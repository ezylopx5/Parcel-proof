"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { DocIcon, PineArt, ShieldIcon, StackIcon } from "@/components/Icons";
import { ITEM_STATUS, OUTCOME } from "@/components/status";
import { TopBar } from "@/components/TopBar";
import { Badge, Card, CardTitle, Spinner } from "@/components/ui";
import type { Report, VerifyResponse } from "@/lib/types";
import { archiveCheck } from "@/lib/archive";
import { b64ToBytes, type Check, type Manifest, runChecks } from "@/lib/verify";

const DT = "mt-2.5 text-xs font-semibold uppercase tracking-wide text-muted first:mt-0 sm:mt-0 sm:text-sm sm:font-normal sm:normal-case sm:tracking-normal";

type State =
  | { phase: "loading" }
  | { phase: "missing" }
  | { phase: "error"; message: string }
  | { phase: "done"; checks: Check[]; manifest: Manifest | null; report: Report | null };

const ICON = { pass: "✓", fail: "✕", warn: "!" } as const;
const ICON_CLASS = {
  pass: "bg-emerald-100 text-emerald-700 winter:bg-emerald-500 winter:text-white",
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
      const { checks: browserChecks, manifest } = await runChecks(body, repoKeyPem);
      const s3 = archiveCheck(body.archive);
      const checks = s3 ? [...browserChecks, s3] : browserChecks;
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
    <>
      <TopBar />
      <main className="mx-auto w-full max-w-2xl space-y-4 px-4 py-6">
        <header>
          <h1 className="flex items-center gap-2 text-2xl font-bold">
            <ShieldIcon className="h-7 w-7 flex-none text-brand" />
            Verify an evidence report
          </h1>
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
          The server also re-hashes every recording chunk, the joined video and the report, and compares the signed
          manifest with its locked copy in Amazon S3 when there is one.
        </p>
      </main>
    </>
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
        className={`relative rounded-2xl p-5 ${
          failed.length
            ? "bg-rose-600 text-white"
            : ok
              ? "pp-card bg-nav text-white ring-1 ring-nav winter:bg-emerald-600/40 winter:ring-emerald-300/50"
              : "bg-amber-100 text-amber-900"
        }`}
      >
        {ok && <PineArt className="absolute bottom-0 right-3 hidden h-20 w-14 winter:block" />}
        <p className="flex items-center gap-2 text-xl font-bold">
          {ok && (
            <span aria-hidden className="flex h-8 w-8 flex-none items-center justify-center rounded-full bg-brand text-base text-on-brand winter:bg-white winter:text-emerald-700">
              ✓
            </span>
          )}
          <span>{failed.length ? "Verification failed" : ok ? "Verified" : "Partly verified"}</span>
        </p>
        <p className={`mt-1 text-[15px] ${ok ? "winter:pr-16" : ""}`}>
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
                {c.detail && <p className="whitespace-pre-line text-sm text-muted wrap-anywhere">{c.detail}</p>}
              </div>
            </li>
          ))}
        </ul>
      </Card>

      {manifest && session && (
        <Card>
          <CardTitle icon={<DocIcon className="h-6 w-6" />}>What was signed</CardTitle>
          {/* On a phone each label sits above its value, so long values are not squeezed. */}
          <dl className="mt-2 grid grid-cols-1 text-sm sm:grid-cols-[auto_1fr] sm:gap-x-4 sm:gap-y-1">
            <dt className={DT}>Order</dt><dd>{manifest.order_id}</dd>
            <dt className={DT}>Recording started</dt><dd className="tabular-nums">{session.started_at}</dd>
            <dt className={DT}>Claim locked</dt><dd className="tabular-nums">{manifest.claim_stated_at}</dd>
            <dt className={DT}>Signed</dt><dd className="tabular-nums">{manifest.created_at}</dd>
            <dt className={DT}>Chunks</dt><dd>{session.chunks.length}</dd>
            <dt className={DT}>Chain head</dt><dd className="break-all font-mono text-xs">{session.chain_head}</dd>
            <dt className={DT}>Pipeline</dt><dd>{manifest.pipeline_version}</dd>
          </dl>
        </Card>
      )}

      {report && (
        <Card>
          <div className="flex items-center justify-between">
            <CardTitle icon={<StackIcon className="h-6 w-6" />}>Signed results</CardTitle>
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
      <p className="text-sm"><Link className="text-brand-ink underline" href="/">ParcelProof home</Link></p>
    </>
  );
}
