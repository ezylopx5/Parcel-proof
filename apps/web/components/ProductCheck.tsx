import type { MainProduct } from "@/lib/types";
import { Badge, Card } from "./ui";

const PRODUCT_BADGE: Record<MainProduct["status"], { label: string; tone: "good" | "warn" | "neutral" }> = {
  match: { label: "Matches the listing", tone: "good" },
  mismatch: { label: "Differs from the listing", tone: "warn" },
  inconclusive: { label: "Can't tell", tone: "neutral" },
};

/** `plain` drops the card frame, for use inside another panel. */
export function ProductCheck({ mp, plain = false }: { mp: MainProduct; plain?: boolean }) {
  const Frame = plain ? "div" : Card;
  return (
    <Frame>
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold">Product check</p>
        <Badge tone={PRODUCT_BADGE[mp.status].tone}>{PRODUCT_BADGE[mp.status].label}</Badge>
      </div>
      <p className="mt-1 text-sm text-muted">{mp.explanation}</p>
      {mp.product_seen && <p className="mt-1 text-sm">Seen: {mp.product_seen}{mp.text_seen ? ` (“${mp.text_seen}”)` : ""}</p>}
    </Frame>
  );
}
