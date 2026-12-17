// The capture state machine, kept out of React: camera, segments, step events, live hints,
// automatic stills and the upload queue. The screen renders snapshots and calls the methods.
//
//   idle → starting → recording ⇄ interrupted → resuming → recording … → stopping → stopped

import { api } from "../api";
import type { CaptureConfig, StartSessionResponse, Step } from "../types";
import { FrameSampler, makeQrDetector } from "./hints";
import { SegmentRecorder, grabStill, openCamera, stopStream, streamIsLive } from "./recorder";
import { stepSpecs, type StepSpec } from "./steps";
import { Uploader, type UploadStats } from "./uploader";

export type CapturePhase = "idle" | "starting" | "recording" | "interrupted" | "resuming" | "stopping" | "stopped";

export type LiveHints = { dark: boolean; blurry: boolean; fast: boolean; steadyMs: number; qr: boolean | null };

export type CaptureSnapshot = {
  phase: CapturePhase;
  session: StartSessionResponse | null;
  specs: Record<Step, StepSpec> | null;
  stepIndex: number;
  stepStartedAt: number;
  recordingStartedAt: number;
  now: number;
  segment: number;
  skipped: Step[];
  stills: Partial<Record<Step, number>>;
  hints: LiveHints;
  uploads: UploadStats | null;
  autoStopped: boolean;
  qrSupported: boolean;
};

const NO_HINTS: LiveHints = { dark: false, blurry: false, fast: false, steadyMs: 0, qr: null };

export const INITIAL_SNAPSHOT: CaptureSnapshot = {
  phase: "idle",
  session: null,
  specs: null,
  stepIndex: 0,
  stepStartedAt: 0,
  recordingStartedAt: 0,
  now: 0,
  segment: 0,
  skipped: [],
  stills: {},
  hints: NO_HINTS,
  uploads: null,
  autoStopped: false,
  qrSupported: false,
};

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function cameraErrorText(e: unknown): string {
  const name = e instanceof DOMException ? e.name : "";
  if (name === "NotAllowedError")
    return "Camera permission was refused. Allow the camera for this site in Chrome (lock icon → Permissions), then try again.";
  if (name === "NotFoundError" || name === "OverconstrainedError") return "No usable camera was found on this device.";
  if (name === "NotReadableError") return "The camera is busy in another app. Close that app and try again.";
  return "The camera couldn't start. Try again.";
}

/** Null when this browser can record; otherwise what to do about it. */
export function checkEnvironment(): string | null {
  if (!window.isSecureContext || !crypto?.subtle)
    return (
      "Chrome only allows the camera on a secure origin. On this phone open chrome://flags/#unsafely-treat-insecure-origin-as-secure, " +
      `add ${window.location.origin}, tap Relaunch, then open this page again.`
    );
  if (!navigator.mediaDevices?.getUserMedia) return "This browser can't open the camera. Use Chrome on Android.";
  if (typeof MediaRecorder === "undefined") return "This browser can't record video. Use Chrome on Android.";
  return null;
}

export class CaptureController {
  private s: CaptureSnapshot;
  private stream: MediaStream | null = null;
  private recorder: SegmentRecorder | null = null;
  private uploader: Uploader | null = null;
  private readonly sampler = new FrameSampler();
  private readonly qr = makeQrDetector();
  private cfg: CaptureConfig | null = null;
  private steadySince: number | null = null;
  private takingStills = false;
  private lastOffset = 0;
  private lastQrCheck = 0;
  private wake: WakeLockSentinel | null = null;
  private disposed = false;

  constructor(
    private readonly video: HTMLVideoElement,
    private readonly mime: string,
    private readonly onChange: (s: CaptureSnapshot) => void,
  ) {
    this.s = { ...INITIAL_SNAPSHOT, qrSupported: !!this.qr };
  }

  snapshot(): CaptureSnapshot {
    return this.s;
  }

  private set(patch: Partial<CaptureSnapshot>): void {
    this.s = { ...this.s, ...patch };
    if (!this.disposed) this.onChange(this.s);
  }

  private currentStep(): Step | null {
    return this.s.session?.steps[this.s.stepIndex] ?? null;
  }

  // ------------------------------------------------------------------ lifecycle

