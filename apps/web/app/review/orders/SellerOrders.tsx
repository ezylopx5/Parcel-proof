"use client";

import { useEffect, useState } from "react";
import { AppShell } from "@/components/AppShell";
import { CASE_STATUS } from "@/components/status";
import { Badge, Button, Card, Notice, Spinner } from "@/components/ui";
import { ApiError, api, errorText } from "@/lib/api";
import { getAuth, useAuth } from "@/lib/auth";
import type { SellerOrder } from "@/lib/types";

/** The seller's orders, each with a printable label: the order ID in large type and a signed QR seal. */
export function SellerOrders() {
  const auth = useAuth("reviewer");
  const [orders, setOrders] = useState<SellerOrder[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [labels, setLabels] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!auth) return;
    api<SellerOrder[]>("/review/orders").then(setOrders, (e) => setError(errorText(e)));
  }, [auth]);

  useEffect(() => () => Object.values(labels).forEach((u) => URL.revokeObjectURL(u)), [labels]);

  const showLabel = async (orderId: string) => {
    setError(null);
    try {
      // The label needs the bearer token, so fetch it rather than linking to it.
      const res = await fetch(`/api/orders/${encodeURIComponent(orderId)}/seal`, {
        headers: { Authorization: `Bearer ${getAuth()?.token ?? ""}` },
        cache: "no-store",
      });
      if (!res.ok) throw new ApiError(res.status, "http_error", `Couldn't make the label (${res.status})`);
      const url = URL.createObjectURL(await res.blob());
      setLabels((l) => ({ ...l, [orderId]: url }));
    } catch (e) {
      setError(errorText(e));
    }
  };

  if (!auth) return <Spinner />;
  return (
    <AppShell auth={auth} title="Orders and seals" back={{ href: "/review", label: "Review queue" }} wide>
      <p className="mb-4 text-sm text-muted">
        Print a label for each parcel before packing. The QR seal is signed for that order, so a recording of
        this parcel binds to it; a seal from another order shows up as a mismatch.
      </p>
      {error && <Notice>{error}</Notice>}
      {!orders && !error && <Spinner label="Loading orders" />}
      <ul className="grid gap-3 md:grid-cols-2">
        {orders?.map((o) => (
          <li key={o.order_id}>
            <Card>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <p className="font-semibold">{o.order_id}</p>
                  <p className="text-sm text-muted">
                    {o.title} · {o.customer_name}
                  </p>
                </div>
                {o.case_status && <Badge tone={CASE_STATUS[o.case_status].tone}>{CASE_STATUS[o.case_status].label}</Badge>}
              </div>
              {labels[o.order_id] ? (
                <div className="mt-3">
                  {/* eslint-disable-next-line @next/next/no-img-element -- local blob URL */}
                  <img src={labels[o.order_id]} alt={`Label for ${o.order_id}`} className="w-full rounded-lg ring-1 ring-line" />
                  <a
                    href={labels[o.order_id]}
                    download={`${o.order_id}-label.png`}
                    className="mt-2 inline-block text-sm font-medium text-brand-ink underline"
                  >
                    Download label (PNG)
                  </a>
                </div>
              ) : (
                <Button variant="secondary" className="mt-3 w-full" onClick={() => void showLabel(o.order_id)}>
                  Show label with QR seal
                </Button>
              )}
            </Card>
          </li>
        ))}
      </ul>
    </AppShell>
  );
}
