import Link from "next/link";
import type { ReactNode } from "react";
import { BoxLogo } from "./Icons";
import { ThemeToggle } from "./ThemeToggle";

/**
 * Full-width top bar: logo, the winter switch, then whatever the page adds (bell, user menu).
 * The logo never shrinks; the user's name gives way first on narrow phones.
 */
export function TopBar({ home = "/", children }: { home?: string; children?: ReactNode }) {
  return (
    <header className="relative bg-nav text-on-nav winter:pt-3">
      {/* normal look: an orange wave in the right corner, wide screens only so it never sits under text */}
      <span aria-hidden className="winter:hidden">
        <svg className="pointer-events-none absolute right-0 top-0 hidden h-full w-36 lg:block" viewBox="0 0 160 60" preserveAspectRatio="none">
          <path d="M160 0v60c-36-4-58-20-80-38C64 9 42 2 18 0Z" fill="#f59e0b" opacity="0.9" />
        </svg>
      </span>
      <div className="relative mx-auto flex h-16 w-full max-w-6xl items-center justify-between gap-3 px-4 sm:px-6">
        <Link href={home} className="flex flex-none items-center gap-2">
          <BoxLogo className="h-7 w-7 flex-none text-brand winter:text-sky-200" />
          <span className="text-[19px] font-extrabold tracking-tight">ParcelProof</span>
        </Link>
        <div className="flex min-w-0 items-center gap-1 sm:gap-2 lg:pr-24">
          <ThemeToggle />
          {children}
        </div>
      </div>
    </header>
  );
}
