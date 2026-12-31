using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Text;
using Unity.Collections;
using Unity.Profiling;
using UnityEngine;
using UnityEngine.Networking;

namespace Studio.Telemetry
{
    // WHY(perf): Unity Mono puts allocations over 85 KB on the Large Object Heap, so uploads go through UploadHandlerRaw(NativeArray<byte>).
    public sealed class TelemetryClient : MonoBehaviour {
        public enum ConsentState { OptedOut = 0, StrictlyNecessaryOnly = 1, ConsentedAnalytics = 2 }

        [Serializable]
        private struct SessionRequest {
            public string build_sha, platform, provider_uid, platform_ticket;
        }

        [Serializable]
        private struct SessionResponse {
#pragma warning disable 0649
            public string token, session_id, player_hash;
            public long server_ts_ms;
            public int expires_in_sec;
#pragma warning restore 0649
        }

        [SerializeField] private string collectorBaseUrl = "http://127.0.0.1:8787";
        [SerializeField] private string buildSha = "dev-local";
        [SerializeField] private string rulesetRev = "0.1.0";
        [SerializeField] private float flushIntervalSec = 20f;

        private const int MaxQueueEvents = 2048, HighWatermark = 1638, BatchMaxEvents = 200;
        private const int MaxSpoolSegments = 8, MaxRawBytes = 524288;
        private int _revocation, _downgrade;
        [Serializable] private sealed class Tier { public string consent_tier = string.Empty; }

        public ConsentState CurrentConsent { get; private set; } = ConsentState.OptedOut;

        private readonly List<string> _pendingLines = new(256);
        private readonly Stopwatch _monoClock = Stopwatch.StartNew();
        private ProfilerRecorder _mainThreadTimeRecorder, _gcAllocRecorder;
        private string _platformName = "windows";
        private string _sessionId, _playerHash;
        private string _bearerToken = string.Empty;
        private string _providerUid = string.Empty;
        private string _platformTicket = string.Empty;
        private double _tokenExpiresAtRealtime;
        private int _eventSeq, _droppedTotal;
        private float _flushTimer;
        private bool _inFlight, _sessionHandshakeInFlight;

        private void Awake() {
            DontDestroyOnLoad(gameObject);
            _platformName = DetectPlatformName();
            RotateVolatileSession();
            _mainThreadTimeRecorder = ProfilerRecorder.StartNew(ProfilerCategory.Internal, "Main Thread", 15);
            _gcAllocRecorder = ProfilerRecorder.StartNew(ProfilerCategory.Memory, "GC Allocated In Frame", 15);
        }

        private void OnDestroy() {
            _mainThreadTimeRecorder.Dispose();
            _gcAllocRecorder.Dispose();
        }

        public void SetSessionCredentials(string bearerToken, string sessionId = null, string playerHash = null, int expiresInSec = 900) {
            _bearerToken = bearerToken ?? string.Empty;
            if (!string.IsNullOrEmpty(sessionId)) _sessionId = sessionId;
            if (!string.IsNullOrEmpty(playerHash)) _playerHash = playerHash;
            _tokenExpiresAtRealtime = string.IsNullOrEmpty(_bearerToken) ? 0.0
                : Time.realtimeSinceStartupAsDouble + Math.Max(30, expiresInSec - 30);
        }

        public void SetPlatformAttestation(string providerUid, string platformTicket) {
            _providerUid = providerUid ?? string.Empty;
            _platformTicket = platformTicket ?? string.Empty;
        }

        public void SetConsent(ConsentState state) {
            if (state == ConsentState.StrictlyNecessaryOnly && CurrentConsent == ConsentState.ConsentedAnalytics) {
                ++_downgrade;
                _pendingLines.RemoveAll(line => !Necessary(line));
            }
            CurrentConsent = state;
            if (state == ConsentState.OptedOut) {
                ++_revocation;
                _pendingLines.Clear();
                SetSessionCredentials(string.Empty);
                return;
            }
            if (NeedsSessionRefresh()) _ = EnsureSessionAndDrainAsync();
        }

