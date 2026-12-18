import type { Step } from "@/lib/types";

// Simple line drawings, one per guided step (24×24, drawn in the current text colour).
const PATHS: Record<Step, React.ReactNode> = {
  label: (
    <>
      <rect x="3" y="5" width="18" height="14" rx="2" />
      <rect x="6" y="8" width="4" height="4" />
      <path d="M13 9h5M13 12h5M6 15.5h12" />
    </>
  ),
  sealed: (
    <>
      <path d="M3 8l9-4 9 4v8l-9 4-9-4z" />
      <path d="M3 8l9 4 9-4M12 12v8" />
      <path d="M7.5 6l9 4" />
    </>
  ),
  open: (
    <>
      <path d="M4 11v7l8 3 8-3v-7" />
      <path d="M4 11l8 3 8-3" />
      <path d="M4 11L2 7l8-2.5 2 3.5M20 11l2-4-8-2.5-2 3.5" />
    </>
  ),
  unpack: (
    <>
      <path d="M4 13v6l8 3 8-3v-6" />
      <path d="M4 13l8 3 8-3" />
      <path d="M12 11V2.5M8.5 6L12 2.5 15.5 6" />
    </>
  ),
  flatlay: (
    <>
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <rect x="6" y="6" width="5" height="5" rx="1" />
      <circle cx="16" cy="8.5" r="2.5" />
      <path d="M6 15.5h5M14 14l3 3 1.5-1.5" />
    </>
  ),
  empty_box: (
    <>
      <path d="M3 9h18v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
      <path d="M3 9l3-5h12l3 5" />
      <path d="M9 15h6" strokeDasharray="2 2" />
    </>
  ),
};

export function StepIcon({ step, className = "h-6 w-6" }: { step: Step; className?: string }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.75}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      className={className}
    >
      {PATHS[step]}
    </svg>
  );
}
