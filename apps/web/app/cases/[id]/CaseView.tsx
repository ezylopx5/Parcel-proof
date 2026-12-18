"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ProductCheck } from "@/components/ProductCheck";
import { CASE_STATUS, DECISION, ITEM_STATUS, OUTCOME, formatTime } from "@/components/status";
import { Badge, Button, Card, Notice, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { AgentOutput, CaseOut, Report, SendNoticeResponse } from "@/lib/types";

const POLL_MS = 4000;

export function CaseView() {
  const { id } = useParams<{ id: string }>();
  const auth = useAuth();
  const router = useRouter();
  const [kase, setCase] = useState<CaseOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  const isReviewer = auth?.user.role === "reviewer";
  useEffect(() => {
    if (isReviewer) router.replace(`/review/cases/${encodeURIComponent(id)}`);
  }, [isReviewer, id, router]);

  const pending = !kase || kase.status === "queued" || kase.status === "analyzing";
  useEffect(() => {
    if (!auth || isReviewer || !pending) return;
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
  }, [auth, isReviewer, id, pending]);

  if (!auth || isReviewer) return <Spinner />;
  const back = kase ? { href: `/orders/${kase.order_id}`, label: "Order" } : undefined;
  const agent = (kase?.agent_output ?? null) as AgentOutput | null;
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

          {kase.decision && (
            <Card className="ring-2 ring-brand/40">
              <div className="flex items-center justify-between">
                <p className="font-semibold">The seller&apos;s decision</p>
                <Badge tone={DECISION[kase.decision.action].tone}>{DECISION[kase.decision.action].label}</Badge>
              </div>
              <p className="mt-2 text-[15px]">{kase.decision.reason}</p>
              <p className="mt-1 text-xs text-muted">
                {kase.decision.by} · {formatTime(kase.decision.at)}
              </p>
            </Card>
          )}

          {agent?.customer_summary && <AssistantCard agent={agent} />}

          {kase.report && <ReportSummary report={kase.report} caseId={kase.case_id} media={kase.media ?? {}} />}

          {kase.status === "ready" && kase.notice_draft && (
            <NoticeCard kase={kase} onSent={(at, text) => setCase({ ...kase, notice_sent_at: at, notice_draft: text })} />
          )}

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

function AssistantCard({ agent }: { agent: AgentOutput }) {
  return (
    <Card>
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold">Summary</p>
        <span className="text-xs text-muted">
          {agent.source === "agent" ? "Written by the evidence assistant" : "Standard summary"}
        </span>
      </div>
      <p className="mt-2 text-[15px] leading-relaxed">{agent.customer_summary}</p>
      {(agent.suggestions ?? []).length > 0 && (
        <ul className="mt-3 space-y-1 text-sm text-muted">
          {(agent.suggestions ?? []).map((s) => (
            <li key={s}>💡 {s}</li>
          ))}
        </ul>
      )}
      {(agent.followups ?? []).map((f) => (
        <p key={f.reason} className="mt-2 rounded-lg bg-slate-50 p-2 text-sm">
          Optional: a short clip could help. {f.reason}
        </p>
      ))}
      <p className="mt-3 text-xs text-muted">
        The assistant explains the results; it can&apos;t change them. A person at the seller decides.
      </p>
    </Card>
  );
}

function NoticeCard({ kase, onSent }: { kase: CaseOut; onSent: (at: string, text: string) => void }) {
  const [text, setText] = useState(kase.notice_draft ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const sent = !!kase.notice_sent_at;

  const send = async () => {
    setBusy(true);
    setError(null);
    try {
      const edited = text.trim() !== (kase.notice_draft ?? "").trim();
      const r = await api<SendNoticeResponse>(`/cases/${encodeURIComponent(kase.case_id)}/send`, {
        method: "POST",
        json: edited ? { text: text.trim() } : {},
      });
      onSent(r.notice_sent_at, text.trim());
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <Card>
      <p className="font-semibold">{sent ? "Message sent to the seller" : "Message to the seller"}</p>
      {sent ? (
        <>
          <p className="mt-2 whitespace-pre-line text-sm [overflow-wrap:anywhere]">{kase.notice_draft}</p>
          <p className="mt-2 text-xs text-muted">Sent {formatTime(kase.notice_sent_at!)}</p>
        </>
      ) : (
        <>
          <p className="mt-1 text-sm text-muted">
            A draft based on your report. Edit it if you like; nothing is sent until you tap Send.
          </p>
          <label htmlFor="notice" className="sr-only">
            Message to the seller
          </label>
          <textarea
            id="notice"
            value={text}
            onChange={(e) => setText(e.target.value)}
            rows={7}
            maxLength={1500}
            className="mt-2 w-full rounded-xl p-3 text-sm ring-1 ring-line focus:outline-none focus:ring-2 focus:ring-brand"
          />
          {error && <Notice>{error}</Notice>}
          <Button className="mt-2 w-full" onClick={send} disabled={busy || text.trim().length < 10}>
            {busy ? "Sending…" : "Send to seller"}
          </Button>
        </>
      )}
    </Card>
  );
}

function ReportSummary({ report, caseId, media }: { report: Report; caseId: string; media: Record<string, string> }) {
  const name = (id: string) => report.items.find((i) => i.item_id === id)?.name ?? id;
  const stills = Object.entries(media).filter(([k]) => k.startsWith("frame:"));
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

      {report.main_product && <ProductCheck mp={report.main_product} />}

      <Card>
        <p className="font-semibold">What the recording shows</p>
        <ul className="mt-2 divide-y divide-line">
          {report.items.map((i) => {
            const thumb = i.annotated ? media[`frame:${i.annotated}`] : undefined;
            return (
              <li key={i.item_id} className="flex gap-3 py-2">
                {thumb && (
                  // eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL, not optimisable
                  <img
                    src={thumb}
                    alt={`${i.name} in the recording`}
                    className="h-16 w-12 flex-none rounded-md object-cover ring-1 ring-line"
                  />
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex items-center justify-between gap-2 text-[15px]">
                    <span className="font-medium">{i.name}</span>
                    <Badge tone={ITEM_STATUS[i.status].tone}>{ITEM_STATUS[i.status].label}</Badge>
                  </div>
                  <p className="text-sm text-muted">{i.explanation}</p>
                </div>
              </li>
            );
          })}
        </ul>
        {stills.length > 0 && (
          <>
            <p className="mt-3 text-sm font-medium">Flat-lay photos, as the system read them</p>
            <div className="mt-2 flex gap-2 overflow-x-auto pb-1">
              {stills.map(([k, url]) => (
                <a key={k} href={url} target="_blank" rel="noreferrer" className="flex-none">
                  {/* eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL */}
                  <img src={url} alt="Annotated photo" className="h-32 rounded-lg ring-1 ring-line" />
                </a>
              ))}
            </div>
            <p className="mt-1 text-xs text-muted">Green: item confirmed. Red: a box the checker rejected.</p>
          </>
        )}
        <Link href={`/verify/${caseId}`} className="mt-3 inline-block text-sm font-medium text-brand underline">
          Check this report&apos;s signature
        </Link>
      </Card>
    </>
  );
}