        public void EmitJsonPayload(string eventName, string payloadJsonObject, int priority = 1, bool strictlyNecessary = false) {
            if (CurrentConsent == ConsentState.OptedOut) return;
            if (CurrentConsent == ConsentState.StrictlyNecessaryOnly && !strictlyNecessary) return;
            if (_pendingLines.Count >= MaxQueueEvents || (_pendingLines.Count >= HighWatermark && priority >= 2)
                || !CompactObject(payloadJsonObject, out string safePayload)) {
                _droppedTotal++;
                return;
            }
            long monoMs = _monoClock.ElapsedMilliseconds, clientTsMs = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
            string consentTier = strictlyNecessary ? "strictly_necessary" : "consented_analytics";
            string line =
                $"{{\"schema_version\":\"1.0.0\",\"event_id\":\"{Guid.NewGuid():D}\",\"event_name\":\"{EscapeJson(eventName)}\"," +
                $"\"session_id\":\"{_sessionId}\",\"player_hash\":\"{_playerHash}\",\"event_seq\":{_eventSeq++}," +
                $"\"session_mono_ms\":{monoMs},\"client_ts_ms\":{clientTsMs}," +
                $"\"build_sha\":\"{EscapeJson(buildSha)}\",\"platform\":\"{_platformName}\",\"engine\":\"unity6\"," +
                $"\"ruleset_rev\":\"{EscapeJson(rulesetRev)}\",\"consent_tier\":\"{consentTier}\"," +
                $"\"source_trust\":\"c2s_unattested\",\"priority\":{Math.Clamp(priority, 0, 2)}," +
                $"\"client_dropped_events_total\":{_droppedTotal},\"payload\":{safePayload}}}";
            if (Encoding.UTF8.GetByteCount(line) + 48 > MaxRawBytes) _droppedTotal++;
            else _pendingLines.Add(line);
        }

        private void Update() {
            if (CurrentConsent == ConsentState.OptedOut) return;
            _flushTimer += Time.unscaledDeltaTime;
            if (!_inFlight && (_flushTimer >= flushIntervalSec || _pendingLines.Count >= BatchMaxEvents)) {
                _flushTimer = 0f;
                if (_pendingLines.Count > 0 || HasSpoolSegments()) _ = FlushBatchAsync();
            }
        }

        private void OnApplicationPause(bool paused) {
            if (paused) SpoolPendingSync();
            else if (CurrentConsent != ConsentState.OptedOut) {
                // WHY(platform): Unity resume drops the volatile session token so a stale JWT is never replayed after suspend.
                SetSessionCredentials(string.Empty);
                RotateVolatileSession();
                _ = EnsureSessionAndDrainAsync();
            }
        }

        private void OnApplicationQuit() => SpoolPendingSync();

        private bool NeedsSessionRefresh() =>
            string.IsNullOrEmpty(_bearerToken) || Time.realtimeSinceStartupAsDouble >= _tokenExpiresAtRealtime;

        private async Awaitable EnsureSessionAndDrainAsync() {
            if (await EnsureSessionAsync() && !_inFlight && HasSpoolSegments()) await FlushBatchAsync();
        }

        public async Awaitable<bool> EnsureSessionAsync() {
            if (CurrentConsent == ConsentState.OptedOut) return false;
            if (!NeedsSessionRefresh()) return true;
            if (_sessionHandshakeInFlight) return false;
            int generation = _revocation;
            _sessionHandshakeInFlight = true;
            try {
                var reqBody = new SessionRequest {
                    build_sha = buildSha, platform = _platformName,
                    provider_uid = _providerUid, platform_ticket = _platformTicket
                };
                byte[] utf8 = Encoding.UTF8.GetBytes(JsonUtility.ToJson(reqBody));
                using var nativeBody = new NativeArray<byte>(utf8, Allocator.Persistent);
                using var req = new UnityWebRequest(GetBaseUrl() + "/v1/telemetry/session", UnityWebRequest.kHttpVerbPOST);
                req.uploadHandler = new UploadHandlerRaw(nativeBody, false);
                req.downloadHandler = new DownloadHandlerBuffer();
                req.SetRequestHeader("Content-Type", "application/json");
                await req.SendWebRequest();
                if (generation != _revocation || CurrentConsent == ConsentState.OptedOut) return false;
                if (req.result != UnityWebRequest.Result.Success || req.responseCode < 200 || req.responseCode >= 300) return false;
                SessionResponse parsed = JsonUtility.FromJson<SessionResponse>(req.downloadHandler.text);
                if (string.IsNullOrEmpty(parsed.token)) return false;
                SetSessionCredentials(parsed.token,
                    string.IsNullOrEmpty(parsed.session_id) ? _sessionId : parsed.session_id,
                    string.IsNullOrEmpty(parsed.player_hash) ? _playerHash : parsed.player_hash,
                    parsed.expires_in_sec > 0 ? parsed.expires_in_sec : 900);
                return true;
            } finally { _sessionHandshakeInFlight = false; }
        }

