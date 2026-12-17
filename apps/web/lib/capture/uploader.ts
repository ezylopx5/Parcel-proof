// Upload queue: one request in flight, so chunks and step events reach the server in order.
// Each chunk is hashed with WebCrypto from the exact bytes that are sent; the server re-hashes and
// rejects a mismatch. Network errors and 5xx retry with backoff; the queue never drops video silently.

import { getAuth } from "../auth";
import type { SessionEventRequest, Step } from "../types";

export type UploadStats = {
  pending: number;
  pendingBytes: number;
  sent: number;
  sentBytes: number;
  retrying: boolean;
  dropped: number;
  lastError: string | null;
  /** Set when uploading cannot continue (signed out, session closed). */
  fatal: string | null;
};

type ChunkJob = {
  type: "chunk";
  seq: number;
  segment: number;
  kind: "video" | "still";
  step?: Step;
  blob: Blob;
  contentType: string;
  tries: number;
};
type EventJob = { type: "event"; body: SessionEventRequest; tries: number };
type Job = ChunkJob | EventJob;
type Outcome = "done" | "retry" | "drop" | "fatal";

const MAX_CHECKSUM_RETRIES = 5;

export async function sha256Base64(buf: ArrayBuffer): Promise<string> {
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", buf));
  let s = "";
  for (const b of digest) s += String.fromCharCode(b);
  return btoa(s);
}

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export class Uploader {
  private queue: Job[] = [];
  private nextSeq = 0;
  private running = false;
  private waiters: (() => void)[] = [];
  readonly stats: UploadStats = {
    pending: 0,
    pendingBytes: 0,
    sent: 0,
    sentBytes: 0,
    retrying: false,
    dropped: 0,
    lastError: null,
    fatal: null,
  };

  constructor(
    private readonly sessionId: string,
    private readonly onChange: (stats: UploadStats) => void,
  ) {}

  /** Queues a chunk and returns the sequence number it will be stored under. */
  chunk(blob: Blob, kind: "video" | "still", segment: number, contentType: string, step?: Step): number {
    const seq = this.nextSeq++;
    this.queue.push({ type: "chunk", seq, segment, kind, step, blob, contentType, tries: 0 });
    this.stats.pending++;
    this.stats.pendingBytes += blob.size;
    this.emit();
    void this.run();
    return seq;
  }

  event(body: SessionEventRequest): void {
    this.queue.push({ type: "event", body, tries: 0 });
    this.stats.pending++;
    this.emit();
    void this.run();
  }

  /** Resolves when everything queued so far has been sent (or uploading has stopped for good). */
  idle(): Promise<void> {
    if ((!this.queue.length && !this.running) || this.stats.fatal) return Promise.resolve();
    return new Promise((resolve) => this.waiters.push(resolve));
  }

  private emit(): void {
    this.onChange({ ...this.stats });
  }

  private async run(): Promise<void> {
    if (this.running) return;
    this.running = true;
    try {
      while (this.queue.length && !this.stats.fatal) {
        const job = this.queue[0];
        const outcome = await this.send(job);
        if (outcome === "retry") {
          job.tries++;
          this.stats.retrying = true;
          this.emit();
          await sleep(Math.min(8000, 500 * 2 ** Math.min(job.tries, 4)) + Math.random() * 250);
          continue;
        }
        if (outcome === "fatal") break;
        this.queue.shift();
        this.stats.pending--;
        this.stats.retrying = false;
        if (job.type === "chunk") {
          this.stats.pendingBytes -= job.blob.size;
          if (outcome === "done") this.stats.sentBytes += job.blob.size;
        }
        if (outcome === "done") this.stats.sent++;
        else this.stats.dropped++;
        this.emit();
      }
    } finally {
      this.running = false;
      if (!this.queue.length || this.stats.fatal) this.waiters.splice(0).forEach((w) => w());
    }
  }

  private async send(job: Job): Promise<Outcome> {
    const auth = getAuth();
    if (!auth) {
      this.stats.fatal = "You were signed out. Sign in again to finish uploading.";
      this.emit();
      return "fatal";
    }
    const base = `/api/sessions/${encodeURIComponent(this.sessionId)}`;
    let res: Response;
    try {
      if (job.type === "chunk") {
        const buf = await job.blob.arrayBuffer();
        const headers: Record<string, string> = {
          Authorization: `Bearer ${auth.token}`,
          "Content-Type": job.contentType,
          "X-Chunk-Sha256": await sha256Base64(buf),
          "X-Chunk-Kind": job.kind,
          "X-Chunk-Segment": String(job.segment),
        };
        if (job.step) headers["X-Chunk-Step"] = job.step;
        res = await fetch(`${base}/chunks/${job.seq}`, { method: "PUT", body: buf, headers });
      } else {
        res = await fetch(`${base}/events`, {
          method: "POST",
          body: JSON.stringify(job.body),
          headers: { Authorization: `Bearer ${auth.token}`, "Content-Type": "application/json" },
        });
      }
    } catch {
      this.stats.lastError = "Connection lost. Retrying…";
      return "retry";
    }
    if (res.ok) {
      this.stats.lastError = null;
      return "done";
    }
    let code = "";
    let message = `Upload failed (${res.status})`;
    try {
      const data = (await res.json()) as { error?: { code: string; message: string } };
      if (data.error) ({ code, message } = data.error);
    } catch {
      /* not JSON */
    }
    this.stats.lastError = message;
    if (res.status === 401 || res.status === 403) {
      this.stats.fatal = message;
      this.emit();
      return "fatal";
    }
    if (res.status >= 500 || res.status === 408 || res.status === 429) return "retry";
    // Bytes changed on the way: send them again (the hash is recomputed from the same blob).
    if (code === "checksum_mismatch" && job.tries < MAX_CHECKSUM_RETRIES) return "retry";
    return "drop";
  }
}
