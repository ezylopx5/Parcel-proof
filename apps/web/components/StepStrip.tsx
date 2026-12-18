import { STEP_LABEL } from "./status";
import { StepIcon } from "./StepIcon";
import type { Step } from "@/lib/types";

const STEPS = Object.keys(STEP_LABEL) as Step[];

/** The six guided steps at a glance, before recording starts. */
export function StepStrip() {
  return (
    <ol aria-label="The six steps" className="grid grid-cols-3 gap-2">
      {STEPS.map((step, n) => (
        <li key={step} className="pp-card flex flex-col items-center gap-1 rounded-xl bg-card px-1 py-2.5 shadow-sm ring-1 ring-line">
          <StepIcon step={step} className="h-7 w-7 text-brand" />
          <span className="text-center text-xs font-medium leading-tight">
            <span className="text-muted">{n + 1}. </span>
            {STEP_LABEL[step]}
          </span>
        </li>
      ))}
    </ol>
  );
}
