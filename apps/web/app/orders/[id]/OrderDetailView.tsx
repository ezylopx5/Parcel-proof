"use client";

import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CASE_STATUS, capitalise } from "@/components/status";
import { StepStrip } from "@/components/StepStrip";
import { Badge, ButtonLink, Card, Notice, Spinner } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { useAuth } from "@/lib/auth";
import type { OrderDetail } from "@/lib/types";

export function OrderDetailView() {
  const { id } = useParams<{ id: string }>();
  const auth = useAuth("customer");
  const [order, setOrder] = useState<OrderDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!auth) return;
    api<OrderDetail>(`/orders/${encodeURIComponent(id)}`).then(setOrder, (e) => setError(errorText(e)));
  }, [auth, id]);

  if (!auth) return <Spinner />;
  return (
    <AppShell auth={auth} title={order?.title ?? "Order"} back={{ href: "/orders", label: "My orders" }}>
      {error && <Notice>{error}</Notice>}
      {!order && !error && <Spinner label="Loading order" />}
      {order && (
        <div className="space-y-4">
          <p className="text-sm text-muted">
            {order.order_id}
            {order.model_number ? ` · Model ${order.model_number}` : ""} · {capitalise(order.status)}
          </p>
          <Card>
            <p className="font-semibold">Your parcel should contain</p>
            <ul className="mt-3 divide-y divide-line">
              {order.items.map((item) => (
                <li key={item.item_id} className="flex items-center justify-between py-2.5">
                  <span>
                    {item.name}
                    {item.critical && <span className="ml-2 text-xs font-semibold text-brand-ink">main item</span>}
                  </span>
                  <span className="text-sm text-muted">× {item.quantity}</span>
                </li>
              ))}
            </ul>
          </Card>
          {order.case_id && order.case_status ? (
            <Card className="flex items-center justify-between">
              <div>
                <p className="font-semibold">Evidence report</p>
                <Badge tone={CASE_STATUS[order.case_status].tone}>{CASE_STATUS[order.case_status].label}</Badge>
              </div>
              <ButtonLink href={`/cases/${order.case_id}`} variant="secondary">
                Open
              </ButtonLink>
            </Card>
          ) : (
            <Card className="space-y-3">
              <div>
                <p className="font-semibold">Record the unboxing</p>
                <p className="text-sm text-muted">About 2 minutes. Six short guided steps, in one take.</p>
              </div>
              <StepStrip />
              <ButtonLink href={`/capture/${order.order_id}`} className="w-full">
                Start verified unboxing
              </ButtonLink>
            </Card>
          )}
        </div>
      )}
    </AppShell>
  );
}
