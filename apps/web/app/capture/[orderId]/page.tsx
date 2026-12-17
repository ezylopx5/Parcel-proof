import type { Metadata } from "next";
import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { CaptureScreen } from "./CaptureScreen";

export const metadata: Metadata = { title: "Verified unboxing" };

export default function CapturePage() {
  return (
    <Suspense fallback={<Spinner />}>
      <CaptureScreen />
    </Suspense>
  );
}
