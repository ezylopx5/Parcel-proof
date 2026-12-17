// Live hints from a 160x120 grey copy of the frame: brightness, sharpness (Laplacian variance)
// and motion (mean absolute difference from the previous sample). Text hints only; never blocking.

export type FrameStats = { brightness: number; sharpness: number; motion: number | null };

const W = 160;
const H = 120;

export class FrameSampler {
  private canvas: HTMLCanvasElement;
  private ctx: CanvasRenderingContext2D | null;
  private prev: Float32Array | null = null;

  constructor() {
    this.canvas = document.createElement("canvas");
    this.canvas.width = W;
    this.canvas.height = H;
    this.ctx = this.canvas.getContext("2d", { willReadFrequently: true });
  }

  reset(): void {
    this.prev = null;
  }

  sample(video: HTMLVideoElement): FrameStats | null {
    if (!this.ctx || video.readyState < 2) return null;
    this.ctx.drawImage(video, 0, 0, W, H);
    const { data } = this.ctx.getImageData(0, 0, W, H);
    const grey = new Float32Array(W * H);
    let sum = 0;
    for (let i = 0, p = 0; i < grey.length; i++, p += 4) {
      const v = 0.299 * data[p] + 0.587 * data[p + 1] + 0.114 * data[p + 2];
      grey[i] = v;
      sum += v;
    }
    let lSum = 0;
    let lSq = 0;
    let n = 0;
    for (let y = 1; y < H - 1; y++) {
      for (let x = 1; x < W - 1; x++) {
        const i = y * W + x;
        const l = grey[i - W] + grey[i + W] + grey[i - 1] + grey[i + 1] - 4 * grey[i];
        lSum += l;
        lSq += l * l;
        n++;
      }
    }
    let motion: number | null = null;
    if (this.prev) {
      let d = 0;
      for (let i = 0; i < grey.length; i++) d += Math.abs(grey[i] - this.prev[i]);
      motion = d / grey.length;
    }
    this.prev = grey;
    const mean = lSum / n;
    return { brightness: sum / grey.length, sharpness: lSq / n - mean * mean, motion };
  }
}

type DetectedBarcode = { rawValue: string };
type BarcodeDetectorLike = { detect(source: CanvasImageSource): Promise<DetectedBarcode[]> };
type BarcodeDetectorCtor = new (opts: { formats: string[] }) => BarcodeDetectorLike;

/** The browser's QR detector, used only for the live "QR found" hint. The server decodes the seal itself. */
export function makeQrDetector(): BarcodeDetectorLike | null {
  const Ctor = (globalThis as unknown as { BarcodeDetector?: BarcodeDetectorCtor }).BarcodeDetector;
  if (!Ctor) return null;
  try {
    return new Ctor({ formats: ["qr_code"] });
  } catch {
    return null;
  }
}
