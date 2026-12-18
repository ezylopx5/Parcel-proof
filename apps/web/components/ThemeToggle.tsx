"use client";

import { useSyncExternalStore } from "react";
import { applyTheme, currentTheme, toggled, type Theme } from "@/lib/theme";
import { Snowflake } from "./Icons";

// Every switch on the page watches the <html data-theme> attribute, so they all stay in step.
function subscribe(onChange: () => void) {
  const observer = new MutationObserver(onChange);
  observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
  return () => observer.disconnect();
}
const snapshot = (): Theme => currentTheme(document.documentElement);
const serverSnapshot = (): Theme => "normal";

function storage(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

/** "❄ Winter theme" pill switch: on shows the winter look, off the normal one. */
export function ThemeToggle({ className = "" }: { className?: string }) {
  const theme = useSyncExternalStore(subscribe, snapshot, serverSnapshot);
  const on = theme === "winter";
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label="Winter theme"
      onClick={() => applyTheme(toggled(theme), document.documentElement, storage())}
      className={`pp-theme-switch inline-flex min-h-10 flex-none items-center gap-2 rounded-full text-sm font-semibold transition sm:px-3 sm:ring-1 ${
        on ? "text-white sm:bg-sky-400/15 sm:ring-sky-300/60" : "text-white sm:bg-white/10 sm:ring-white/25 sm:hover:bg-white/15"
      } ${className}`}
    >
      {/* wider screens: "❄ Winter theme" label beside the switch, as in the mockup */}
      <Snowflake className="hidden h-5 w-5 sm:block" />
      <span className="hidden sm:inline">Winter theme</span>
      {/* the switch itself; on phones the snowflake rides in the knob so the bar keeps room for the logo */}
      <span
        aria-hidden
        className={`relative h-7 w-12 flex-none rounded-full ring-1 transition-colors sm:h-6 sm:w-10 sm:ring-0 ${
          on ? "bg-sky-500 ring-sky-300/60" : "bg-white/25 ring-white/30"
        }`}
      >
        <span
          className={`absolute top-0.5 flex h-6 w-6 items-center justify-center rounded-full bg-white shadow transition-[left] sm:h-5 sm:w-5 ${
            on ? "left-[22px] sm:left-[18px]" : "left-0.5"
          }`}
        >
          <Snowflake className={`h-4 w-4 sm:hidden ${on ? "text-sky-600" : "text-slate-500"}`} />
        </span>
      </span>
    </button>
  );
}
