/**
 * One-tap demo accounts on the sign-in page. On this machine or the home network they use the shared local
 * demo password. On the public link the server refuses that password (backend/parcelproof/api/public_link.py),
 * so the buttons use each account's own public password, passed in at build time through
 * NEXT_PUBLIC_DEMO_LOGINS (a JSON map of email to password, set on Vercel, never in the repo). Without that
 * setting the public link shows no buttons.
 */
export const LOCAL_DEMO_PASSWORD = "parcelproof-demo";

export const DEMO_ACCOUNTS = [
  { email: "asha@demo.parcelproof", label: "Asha · customer", hint: "has a signed evidence report" },
  { email: "ravi@demo.parcelproof", label: "Ravi · customer", hint: "orders ready to record" },
  { email: "meera@demo.parcelproof", label: "Meera · seller reviewer", hint: "the review queue" },
] as const;

export type DemoLogin = { email: string; label: string; hint: string; password: string };

export function demoLogins(local: boolean, publicSetting: string | undefined): DemoLogin[] {
  if (local) return DEMO_ACCOUNTS.map((a) => ({ ...a, password: LOCAL_DEMO_PASSWORD }));
  let map: unknown;
  try {
    map = JSON.parse(publicSetting ?? "");
  } catch {
    return [];
  }
  if (!map || typeof map !== "object" || Array.isArray(map)) return [];
  const passwords = map as Record<string, unknown>;
  return DEMO_ACCOUNTS.flatMap((a) =>
    typeof passwords[a.email] === "string" ? [{ ...a, password: passwords[a.email] as string }] : [],
  );
}
