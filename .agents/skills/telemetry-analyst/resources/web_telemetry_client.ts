// WHY(platform): Chromium and WebKit cap in-flight keepalive fetch bodies at 64 KiB, so pagehide flushes send a <= 48 KiB prefix.
// WHY(invariant): ePrivacy Art. 5(3) / UK AADC: `opted_out` means zero storage reads/writes and zero network I/O before opt-in.
export type ConsentTier = "opted_out" | "strictly_necessary" | "consented_analytics";

export interface TelemetryClientOptions {
  collectorBaseUrl: string;
  buildSha: string;
  rulesetRev: string;
  flushIntervalMs?: number;
}

const MAX_QUEUE_EVENTS = 1024;
const HIGH_WATERMARK = 820;
const BATCH_MAX_EVENTS = 200;
const MAX_RAW_BYTES = 524288;
const MAX_GZIP_BYTES = 131072;
const RATIO_THRESHOLD = 65536;
const MAX_GZIP_RATIO = 20;
const KEEPALIVE_SAFE_BYTES = 49152;

export class WebTelemetryClient {
  private consent: ConsentTier = "opted_out";
  private sessionId = "";
  private playerHash = "";
  private bearerToken = "";
  private eventSeq = 0;
  private droppedTotal = 0;
  private bootMonoMs = performance.now();
  private queue: Record<string, unknown>[] = [];
  private revocation = 0;
  private downgrade = 0;
  private keepaliveSlice: { prefix: string; bytes: number }[] = [];
  private keepaliveBytes = 0;
  private flushing = false;
  private sessionPromise: Promise<void> | null = null;
  private timerId: ReturnType<typeof setInterval> | null = null;
  private readonly opts: TelemetryClientOptions;
  private readonly baseUrl: string;
  private readonly encoder = new TextEncoder();

  constructor(opts: TelemetryClientOptions) {
    this.opts = opts;
    this.baseUrl = opts.collectorBaseUrl.replace(/\/+$/, "");
    this.rotateVolatileSession();
    if (typeof document !== "undefined") {
      document.addEventListener("visibilitychange", () => {
        if (document.visibilityState === "hidden") this.flushKeepaliveSync();
      });
    }
    if (typeof window !== "undefined") {
      window.addEventListener("pagehide", () => this.flushKeepaliveSync());
    }
  }

  public async setConsent(tier: ConsentTier): Promise<void> {
    if (tier === "strictly_necessary" && this.consent === "consented_analytics") {
      this.downgrade++;
      this.queue = this.queue.filter(ev => ev.consent_tier === tier);
      this.rebuildKeepaliveSlice();
    }
    this.consent = tier;
    if (tier === "opted_out") {
      this.revocation++;
      this.sessionPromise = null;
      this.queue = [];
      this.resetKeepaliveSlice();
      this.bearerToken = "";
      if (this.timerId !== null) clearInterval(this.timerId);
      this.timerId = null;
      return;
    }
    const generation = this.revocation;
    if (!this.bearerToken) await this.openSession();
    if (generation === this.revocation && this.timerId === null) {
      this.timerId = setInterval(() => void this.flushAsync(), this.opts.flushIntervalMs ?? 20_000);
    }
  }

  public emit(eventName: string, payload: Record<string, unknown>, priority: 0 | 1 | 2 = 1, necessary = false): void {
    if (this.consent === "opted_out") return;
    if (this.consent === "strictly_necessary" && !necessary) return;

    if (this.queue.length >= MAX_QUEUE_EVENTS || (this.queue.length >= HIGH_WATERMARK && priority === 2)) {
      this.droppedTotal += 1;
      return;
    }

    const monoMs = Math.max(0, Math.round(performance.now() - this.bootMonoMs));
    const ev = {
      schema_version: "1.0.0",
      event_id: crypto.randomUUID(),
      event_name: eventName,
      session_id: this.sessionId,
      player_hash: this.playerHash,
      event_seq: this.eventSeq++,
      session_mono_ms: monoMs,
      batch_sent_mono_ms: monoMs,
      client_ts_ms: Date.now(),
      build_sha: this.opts.buildSha,
      platform: "web",
      engine: "web_ts",
      ruleset_rev: this.opts.rulesetRev,
      consent_tier: necessary ? "strictly_necessary" : "consented_analytics",
      source_trust: "c2s_unattested",
      priority,
      client_dropped_events_total: this.droppedTotal,
      payload,
    };
    this.queue.push(ev);

    // WHY(invariant): `keepaliveSlice` only grows contiguously from index 0 so `flushKeepaliveSync` splices the exact sent prefix.
    if (this.keepaliveSlice.length === this.queue.length - 1) this.cacheKeepaliveLine(ev);
  }

