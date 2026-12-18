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
      className={`pp-theme-switch inline-flex min-h-10 items-center gap-2 rounded-full px-2.5 text-sm font-medium ring-1 transition ${
        on ? "bg-sky-400/15 text-white ring-sky-300/60" : "bg-white/10 text-white ring-white/25 hover:bg-white/15"
      } ${className}`}
    >
      <Snowflake className="h-5 w-5" />
      <span className="hidden sm:inline">Winter theme{on ? " on" : ""}</span>
      <span
        aria-hidden
        className={`relative h-6 w-10 flex-none rounded-full transition-colors ${on ? "bg-sky-500" : "bg-white/30"}`}
      >
        <span
          className={`absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-[left] ${on ? "left-[18px]" : "left-0.5"}`}
        />
      </span>
    </button>
  );
}
