"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import { Button, Notice } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { homeFor, setAuth } from "@/lib/auth";
import { isLocalHost } from "@/lib/host";
import type { LoginResponse } from "@/lib/types";

// Local demo accounts, documented in the README. They exist only in this machine's database, and are offered
// only when the page is opened from this machine or the home network: the public link refuses this password.
const DEMO_PASSWORD = "parcelproof-demo";
const DEMO_ACCOUNTS = [
  { email: "asha@demo.parcelproof", label: "Asha · customer" },
  { email: "ravi@demo.parcelproof", label: "Ravi · customer" },
  { email: "meera@demo.parcelproof", label: "Meera · seller reviewer" },
];
const noSubscribe = () => () => {};

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const local = useSyncExternalStore(noSubscribe, () => isLocalHost(window.location.hostname), () => false);

  async function signIn(e?: FormEvent, override?: { email: string; password: string }) {
    e?.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const res = await api<LoginResponse>("/auth/login", { method: "POST", json: override ?? { email, password } });
      setAuth({ token: res.token, user: res.user });
      const next = params.get("next");
      // Only same-site paths, never an absolute URL from the query string.
      const safeNext = next && next.startsWith("/") && !next.startsWith("//") ? next : null;
      router.replace(safeNext ?? homeFor(res.user.role));
    } catch (err) {
      setError(errorText(err));
      setBusy(false);
    }
  }

  return (
    <div className="mt-8 space-y-6">
      <form onSubmit={signIn} className="space-y-3">
        <label className="block">
          <span className="text-sm font-medium">Email</span>
          <input
            type="email"
            autoComplete="username"
            required
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 block w-full rounded-xl border-0 bg-card px-4 py-3 ring-1 ring-line focus:ring-2 focus:ring-brand focus:outline-none"
          />
        </label>
        <label className="block">
          <span className="text-sm font-medium">Password</span>
          <input
            type="password"
            autoComplete="current-password"
            required
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 block w-full rounded-xl border-0 bg-card px-4 py-3 ring-1 ring-line focus:ring-2 focus:ring-brand focus:outline-none"
          />
        </label>
        {error && <Notice>{error}</Notice>}
        <Button type="submit" disabled={busy} className="w-full">
          {busy ? "Signing in…" : "Sign in"}
        </Button>
      </form>
      {local && (
        <div>
          <p className="mb-2 text-sm text-muted">Demo accounts (this machine only)</p>
          <div className="grid gap-2">
            {DEMO_ACCOUNTS.map((a) => (
              <Button
                key={a.email}
                variant="secondary"
                disabled={busy}
                onClick={() => {
                  setEmail(a.email);
                  setPassword(DEMO_PASSWORD);
                  void signIn(undefined, { email: a.email, password: DEMO_PASSWORD });
                }}
              >
                {a.label}
              </Button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
