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
    public sealed class TelemetryClient : MonoBehaviour
    {
        public enum ConsentState { OptedOut = 0, StrictlyNecessaryOnly = 1, ConsentedAnalytics = 2 }

        [Serializable]
        private struct SessionRequest
        {
            public string build_sha;
            public string platform;
            public string provider_uid;
            public string platform_ticket;
        }

        [Serializable]
        private struct SessionResponse
        {
#pragma warning disable 0649
            public string token;
            public string session_id;
            public string player_hash;
            public long server_ts_ms;
            public int expires_in_sec;
#pragma warning restore 0649
        }

        [SerializeField] private string collectorBaseUrl = "http://127.0.0.1:8787";
        [SerializeField] private string buildSha = "dev-local";
        [SerializeField] private string rulesetRev = "0.1.0";
        [SerializeField] private float flushIntervalSec = 20f;

        private const int MaxQueueEvents = 2048;
        private const int HighWatermark = 1638;
        private const int BatchMaxEvents = 200;
        private const int MaxSpoolSegments = 8;

        public ConsentState CurrentConsent { get; private set; } = ConsentState.OptedOut;

        private readonly List<string> _pendingLines = new(256);
        private readonly Stopwatch _monoClock = Stopwatch.StartNew();
        private ProfilerRecorder _mainThreadTimeRecorder;
        private ProfilerRecorder _gcAllocRecorder;
        private string _platformName = "windows";
        private string _sessionId;
        private string _playerHash;
        private string _bearerToken = string.Empty;
        private string _providerUid = string.Empty;
        private string _platformTicket = string.Empty;
        private double _tokenExpiresAtRealtime;
        private int _eventSeq;
        private int _droppedTotal;
        private float _flushTimer;
        private bool _inFlight;
        private bool _sessionHandshakeInFlight;

        private void Awake()
        {
            DontDestroyOnLoad(gameObject);
            _platformName = DetectPlatformName();
            RotateVolatileSession();
            _mainThreadTimeRecorder = ProfilerRecorder.StartNew(ProfilerCategory.Internal, "Main Thread", 15);
            _gcAllocRecorder = ProfilerRecorder.StartNew(ProfilerCategory.Memory, "GC Allocated In Frame", 15);
        }

        private void OnDestroy()
        {
            _mainThreadTimeRecorder.Dispose();
            _gcAllocRecorder.Dispose();
        }

        public void SetSessionCredentials(string bearerToken, string sessionId = null, string playerHash = null, int expiresInSec = 900)
        {
            _bearerToken = bearerToken ?? string.Empty;
            if (!string.IsNullOrEmpty(sessionId)) _sessionId = sessionId;
            if (!string.IsNullOrEmpty(playerHash)) _playerHash = playerHash;
            _tokenExpiresAtRealtime = string.IsNullOrEmpty(_bearerToken)
                ? 0.0
                : Time.realtimeSinceStartupAsDouble + Math.Max(30, expiresInSec - 30);
        }

        public void SetPlatformAttestation(string providerUid, string platformTicket)
        {
            _providerUid = providerUid ?? string.Empty;
            _platformTicket = platformTicket ?? string.Empty;
        }

        public void SetConsent(ConsentState state)
        {
            CurrentConsent = state;
            if (state == ConsentState.OptedOut)
            {
                _pendingLines.Clear();
                _bearerToken = string.Empty;
                _tokenExpiresAtRealtime = 0.0;
                return;
            }
            if (NeedsSessionRefresh())
            {
                _ = EnsureSessionAndDrainAsync();
            }
        }

        public void EmitJsonPayload(string eventName, string payloadJsonObject, int priority = 1, bool strictlyNecessary = false)
        {
            if (CurrentConsent == ConsentState.OptedOut) return;
            if (CurrentConsent == ConsentState.StrictlyNecessaryOnly && !strictlyNecessary) return;

            if (_pendingLines.Count >= MaxQueueEvents || (_pendingLines.Count >= HighWatermark && priority >= 2))
            {
                _droppedTotal++;
                return;
            }

            long monoMs = _monoClock.ElapsedMilliseconds;
            long clientTsMs = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
            string consentTier = strictlyNecessary ? "strictly_necessary" : "consented_analytics";
            string safeEvent = EscapeJson(eventName);
            string safePayload = string.IsNullOrWhiteSpace(payloadJsonObject) ? "{}" : payloadJsonObject;
            string line =
                $"{{\"schema_version\":\"1.0.0\",\"event_id\":\"{Guid.NewGuid():D}\",\"event_name\":\"{safeEvent}\"," +
                $"\"session_id\":\"{_sessionId}\",\"player_hash\":\"{_playerHash}\",\"event_seq\":{_eventSeq++}," +
                $"\"session_mono_ms\":{monoMs},\"client_ts_ms\":{clientTsMs}," +
                $"\"build_sha\":\"{EscapeJson(buildSha)}\",\"platform\":\"{_platformName}\",\"engine\":\"unity6\"," +
                $"\"ruleset_rev\":\"{EscapeJson(rulesetRev)}\",\"consent_tier\":\"{consentTier}\"," +
                $"\"source_trust\":\"c2s_unattested\",\"priority\":{Math.Clamp(priority, 0, 2)}," +
                $"\"client_dropped_events_total\":{_droppedTotal},\"payload\":{safePayload}}}";
            _pendingLines.Add(line);
        }

        private void Update()
        {
            if (CurrentConsent == ConsentState.OptedOut) return;
            _flushTimer += Time.unscaledDeltaTime;
            if (!_inFlight && (_flushTimer >= flushIntervalSec || _pendingLines.Count >= BatchMaxEvents))
            {
                _flushTimer = 0f;
                if (_pendingLines.Count > 0 || HasSpoolSegments())
                {
                    _ = FlushBatchAsync();
                }
            }
        }

        private void OnApplicationPause(bool paused)
        {
            if (paused)
            {
                SpoolPendingSync();
            }
            else if (CurrentConsent != ConsentState.OptedOut)
            {
                // WHY(platform): Unity resume drops the volatile session token so a stale JWT is never replayed after suspend.
                _bearerToken = string.Empty;
                _tokenExpiresAtRealtime = 0.0;
                RotateVolatileSession();
                _ = EnsureSessionAndDrainAsync();
            }
        }

        private void OnApplicationQuit() => SpoolPendingSync();

        private bool NeedsSessionRefresh()
        {
            return string.IsNullOrEmpty(_bearerToken) || Time.realtimeSinceStartupAsDouble >= _tokenExpiresAtRealtime;
        }

        private async Awaitable EnsureSessionAndDrainAsync()
        {
            if (await EnsureSessionAsync() && !_inFlight && HasSpoolSegments())
            {
                await FlushBatchAsync();
            }
        }

        public async Awaitable<bool> EnsureSessionAsync()
        {
            if (CurrentConsent == ConsentState.OptedOut) return false;
            if (!NeedsSessionRefresh()) return true;
            if (_sessionHandshakeInFlight) return false;

            _sessionHandshakeInFlight = true;
            try
            {
                var reqBody = new SessionRequest
                {
                    build_sha = buildSha,
                    platform = _platformName,
                    provider_uid = _providerUid,
                    platform_ticket = _platformTicket,
                };
                byte[] utf8 = Encoding.UTF8.GetBytes(JsonUtility.ToJson(reqBody));
                using var nativeBody = new NativeArray<byte>(utf8, Allocator.Persistent);
                using var req = new UnityWebRequest(GetBaseUrl() + "/v1/telemetry/session", UnityWebRequest.kHttpVerbPOST);
                req.uploadHandler = new UploadHandlerRaw(nativeBody, false);
                req.downloadHandler = new DownloadHandlerBuffer();
                req.SetRequestHeader("Content-Type", "application/json");

                await req.SendWebRequest();
                if (CurrentConsent == ConsentState.OptedOut) return false;
                if (req.result != UnityWebRequest.Result.Success || req.responseCode < 200 || req.responseCode >= 300)
                {
                    return false;
                }

                SessionResponse parsed = JsonUtility.FromJson<SessionResponse>(req.downloadHandler.text);
                if (string.IsNullOrEmpty(parsed.token)) return false;

                SetSessionCredentials(
                    parsed.token,
                    string.IsNullOrEmpty(parsed.session_id) ? _sessionId : parsed.session_id,
                    string.IsNullOrEmpty(parsed.player_hash) ? _playerHash : parsed.player_hash,
                    parsed.expires_in_sec > 0 ? parsed.expires_in_sec : 900
                );
                return true;
            }
            finally
            {
                _sessionHandshakeInFlight = false;
            }
        }

        private async Awaitable FlushBatchAsync()
        {
            if (_inFlight || CurrentConsent == ConsentState.OptedOut) return;
            _inFlight = true;
            try
            {
                if (!await EnsureSessionAsync())
                {
                    if (CurrentConsent != ConsentState.OptedOut) SpoolPendingSync();
                    return;
                }

                await DrainOneSpoolSegmentAsync();

                if (CurrentConsent == ConsentState.OptedOut || _pendingLines.Count == 0 || string.IsNullOrEmpty(_bearerToken)) return;

                int count = Math.Min(_pendingLines.Count, BatchMaxEvents);
                long batchMonoMs = _monoClock.ElapsedMilliseconds;
                var sb = new StringBuilder(count * 256);
                for (int i = 0; i < count; i++)
                {
                    string line = _pendingLines[i];
                    if (line.Length > 1 && line[^1] == '}')
                    {
                        sb.Append(line, 0, line.Length - 1).Append(",\"batch_sent_mono_ms\":").Append(batchMonoMs).Append("}\n");
                    }
                    else
                    {
                        sb.Append(line).Append('\n');
                    }
                }
                _pendingLines.RemoveRange(0, count);
                string joined = sb.ToString();

                long statusCode = await UploadNdjsonAsync(joined);
                if (CurrentConsent == ConsentState.OptedOut) return;
                if (statusCode == 401)
                {
                    _bearerToken = string.Empty;
                    _tokenExpiresAtRealtime = 0.0;
                    WriteSpoolSegment(Encoding.UTF8.GetBytes(joined));
                }
                else if (statusCode < 200 || statusCode >= 300)
                {
                    if (statusCode != 400 && statusCode != 413 && statusCode != 422)
                    {
                        WriteSpoolSegment(Encoding.UTF8.GetBytes(joined));
                    }
                }
            }
            finally
            {
                _inFlight = false;
            }
        }

        private async Awaitable DrainOneSpoolSegmentAsync()
        {
            string spoolDir = GetSpoolDirectory();
            if (!Directory.Exists(spoolDir) || string.IsNullOrEmpty(_bearerToken)) return;

            string[] segments = Directory.GetFiles(spoolDir, "seg_*.jsonl");
            if (segments.Length == 0) return;
            Array.Sort(segments, StringComparer.Ordinal);
            string oldest = segments[0];

            await Awaitable.BackgroundThreadAsync();
            string content;
            try
            {
                content = File.ReadAllText(oldest, Encoding.UTF8);
            }
            catch
            {
                await Awaitable.MainThreadAsync();
                return;
            }
            await Awaitable.MainThreadAsync();

            if (string.IsNullOrWhiteSpace(content))
            {
                TryDeleteFile(oldest);
                return;
            }

            long statusCode = await UploadNdjsonAsync(content);
            if ((statusCode >= 200 && statusCode < 300) || statusCode == 400 || statusCode == 413 || statusCode == 422)
            {
                TryDeleteFile(oldest);
            }
            else if (statusCode == 401)
            {
                _bearerToken = string.Empty;
                _tokenExpiresAtRealtime = 0.0;
            }
        }

        private async Awaitable<long> UploadNdjsonAsync(string ndjson)
        {
            // WHY(platform): Unity 6 Awaitable.BackgroundThreadAsync moves gzip off the main thread, keeping compression out of frame time.
            await Awaitable.BackgroundThreadAsync();
            byte[] compressed = CompressGzipUtf8(ndjson);
            await Awaitable.MainThreadAsync();

            if (CurrentConsent == ConsentState.OptedOut || string.IsNullOrEmpty(_bearerToken))
            {
                return 0;
            }

            using var nativeSlice = new NativeArray<byte>(compressed, Allocator.Persistent);
            using var req = new UnityWebRequest(GetBaseUrl() + "/v1/telemetry/batch", UnityWebRequest.kHttpVerbPOST);
            req.uploadHandler = new UploadHandlerRaw(nativeSlice, false);
            req.downloadHandler = new DownloadHandlerBuffer();
            req.SetRequestHeader("Authorization", "Bearer " + _bearerToken);
            req.SetRequestHeader("Content-Type", "application/x-ndjson");
            req.SetRequestHeader("Content-Encoding", "gzip");

            await req.SendWebRequest();
            if (req.result == UnityWebRequest.Result.Success)
            {
                return req.responseCode;
            }
            return req.responseCode > 0 ? req.responseCode : 0;
        }

        private static byte[] CompressGzipUtf8(string text)
        {
            byte[] raw = Encoding.UTF8.GetBytes(text);
            using var ms = new MemoryStream(Math.Max(256, raw.Length / 2));
            using (var gz = new GZipStream(ms, System.IO.Compression.CompressionLevel.Fastest, leaveOpen: true))
            {
                gz.Write(raw, 0, raw.Length);
            }
            return ms.ToArray();
        }

        private void SpoolPendingSync()
        {
            if (_pendingLines.Count == 0 || CurrentConsent == ConsentState.OptedOut) return;
            var sb = new StringBuilder(_pendingLines.Count * 256);
            for (int i = 0; i < _pendingLines.Count; i++)
            {
                string line = _pendingLines[i];
                if (line.Length > 1 && line[^1] == '}')
                {
                    sb.Append(line, 0, line.Length - 1).Append(",\"persisted_session_flag\":true}\n");
                }
                else
                {
                    sb.Append(line).Append('\n');
                }
            }
            _pendingLines.Clear();
            WriteSpoolSegment(Encoding.UTF8.GetBytes(sb.ToString()));
        }

        private string GetSpoolDirectory() => Path.Combine(Application.persistentDataPath, "telemetry_spool");

        private bool HasSpoolSegments()
        {
            string spoolDir = GetSpoolDirectory();
            return Directory.Exists(spoolDir) && Directory.GetFiles(spoolDir, "seg_*.jsonl").Length > 0;
        }

        private void WriteSpoolSegment(byte[] utf8Bytes)
        {
            if (CurrentConsent == ConsentState.OptedOut || utf8Bytes == null || utf8Bytes.Length == 0) return;
            string spoolDir = GetSpoolDirectory();
            Directory.CreateDirectory(spoolDir);
            string[] existing = Directory.GetFiles(spoolDir, "seg_*.jsonl");
            Array.Sort(existing, StringComparer.Ordinal);
            for (int i = 0; i <= existing.Length - MaxSpoolSegments; i++)
            {
                TryDeleteFile(existing[i]);
            }
            string path = Path.Combine(spoolDir, $"seg_{DateTimeOffset.UtcNow.ToUnixTimeMilliseconds()}_{Guid.NewGuid().ToString("N")[..6]}.jsonl");
            File.WriteAllBytes(path, utf8Bytes);
        }

        private string GetBaseUrl() => string.IsNullOrEmpty(collectorBaseUrl) ? string.Empty : collectorBaseUrl.TrimEnd('/');

        private static void TryDeleteFile(string path)
        {
            try
            {
                if (File.Exists(path)) File.Delete(path);
            }
            catch
            {
            }
        }

        private static string DetectPlatformName()
        {
            return Application.platform switch
            {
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
        }

        private static string EscapeJson(string s)
        {
            if (string.IsNullOrEmpty(s)) return string.Empty;
            var sb = new StringBuilder(s.Length + 8);
            foreach (char ch in s)
            {
                switch (ch)
                {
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

        private void RotateVolatileSession()
        {
            _sessionId = "s_" + Guid.NewGuid().ToString("N")[..24];
            _playerHash = "anon_session:" + _sessionId;
            _eventSeq = 0;
            _monoClock.Restart();
        }
    }
}
