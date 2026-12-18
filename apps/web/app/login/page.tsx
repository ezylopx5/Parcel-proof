import type { Metadata } from "next";
import { Suspense } from "react";
import { TopBar } from "@/components/TopBar";
import { Spinner } from "@/components/ui";
import { LoginForm } from "./LoginForm";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <>
      <TopBar />
      <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center px-4 py-10">
        <p className="text-sm font-semibold uppercase tracking-widest text-brand-ink">ParcelProof</p>
        <h1 className="mt-1 text-3xl font-bold tracking-tight">Proof of what was in the box</h1>
        <p className="mt-2 text-muted">
          Record a guided unboxing. ParcelProof checks every item and gives you a signed evidence report.
        </p>
        <Suspense fallback={<Spinner />}>
          <LoginForm />
        </Suspense>
      </main>
    </>
  );
}
