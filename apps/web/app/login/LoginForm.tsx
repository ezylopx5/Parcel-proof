"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { useState, useSyncExternalStore, type FormEvent } from "react";
import { Button, Notice } from "@/components/ui";
import { api, errorText } from "@/lib/api";
import { homeFor, setAuth } from "@/lib/auth";
import { demoLogins } from "@/lib/demo";
import { isLocalHost } from "@/lib/host";
import type { LoginResponse } from "@/lib/types";

// One-tap demo accounts (lib/demo.ts): the local demo password on this machine, the build-time public
// passwords on the public link, none if those weren't set.
const PUBLIC_DEMO_LOGINS = process.env.NEXT_PUBLIC_DEMO_LOGINS;
const noSubscribe = () => () => {};

export function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const local = useSyncExternalStore(noSubscribe, () => isLocalHost(window.location.hostname), () => false);
  const demos = demoLogins(local, PUBLIC_DEMO_LOGINS);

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
      {demos.length > 0 && (
        <div>
          <p className="mb-2 text-sm text-muted">Try it with a demo account: one tap signs you in.</p>
          <div className="grid gap-2">
            {demos.map((a) => (
              <Button
                key={a.email}
                variant="secondary"
                disabled={busy}
                onClick={() => {
                  setEmail(a.email);
                  setPassword(a.password);
                  void signIn(undefined, { email: a.email, password: a.password });
                }}
              >
                {a.label}
                <span className="ml-1 font-normal opacity-75">· {a.hint}</span>
              </Button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
