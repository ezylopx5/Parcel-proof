"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ReactNode } from "react";
import { clearAuth, homeFor, type AuthState } from "@/lib/auth";
import { NotificationBell } from "./NotificationBell";

export function AppShell({ auth, title, back, wide = false, children }: {
  auth: AuthState;
  title: string;
  back?: { href: string; label: string };
  wide?: boolean;
  children: ReactNode;
}) {
  const router = useRouter();
  return (
    <div className={`mx-auto flex w-full ${wide ? "max-w-6xl" : "max-w-md"} flex-1 flex-col px-4 pb-10`}>
      <header className="flex items-center justify-between py-4">
        <Link href={homeFor(auth.user.role)} className="text-lg font-bold tracking-tight text-brand">
          ParcelProof
        </Link>
        <div className="flex items-center gap-3 text-sm text-muted">
          <NotificationBell role={auth.user.role} />
          <span className="max-w-32 truncate">{auth.user.display_name}</span>
          <button
            className="rounded-lg px-2 py-1 ring-1 ring-line hover:text-ink"
            onClick={() => {
              clearAuth();
              router.replace("/login");
            }}
          >
            Sign out
          </button>
        </div>
      </header>
      {back && (
        <Link href={back.href} className="mb-1 text-sm text-muted hover:text-ink">
          ← {back.label}
        </Link>
      )}
      <h1 className="mb-4 text-2xl font-bold tracking-tight">{title}</h1>
      {children}
    </div>
  );
}
