"use client";

import { Button } from "@/components/ui";

export default function ErrorPage({ error, reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="mx-auto w-full max-w-md space-y-4 px-4 py-10">
      <h1 className="text-2xl font-bold">Something went wrong</h1>
      <p className="text-muted">{error.digest ? `Reference ${error.digest}` : "Please try again."}</p>
      <Button onClick={reset}>Try again</Button>
    </main>
  );
}