  async start(orderId: string): Promise<void> {
    if (this.s.phase !== "idle") return;
    this.set({ phase: "starting" });
    try {
      this.stream = await openCamera();
    } catch (e) {
      this.set({ phase: "idle" });
      throw new Error(cameraErrorText(e));
    }
    await this.show(this.stream, true);
    let session: StartSessionResponse;
    try {
      session = await api<StartSessionResponse>("/sessions", {
        method: "POST",
        json: { order_id: orderId, mode: "unboxing" },
      });
    } catch (e) {
      stopStream(this.stream);
      this.stream = null;
      this.set({ phase: "idle" });
      throw e;
    }
    if (this.disposed) {
      stopStream(this.stream);
      return;
    }
    this.cfg = session.capture;
    const uploader = new Uploader(session.session_id, (uploads) => this.set({ uploads }));
    this.uploader = uploader;
    this.recorder = new SegmentRecorder(this.stream, this.mime, session.chunk_seconds * 1000, (blob, seg) => {
      uploader.chunk(blob, "video", seg, this.mime);
    });
    const t = Date.now();
    this.set({
      session,
      specs: stepSpecs(session.capture),
      stepIndex: 0,
      stepStartedAt: t,
      recordingStartedAt: t,
      now: t,
    });
    this.beginSegment(0);
    await this.keepAwake();
    this.set({ phase: "recording" });
  }

  next(): void {
    this.advance(false);
  }

  skip(): void {
    this.advance(true);
  }

  /** Called when the tab is hidden or the camera track ends: closes the segment and notes the gap. */
  async interrupt(): Promise<void> {
    if (this.s.phase !== "recording" || !this.recorder?.active) return;
    this.set({ phase: "interrupted" });
    const offset = this.recorder.offsetMs();
    this.lastOffset = offset;
    await this.recorder.stop();
    this.uploader?.event({ type: "interrupted", segment: this.s.segment, offset_ms: offset });
    await this.releaseWake();
  }

  async resume(): Promise<void> {
    if (this.s.phase !== "interrupted" || !this.recorder) return;
    this.set({ phase: "resuming" });
    try {
      if (!streamIsLive(this.stream)) {
        stopStream(this.stream);
        this.stream = await openCamera();
        this.recorder.setStream(this.stream);
        await this.show(this.stream, true);
      } else {
        await this.show(this.stream!, false);
      }
    } catch (e) {
      this.set({ phase: "interrupted" });
      throw new Error(cameraErrorText(e));
    }
    this.beginSegment(this.s.segment + 1);
    this.set({ stepStartedAt: Date.now() });
    await this.keepAwake();
    this.set({ phase: "recording" });
  }

  async finish(auto: boolean): Promise<void> {
    const { phase } = this.s;
    if (phase !== "recording" && phase !== "interrupted") return;
    this.set({ phase: "stopping" });
    if (this.recorder && this.uploader) {
      const offset = this.recorder.active ? this.recorder.offsetMs() : this.lastOffset;
      await this.recorder.stop();
      this.uploader.event({ type: "stop", segment: this.s.segment, offset_ms: offset });
    }
    stopStream(this.stream);
    this.stream = null;
    this.video.srcObject = null;
    await this.releaseWake();
    this.set({ phase: "stopped", autoStopped: auto });
  }

  /** Waits for every queued chunk and event to reach the server. */
  async uploadsDone(): Promise<UploadStats | null> {
    await this.uploader?.idle();
    return this.uploader ? { ...this.uploader.stats } : null;
  }

  /** Stops the camera when the screen goes away. Queued uploads keep going. */
  dispose(): void {
    if (this.recorder?.active) {
      const offset = this.recorder.offsetMs();
      const segment = this.s.segment;
      void this.recorder.stop().then(() => this.uploader?.event({ type: "interrupted", segment, offset_ms: offset }));
    }
    this.disposed = true;
    stopStream(this.stream);
    this.stream = null;
    void this.releaseWake();
  }

  // ------------------------------------------------------------------ live hints and stills

