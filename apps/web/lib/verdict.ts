// One-line answer to "what does the footage say about my claim?", built from the signed report.
// Plain module (only type imports and a `.ts` path) so `node --test` can load it without a bundler.
import { ITEM_STATUS } from "../components/status.ts";
import type { ClaimOutcome, Report } from "./types";

export type Tone = "good" | "info" | "warn" | "neutral";
export type VerdictLine = { name: string; text: string; tone: Tone };
export type Verdict = { headline: string; tone: Tone; lines: VerdictLine[] };

const LINE: Record<ClaimOutcome, { text: string; tone: Tone }> = {
  supported: { text: "the footage agrees", tone: "good" },
  contradicted: { text: "the footage shows the item", tone: "warn" },
  unverified: { text: "can't be confirmed", tone: "neutral" },
};

/** `voice` picks "your claim" (the customer) or "the claim" (the seller's reviewer). */
export function claimVerdict(report: Report, voice: "customer" | "reviewer"): Verdict {
  const you = voice === "customer";
  const claim = you ? "your claim" : "the claim";
  const name = (id: string) => report.items.find((i) => i.item_id === id)?.name ?? id;

  if (report.claim.all_good) {
    const unseen = report.items.filter((i) => i.status !== "observed");
    if (unseen.length === 0)
      return { headline: you ? "Everything you expected was seen" : "Everything on the order was seen", tone: "good", lines: [] };
    const n = unseen.length;
    return {
      headline: `${you ? "Your" : "The"} parcel looks complete, but ${n} item${n > 1 ? "s" : ""} couldn't be confirmed`,
      tone: "neutral",
      lines: unseen.map((i) => ({ name: i.name, text: ITEM_STATUS[i.status].label, tone: "neutral" })),
    };
  }

  const outcomes = report.claim_outcomes ?? [];
  if (outcomes.length === 0) {
    const whose = you ? "Your" : "The customer's";
    return { headline: `${whose} note is saved with the report`, tone: "neutral", lines: [] };
  }

  const lines = outcomes.map((o) => ({ name: `${name(o.item_id)} (${o.type})`, ...LINE[o.outcome] }));
  const count = (k: ClaimOutcome) => outcomes.filter((o) => o.outcome === k).length;
  if (count("supported") === outcomes.length) return { headline: `The footage backs ${claim}`, tone: "good", lines };
  if (count("supported") > 0) return { headline: `The footage backs part of ${claim}`, tone: "info", lines };
  if (count("contradicted") > 0)
    return { headline: `The footage shows something different from ${claim}`, tone: "warn", lines };
  return { headline: `The footage can't confirm ${claim} either way`, tone: "neutral", lines };
}