        private async Awaitable FlushBatchAsync() {
            if (_inFlight || CurrentConsent == ConsentState.OptedOut) return;
            int generation = _revocation;
            _inFlight = true;
            try {
                if (!await EnsureSessionAsync()) {
                    if (CurrentConsent != ConsentState.OptedOut) SpoolPendingSync();
                    return;
                }
                if (generation != _revocation) return;
                await DrainOneSpoolSegmentAsync();
                if (generation != _revocation) return;
                if (CurrentConsent == ConsentState.OptedOut || _pendingLines.Count == 0 || string.IsNullOrEmpty(_bearerToken)) return;
                int tier = _downgrade;
                string joined = Prefix(_pendingLines, ",\"batch_sent_mono_ms\":" + _monoClock.ElapsedMilliseconds, out int count, BatchMaxEvents);
                var removed = _pendingLines.GetRange(0, count);
                _pendingLines.RemoveRange(0, count);
                long statusCode = await UploadNdjsonAsync(joined);
                if (generation != _revocation || CurrentConsent == ConsentState.OptedOut || Terminal(statusCode)) return;
                if (tier != _downgrade || !WriteSpoolSegment(Encoding.UTF8.GetBytes(joined))) {
                    if (tier != _downgrade) removed.RemoveAll(line => !Necessary(line));
                    int room = MaxQueueEvents - _pendingLines.Count;
                    if (removed.Count > room) {
                        _droppedTotal += removed.Count - room;
                        removed.RemoveRange(room, removed.Count - room);
                    }
                    _pendingLines.InsertRange(0, removed);
                }
            } finally { _inFlight = false; }
        }

        private async Awaitable DrainOneSpoolSegmentAsync() {
            string spoolDir = GetSpoolDirectory();
            if (!Directory.Exists(spoolDir) || string.IsNullOrEmpty(_bearerToken)) return;
            string[] segments = Directory.GetFiles(spoolDir, "seg_*.jsonl");
            if (segments.Length == 0) return;
            Array.Sort(segments, StringComparer.Ordinal);
            string oldest = segments[0];
            int generation = _revocation;
            int tier = _downgrade;
            await Awaitable.BackgroundThreadAsync();
            string content;
            try {
                content = File.ReadAllText(oldest, Encoding.UTF8);
            } catch {
                await Awaitable.MainThreadAsync();
                return;
            }
            await Awaitable.MainThreadAsync();
            if (generation != _revocation || CurrentConsent == ConsentState.OptedOut) return;
            var rows = new List<string>();
            foreach (var line in content.Split('\n')) {
                if (string.IsNullOrWhiteSpace(line)) continue;
                if ((tier != _downgrade || CurrentConsent == ConsentState.StrictlyNecessaryOnly) && !Necessary(line)) continue;
                if (Encoding.UTF8.GetByteCount(line) + 1 > MaxRawBytes) { ++_droppedTotal; continue; }
                rows.Add(line);
            }
            while (rows.Count > 0) {
                string batch = Prefix(rows, null, out int count);
                long statusCode = await UploadNdjsonAsync(batch);
                if (generation != _revocation || CurrentConsent == ConsentState.OptedOut || !Terminal(statusCode)) return;
                rows.RemoveRange(0, count);
                if (tier != _downgrade) rows.RemoveAll(line => !Necessary(line));
                if (rows.Count > 0 && !Publish(oldest, Encoding.UTF8.GetBytes(string.Join("\n", rows) + "\n"), true)) return;
            }
            TryDeleteFile(oldest);
        }

        private static bool Terminal(long code) => (code >= 200 && code < 300) || code == 400 || code == 413 || code == 422;

        private static bool Necessary(string line) {
            try { return JsonUtility.FromJson<Tier>(line)?.consent_tier == "strictly_necessary"; }
            catch (ArgumentException) { return false; }
        }

