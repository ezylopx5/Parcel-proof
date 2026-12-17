import type { CaseStatus, ClaimOutcome, ItemStatus } from "@/lib/types";

export const CASE_STATUS: Record<CaseStatus, { label: string; tone: "info" | "good" | "warn" | "bad" }> = {
  queued: { label: "Waiting to analyse", tone: "info" },
  analyzing: { label: "Analysing", tone: "info" },
  ready: { label: "Report ready", tone: "good" },
  failed: { label: "Analysis failed", tone: "bad" },
};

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

export const OUTCOME: Record<ClaimOutcome, { label: string; tone: Tone }> = {
  supported: { label: "the footage agrees", tone: "good" },
  contradicted: { label: "the footage shows the item", tone: "warn" },
  unverified: { label: "can't be confirmed from the footage", tone: "neutral" },
};
