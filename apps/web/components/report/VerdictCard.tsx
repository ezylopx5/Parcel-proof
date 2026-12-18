import type { Tone, Verdict } from "@/lib/verdict";

const BOX: Record<Tone, string> = {
  good: "bg-emerald-50 ring-emerald-200",
  info: "bg-sky-50 ring-sky-200",
  warn: "bg-amber-50 ring-amber-200",
  neutral: "bg-white ring-line",
};

const MARK: Record<Tone, { sign: string; cls: string }> = {
  good: { sign: "✓", cls: "bg-emerald-600 text-white" },
  info: { sign: "◐", cls: "bg-sky-600 text-white" },
  warn: { sign: "!", cls: "bg-amber-500 text-white" },
  neutral: { sign: "?", cls: "bg-slate-400 text-white" },
};

const DOT: Record<Tone, string> = {
  good: "bg-emerald-500",
  info: "bg-sky-500",
  warn: "bg-amber-500",
  neutral: "bg-slate-400",
};

/** The answer the customer came for, first on the report page. */
export function VerdictCard({ verdict, caption }: { verdict: Verdict; caption?: string }) {
  const mark = MARK[verdict.tone];
  return (
    <section aria-label="Result" className={`rounded-2xl p-4 ring-1 ${BOX[verdict.tone]}`}>
      <div className="flex items-start gap-3">
        <span
          aria-hidden
          className={`flex h-9 w-9 flex-none items-center justify-center rounded-full text-lg font-bold ${mark.cls}`}
        >
          {mark.sign}
        </span>
        <div className="min-w-0">
          <p className="text-xl font-bold leading-snug tracking-tight">{verdict.headline}</p>
          {caption && <p className="mt-0.5 text-sm text-muted">{caption}</p>}
        </div>
      </div>
      {verdict.lines.length > 0 && (
        <ul className="mt-3 space-y-1.5 pl-12 text-[15px]">
          {verdict.lines.map((l) => (
            <li key={l.name} className="flex items-baseline gap-2">
              <span aria-hidden className={`h-2 w-2 flex-none translate-y-[-1px] rounded-full ${DOT[l.tone]}`} />
              <span>
                <span className="font-medium">{l.name}</span>: {l.text}
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
