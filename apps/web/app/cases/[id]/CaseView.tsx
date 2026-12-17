"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CASE_STATUS, formatTime } from "@/components/status";
import { Badge, Card, Notice, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { CaseOut } from "@/lib/types";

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
