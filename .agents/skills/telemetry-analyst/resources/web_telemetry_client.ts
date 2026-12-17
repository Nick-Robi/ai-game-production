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
  private keepaliveSlice = "";
  private keepaliveBytes = 0;
  private keepaliveCount = 0;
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
    this.consent = tier;
    if (tier === "opted_out") {
      this.queue = [];
      this.resetKeepaliveSlice();
      this.bearerToken = "";
      if (this.timerId) clearInterval(this.timerId);
      this.timerId = null;
      return;
    }
    if (!this.bearerToken) await this.openSession();
    if (!this.timerId) {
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
    if (this.keepaliveCount === this.queue.length - 1) {
      const line = JSON.stringify(ev) + "\n";
      const lineBytes = this.encoder.encode(line).byteLength;
      if (this.keepaliveBytes + lineBytes <= KEEPALIVE_SAFE_BYTES) {
        this.keepaliveSlice += line;
        this.keepaliveBytes += lineBytes;
        this.keepaliveCount += 1;
      }
    }
  }

  public async flushAsync(): Promise<void> {
    if (this.consent === "opted_out" || this.queue.length === 0 || this.flushing) return;
    if (!this.bearerToken) {
      await this.openSession();
      if (!this.bearerToken) return;
    }
    this.flushing = true;
    try {
      const batchMonoMs = Math.max(0, Math.round(performance.now() - this.bootMonoMs));
      const rawBatch = this.queue.splice(0, BATCH_MAX_EVENTS);
      this.rebuildKeepaliveSlice();

      const batch = rawBatch.map((ev) => ({ ...ev, batch_sent_mono_ms: batchMonoMs }));
      const ndjson = batch.map((r) => JSON.stringify(r)).join("\n") + "\n";

      let body: BodyInit = ndjson;
      const headers: Record<string, string> = {
        Authorization: `Bearer ${this.bearerToken}`,
        "Content-Type": "application/x-ndjson",
      };

      if (typeof CompressionStream !== "undefined") {
        const stream = new Blob([ndjson]).stream().pipeThrough(new CompressionStream("gzip"));
        body = await new Response(stream).arrayBuffer();
        headers["Content-Encoding"] = "gzip";
      }

      const res = await fetch(`${this.baseUrl}/v1/telemetry/batch`, {
        method: "POST",
        headers,
        body,
      }).catch(() => null);

      if (this.consent === "opted_out") return;
      const status = res ? res.status : 0;
      if (status === 401) {
        this.bearerToken = "";
        this.requeueFront(rawBatch);
      } else if (!res || status >= 500 || status === 429) {
        this.requeueFront(rawBatch);
      }
    } finally {
      this.flushing = false;
    }
  }

  private flushKeepaliveSync(): void {
    if (this.consent === "opted_out" || !this.keepaliveSlice || this.keepaliveCount === 0 || !this.bearerToken) {
      return;
    }
    const payload = this.keepaliveSlice;
    const sentCount = this.keepaliveCount;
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

  private requeueFront(events: Record<string, unknown>[]): void {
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
    this.keepaliveSlice = "";
    this.keepaliveBytes = 0;
    this.keepaliveCount = 0;
  }

  private rebuildKeepaliveSlice(): void {
    this.resetKeepaliveSlice();
    for (const ev of this.queue) {
      const line = JSON.stringify(ev) + "\n";
      const lineBytes = this.encoder.encode(line).byteLength;
      if (this.keepaliveBytes + lineBytes > KEEPALIVE_SAFE_BYTES) break;
      this.keepaliveSlice += line;
      this.keepaliveBytes += lineBytes;
      this.keepaliveCount += 1;
    }
  }

  private async openSession(): Promise<void> {
    if (this.consent === "opted_out") return;
    if (this.sessionPromise) return this.sessionPromise;
    this.sessionPromise = (async () => {
      const res = await fetch(`${this.baseUrl}/v1/telemetry/session`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ build_sha: this.opts.buildSha, platform: "web" }),
      }).catch(() => null);
      if (!res || !res.ok || this.consent === "opted_out") return;
      const data = (await res.json().catch(() => null)) as {
        token?: string;
        session_id?: string;
        player_hash?: string;
      } | null;
      if (!data || !data.token || this.consent === "opted_out") return;
      this.bearerToken = data.token;
      if (data.session_id) this.sessionId = data.session_id;
      if (data.player_hash) this.playerHash = data.player_hash;
    })().finally(() => {
      this.sessionPromise = null;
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
