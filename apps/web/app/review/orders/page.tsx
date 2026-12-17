import type { Metadata } from "next";
import { SellerOrders } from "./SellerOrders";

export const metadata: Metadata = { title: "Orders and seals" };

export default function SellerOrdersPage() {
  return <SellerOrders />;
}
