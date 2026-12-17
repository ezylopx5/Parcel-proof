import type { Metadata } from "next";
import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { CaseView } from "./CaseView";

export const metadata: Metadata = { title: "Evidence report" };

export default function CasePage() {
  return (
    <Suspense fallback={<Spinner />}>
      <CaseView />
    </Suspense>
  );
}