  /** Runs every `hint_interval_ms` while recording. */
  tick(): void {
    const now = Date.now();
    const step = this.currentStep();
    const spec = step ? this.s.specs?.[step] : null;
    const cfg = this.cfg;
    if (this.s.phase !== "recording" || !cfg || !step || !spec) return;
    if ((now - this.s.recordingStartedAt) / 1000 >= cfg.hard_stop_s) {
      void this.finish(true);
      return;
    }
    const stats = this.sampler.sample(this.video);
    let hints = this.s.hints;
    if (stats) {
      const dark = stats.brightness < cfg.dark_brightness;
      const steady = stats.motion !== null && stats.motion < cfg.still_diff && !dark;
      if (!steady) this.steadySince = null;
      else this.steadySince ??= now;
      hints = {
        dark,
        blurry: !dark && stats.sharpness < cfg.blur_laplacian,
        fast: stats.motion !== null && stats.motion > cfg.motion_diff,
        steadyMs: this.steadySince ? now - this.steadySince : 0,
        qr: this.s.hints.qr,
      };
    }
    this.set({ now, hints });

    const taken = this.s.stills[step] ?? 0;
    if (spec.stills > taken && !this.takingStills && !hints.blurry && hints.steadyMs >= cfg.still_hold_s * 1000) {
      void this.takeStills(step, spec.stills - taken);
    }
    if (spec.hints.includes("qr") && this.qr && now - this.lastQrCheck > 1000) {
      this.lastQrCheck = now;
      this.qr
        .detect(this.video)
        .then((codes) => {
          if (this.s.phase === "recording" && this.currentStep() === step)
            this.set({ hints: { ...this.s.hints, qr: codes.length > 0 || this.s.hints.qr === true } });
        })
        .catch(() => undefined);
    }
  }

  private async takeStills(step: Step, count: number): Promise<void> {
    this.takingStills = true;
    try {
      for (let i = 0; i < count; i++) {
        if (this.s.phase !== "recording" || this.currentStep() !== step || !this.uploader) break;
        const blob = await grabStill(this.video);
        if (blob) {
          this.uploader.chunk(blob, "still", this.s.segment, "image/jpeg", step);
          this.set({ stills: { ...this.s.stills, [step]: (this.s.stills[step] ?? 0) + 1 } });
        }
        await sleep(400);
      }
    } finally {
      this.takingStills = false;
    }
  }

  // ------------------------------------------------------------------ internals

  private advance(skip: boolean): void {
    const { session, stepIndex, phase, segment } = this.s;
    if (phase !== "recording" || !session || !this.recorder || !this.uploader) return;
    const step = session.steps[stepIndex];
    const offset = this.recorder.offsetMs();
    if (skip) {
      this.uploader.event({ type: "skip", step, segment, offset_ms: offset });
      this.set({ skipped: [...this.s.skipped, step] });
    }
    if (stepIndex >= session.steps.length - 1) {
      void this.finish(false);
      return;
    }
    const next = session.steps[stepIndex + 1];
    this.uploader.event({ type: "step", step: next, segment, offset_ms: offset });
    this.steadySince = null;
    this.set({ stepIndex: stepIndex + 1, stepStartedAt: Date.now(), hints: NO_HINTS });
  }

  private beginSegment(segment: number): void {
    const step = this.currentStep();
    if (!this.recorder || !this.uploader || !step) return;
    this.recorder.start(segment);
    this.uploader.event({ type: "segment_start", segment, mime_type: this.mime });
    this.uploader.event({ type: "step", step, segment, offset_ms: 0 });
    this.sampler.reset();
    this.steadySince = null;
    this.set({ segment, hints: NO_HINTS });
  }

  private async show(stream: MediaStream, watchEnd: boolean): Promise<void> {
    this.video.srcObject = stream;
    this.video.muted = true;
    this.video.playsInline = true;
    try {
      await this.video.play();
    } catch {
      /* muted inline video may autoplay; the stream still records either way */
    }
    if (watchEnd) stream.getVideoTracks()[0]?.addEventListener("ended", () => void this.interrupt());
  }

  private async keepAwake(): Promise<void> {
    try {
      if ("wakeLock" in navigator && !this.wake) {
        const wake = await navigator.wakeLock.request("screen");
        this.wake = wake;
        wake.addEventListener("release", () => {
          if (this.wake === wake) this.wake = null;
        });
      }
    } catch {
      /* not critical */
    }
  }

  private async releaseWake(): Promise<void> {
    const wake = this.wake;
    this.wake = null;
    try {
      await wake?.release();
    } catch {
      /* already released */
    }
  }
}
