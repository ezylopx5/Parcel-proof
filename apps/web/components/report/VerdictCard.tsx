import type { Tone, Verdict } from "@/lib/verdict";
import { OpenBoxArt, PineArt } from "../Icons";

const BOX: Record<Tone, string> = {
  // normal look: orange is the brand and "good", so "warn" is rose; winter: green glass, amber warn
  good: "bg-brand-soft ring-brand-line winter:bg-emerald-500/20 winter:ring-emerald-300/45",
  info: "bg-sky-50 ring-sky-200 winter:bg-sky-400/15 winter:ring-sky-300/40",
  warn: "bg-rose-50 ring-rose-200 winter:bg-amber-400/15 winter:ring-amber-300/40",
  neutral: "bg-card ring-line",
};

const MARK: Record<Tone, { sign: string; cls: string }> = {
  good: { sign: "✓", cls: "bg-brand text-white winter:bg-emerald-500" },
  info: { sign: "◐", cls: "bg-sky-600 text-white" },
  warn: { sign: "!", cls: "bg-rose-500 text-white winter:bg-amber-500" },
  neutral: { sign: "?", cls: "bg-slate-400 text-white" },
};

const DOT: Record<Tone, string> = {
  good: "bg-brand winter:bg-emerald-400",
  info: "bg-sky-500",
  warn: "bg-rose-500 winter:bg-amber-400",
  neutral: "bg-slate-400",
};

/** The answer the customer came for, first on the report page. */
export function VerdictCard({ verdict, caption }: { verdict: Verdict; caption?: string }) {
  const mark = MARK[verdict.tone];
  const art = verdict.tone === "good";
  return (
    <section aria-label="Result" className={`pp-card rounded-2xl p-4 shadow-sm ring-1 ${BOX[verdict.tone]}`}>
      {art && (
        <>
          <OpenBoxArt className="absolute bottom-2 right-2 h-12 w-16 winter:hidden sm:h-16 sm:w-20" />
          <PineArt className="absolute bottom-1 right-3 hidden h-20 w-14 winter:block" />
        </>
      )}
      <div className={`flex items-start gap-3 ${art && verdict.lines.length === 0 ? "pr-16 sm:pr-20" : ""}`}>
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
        <ul className={`mt-3 space-y-1.5 pl-12 text-[15px] ${art ? "pr-14 sm:pr-20" : ""}`}>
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
