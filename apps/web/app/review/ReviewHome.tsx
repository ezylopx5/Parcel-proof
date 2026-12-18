"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CASE_STATUS, DECISION, STRENGTH, formatTime } from "@/components/status";
import { Badge, Card, Notice, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { ReviewCaseSummary } from "@/lib/types";

const POLL_MS = 10000;

/** The seller's review queue: undecided cases first, then the ones the customer sent, newest first. */
export function ReviewHome() {
  const auth = useAuth("reviewer");
  const [cases, setCases] = useState<ReviewCaseSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!auth) return;
    let stop = false;
    const load = () =>
      api<ReviewCaseSummary[]>("/review/cases").then(
        (c) => !stop && (setCases(c), setError(null)),
        (e) => !stop && setError(errorText(e)),
      );
    void load();
    const t = window.setInterval(load, POLL_MS);
    return () => {
      stop = true;
      window.clearInterval(t);
    };
  }, [auth]);

  if (!auth) return <Spinner />;
  const open = cases?.filter((c) => !c.decision) ?? [];
  const done = cases?.filter((c) => c.decision) ?? [];
  return (
    <AppShell auth={auth} title="Review queue" wide>
      <p className="-mt-2 mb-4 text-sm">
        <Link href="/review/orders" className="font-medium text-brand-ink underline">
          Orders and printable QR seals
        </Link>
      </p>
      {error && <Notice>{error}</Notice>}
      {!cases && !error && <Spinner label="Loading cases" />}
      {cases && cases.length === 0 && (
        <Card>
          <p className="text-[15px] text-muted">No cases to review yet.</p>
        </Card>
      )}
      {open.length > 0 && <Section title={`To decide (${open.length})`} cases={open} />}
      {done.length > 0 && <Section title="Decided" cases={done} />}
    </AppShell>
  );
}

function Section({ title, cases }: { title: string; cases: ReviewCaseSummary[] }) {
  return (
    <section className="mb-6">
      <h2 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">{title}</h2>
      <ul className="grid gap-3 md:grid-cols-2">
        {cases.map((c) => (
          <li key={c.case_id}>
            <Link href={`/review/cases/${c.case_id}`} className="pp-card block rounded-2xl bg-card p-4 shadow-sm ring-1 ring-line hover:ring-brand">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="truncate font-semibold">{c.title}</p>
                  <p className="text-sm text-muted">
                    {c.order_id} · {c.customer_name} · {formatTime(c.created_at)}
                  </p>
                </div>
                {c.evidence_strength ? (
                  <Badge tone={STRENGTH[c.evidence_strength].tone}>{STRENGTH[c.evidence_strength].label}</Badge>
                ) : (
                  <Badge tone={CASE_STATUS[c.status].tone}>{CASE_STATUS[c.status].label}</Badge>
                )}
              </div>
              <div className="mt-2 flex flex-wrap items-center gap-2 text-sm">
                {c.claim_all_good ? (
                  <Badge>No claim: all good</Badge>
                ) : (
                  c.claim_types.map((t) => (
                    <Badge key={t} tone="info">
                      Claims {t}
                    </Badge>
                  ))
                )}
                {c.notice_sent_at && <Badge tone="info">Customer sent notice</Badge>}
                {c.decision && <Badge tone={DECISION[c.decision].tone}>{DECISION[c.decision].label}</Badge>}
                {c.claims_30d > 1 && <span className="text-xs text-muted">{c.claims_30d} cases in 30 days</span>}
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}
