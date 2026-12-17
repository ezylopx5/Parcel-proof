import type { Metadata } from "next";
import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { ReviewCaseView } from "./ReviewCaseView";

export const metadata: Metadata = { title: "Case review" };

export default function ReviewCasePage() {
  return (
    <Suspense fallback={<Spinner />}>
      <ReviewCaseView />
    </Suspense>
  );
}