  public async flushAsync(): Promise<void> {
    if (this.consent === "opted_out" || this.queue.length === 0 || this.flushing) return;
    const generation = this.revocation;
    if (!this.bearerToken) {
      await this.openSession();
      if (generation !== this.revocation || !this.bearerToken || this.flushing) return;
    }
    const tierRevision = this.downgrade;
    this.flushing = true;
    try {
      const batchMonoMs = Math.max(0, Math.round(performance.now() - this.bootMonoMs));
      const rawBatch = [];
      const lines = [];
      let rawBytes = 0;
      let consumed = 0;
      for (const ev of this.queue) {
        if (rawBatch.length === BATCH_MAX_EVENTS) break;
        const line = JSON.stringify({ ...ev, batch_sent_mono_ms: batchMonoMs }) + "\n";
        const size = this.encoder.encode(line).byteLength;
        if (size > MAX_RAW_BYTES) {
          this.droppedTotal++;
          consumed++;
          continue;
        }
        if (rawBytes + size > MAX_RAW_BYTES) break;
        rawBytes += size;
        rawBatch.push(ev);
        lines.push(line);
        consumed++;
      }
      this.queue.splice(0, consumed);
      this.rebuildKeepaliveSlice();
      if (rawBatch.length === 0) return;
      const ndjson = lines.join("");

      let body: BodyInit = ndjson;
      const headers: Record<string, string> = {
        Authorization: `Bearer ${this.bearerToken}`,
        "Content-Type": "application/x-ndjson",
      };

      if (typeof CompressionStream !== "undefined") {
        try {
          const stream = new Blob([ndjson]).stream().pipeThrough(new CompressionStream("gzip"));
          const gzip = await new Response(stream).arrayBuffer();
          if (gzip.byteLength <= MAX_GZIP_BYTES && (rawBytes <= RATIO_THRESHOLD || rawBytes <= gzip.byteLength * MAX_GZIP_RATIO)) {
            body = gzip;
            headers["Content-Encoding"] = "gzip";
          }
        } catch {
          body = ndjson;
        }
      }

      if (generation !== this.revocation) return;
      if (tierRevision !== this.downgrade) {
        this.requeueFront(rawBatch, tierRevision);
        return;
      }
      const res = await fetch(`${this.baseUrl}/v1/telemetry/batch`, {
        method: "POST",
        headers,
        body,
      }).catch(() => null);

      if (generation !== this.revocation) return;
      const status = res ? res.status : 0;
      if (status === 401) {
        this.bearerToken = "";
        this.requeueFront(rawBatch, tierRevision);
      } else if (!res || status >= 500 || status === 429) {
        this.requeueFront(rawBatch, tierRevision);
      }
    } finally {
      this.flushing = false;
    }
  }

  private flushKeepaliveSync(): void {
    if (this.consent === "opted_out" || !this.bearerToken) return;
    const sentMono = Math.max(0, Math.round(performance.now() - this.bootMonoMs));
    const suffix = ',"batch_sent_mono_ms":' + sentMono + '}\n';
    const lines = [];
    let bytes = 0;
    for (const line of this.keepaliveSlice) {
      bytes += line.bytes + suffix.length;
      if (bytes > KEEPALIVE_SAFE_BYTES) break;
      lines.push(line.prefix + suffix);
    }
    const sentCount = lines.length;
    if (!sentCount) return;
    const payload = lines.join("");
    this.queue.splice(0, sentCount);
    this.rebuildKeepaliveSlice();

    void fetch(`${this.baseUrl}/v1/telemetry/batch`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${this.bearerToken}`,
        "Content-Type": "application/x-ndjson",
      },
      body: payload,
      keepalive: true,
    }).catch(() => undefined);
  }

  private requeueFront(events: Record<string, unknown>[], tierRevision: number): void {
    if (tierRevision !== this.downgrade) events = events.filter(ev => ev.consent_tier === "strictly_necessary");
    const room = Math.max(0, MAX_QUEUE_EVENTS - this.queue.length);
    if (room === 0) {
      this.droppedTotal += events.length;
      return;
    }
    const toKeep = events.slice(0, room);
    this.droppedTotal += events.length - toKeep.length;
    this.queue.unshift(...toKeep);
    this.rebuildKeepaliveSlice();
  }

  private resetKeepaliveSlice(): void {
    this.keepaliveSlice = [];
    this.keepaliveBytes = 0;
  }

  private cacheKeepaliveLine(ev: Record<string, unknown>): boolean {
    const { batch_sent_mono_ms, ...rest } = ev;
    const prefix = JSON.stringify(rest).slice(0, -1);
    const prefixBytes = this.encoder.encode(prefix).byteLength;
    const bytes = prefixBytes + ',"batch_sent_mono_ms":0}\n'.length;
    if (this.keepaliveBytes + bytes > KEEPALIVE_SAFE_BYTES) return false;
    this.keepaliveSlice.push({ prefix, bytes: prefixBytes });
    this.keepaliveBytes += bytes;
    return true;
  }

  private rebuildKeepaliveSlice(): void {
    this.resetKeepaliveSlice();
    for (const ev of this.queue) {
      if (!this.cacheKeepaliveLine(ev)) break;
    }
  }

  private async openSession(): Promise<void> {
    if (this.consent === "opted_out") return;
    if (this.sessionPromise) return this.sessionPromise;
    const generation = this.revocation;
    this.sessionPromise = (async () => {
      const res = await fetch(`${this.baseUrl}/v1/telemetry/session`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ build_sha: this.opts.buildSha, platform: "web" }),
      }).catch(() => null);
      if (!res || !res.ok || generation !== this.revocation) return;
      const data = (await res.json().catch(() => null)) as {
        token?: string;
        session_id?: string;
        player_hash?: string;
      } | null;
      if (!data || !data.token || generation !== this.revocation) return;
      this.bearerToken = data.token;
      if (data.session_id) this.sessionId = data.session_id;
      if (data.player_hash) this.playerHash = data.player_hash;
    })().finally(() => {
      if (generation === this.revocation) this.sessionPromise = null;
    });
    return this.sessionPromise;
  }

  private rotateVolatileSession(): void {
    this.sessionId = "s_" + crypto.randomUUID().replace(/-/g, "").slice(0, 24);
    this.playerHash = `anon_session:${this.sessionId}`;
    this.bootMonoMs = performance.now();
    this.eventSeq = 0;
  }
}