        private async Awaitable<long> UploadNdjsonAsync(string ndjson) {
            // WHY(platform): Unity 6 Awaitable.BackgroundThreadAsync moves gzip off the main thread, keeping compression out of frame time.
            int generation = _revocation;
            int tier = _downgrade;
            await Awaitable.BackgroundThreadAsync();
            byte[] raw = Encoding.UTF8.GetBytes(ndjson);
            byte[] compressed = CompressGzipUtf8(raw);
            bool gzip = compressed.Length <= 131072 && (raw.Length <= 65536 || raw.Length <= compressed.Length * 20);
            await Awaitable.MainThreadAsync();
            if (generation != _revocation || tier != _downgrade || CurrentConsent == ConsentState.OptedOut || string.IsNullOrEmpty(_bearerToken)) return 0;
            using var nativeSlice = new NativeArray<byte>(gzip ? compressed : raw, Allocator.Persistent);
            using var req = new UnityWebRequest(GetBaseUrl() + "/v1/telemetry/batch", UnityWebRequest.kHttpVerbPOST);
            req.uploadHandler = new UploadHandlerRaw(nativeSlice, false);
            req.downloadHandler = new DownloadHandlerBuffer();
            req.SetRequestHeader("Authorization", "Bearer " + _bearerToken);
            req.SetRequestHeader("Content-Type", "application/x-ndjson");
            if (gzip) req.SetRequestHeader("Content-Encoding", "gzip");
            await req.SendWebRequest();
            long statusCode = Math.Max(0, req.responseCode);
            if (statusCode == 401 && generation == _revocation) {
                _bearerToken = string.Empty;
                _tokenExpiresAtRealtime = 0.0;
            }
            return statusCode;
        }

        private static byte[] CompressGzipUtf8(byte[] raw) {
            using var ms = new MemoryStream(Math.Max(256, raw.Length / 2));
            using (var gz = new GZipStream(ms, System.IO.Compression.CompressionLevel.Fastest, leaveOpen: true))
                gz.Write(raw, 0, raw.Length);
            return ms.ToArray();
        }

        private static string Prefix(List<string> lines, string metadata, out int count, int limit = int.MaxValue) {
            var sb = new StringBuilder();
            int bytes = 0;
            count = 0;
            foreach (string line in lines) {
                string row = metadata == null ? line : line[..^1] + metadata + "}";
                bytes += Encoding.UTF8.GetByteCount(row) + 1;
                if (bytes > MaxRawBytes) break;
                sb.Append(row).Append('\n');
                if (++count >= limit) break;
            }
            return sb.ToString();
        }

        private void SpoolPendingSync() {
            while (_pendingLines.Count > 0 && CurrentConsent != ConsentState.OptedOut) {
                string joined = Prefix(_pendingLines, ",\"persisted_session_flag\":true", out int count);
                if (!WriteSpoolSegment(Encoding.UTF8.GetBytes(joined))) return;
                _pendingLines.RemoveRange(0, count);
            }
        }

        private string GetSpoolDirectory() => Path.Combine(Application.persistentDataPath, "telemetry_spool");

        private bool HasSpoolSegments() {
            string spoolDir = GetSpoolDirectory();
            return Directory.Exists(spoolDir) && Directory.GetFiles(spoolDir, "seg_*.jsonl").Length > 0;
        }

        private static bool Publish(string path, byte[] bytes, bool replace) {
            string temp = path + "." + Guid.NewGuid().ToString("N") + ".tmp";
            try {
                using (var stream = new FileStream(temp, FileMode.CreateNew, FileAccess.Write)) {
                    stream.Write(bytes, 0, bytes.Length);
                    stream.Flush(true);
                    if (stream.Length != bytes.Length) return false;
                }
                if (replace) File.Replace(temp, path, null);
                else File.Move(temp, path);
                return true;
            } catch (Exception ex) when (ex is IOException || ex is UnauthorizedAccessException || ex is NotSupportedException) {
                return false;
            } finally { TryDeleteFile(temp); }
        }

        private bool WriteSpoolSegment(byte[] utf8Bytes) {
            if (CurrentConsent == ConsentState.OptedOut || utf8Bytes.Length == 0 || utf8Bytes.Length > MaxRawBytes) return false;
            string spoolDir = GetSpoolDirectory();
            string[] existing;
            try {
                Directory.CreateDirectory(spoolDir);
                existing = Directory.GetFiles(spoolDir, "seg_*.jsonl");
            } catch (Exception ex) when (ex is IOException || ex is UnauthorizedAccessException) { return false; }
            Array.Sort(existing, StringComparer.Ordinal);
            string path = Path.Combine(spoolDir, $"seg_{DateTime.UtcNow.Ticks}_{Guid.NewGuid():N}.jsonl");
            if (!Publish(path, utf8Bytes, false)) return false;
            for (int i = 0; i <= existing.Length - MaxSpoolSegments; i++) TryDeleteFile(existing[i]);
            return true;
        }

        private string GetBaseUrl() => string.IsNullOrEmpty(collectorBaseUrl) ? string.Empty : collectorBaseUrl.TrimEnd('/');

