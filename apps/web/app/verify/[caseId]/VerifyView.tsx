"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ITEM_STATUS, OUTCOME } from "@/components/status";
import { Badge, Card, Spinner } from "@/components/ui";
import type { Report, VerifyResponse } from "@/lib/types";
import { b64ToBytes, type Check, type Manifest, runChecks } from "@/lib/verify";

type State =
  | { phase: "loading" }
  | { phase: "missing" }
  | { phase: "error"; message: string }
  | { phase: "done"; checks: Check[]; manifest: Manifest | null; report: Report | null };

const ICON = { pass: "✓", fail: "✕", warn: "!" } as const;
const ICON_CLASS = {
  pass: "bg-emerald-100 text-emerald-700",
  fail: "bg-rose-100 text-rose-700",
  warn: "bg-amber-100 text-amber-800",
} as const;

export function VerifyView({ repoKeyPem }: { repoKeyPem: string | null }) {
  const { caseId } = useParams<{ caseId: string }>();
  const [state, setState] = useState<State>({ phase: "loading" });

  useEffect(() => {
    let stop = false;
    (async () => {
      const res = await fetch(`/api/verify/${encodeURIComponent(caseId)}`, { cache: "no-store" });
      if (res.status === 404) return !stop && setState({ phase: "missing" });
      if (!res.ok) return !stop && setState({ phase: "error", message: `The server answered ${res.status}.` });
      const body = (await res.json()) as VerifyResponse;
      const { checks, manifest } = await runChecks(body, repoKeyPem);
      let report: Report | null = null;
      try {
        report = JSON.parse(new TextDecoder().decode(b64ToBytes(body.report_b64))) as Report;
      } catch {
        report = null;
      }
      if (!stop) setState({ phase: "done", checks, manifest, report });
    })().catch(() => !stop && setState({ phase: "error", message: "Couldn't reach the server." }));
    return () => {
      stop = true;
    };
  }, [caseId, repoKeyPem]);

  return (
    <main className="mx-auto max-w-2xl space-y-4 px-4 py-6">
      <header>
        <p className="text-sm font-semibold text-brand">ParcelProof</p>
        <h1 className="text-2xl font-bold">Verify an evidence report</h1>
        <p className="mt-1 break-all text-sm text-muted">Case {caseId}</p>
      </header>

      {state.phase === "loading" && <Spinner label="Checking the signature and every file" />}
      {state.phase === "missing" && (
        <Card>
          <p className="font-semibold">No signed report for this case</p>
          <p className="mt-1 text-[15px] text-muted">The case doesn&apos;t exist, or its report isn&apos;t signed yet.</p>
        </Card>
      )}
      {state.phase === "error" && <Card><p className="text-[15px]">{state.message}</p></Card>}
      {state.phase === "done" && <Result {...state} />}

      <p className="text-xs text-muted">
        The signature is checked in your browser against the public key published in the ParcelProof repository.
        The server also re-hashes every recording chunk, the joined video and the report.
      </p>
    </main>
  );
}

function Result({ checks, manifest, report }: { checks: Check[]; manifest: Manifest | null; report: Report | null }) {
  const failed = checks.filter((c) => c.state === "fail");
  const ok = failed.length === 0 && checks.every((c) => c.state === "pass");
  const session = manifest?.sessions[0];
  return (
    <>
      <div
        role="status"
        className={`rounded-2xl p-5 ${failed.length ? "bg-rose-600 text-white" : ok ? "bg-emerald-600 text-white" : "bg-amber-100 text-amber-900"}`}
      >
        <p className="text-xl font-bold">
          {failed.length ? "Verification failed" : ok ? "Verified" : "Partly verified"}
        </p>
        <p className="mt-1 text-[15px]">
          {failed.length
            ? "Something changed after the report was signed. The failing checks below name what."
            : ok
              ? "The report and every evidence file are exactly as they were when the report was signed."
              : "The files check out, but this browser couldn't check everything."}
        </p>
      </div>

      <Card>
        <ul className="space-y-3">
          {checks.map((c) => (
            <li key={c.id} className="flex gap-3">
              <span className={`mt-0.5 flex h-6 w-6 flex-none items-center justify-center rounded-full text-sm font-bold ${ICON_CLASS[c.state]}`}>
                {ICON[c.state]}
              </span>
              <div className="min-w-0">
                <p className="font-medium">{c.label}</p>
                {c.detail && <p className="whitespace-pre-line break-all text-sm text-muted">{c.detail}</p>}
              </div>
            </li>
          ))}
        </ul>
      </Card>

      {manifest && session && (
        <Card>
          <p className="font-semibold">What was signed</p>
          <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-muted">Order</dt><dd>{manifest.order_id}</dd>
            <dt className="text-muted">Recording started</dt><dd>{session.started_at}</dd>
            <dt className="text-muted">Claim locked</dt><dd>{manifest.claim_stated_at}</dd>
            <dt className="text-muted">Signed</dt><dd>{manifest.created_at}</dd>
            <dt className="text-muted">Chunks</dt><dd>{session.chunks.length}</dd>
            <dt className="text-muted">Chain head</dt><dd className="break-all font-mono text-xs">{session.chain_head}</dd>
            <dt className="text-muted">Pipeline</dt><dd>{manifest.pipeline_version}</dd>
          </dl>
        </Card>
      )}

      {report && (
        <Card>
          <div className="flex items-center justify-between">
            <p className="font-semibold">Signed results</p>
            <Badge tone={report.evidence_strength === "strong" ? "good" : report.evidence_strength === "moderate" ? "info" : "warn"}>
              Evidence {report.evidence_strength}
            </Badge>
          </div>
          <ul className="mt-2 divide-y divide-line">
            {report.items.map((i) => (
              <li key={i.item_id} className="flex items-center justify-between py-2 text-[15px]">
                <span>{i.name}</span>
                <Badge tone={ITEM_STATUS[i.status].tone}>{ITEM_STATUS[i.status].label}</Badge>
              </li>
            ))}
          </ul>
          {(report.claim_outcomes ?? []).length > 0 && (
            <ul className="mt-3 space-y-1 text-sm">
              {(report.claim_outcomes ?? []).map((o) => (
                <li key={`${o.item_id}-${o.type}`}>
                  <span className="font-medium">{report.items.find((i) => i.item_id === o.item_id)?.name ?? o.item_id}</span>{" "}
                  claimed {o.type}: <span className="font-medium">{OUTCOME[o.outcome].label}</span>
                </li>
              ))}
            </ul>
          )}
        </Card>
      )}
      <p className="text-sm"><Link className="text-brand underline" href="/">ParcelProof home</Link></p>
    </>
  );
}
