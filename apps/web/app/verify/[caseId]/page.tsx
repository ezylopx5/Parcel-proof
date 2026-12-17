import { readFileSync } from "node:fs";
import path from "node:path";
import type { Metadata } from "next";
import { Suspense } from "react";
import { Spinner } from "@/components/ui";
import { VerifyView } from "./VerifyView";

export const metadata: Metadata = { title: "Verify an evidence report" };

// The public key committed in the repo is the trust anchor: the browser checks signatures against it,
// not against whatever key the server sends. Read once when the server starts.
const REPO_KEY = (() => {
  try {
    return readFileSync(path.join(process.cwd(), "..", "..", "keys", "signing-public.pem"), "utf8");
  } catch {
    return null;
  }
})();

export default function VerifyPage() {
  return (
    <Suspense fallback={<Spinner />}>
      <VerifyView repoKeyPem={REPO_KEY} />
    </Suspense>
  );
}
