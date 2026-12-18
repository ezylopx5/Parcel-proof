"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CASE_STATUS, capitalise } from "@/components/status";
import { Badge, Notice, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { OrderSummary } from "@/lib/types";

export function OrdersList() {
  const auth = useAuth("customer");
  const [orders, setOrders] = useState<OrderSummary[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!auth) return;
    api<OrderSummary[]>("/orders").then(setOrders, (e) => setError(errorText(e)));
  }, [auth]);

  if (!auth) return <Spinner />;
  return (
    <AppShell auth={auth} title="My orders">
      {error && <Notice>{error}</Notice>}
      {!orders && !error && <Spinner label="Loading orders" />}
      <ul className="space-y-3">
        {orders?.map((o) => (
          <li key={o.order_id}>
            <Link
              href={`/orders/${o.order_id}`}
              className="pp-card block rounded-2xl bg-card p-4 shadow-sm ring-1 ring-line transition hover:ring-brand"
            >
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="text-[17px] font-bold leading-snug tracking-tight">{o.title}</p>
                  <p className="mt-0.5 text-sm text-muted">
                    {o.order_id} · {capitalise(o.status)}
                  </p>
                </div>
                {o.case_status && (
                  <Badge tone={CASE_STATUS[o.case_status].tone}>{CASE_STATUS[o.case_status].label}</Badge>
                )}
              </div>
              <p className={`mt-3 text-sm font-semibold ${o.case_id ? "text-ink" : "text-brand-ink"}`}>
                {o.case_id ? "View report →" : "Record unboxing →"}
              </p>
            </Link>
          </li>
        ))}
      </ul>
    </AppShell>
  );
}
