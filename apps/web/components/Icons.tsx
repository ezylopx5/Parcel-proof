import type { ReactNode } from "react";

/** Line icons (24 px grid, currentColor) and two small decorative drawings. */
function Line({ className = "h-5 w-5", children }: { className?: string; children: ReactNode }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      className={className}
    >
      {children}
    </svg>
  );
}

type P = { className?: string };

export const BoxLogo = ({ className }: P) => (
  <Line className={className}>
    <path d="M12 2.6 3.6 7v10L12 21.4 20.4 17V7L12 2.6Z" />
    <path d="M3.6 7 12 11.4 20.4 7M12 11.4v10M7.8 4.8l8.4 4.4" />
  </Line>
);

export const Snowflake = ({ className }: P) => (
  <Line className={className}>
    <path d="M12 2v20M3.3 7l17.4 10M3.3 17 20.7 7" />
    <path d="m9.5 3.8 2.5 2.4 2.5-2.4M9.5 20.2l2.5-2.4 2.5 2.4M4 10.6l3.3-.9-.9-3.3M20 13.4l-3.3.9.9 3.3M4 13.4l3.3.9-.9 3.3M20 10.6l-3.3-.9.9-3.3" />
  </Line>
);

export const BellIcon = ({ className }: P) => (
  <Line className={className}>
    <path d="M6 9a6 6 0 1 1 12 0c0 6.5 2.5 8 2.5 8h-17S6 15.5 6 9Z" />
    <path d="M10.2 20.5a2 2 0 0 0 3.6 0" />
  </Line>
);

export const ListIcon = ({ className }: P) => (
  <Line className={className}>
    <rect x="4" y="3" width="16" height="18" rx="2.5" />
    <path d="M8 8h.01M11 8h5M8 12h.01M11 12h5M8 16h.01M11 16h5" />
  </Line>
);

export const MessageIcon = ({ className }: P) => (
  <Line className={className}>
    <path d="M4 5.5A1.5 1.5 0 0 1 5.5 4h13A1.5 1.5 0 0 1 20 5.5v9a1.5 1.5 0 0 1-1.5 1.5H9l-5 4V5.5Z" />
    <path d="M8 9h8M8 12h5" />
  </Line>
);

export const FilmIcon = ({ className }: P) => (
  <Line className={className}>
    <rect x="3" y="5" width="18" height="14" rx="2.5" />
    <path d="M3 9.5h18M7.5 5v4.5M12 5v4.5M16.5 5v4.5" />
  </Line>
);

export const DocIcon = ({ className }: P) => (
  <Line className={className}>
    <path d="M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8l-5-5Z" />
    <path d="M14 3v5h5M8.5 13h7M8.5 17h5" />
  </Line>
);

export const StackIcon = ({ className }: P) => (
  <Line className={className}>
    <path d="m12 3 9.5 5-9.5 5-9.5-5L12 3Z" />
    <path d="m2.5 12 9.5 5 9.5-5M2.5 16l9.5 5 9.5-5" />
  </Line>
);

export const ShieldIcon = ({ className }: P) => (
  <Line className={className}>
    <path d="M12 2.8 4.5 5.8V12c0 4.4 3.2 7.8 7.5 9.2 4.3-1.4 7.5-4.8 7.5-9.2V5.8L12 2.8Z" />
    <path d="m8.6 12 2.4 2.4 4.4-4.6" />
  </Line>
);

export const SendIcon = ({ className }: P) => (
  <Line className={className}>
    <path d="M21 3 10.5 13.5M21 3l-6.5 18-4-7.5L3 9.5 21 3Z" />
  </Line>
);

export const CameraIcon = ({ className }: P) => (
  <Line className={className}>
    <rect x="2.5" y="6.5" width="13" height="11" rx="2" />
    <path d="m15.5 10.5 6-3.5v10l-6-3.5" />
  </Line>
);

/** A plain open cardboard box (normal look only). Decorative. */
export function OpenBoxArt({ className = "h-20 w-24" }: P) {
  return (
    <svg viewBox="0 0 120 100" aria-hidden className={className}>
      <path d="M22 44 60 30l38 14-38 14-38-14Z" fill="#b8650f" />
      <path d="M22 44v34l38 16V58L22 44Z" fill="#f2a43a" />
      <path d="M98 44v34L60 94V58l38-14Z" fill="#e08b1f" />
      <path d="M22 44 6 60l38 14 16-16-38-14Z" fill="#f7b955" />
      <path d="m98 44 16 16-38 14-16-16 38-14Z" fill="#eb9a2e" />
      <path d="M60 30 44 16 6 30l16 14 38-14Z" fill="#f5ae47" />
      <path d="m60 30 16-14 38 14-16 14-38-14Z" fill="#e6952a" />
      <path d="M33 66 49 72M33 71l10 4" stroke="#a35a0f" strokeWidth={2} strokeLinecap="round" opacity={0.5} />
      <path d="M84 12 88 4M94 18l8-5M74 10V2" stroke="#f59e0b" strokeWidth={3} strokeLinecap="round" />
    </svg>
  );
}

/** A snowy pine (winter look only). Decorative. */
export function PineArt({ className = "h-20 w-14" }: P) {
  return (
    <svg viewBox="0 0 60 90" aria-hidden className={className}>
      <rect x="27" y="74" width="6" height="12" rx="1" fill="#2b3a55" />
      <path d="M30 4 14 32h8L8 54h9L3 76h54L43 54h9L38 32h8L30 4Z" fill="#163a52" />
      <path
        d="M30 4 22 18l4-1 4 3 4-3 4 1-8-14ZM14 32l6-3 5 3 5-3 5 3 5-3 6 3-4-6H18l-4 6ZM8 54l7-4 6 4 5-4 4 3 4-3 5 4 6-4 7 4-4-6H12l-4 6ZM3 76l8-4 7 4 6-4 6 4 6-4 6 4 7-4 8 4H3Z"
        fill="#eaf3ff"
        opacity={0.92}
      />
    </svg>
  );
}
