"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CASE_STATUS, ITEM_STATUS, OUTCOME, formatTime } from "@/components/status";
import { Badge, Card, Notice, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { CaseOut, Report } from "@/lib/types";

const POLL_MS = 4000;

export function CaseView() {
  const { id } = useParams<{ id: string }>();
  const auth = useAuth();
  const [kase, setCase] = useState<CaseOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  const pending = !kase || kase.status === "queued" || kase.status === "analyzing";
  useEffect(() => {
    if (!auth || !pending) return;
    let stop = false;
    const load = () =>
      api<CaseOut>(`/cases/${encodeURIComponent(id)}`).then(
        (c) => !stop && setCase(c),
        (e) => !stop && setError(errorText(e)),
      );
    void load();
    const t = window.setInterval(load, POLL_MS);
    return () => {
      stop = true;
      window.clearInterval(t);
    };
  }, [auth, id, pending]);

  if (!auth) return <Spinner />;
  const back = auth.user.role === "customer" && kase ? { href: `/orders/${kase.order_id}`, label: "Order" } : undefined;
  return (
    <AppShell auth={auth} title="Evidence report" back={back}>
      {error && <Notice>{error}</Notice>}
      {!kase && !error && <Spinner label="Loading the case" />}
      {kase && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <p className="text-sm text-muted">
              {kase.title} · {kase.order_id}
            </p>
            <Badge tone={CASE_STATUS[kase.status].tone}>{CASE_STATUS[kase.status].label}</Badge>
          </div>

          {pending && (
            <Card className="flex items-center gap-3">
              <span className="h-5 w-5 flex-none animate-spin rounded-full border-2 border-slate-300 border-t-brand" />
              <p className="text-[15px]">
                {kase.waiting_for_model_host
                  ? "Analysis is waiting for the model host. It starts by itself as soon as the host is back."
                  : kase.status === "analyzing"
                    ? "Checking every item in your recording. This page updates by itself."
                    : "Your recording is saved and queued for analysis. This page updates by itself."}
              </p>
            </Card>
          )}

          {kase.status === "failed" && (
            <Notice tone="warn">
              We couldn&apos;t analyse this recording. Your claim and recording are saved, and the seller can still
              review them.
            </Notice>
          )}

          {kase.report && <ReportSummary report={kase.report} caseId={kase.case_id} />}

          <Card>
            <div className="flex items-center justify-between">
              <p className="font-semibold">What you told us</p>
              <span className="text-xs text-muted">🔒 locked {formatTime(kase.claim.stated_at)}</span>
            </div>
            {kase.claim.all_good ? (
              <p className="mt-2 text-[15px]">Everything arrived as expected.</p>
            ) : (
              <ul className="mt-2 space-y-1 text-[15px]">
                {(kase.claim.items ?? []).map((i) => (
                  <li key={i.item_id}>
                    <span className="font-medium">
                      {kase.items?.find((it) => it.item_id === i.item_id)?.name ?? i.item_id}
                    </span>
                    : {i.type}
                  </li>
                ))}
                {kase.claim.note && <li className="text-muted">“{kase.claim.note}”</li>}
              </ul>
            )}
          </Card>
        </div>
      )}
    </AppShell>
  );
}

function ReportSummary({ report, caseId }: { report: Report; caseId: string }) {
  const name = (id: string) => report.items.find((i) => i.item_id === id)?.name ?? id;
  return (
    <>
      <Card>
        <div className="flex items-center justify-between">
          <p className="font-semibold">Evidence quality</p>
          <Badge tone={report.quality.level === "good" ? "good" : "warn"}>
            {report.quality.level === "good" ? "Good" : "Limited"}
          </Badge>
        </div>
        {(report.quality.reasons ?? []).length > 0 && (
          <ul className="mt-2 list-disc space-y-1 pl-5 text-[15px]">
            {(report.quality.reasons ?? []).map((r) => <li key={r}>{r}</li>)}
          </ul>
        )}
        {report.quality.tip && <p className="mt-2 text-sm text-muted">Tip: {report.quality.tip}</p>}
      </Card>

      {(report.claim_outcomes ?? []).length > 0 && (
        <Card>
          <p className="font-semibold">Your claim</p>
          <ul className="mt-2 space-y-2">
            {(report.claim_outcomes ?? []).map((o) => (
              <li key={`${o.item_id}-${o.type}`} className="text-[15px]">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-medium">{name(o.item_id)} ({o.type})</span>
                  <Badge tone={OUTCOME[o.outcome].tone}>{o.outcome}</Badge>
                </div>
                <p className="text-sm text-muted">{o.explanation}</p>
              </li>
            ))}
          </ul>
        </Card>
      )}

      {(report.notes ?? []).map((n) => (
        <Notice key={n.item_id} tone="info">{n.text}</Notice>
      ))}

      <Card>
        <p className="font-semibold">What the recording shows</p>
        <ul className="mt-2 divide-y divide-line">
          {report.items.map((i) => (
            <li key={i.item_id} className="py-2">
              <div className="flex items-center justify-between gap-2 text-[15px]">
                <span className="font-medium">{i.name}</span>
                <Badge tone={ITEM_STATUS[i.status].tone}>{ITEM_STATUS[i.status].label}</Badge>
              </div>
              <p className="text-sm text-muted">{i.explanation}</p>
            </li>
          ))}
        </ul>
        <Link href={`/verify/${caseId}`} className="mt-3 inline-block text-sm font-medium text-brand underline">
          Check this report&apos;s signature
        </Link>
      </Card>
    </>
  );
}
