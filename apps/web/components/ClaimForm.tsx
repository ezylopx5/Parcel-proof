"use client";

import { useState } from "react";
import type { CaptureSnapshot } from "@/lib/capture/controller";
import type { Claim, ClaimType, OrderDetail } from "@/lib/types";
import { Button, Card, Notice } from "./ui";

const CHOICES: { value: ClaimType | null; label: string }[] = [
  { value: null, label: "OK" },
  { value: "missing", label: "Missing" },
  { value: "wrong", label: "Wrong" },
  { value: "damaged", label: "Damaged" },
];

/** The claim is stated before any result is shown; the server stamps and locks it. */
export function ClaimForm({ order, snap, submitting, error, onSubmit }: {
  order: OrderDetail;
  snap: CaptureSnapshot;
  submitting: boolean;
  error: string | null;
  onSubmit: (claim: Claim) => void;
}) {
  const [allGood, setAllGood] = useState<boolean | null>(null);
  const [marks, setMarks] = useState<Record<string, ClaimType | null>>({});
  const [note, setNote] = useState("");

  const items = Object.entries(marks)
    .filter((e): e is [string, ClaimType] => e[1] !== null)
    .map(([item_id, type]) => ({ item_id, type }));
  const canSubmit = allGood === true || (allGood === false && (items.length > 0 || note.trim().length > 0));
  const uploads = snap.uploads;

  return (
    <div className="space-y-4">
      <div>
        <p className="text-sm text-muted">{order.title}</p>
        <h1 className="text-2xl font-bold tracking-tight">What did you find?</h1>
        <p className="mt-1 text-[15px] text-muted">
          Answer before you see any result. Your answer is time-stamped and locked; it can&apos;t be changed later.
        </p>
      </div>

      {snap.autoStopped && <Notice tone="info">The recording reached its time limit and stopped.</Notice>}
      {snap.skipped.length > 0 && (
        <Notice tone="warn">
          You skipped {snap.skipped.length} step{snap.skipped.length > 1 ? "s" : ""}. The report will say so.
        </Notice>
      )}

      <div className="grid grid-cols-2 gap-3">
        <button
          aria-pressed={allGood === true}
          onClick={() => setAllGood(true)}
          className={`min-h-16 rounded-2xl px-3 text-base font-semibold ring-2 transition ${
            allGood === true ? "bg-emerald-50 text-emerald-800 ring-emerald-500 winter:bg-emerald-500/20 winter:text-emerald-100" : "bg-card ring-line"
          }`}
        >
          ✓ All good
        </button>
        <button
          aria-pressed={allGood === false}
          onClick={() => setAllGood(false)}
          className={`min-h-16 rounded-2xl px-3 text-base font-semibold ring-2 transition ${
            allGood === false ? "bg-rose-50 text-rose-800 ring-rose-500 winter:bg-rose-500/20 winter:text-rose-100" : "bg-card ring-line"
          }`}
        >
          Something&apos;s wrong
        </button>
      </div>

      {allGood === false && (
        <Card className="space-y-4">
          <p className="font-semibold">Mark each item</p>
          {order.items.map((item) => (
            <div key={item.item_id}>
              <p className="mb-1.5 text-[15px]">
                {item.name}
                {item.quantity > 1 && <span className="text-muted"> × {item.quantity}</span>}
              </p>
              <div role="radiogroup" aria-label={item.name} className="grid grid-cols-4 gap-1 rounded-xl bg-sunken p-1 ring-1 ring-line">
                {CHOICES.map((c) => {
                  const selected = (marks[item.item_id] ?? null) === c.value;
                  return (
                    <button
                      key={c.label}
                      role="radio"
                      aria-checked={selected}
                      onClick={() => setMarks((m) => ({ ...m, [item.item_id]: c.value }))}
                      className={`min-h-10 rounded-lg text-sm font-medium transition ${
                        selected ? (c.value ? "bg-rose-600 text-white" : "bg-popover text-ink shadow-sm ring-1 ring-line") : "text-muted"
                      }`}
                    >
                      {c.label}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
          <label className="block">
            <span className="text-sm font-medium">Anything else? (optional)</span>
            <textarea
              value={note}
              onChange={(e) => setNote(e.target.value.slice(0, 2000))}
              rows={3}
              className="mt-1 block w-full rounded-xl border-0 bg-card px-3 py-2 ring-1 ring-line focus:ring-2 focus:ring-brand focus:outline-none"
              placeholder="For example: the remote was a different model"
            />
          </label>
        </Card>
      )}

      <p className="text-sm text-muted">
        {uploads?.fatal
          ? uploads.fatal
          : uploads && uploads.pending > 0
            ? `Uploading the recording… ${uploads.pending} part${uploads.pending > 1 ? "s" : ""} left`
            : `Recording uploaded${uploads ? ` (${(uploads.sentBytes / 1e6).toFixed(1)} MB, every part hash-checked)` : ""}.`}
        {uploads && uploads.dropped > 0 && ` ${uploads.dropped} part(s) could not be stored; the report will note the gap.`}
      </p>
      {error && <Notice>{error}</Notice>}
      <Button
        className="w-full"
        disabled={!canSubmit || submitting}
        onClick={() => onSubmit({ all_good: allGood === true, items: allGood ? [] : items, note: note.trim() || null })}
      >
        {submitting ? (uploads && uploads.pending > 0 ? "Finishing the upload…" : "Locking your answer…") : "Lock my answer and analyse"}
      </Button>
    </div>
  );
}
