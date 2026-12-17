import type { Metadata } from "next";
import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { OrderDetailView } from "./OrderDetailView";

export const metadata: Metadata = { title: "Order" };

export default function OrderPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <OrderDetailView />
    </Suspense>
  );
}
