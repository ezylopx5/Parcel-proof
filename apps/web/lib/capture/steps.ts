import type { CaptureConfig, Step } from "../types";

export type HintKind = "qr" | "dark" | "blur" | "motion" | "still";

export type StepSpec = {
  title: string;
  prompt: string;
  /** Seconds before Next is offered. Skip is always available. */
  minSeconds: number;
  hints: HintKind[];
  /** Stills taken automatically once the picture has been steady for `still_hold_s`. */
  stills: number;
};

/** The six guided steps (AGENTS.md section 3). */
export function stepSpecs(cfg: CaptureConfig): Record<Step, StepSpec> {
  return {
    label: {
      title: "Shipping label",
      prompt: "Show the shipping label and QR seal. Hold still.",
      minSeconds: 4,
      hints: ["qr", "dark", "blur"],
      stills: 1,
    },
    sealed: {
      title: "Sealed box",
      prompt: "Turn the sealed box slowly. Show every side and the tape.",
      minSeconds: 8,
      hints: ["motion", "dark"],
      stills: 0,
    },
    open: {
      title: "Open the box",
      prompt: "Open the box in one continuous shot. Keep it in frame.",
      minSeconds: 0,
      hints: [],
      stills: 0,
    },
    unpack: {
      title: "Unpack",
      prompt: "Take out each item and show it to the camera.",
      minSeconds: 0,
      hints: [],
      stills: 0,
    },
    flatlay: {
      title: "Flat-lay",
      prompt: "Lay every item flat on a table, phone above. Hold still.",
      minSeconds: 3,
      hints: ["still", "dark"],
      stills: cfg.flatlay_stills,
    },
    empty_box: {
      title: "Empty box",
      prompt: "Show the inside of the empty box and the packing. Hold still for a photo.",
      minSeconds: 3,
      hints: ["still", "dark", "blur"],
      stills: 1,
    },
  };
}
