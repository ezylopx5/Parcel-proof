"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { clearAuth, homeFor, type AuthState } from "@/lib/auth";
import { NotificationBell } from "./NotificationBell";
import { TopBar } from "./TopBar";

export function AppShell({ auth, title, back, wide = false, children }: {
  auth: AuthState;
  title: string;
  back?: { href: string; label: string };
  wide?: boolean;
  children: ReactNode;
}) {
  const router = useRouter();
  return (
    <>
      <TopBar home={homeFor(auth.user.role)}>
        <NotificationBell role={auth.user.role} />
        <UserMenu
          name={auth.user.display_name}
          onSignOut={() => {
            clearAuth();
            router.replace("/login");
          }}
        />
      </TopBar>
      <div className={`mx-auto flex w-full ${wide ? "max-w-6xl" : "max-w-md"} flex-1 flex-col px-4 pb-10 pt-5`}>
        {back && (
          <Link href={back.href} className="mb-1 text-sm text-muted hover:text-ink">
            ← {back.label}
          </Link>
        )}
        <h1 className="mb-4 text-[28px] font-extrabold leading-tight tracking-tight">{title}</h1>
        {children}
      </div>
    </>
  );
}

/** "Asha ⌄": the signed-in name, with Sign out in a small menu (full name on wider screens). */
function UserMenu({ name, onSignOut }: { name: string; onSignOut: () => void }) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("click", close);
    return () => document.removeEventListener("click", close);
  }, [open]);
  const first = name.split(" ")[0] || name;
  return (
    <div className="relative min-w-0" ref={box}>
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={`${name}, account menu`}
        onClick={() => setOpen(!open)}
        className="flex min-h-10 min-w-0 max-w-full items-center gap-1 rounded-lg px-1.5 text-[15px] font-semibold hover:bg-white/10"
      >
        <span className="min-w-0 truncate sm:hidden">{first}</span>
        <span className="hidden min-w-0 max-w-48 truncate sm:inline">{name}</span>
        <svg viewBox="0 0 20 20" aria-hidden className="h-4 w-4 flex-none opacity-80">
          <path d="m5 7.5 5 5 5-5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {open && (
        <div role="menu" className="absolute right-0 z-20 mt-2 w-44 rounded-xl bg-popover p-1 text-ink shadow-lg ring-1 ring-line">
          <button
            type="button"
            role="menuitem"
            onClick={onSignOut}
            className="block w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-sunken"
          >
            Sign out
          </button>
        </div>
      )}
    </div>
  );
}
