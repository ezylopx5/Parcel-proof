// Camera and MediaRecorder. One recorder per segment; a segment ends when the recording is interrupted.

// MP4/H.264 first (Android Chrome supports it on recent versions), WebM as the fallback.
const MIME_CANDIDATES = [
  "video/mp4;codecs=avc1.42E01E",
  "video/mp4;codecs=avc1",
  "video/mp4",
  "video/webm;codecs=vp9",
  "video/webm;codecs=vp8",
  "video/webm",
];

export function pickMimeType(): string | null {
  if (typeof MediaRecorder === "undefined") return null;
  return MIME_CANDIDATES.find((t) => MediaRecorder.isTypeSupported(t)) ?? null;
}

export function openCamera(): Promise<MediaStream> {
  return navigator.mediaDevices.getUserMedia({
    audio: false,
    video: {
      facingMode: { ideal: "environment" },
      width: { ideal: 1280 },
      height: { ideal: 720 },
      frameRate: { ideal: 30 },
    },
  });
}

export function streamIsLive(stream: MediaStream | null): boolean {
  return !!stream && stream.getVideoTracks().some((t) => t.readyState === "live");
}

export function stopStream(stream: MediaStream | null): void {
  stream?.getTracks().forEach((t) => t.stop());
}

export class SegmentRecorder {
  private rec: MediaRecorder | null = null;
  private startedAt = 0;
  segment = -1;

  constructor(
    private stream: MediaStream,
    readonly mimeType: string,
    private readonly timesliceMs: number,
    private readonly onChunk: (blob: Blob, segment: number) => void,
  ) {}

  setStream(stream: MediaStream): void {
    this.stream = stream;
  }

  start(segment: number): void {
    // MP4 fragments end only at keyframes, so ask for one per chunk; otherwise Chrome's default GOP
    // gives ~6 s chunks. Browsers that don't know the option ignore it.
    const options: MediaRecorderOptions & { videoKeyFrameIntervalDuration?: number } = {
      mimeType: this.mimeType,
      videoBitsPerSecond: 2_500_000,
      videoKeyFrameIntervalDuration: this.timesliceMs,
    };
    const rec = new MediaRecorder(this.stream, options);
    rec.ondataavailable = (e) => {
      if (e.data && e.data.size > 0) this.onChunk(e.data, segment);
    };
    rec.start(this.timesliceMs);
    this.rec = rec;
    this.segment = segment;
    this.startedAt = performance.now();
  }

  get active(): boolean {
    return this.rec?.state === "recording";
  }

  /** Milliseconds since this segment started. Step events carry it; the server stamps its own time too. */
  offsetMs(): number {
    return Math.max(0, Math.round(performance.now() - this.startedAt));
  }

  /** Stops the segment. Resolves after the final chunk has been handed to onChunk. */
  stop(): Promise<void> {
    const rec = this.rec;
    this.rec = null;
    if (!rec || rec.state === "inactive") return Promise.resolve();
    return new Promise((resolve) => {
      rec.addEventListener("stop", () => resolve(), { once: true });
      rec.stop();
    });
  }
}

/** A full-resolution JPEG of the current frame. Canvas grab, so the recording is never interrupted. */
export async function grabStill(video: HTMLVideoElement): Promise<Blob | null> {
  const w = video.videoWidth;
  const h = video.videoHeight;
  if (!w || !h) return null;
  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  canvas.getContext("2d")?.drawImage(video, 0, 0, w, h);
  return new Promise((resolve) => canvas.toBlob((b) => resolve(b), "image/jpeg", 0.92));
}
