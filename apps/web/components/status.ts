import type { CaseStatus } from "@/lib/types";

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
