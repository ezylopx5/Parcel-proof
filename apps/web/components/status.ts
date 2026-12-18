import type { CaseStatus, ClaimOutcome, DecisionAction, ItemStatus, Report, Step } from "@/lib/types";

type EvidenceStrength = Report["evidence_strength"];

export const CASE_STATUS: Record<CaseStatus, { label: string; tone: "info" | "good" | "warn" | "bad" }> = {
  queued: { label: "Waiting to analyse", tone: "info" },
  analyzing: { label: "Analysing", tone: "info" },
  ready: { label: "Report ready", tone: "good" },
  failed: { label: "Analysis failed", tone: "bad" },
};

/** "delivered" -> "Delivered" (order statuses come from the shop in lower case). */
export function capitalise(s: string): string {
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function formatTime(iso: string): string {
  return new Date(iso).toLocaleString(undefined, {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}

type Tone = "neutral" | "info" | "good" | "warn" | "bad";

// Item statuses describe what the footage shows, never the person.
export const ITEM_STATUS: Record<ItemStatus, { label: string; tone: Tone }> = {
  observed: { label: "Seen", tone: "good" },
  partial: { label: "Fewer than expected", tone: "warn" },
  not_observed: { label: "Not seen", tone: "warn" },
  inconclusive: { label: "Can't tell", tone: "neutral" },
};

// `label` is used inside a sentence ("earphones claimed missing: the footage agrees"); `badge` stands alone.
export const OUTCOME: Record<ClaimOutcome, { label: string; badge: string; tone: Tone }> = {
  supported: { label: "the footage agrees", badge: "Footage agrees", tone: "good" },
  contradicted: { label: "the footage shows the item", badge: "Footage shows it", tone: "warn" },
  unverified: { label: "can't be confirmed from the footage", badge: "Can't confirm", tone: "neutral" },
};

export const DECISION: Record<DecisionAction, { label: string; tone: Tone }> = {
  replace: { label: "Replacement approved", tone: "good" },
  refund: { label: "Refund approved", tone: "good" },
  more_info: { label: "More information requested", tone: "info" },
  decline: { label: "Claim declined", tone: "warn" },
};

export const STRENGTH: Record<EvidenceStrength, { label: string; tone: Tone }> = {
  strong: { label: "Strong evidence", tone: "good" },
  moderate: { label: "Moderate evidence", tone: "info" },
  weak: { label: "Weak evidence", tone: "warn" },
};

export const STEP_LABEL: Record<Step, string> = {
  label: "Label",
  sealed: "Sealed box",
  open: "Opening",
  unpack: "Unpacking",
  flatlay: "Flat-lay",
  empty_box: "Empty box",
};
