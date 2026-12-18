import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "pp-btn-primary bg-brand text-on-brand hover:bg-brand-dark disabled:bg-slate-300 disabled:text-slate-500",
  secondary: "bg-card text-ink ring-1 ring-line hover:bg-sunken disabled:text-muted",
  ghost: "bg-transparent text-muted hover:text-ink disabled:text-slate-300",
  danger: "bg-rose-600 text-white hover:bg-rose-700 disabled:bg-slate-300",
};

export function Button({
  variant = "primary",
  className = "",
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }) {
  return (
    <button
      className={`inline-flex min-h-12 items-center justify-center gap-2 rounded-xl px-5 text-base font-bold tracking-tight transition disabled:cursor-not-allowed ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  );
}

export function ButtonLink({ href, children, variant = "primary", className = "" }: {
  href: string;
  children: ReactNode;
  variant?: Variant;
  className?: string;
}) {
  return (
    <Link
      href={href}
      className={`inline-flex min-h-12 items-center justify-center gap-2 rounded-xl px-5 text-base font-bold tracking-tight transition ${VARIANTS[variant]} ${className}`}
    >
      {children}
    </Link>
  );
}

/** `surface` replaces the default background and ring (two bg-* classes on one element don't reliably override). */
export function Card({ children, className = "", surface = "bg-card ring-1 ring-line" }: {
  children: ReactNode;
  className?: string;
  surface?: string;
}) {
  return <div className={`pp-card rounded-2xl p-4 shadow-sm ${surface} ${className}`}>{children}</div>;
}

/** A card heading with an optional brand-coloured line icon (as in the mockups). */
export function CardTitle({ icon, children, className = "" }: { icon?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <p className={`flex items-center gap-2 text-[17px] font-bold tracking-tight ${className}`}>
      {icon && <span className="flex-none text-brand">{icon}</span>}
      <span>{children}</span>
    </p>
  );
}

type Tone = "neutral" | "info" | "good" | "warn" | "bad";
const TONES: Record<Tone, string> = {
  neutral: "bg-slate-100 text-slate-700",
  info: "bg-sky-100 text-sky-800",
  good: "bg-emerald-100 text-emerald-800",
  warn: "bg-amber-100 text-amber-900",
  bad: "bg-rose-100 text-rose-800",
};

export function Badge({ tone = "neutral", children }: { tone?: Tone; children: ReactNode }) {
  return (
    <span className={`inline-flex flex-none items-center whitespace-nowrap rounded-full px-2.5 py-0.5 text-xs font-semibold ${TONES[tone]}`}>
      {children}
    </span>
  );
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-3 py-8 text-muted" role="status">
      <span className="h-5 w-5 animate-spin rounded-full border-2 border-line border-t-brand" />
      <span>{label}…</span>
    </div>
  );
}

export function Notice({ tone = "bad", children }: { tone?: "bad" | "warn" | "info"; children: ReactNode }) {
  const cls = {
    bad: "bg-rose-50 text-rose-800 ring-rose-200 winter:bg-rose-500/15 winter:text-rose-100 winter:ring-rose-300/40",
    warn: "bg-amber-50 text-amber-900 ring-amber-200 winter:bg-amber-400/15 winter:text-amber-100 winter:ring-amber-300/40",
    info: "bg-sky-50 text-sky-900 ring-sky-200 winter:bg-sky-400/15 winter:text-sky-100 winter:ring-sky-300/40",
  }[tone];
  return <div className={`rounded-xl p-3 text-sm ring-1 ${cls}`} role={tone === "bad" ? "alert" : "status"}>{children}</div>;
}