        private static void TryDeleteFile(string path) {
            try { File.Delete(path); }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }

        private static string DetectPlatformName() => Application.platform switch {
            RuntimePlatform.WindowsPlayer or RuntimePlatform.WindowsEditor or RuntimePlatform.WindowsServer => "windows",
            RuntimePlatform.LinuxPlayer or RuntimePlatform.LinuxEditor or RuntimePlatform.LinuxServer =>
                    !string.IsNullOrEmpty(Environment.GetEnvironmentVariable("SteamDeck")) ? "steamos_deck" : "linux",
            RuntimePlatform.OSXPlayer or RuntimePlatform.OSXEditor or RuntimePlatform.OSXServer => "macos",
            RuntimePlatform.IPhonePlayer => "ios",
            RuntimePlatform.Android => "android",
            RuntimePlatform.PS5 => "ps5",
            RuntimePlatform.GameCoreXboxOne or RuntimePlatform.GameCoreXboxSeries => "xbox_gdk",
            RuntimePlatform.Switch => "switch",
            RuntimePlatform.WebGLPlayer => "web",
            _ => "windows",
        };

        private static bool CompactObject(string text, out string result) {
            result = "{}";
            if (string.IsNullOrWhiteSpace(text)) return true;
            var output = new StringBuilder(text.Length);
            int i = 0;
            char Peek() => i < text.Length ? text[i] : '\0';
            void Space() { while (i < text.Length && " \t\r\n".IndexOf(text[i]) >= 0) i++; }
            bool Take(char c) {
                if (Peek() != c) return false;
                output.Append(text[i++]);
                return true;
            }
            bool Quoted() {
                if (!Take('"')) return false;
                while (i < text.Length) {
                    if (Take('"')) return true;
                    if (Take('\\')) {
                        if (Take('u')) {
                            for (int j = 0; j < 4; j++) {
                                if (!Uri.IsHexDigit(Peek())) return false;
                                output.Append(text[i++]);
                            }
                            continue;
                        }
                        if ("\"\\/bfnrt".IndexOf(Peek()) < 0) return false;
                    }
                    if (Peek() < ' ') return false;
                    output.Append(text[i++]);
                }
                return false;
            }
            bool Digits() {
                int start = i;
                while (Peek() >= '0' && Peek() <= '9') output.Append(text[i++]);
                return start < i;
            }
            bool Value(int depth) {
                Space();
                if (depth > 64) return false;
                if (Peek() == '"') return Quoted();
                bool obj = Take('{');
                if (obj || Take('[')) {
                    char end = obj ? '}' : ']';
                    Space();
                    if (Take(end)) return true;
                    do {
                        Space();
                        if (obj) {
                            if (!Quoted()) return false;
                            Space();
                            if (!Take(':')) return false;
                        }
                        if (!Value(depth + 1)) return false;
                        Space();
                    } while (Take(','));
                    return Take(end);
                }
                if (Peek() == 't' || Peek() == 'f' || Peek() == 'n') {
                    string word = Peek() == 't' ? "true" : Peek() == 'f' ? "false" : "null";
                    foreach (char c in word) if (!Take(c)) return false;
                    return true;
                }
                Take('-');
                if (!Take('0') && !Digits()) return false;
                if (Take('.') && !Digits()) return false;
                if (!Take('e') && !Take('E')) return true;
                if (!Take('-')) Take('+');
                return Digits();
            }
            Space();
            if (Peek() != '{' || !Value(0)) return false;
            Space();
            if (i != text.Length) return false;
            result = output.ToString();
            return true;
        }


        private static string EscapeJson(string s) {
            if (string.IsNullOrEmpty(s)) return string.Empty;
            var sb = new StringBuilder(s.Length + 8);
            foreach (char ch in s) {
                switch (ch) {
                    case '\\': sb.Append("\\\\"); break;
                    case '"': sb.Append("\\\""); break;
                    case '\n': sb.Append("\\n"); break;
                    case '\r': sb.Append("\\r"); break;
                    case '\t': sb.Append("\\t"); break;
                    default:
                        if (ch < 0x20) sb.Append($"\\u{(int)ch:x4}");
                        else sb.Append(ch);
                        break;
                }
            }
            return sb.ToString();
        }

        private void RotateVolatileSession() {
            _sessionId = "s_" + Guid.NewGuid().ToString("N")[..24];
            _playerHash = "anon_session:" + _sessionId;
            _eventSeq = 0;
            _monoClock.Restart();
        }
    }
}
