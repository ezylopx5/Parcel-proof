"use client";

import { useRouter } from "next/navigation";
import { useEffect, useMemo, useSyncExternalStore } from "react";
import type { Role, UserOut } from "./types";

// The bearer token lives in localStorage on the phone. The app loads no third-party scripts,
// and the token expires after 12 hours (server setting).
const KEY = "parcelproof.auth";
const CHANGED = "parcelproof-auth-changed"; // same-tab changes; "storage" only fires in other tabs

export type AuthState = { token: string; user: UserOut };

function readRaw(): string | null {
  try {
    return window.localStorage.getItem(KEY);
  } catch {
    return null;
  }
}

function parse(raw: string | null): AuthState | null {
  if (!raw) return null;
  try {
    return JSON.parse(raw) as AuthState;
  } catch {
    return null;
  }
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGED, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGED, onChange);
  };
}

export function getAuth(): AuthState | null {
  return typeof window === "undefined" ? null : parse(readRaw());
}

export function setAuth(state: AuthState): void {
  window.localStorage.setItem(KEY, JSON.stringify(state));
  window.dispatchEvent(new Event(CHANGED));
}

export function clearAuth(): void {
  window.localStorage.removeItem(KEY);
  window.dispatchEvent(new Event(CHANGED));
}

export function homeFor(role: Role): string {
  return role === "reviewer" ? "/review" : "/orders";
}

/** Returns the signed-in user, or redirects to /login (or to the user's home if the role is wrong). */
export function useAuth(role?: Role): AuthState | null {
  const router = useRouter();
  const raw = useSyncExternalStore(subscribe, readRaw, () => null);
  const auth = useMemo(() => parse(raw), [raw]);
  useEffect(() => {
    // Read storage directly: during hydration `raw` still holds the server value (null).
    const current = getAuth();
    if (!current) {
      const next = window.location.pathname + window.location.search;
      router.replace(`/login?next=${encodeURIComponent(next)}`);
    } else if (role && current.user.role !== role) {
      router.replace(homeFor(current.user.role));
    }
  }, [raw, role, router]);
  return auth && (!role || auth.user.role === role) ? auth : null;
}
