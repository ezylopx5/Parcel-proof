"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { ProductCheck } from "@/components/ProductCheck";
import { CASE_STATUS, DECISION, ITEM_STATUS, OUTCOME, STEP_LABEL, STRENGTH, capitalise, formatTime } from "@/components/status";
import { Badge, Button, Card, Notice, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { groupRepeats } from "@/lib/audit";
import { useAuth } from "@/lib/auth";
import { claimVerdict, type Tone } from "@/lib/verdict";
import type {
  AgentOutput,
  AskResponse,
  AuditEntry,
  CaseDecision,
  CaseOut,
  DecisionAction,
  Report,
  TraceOut,
} from "@/lib/types";

const POLL_MS = 5000;

/** The reviewer's case page: video with markers, evidence, integrity, the assistant's brief, the decision,
 * and the Access and agent trace panel (Cedar decisions and the Strands agent's tool calls). */
export function ReviewCaseView() {
  const { id } = useParams<{ id: string }>();
  const auth = useAuth("reviewer");
  const [kase, setCase] = useState<CaseOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [traceKey, setTraceKey] = useState(0);
  const video = useRef<HTMLVideoElement>(null);

  const load = useCallback(
    () =>
      api<CaseOut>(`/cases/${encodeURIComponent(id)}`).then(
        (c) => (setCase(c), setError(null)),
        (e) => setError(errorText(e)),
      ),
    [id],
  );

  const pending = !kase || kase.status === "queued" || kase.status === "analyzing";
  useEffect(() => {
    if (!auth || !pending) return;
    let stop = false;
    const tick = () => !stop && void load();
    tick();
    const t = window.setInterval(tick, POLL_MS);
    return () => {
      stop = true;
      window.clearInterval(t);
    };
  }, [auth, pending, load]);

  const seek = (t: number) => {
    const v = video.current;
    if (!v) return;
    v.currentTime = t;
    void v.play().catch(() => undefined);
    v.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  if (!auth) return <Spinner />;
  const agent = (kase?.agent_output ?? null) as AgentOutput | null;
  const report = kase?.report ?? null;
  return (
    <AppShell auth={auth} title="Case review" back={{ href: "/review", label: "Review queue" }} wide>
      {error && <Notice>{error}</Notice>}
      {!kase && !error && <Spinner label="Loading the case" />}
      {kase && (
        <>
          <div className="mb-4 flex flex-wrap items-center gap-2">
            <p className="mr-auto text-sm text-muted">
              {kase.title} · {kase.order_id} · opened {formatTime(kase.created_at)}
              {kase.claims_30d != null && ` · ${kase.claims_30d} case${kase.claims_30d === 1 ? "" : "s"} from this customer in 30 days`}
            </p>
            {kase.evidence_strength && (
              <Badge tone={STRENGTH[kase.evidence_strength].tone}>{STRENGTH[kase.evidence_strength].label}</Badge>
            )}
            <Badge tone={CASE_STATUS[kase.status].tone}>{CASE_STATUS[kase.status].label}</Badge>
          </div>
          {pending && <Notice tone="info">The evidence report isn&apos;t ready yet. This page updates by itself.</Notice>}
          {report && <SummaryStrip report={report} />}

          <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
            <div className="space-y-4">
              <Card>
                <p className="font-semibold">Recording</p>
                {kase.media?.playback ? (
                  <>
                    <video
                      ref={video}
                      src={kase.media.playback}
                      controls
                      playsInline
                      preload="metadata"
                      onError={() => void load()} /* media links last 5 minutes; fetch fresh ones */
                      className="mt-2 max-h-[60vh] w-full rounded-xl bg-black"
                    />
                    <Markers kase={kase} onSeek={seek} />
                  </>
                ) : (
                  <p className="mt-2 text-sm text-muted">No playback video for this case.</p>
                )}
              </Card>
              {report && <Stills report={report} media={kase.media ?? {}} />}
              {report && <IntegrityPanel report={report} />}
            </div>

            <div className="space-y-4">
              <ClaimCard kase={kase} />
              {agent?.reviewer_brief && (
                <Card>
                  <div className="flex items-center justify-between gap-2">
                    <p className="font-semibold">Assistant&apos;s brief</p>
                    <Badge tone={agent.source === "agent" ? "info" : "neutral"}>
                      {agent.source === "agent" ? "Strands agent" : "Template (agent fell back)"}
                    </Badge>
                  </div>
                  <ul className="mt-2 list-disc space-y-1 pl-5 text-[15px]">
                    {agent.reviewer_brief.map((b) => (
                      <li key={b}>{b}</li>
                    ))}
                  </ul>
                  <p className="mt-2 text-xs text-muted">
                    Statuses come from the rules in decide.py; the assistant only explains them. See the trace below.
                  </p>
                </Card>
              )}
              {report?.main_product && <ProductCheck mp={report.main_product} />}
              {report && <ItemsTable report={report} onSeek={seek} />}
              {kase.status === "ready" && (
                <DecisionCard kase={kase} onDecided={(d) => (setCase({ ...kase, decision: d }), setTraceKey((k) => k + 1))} />
              )}
              {report && <AskPanel caseId={kase.case_id} onAsked={() => setTraceKey((k) => k + 1)} />}
            </div>
          </div>

          <TracePanel caseId={kase.case_id} refreshKey={traceKey} />
          <p className="mt-4 text-sm">
            <Link href={`/verify/${kase.case_id}`} className="font-medium text-brand-ink underline">
              Verify this report&apos;s signature
            </Link>
          </p>
        </>
      )}
    </AppShell>
  );
}

function Markers({ kase, onSeek }: { kase: CaseOut; onSeek: (t: number) => void }) {
  const evidence = (kase.report?.items ?? []).flatMap((i) =>
    (i.evidence ?? [])
      .filter((e) => e.t != null)
      .map((e) => ({ key: `${i.item_id}-${e.frame_id}`, t: e.t as number, name: i.name, answer: e.verifier })),
  );
  return (
    <div className="mt-3 space-y-2">
      {(kase.step_marks ?? []).length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {(kase.step_marks ?? []).map((m) => (
            <button key={m.step} onClick={() => onSeek(m.t)} className="rounded-lg bg-sunken px-2 py-1 text-xs ring-1 ring-line hover:ring-brand">
              {STEP_LABEL[m.step]} · {m.t.toFixed(0)} s
            </button>
          ))}
        </div>
      )}
      {evidence.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {evidence.map((e) => (
            <button
              key={e.key}
              onClick={() => onSeek(Math.max(0, e.t - 1))}
              className={`rounded-lg px-2 py-1 text-xs ring-1 ${
                e.answer === "yes" ? "bg-emerald-50 ring-emerald-200 winter:bg-emerald-500/15 winter:ring-emerald-300/40" : e.answer === "no" ? "bg-rose-50 ring-rose-200 winter:bg-rose-500/15 winter:ring-rose-300/40" : "bg-card ring-line"
              }`}
            >
              {e.answer === "yes" ? "✓" : e.answer === "no" ? "✗" : "?"} {e.name} · {e.t.toFixed(1)} s
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

function Stills({ report, media }: { report: Report; media: Record<string, string> }) {
  const stills = Object.entries(media).filter(([k]) => k.startsWith("frame:"));
  if (!stills.length) return null;
  const best = new Set(report.items.map((i) => i.annotated).filter(Boolean));
  return (
    <Card>
      <p className="font-semibold">Annotated stills</p>
      <p className="text-xs text-muted">Green: verified item. Red: a box the verifier rejected. Amber: unconfirmed.</p>
      <div className="mt-2 grid grid-cols-3 gap-2">
        {stills.map(([k, url]) => (
          <a key={k} href={url} target="_blank" rel="noreferrer" className="block">
            {/* eslint-disable-next-line @next/next/no-img-element -- short-lived signed URL */}
            <img src={url} alt={k.slice(6)} className={`w-full rounded-lg ring-1 ${best.has(k.slice(6)) ? "ring-2 ring-brand" : "ring-line"}`} />
            <span className="text-[11px] text-muted">{k.slice(6)}</span>
          </a>
        ))}
      </div>
    </Card>
  );
}

function ClaimCard({ kase }: { kase: CaseOut }) {
  const name = (id: string) => kase.items?.find((i) => i.item_id === id)?.name ?? id;
  return (
    <Card>
      <div className="flex items-center justify-between">
        <p className="font-semibold">Customer&apos;s claim</p>
        <span className="text-xs text-muted">🔒 stated {formatTime(kase.claim.stated_at)}, before analysis</span>
      </div>
      {kase.claim.all_good ? (
        <p className="mt-2 text-[15px]">All good: no claim.</p>
      ) : (
        <ul className="mt-2 space-y-2">
          {(kase.report?.claim_outcomes ?? []).map((o) => (
            <li key={`${o.item_id}-${o.type}`} className="text-[15px]">
              <div className="flex items-center justify-between gap-2">
                <span className="font-medium">
                  {name(o.item_id)} ({o.type})
                </span>
                <Badge tone={OUTCOME[o.outcome].tone}>{OUTCOME[o.outcome].badge}</Badge>
              </div>
              <p className="text-sm text-muted">{o.explanation}</p>
            </li>
          ))}
          {!kase.report && (kase.claim.items ?? []).map((i) => <li key={i.item_id}>{name(i.item_id)}: {i.type}</li>)}
        </ul>
      )}
      {kase.claim.note && (
        <p className="mt-2 rounded-lg bg-sunken p-2 text-sm">
          <span className="text-muted">Customer note: </span>“{kase.claim.note}”
        </p>
      )}
      {kase.notice_sent_at && (
        <details className="mt-2 text-sm">
          <summary className="cursor-pointer text-muted">Notice sent by the customer {formatTime(kase.notice_sent_at)}</summary>
          <p className="mt-1 whitespace-pre-line [overflow-wrap:anywhere]">{kase.notice_draft}</p>
        </details>
      )}
    </Card>
  );
}

function ItemsTable({ report, onSeek }: { report: Report; onSeek: (t: number) => void }) {
  return (
    <Card>
      <p className="font-semibold">Items</p>
      <ul className="mt-2 divide-y divide-line">
        {report.items.map((i) => (
          <li key={i.item_id} className="py-2">
            <div className="flex items-center justify-between gap-2 text-[15px]">
              <span className="font-medium">
                {i.name}
                {i.critical && <span className="ml-1 text-xs text-muted">(critical)</span>}
              </span>
              <span className="flex items-center gap-2">
                <span className="text-xs text-muted">
                  {i.qty_seen}/{i.expected_qty}
                </span>
                <Badge tone={ITEM_STATUS[i.status].tone}>{capitalise(i.status.replace("_", " "))}</Badge>
              </span>
            </div>
            <p className="text-sm text-muted">
              {i.explanation} <code className="text-[11px]">{i.reason}</code>
              {i.flatlay_verifier && <> · flat-lay check: {i.flatlay_verifier}</>}
            </p>
            {(i.evidence ?? []).length > 0 && (
              <ul className="mt-1 space-y-0.5 text-xs text-muted">
                {(i.evidence ?? []).map((e) => (
                  <li key={e.frame_id + e.box.join(",")}>
                    {e.t != null ? (
                      <button className="underline" onClick={() => onSeek(Math.max(0, (e.t as number) - 1))}>
                        {e.t.toFixed(1)} s
                      </button>
                    ) : (
                      e.frame_id
                    )}{" "}
                    {e.step ? STEP_LABEL[e.step] : ""} · detector {e.det_score.toFixed(2)} · verifier{" "}
                    <strong className="text-ink">{e.verifier}</strong>
                    {e.object_seen && <> · saw “{e.object_seen}”</>}
                  </li>
                ))}
              </ul>
            )}
          </li>
        ))}
      </ul>
      <p className="mt-2 text-xs text-muted">
        Models: {report.models.detector} + {report.models.verifier} (prompt {report.models.prompt_version}).
      </p>
    </Card>
  );
}

/** The integrity checks as [name, value, ok] rows, shared by the summary strip and the Integrity panel. */
function integrityRows(report: Report): [string, string, boolean][] {
  const i = report.integrity;
  return [
    ["Chunks received", `${i.chunks}${i.missing_seq.length ? `, missing ${i.missing_seq.join(", ")}` : ""}`, !i.missing_seq.length],
    ["Checksums", i.checksums_ok ? "all match" : "mismatch", i.checksums_ok],
    ["Live pace", `${i.media_s.toFixed(0)} s of video over ${i.wall_s.toFixed(0)} s`, i.realtime_ok],
    ["Interruptions", String(i.discontinuities), i.discontinuities === 0],
    ["Parcel label", `${report.binding.status} (${report.binding.method}) ${report.binding.detail}`, report.binding.status === "bound"],
    ["Coverage", report.coverage.full ? "full" : "gaps", report.coverage.full],
  ];
}

const STRIP_TONE: Record<Tone, string> = {
  good: "text-emerald-700 winter:text-emerald-300",
  info: "text-sky-700 winter:text-sky-300",
  warn: "text-amber-800 winter:text-amber-300",
  neutral: "text-ink",
};

/** One line to read before anything else: the claim, the evidence strength and what integrity flags. */
function SummaryStrip({ report }: { report: Report }) {
  const verdict = claimVerdict(report, "reviewer");
  const strength = STRENGTH[report.evidence_strength];
  const issues = integrityRows(report).filter(([, , ok]) => !ok).map(([k]) => k);
  const cells: [string, string, Tone][] = [
    ["Claim", verdict.headline, verdict.tone],
    ["Evidence", strength.label, strength.tone === "bad" ? "warn" : (strength.tone as Tone)],
    [
      "Integrity",
      issues.length === 0
        ? `All ${report.integrity.chunks} chunks checked, nothing flagged`
        : `${issues.length} to look at: ${issues.join(", ")}`,
      issues.length === 0 ? "good" : "warn",
    ],
  ];
  return (
    <dl className="mb-4 grid gap-px overflow-hidden rounded-2xl bg-line ring-1 ring-line sm:grid-cols-3">
      {cells.map(([k, v, tone]) => (
        <div key={k} className="bg-card px-4 py-3">
          <dt className="text-xs font-semibold uppercase tracking-wider text-muted">{k}</dt>
          <dd className={`mt-0.5 font-semibold leading-snug ${STRIP_TONE[tone]}`}>{v}</dd>
        </div>
      ))}
    </dl>
  );
}

function IntegrityPanel({ report }: { report: Report }) {
  const rows = integrityRows(report);
  return (
    <Card>
      <p className="font-semibold">Integrity</p>
      <dl className="mt-2 divide-y divide-line text-sm">
        {rows.map(([k, v, ok]) => (
          <div key={k} className="flex justify-between gap-3 py-1.5">
            <dt className="text-muted">{k}</dt>
            <dd className={`text-right ${ok ? "" : "font-semibold text-amber-800 winter:text-amber-300"}`}>
              {ok ? "✓ " : "! "}
              {v}
            </dd>
          </div>
        ))}
      </dl>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {report.coverage.steps.map((s) => (
          <Badge key={s.step} tone={s.passed ? "good" : s.skipped ? "warn" : "neutral"}>
            {STEP_LABEL[s.step]} {s.passed ? "✓" : s.skipped ? "skipped" : "unclear"}
          </Badge>
        ))}
      </div>
      {(report.risk_signals ?? []).length > 0 && (
        <div className="mt-3 rounded-xl bg-amber-50 p-3 ring-1 ring-amber-200 winter:bg-amber-400/15 winter:ring-amber-300/40">
          <p className="text-sm font-semibold text-amber-900 winter:text-amber-100">Reviewer-only signals</p>
          <ul className="mt-1 list-disc pl-5 text-sm text-amber-900 winter:text-amber-100">
            {(report.risk_signals ?? []).map((r) => (
              <li key={r.code + r.detail}>{r.detail}</li>
            ))}
          </ul>
          <p className="mt-1 text-xs text-amber-900/80 winter:text-amber-100/80">Signals are for judgement, not verdicts. The customer doesn&apos;t see them.</p>
        </div>
      )}
    </Card>
  );
}

const ACTIONS: DecisionAction[] = ["replace", "refund", "more_info", "decline"];

function DecisionCard({ kase, onDecided }: { kase: CaseOut; onDecided: (d: CaseDecision) => void }) {
  const [action, setAction] = useState<DecisionAction | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (kase.decision) {
    return (
      <Card surface="bg-card ring-2 ring-brand/40">
        <div className="flex items-center justify-between">
          <p className="font-semibold">Decision</p>
          <Badge tone={DECISION[kase.decision.action].tone}>{DECISION[kase.decision.action].label}</Badge>
        </div>
        <p className="mt-2 text-[15px]">{kase.decision.reason}</p>
        <p className="mt-1 text-xs text-muted">
          {kase.decision.by} · {formatTime(kase.decision.at)} · locked
        </p>
      </Card>
    );
  }
  const submit = async () => {
    if (!action) return;
    setBusy(true);
    setError(null);
    try {
      const d = await api<CaseDecision>(`/cases/${encodeURIComponent(kase.case_id)}/decision`, {
        method: "POST",
        json: { action, reason: reason.trim() },
      });
      onDecided(d);
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card>
      <p className="font-semibold">Your decision</p>
      <p className="text-xs text-muted">Only a person decides. The customer is notified in the app.</p>
      <div className="mt-2 grid grid-cols-2 gap-2" role="radiogroup" aria-label="Decision">
        {ACTIONS.map((a) => (
          <button
            key={a}
            role="radio"
            aria-checked={action === a}
            onClick={() => setAction(a)}
            className={`rounded-xl px-3 py-2 text-sm font-medium ring-1 ${action === a ? "bg-brand text-on-brand ring-brand" : "bg-card ring-line hover:bg-sunken"}`}
          >
            {DECISION[a].label}
          </button>
        ))}
      </div>
      <label htmlFor="reason" className="mt-3 block text-sm font-medium">
        Reason (required, shown to the customer)
      </label>
      <textarea
        id="reason"
        value={reason}
        onChange={(e) => setReason(e.target.value)}
        rows={3}
        maxLength={1000}
        className="mt-1 w-full rounded-xl bg-card p-3 text-sm ring-1 ring-line focus:outline-none focus:ring-2 focus:ring-brand"
      />
      {error && <Notice>{error}</Notice>}
      <Button className="mt-2 w-full" onClick={submit} disabled={!action || reason.trim().length < 5 || busy}>
        {busy ? "Saving…" : "Save decision"}
      </Button>
    </Card>
  );
}

function AskPanel({ caseId, onAsked }: { caseId: string; onAsked: () => void }) {
  const [q, setQ] = useState("");
  const [busy, setBusy] = useState(false);
  const [log, setLog] = useState<{ q: string; a: AskResponse }[]>([]);
  const [error, setError] = useState<string | null>(null);
  const ask = async () => {
    const question = q.trim();
    if (question.length < 3) return;
    setBusy(true);
    setError(null);
    try {
      const a = await api<AskResponse>(`/cases/${encodeURIComponent(caseId)}/ask`, { method: "POST", json: { question } });
      setLog((l) => [...l, { q: question, a }]);
      setQ("");
      onAsked();
    } catch (e) {
      setError(errorText(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card>
      <p className="font-semibold">Ask the evidence assistant</p>
      <p className="text-xs text-muted">Same read-only tools and Cedar checks. It can&apos;t decide or change anything.</p>
      <ul className="mt-2 space-y-2">
        {log.map((m) => (
          <li key={m.a.run_id} className="text-sm">
            <p className="font-medium">{m.q}</p>
            <p className="mt-0.5 rounded-lg bg-sunken p-2">
              {m.a.answer}
              <span className="ml-1 text-[11px] text-muted">({m.a.source === "agent" ? "Strands agent" : "fallback"})</span>
            </p>
          </li>
        ))}
      </ul>
      <form
        className="mt-2 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          void ask();
        }}
      >
        <label htmlFor="ask" className="sr-only">
          Question
        </label>
        <input
          id="ask"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          maxLength={500}
          placeholder="e.g. Where was the cable last seen?"
          className="min-h-12 min-w-0 flex-1 rounded-xl bg-card px-3 text-sm ring-1 ring-line focus:outline-none focus:ring-2 focus:ring-brand"
        />
        <Button type="submit" variant="secondary" disabled={busy || q.trim().length < 3}>
          {busy ? "…" : "Ask"}
        </Button>
      </form>
      {busy && <p className="mt-1 text-xs text-muted">The agent is reading the evidence (about 10–30 s)…</p>}
      {error && <Notice>{error}</Notice>}
    </Card>
  );
}

function TracePanel({ caseId, refreshKey }: { caseId: string; refreshKey: number }) {
  const [trace, setTrace] = useState<TraceOut | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let stop = false;
    api<TraceOut>(`/cases/${encodeURIComponent(caseId)}/trace`).then(
      (t) => !stop && setTrace(t),
      (e) => !stop && setError(errorText(e)),
    );
    return () => {
      stop = true;
    };
  }, [caseId, refreshKey]);

  return (
    <Card className="mt-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-semibold">Access and agent trace</p>
        {trace && (
          <Badge tone={trace.case_chain_ok ? "good" : "bad"}>
            {trace.audit_chain_ok ? "Audit hash chain intact" : trace.case_chain_ok ? "Audit trail intact" : "Audit chain broken"}
          </Badge>
        )}
      </div>
      <p className="text-xs text-muted">
        Every request and every agent tool call is checked by Cedar (policies/parcelproof.cedar). The evidence
        assistant is a Strands agent.
      </p>
      {trace && !trace.audit_chain_ok && trace.case_chain_ok && (
        <p className="mt-1 text-xs text-muted">
          Every entry for this case is on the hash chain. {trace.off_chain} other{" "}
          {trace.off_chain === 1 ? "entry" : "entries"} in the log {trace.off_chain === 1 ? "is" : "are"} not; none
          belong to this case.
        </p>
      )}
      {error && <Notice>{error}</Notice>}
      {trace && (
        <div className="mt-3 grid gap-4 lg:grid-cols-2 [&>div]:min-w-0">
          <div>
            <p className="text-sm font-semibold">Strands agent runs</p>
            {trace.agent_runs.length === 0 && <p className="text-sm text-muted">No runs yet.</p>}
            {trace.agent_runs.map((r) => (
              <div key={r.run_id} className="mt-2 rounded-xl p-3 ring-1 ring-line">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <span className="font-medium">{r.kind === "explain" ? "Explain report" : "Reviewer question"}</span>
                  <Badge tone={r.accepted ? "good" : "warn"}>{r.accepted ? "accepted" : "template fallback"}</Badge>
                  <span className="text-xs text-muted">
                    {r.model_id ?? "no model"} · {((r.duration_ms ?? 0) / 1000).toFixed(1)} s · {formatTime(r.created_at)}
                  </span>
                </div>
                {r.fallback_reason && <p className="mt-1 text-xs text-amber-800 winter:text-amber-300">Why: {r.fallback_reason}</p>}
                <ul className="mt-2 divide-y divide-line text-xs sm:hidden">
                  {r.tool_calls.map((t, n) => (
                    <li key={n} className="py-1.5">
                      <p className="font-medium wrap-anywhere">{t.kind === "permission_check" ? <em>check only</em> : t.tool}</p>
                      <p className="mt-0.5">
                        {t.action} ·{" "}
                        <span className={t.decision === "allow" ? "text-emerald-700 winter:text-emerald-300" : "font-semibold text-rose-700 winter:text-rose-300"}>
                          {t.decision}
                          {t.outcome !== "ok" && t.outcome !== "checked" ? ` (${t.outcome})` : ""}
                        </span>{" "}
                        <span className="font-mono text-[10px] text-muted wrap-anywhere">[{t.policy_ids.join(", ")}]</span>
                      </p>
                    </li>
                  ))}
                </ul>
                <table className="mt-2 hidden w-full text-left text-xs sm:table [&_td]:pr-2 [&_th]:pr-2">
                  <thead className="text-muted">
                    <tr>
                      <th className="py-1 font-normal">Tool</th>
                      <th className="font-normal">Cedar action</th>
                      <th className="font-normal">Decision</th>
                      <th className="font-normal">Policy</th>
                    </tr>
                  </thead>
                  <tbody>
                    {r.tool_calls.map((t, n) => (
                      <tr key={n} className="border-t border-line">
                        <td className="py-1">{t.kind === "permission_check" ? <em>check only</em> : t.tool}</td>
                        <td>{t.action}</td>
                        <td className={t.decision === "allow" ? "text-emerald-700 winter:text-emerald-300" : "font-semibold text-rose-700 winter:text-rose-300"}>
                          {t.decision}
                          {t.outcome !== "ok" && t.outcome !== "checked" ? ` (${t.outcome})` : ""}
                        </td>
                        <td className="font-mono text-[10px]">{t.policy_ids.join(", ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))}
          </div>
          <div>
            <p className="text-sm font-semibold">Audit log (newest first)</p>
            <ul className="mt-2 max-h-[28rem] space-y-1 overflow-y-auto text-xs">
              {groupRepeats(trace.audit).map((g, n) => (
                <AuditLine key={n} a={g.entry} count={g.count} oldest={g.oldest} />
              ))}
            </ul>
          </div>
        </div>
      )}
    </Card>
  );
}

function AuditLine({ a, count, oldest }: { a: AuditEntry; count: number; oldest: string }) {
  const d = a.details as Record<string, unknown>;
  const decision = typeof d.decision === "string" ? d.decision : null;
  const policies = (d.policies ?? d.policy_ids) as string[] | undefined;
  return (
    <li className="rounded-lg bg-sunken px-2 py-1 wrap-anywhere">
      <span className="text-muted">{formatTime(a.ts)}</span>{" "}
      {a.actor_label ? <span className="font-medium">{a.actor_label}</span> : <span className="font-mono">{a.actor}</span>}{" "}
      <span className="font-medium">{a.event}</span>
      {typeof d.action === "string" && <> · {d.action}</>}
      {decision && <span className={decision === "allow" ? " text-emerald-700 winter:text-emerald-300" : " font-semibold text-rose-700 winter:text-rose-300"}> → {decision}</span>}
      {policies && policies.length > 0 && <span className="font-mono text-[10px] text-muted"> [{policies.join(", ")}]</span>}
      {count > 1 && (
        <span className="text-muted" title={`${count} times, from ${formatTime(oldest)}`}>
          {" "}· ×{count} since {formatTime(oldest)}
        </span>
      )}
    </li>
  );
}
