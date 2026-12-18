/** Centre-screen cue while a step waits for its photo: the ring fills as the phone stays still, then ticks and
 * fades (the fade is a CSS animation, so it plays once when `done` turns on). Never catches taps. */
export function HoldStillRing({ progress, done }: { progress: number; done: boolean }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const p = Math.max(0, Math.min(1, progress));
  return (
    <div
      aria-live="polite"
      className={`pointer-events-none absolute inset-0 flex items-center justify-center ${done ? "pp-fade-out" : ""}`}
    >
      <div className="flex flex-col items-center gap-2">
        <svg viewBox="0 0 128 128" className="h-32 w-32 drop-shadow-lg" aria-hidden>
          <circle cx="64" cy="64" r={r} fill="rgba(0,0,0,0.35)" stroke="rgba(255,255,255,0.35)" strokeWidth="8" />
          <circle
            cx="64"
            cy="64"
            r={r}
            fill="none"
            stroke={done ? "#2dd4bf" : "#ffffff"}
            strokeWidth="8"
            strokeLinecap="round"
            strokeDasharray={c}
            strokeDashoffset={done ? 0 : c * (1 - p)}
            transform="rotate(-90 64 64)"
            className="transition-[stroke-dashoffset] duration-300"
          />
          {done && (
            <path d="M44 66l13 13 27-29" fill="none" stroke="#2dd4bf" strokeWidth="9" strokeLinecap="round" strokeLinejoin="round" />
          )}
        </svg>
        <span className="rounded-full bg-black/55 px-3 py-1 text-base font-semibold text-white">
          {done ? "Photo taken" : "Hold still"}
        </span>
      </div>
    </div>
  );
}
