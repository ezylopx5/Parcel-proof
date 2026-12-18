/**
 * Page background decoration, behind all content (negative z-index, no pointer events, hidden from
 * screen readers). CSS shows the orange wave in the normal look and the night scene in the winter look.
 * The camera view (fixed, z-10, black) covers all of it while recording.
 */
export function SceneDecor() {
  return (
    <div aria-hidden className="pointer-events-none">
      {/* normal look: one soft orange wave in the bottom-left corner */}
      {/* (wider screens only: on a phone it would peek out behind the cards) */}
      <div className="hidden sm:block">
      <svg className="pp-wave fixed bottom-0 left-0 -z-10 h-28 w-56 winter:hidden" viewBox="0 0 220 110" preserveAspectRatio="none">
        <defs>
          <linearGradient id="pp-wave-fill" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="#fbbf24" />
            <stop offset="1" stopColor="#f97316" />
          </linearGradient>
        </defs>
        <path d="M0 18C40 30 70 62 112 80c34 15 70 20 108 30H0V18Z" fill="url(#pp-wave-fill)" opacity="0.9" />
        <path d="M0 50c30 6 58 26 90 42 22 10 40 14 60 18H0V50Z" fill="#fde7c4" opacity="0.6" />
      </svg>
      </div>

      {/* winter look */}
      <div className="hidden winter:block">
        <div className="pp-sky fixed inset-0 -z-40" />
        <div className="pp-stars fixed inset-0 -z-30" />
        <Scenery />
        <div className="pp-snow fixed inset-0 -z-10 overflow-hidden">
          <i className="pp-snow-layer pp-snow-small" />
          <i className="pp-snow-layer pp-snow-big" />
        </div>
        <PineCorner className="fixed left-0 top-0 -z-10 h-11 w-32 sm:h-14 sm:w-44" />
        <PineCorner className="fixed right-0 top-0 -z-10 h-11 w-32 -scale-x-100 sm:h-14 sm:w-44" />
        <div className="pp-lights fixed inset-x-0 top-0 -z-10 h-6" />
      </div>
    </div>
  );
}

// Snow caps on the far range's peaks: [peak x, peak y, drop 28 px to the left, drop 30 px to the right].
const CAPS: [number, number, number, number][] = [[340, 54, 18, 19], [570, 70, 15, 18], [1110, 58, 21, 18]];
const cap = ([x, y, l, r]: [number, number, number, number]) =>
  `M${x} ${y}L${x - 28} ${y + l}L${x - 12} ${y + l - 5}L${x} ${y + Math.min(l, r) + 2}L${x + 12} ${y + r - 5}L${x + 30} ${y + r}Z`;

const PINES: [number, number, number][] = [
  // x, base y, height
  [40, 238, 120], [95, 242, 86], [150, 236, 104], [438, 236, 92], [470, 240, 70], [700, 232, 84],
  [745, 238, 112], [790, 236, 74], [905, 234, 96], [950, 240, 128], [1000, 236, 82], [1290, 238, 110],
  [1340, 242, 140], [1395, 238, 96], [1230, 240, 72],
];

function Scenery() {
  return (
    <svg
      className="fixed inset-x-0 bottom-0 -z-20 h-36 w-full sm:h-48"
      viewBox="0 0 1440 260"
      preserveAspectRatio="xMidYMax slice"
    >
      <defs>
        <linearGradient id="pp-snowfield" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#dbe8ff" />
          <stop offset="1" stopColor="#9fb9e6" />
        </linearGradient>
        <radialGradient id="pp-window-glow">
          <stop offset="0" stopColor="#ffd27a" stopOpacity="0.9" />
          <stop offset="1" stopColor="#ffb347" stopOpacity="0" />
        </radialGradient>
        <symbol id="pp-pine" viewBox="0 0 60 100">
          <rect x="27" y="86" width="6" height="14" fill="#1a2740" />
          <path d="M30 0 12 34h9L5 60h10L0 88h60L45 60h10L39 34h9L30 0Z" fill="#12304a" />
          <path
            d="M30 0 21 17l5-1 4 3 4-3 5 1-9-17ZM12 34l7-3 6 3 5-3 5 3 6-3 7 3-4-6H16l-4 6ZM5 60l8-4 7 4 5-4 5 3 5-3 5 4 7-4 8 4-4-6H9l-4 6ZM0 88l9-4 8 4 7-4 6 4 6-4 7 4 8-4 9 4H0Z"
            fill="#eaf3ff"
          />
        </symbol>
      </defs>
      {/* far and near mountains */}
      <path d="M0 150 120 92l90 46 130-84 120 76 110-60 150 90 120-70 140 64 130-96 140 82 90-40 100 52v110H0Z" fill="#23427c" opacity="0.75" />
      <path d={CAPS.map(cap).join("")} fill="#c9dbfb" opacity="0.8" />
      <path d="M0 180 160 128l120 50 170-70 150 80 130-50 160 66 150-56 150 60 130-40 120 40v92H0Z" fill="#1a3566" />
      {/* snowfield */}
      <path d="M0 214c180-26 360-30 560-10s420 18 600-4c120-14 210-8 280 0v60H0Z" fill="url(#pp-snowfield)" />
      {/* pines */}
      {PINES.map(([x, y, h]) => (
        <use key={`${x}-${y}`} href="#pp-pine" x={x - h * 0.3} y={y - h} width={h * 0.6} height={h} />
      ))}
      {/* cabin */}
      <g transform="translate(560 150)">
        <ellipse cx="62" cy="58" rx="120" ry="44" fill="url(#pp-window-glow)" opacity="0.55" />
        <rect x="74" y="-6" width="12" height="26" fill="#3a2a26" />
        <path d="M70 -8h20v6H70Z" fill="#eef4ff" />
        <rect x="8" y="34" width="110" height="58" fill="#4a3127" />
        <path d="M8 46h110M8 58h110M8 70h110M8 82h110" stroke="#3a251d" strokeWidth="2" />
        <path d="M-6 38 63 -2l69 40-8 4-61-34-61 34Z" fill="#2f211d" />
        <path d="M-10 38 63 -6l73 44-6 5-67-38-67 38Z" fill="#f2f7ff" />
        <rect x="22" y="52" width="24" height="22" fill="#ffcf6b" />
        <rect x="80" y="52" width="24" height="22" fill="#ffcf6b" />
        <path d="M34 52v22M22 63h24M92 52v22M80 63h24" stroke="#7a4a20" strokeWidth="2" />
        <rect x="54" y="60" width="18" height="32" fill="#2c1d18" />
        <path d="M2 92h124" stroke="#eaf3ff" strokeWidth="6" strokeLinecap="round" />
      </g>
      {/* fence */}
      <g stroke="#3a2a26" strokeWidth="4" strokeLinecap="round">
        {[700, 730, 760, 790, 820, 850].map((x) => (
          <path key={x} d={`M${x} 236v-26`} />
        ))}
        <path d="M694 218h162M694 228h162" strokeWidth="3" />
      </g>
    </svg>
  );
}

/** Snowy pine branches tucked into a top corner (the fairy lights run across them). */
function PineCorner({ className }: { className: string }) {
  return (
    <svg className={className} viewBox="0 0 176 56" preserveAspectRatio="xMinYMin meet">
      <g fill="#123a30">
        <path d="M0 0h176c-20 8-44 12-70 13-30 2-64 8-106 26Z" />
        <path d="M0 30c14-6 30-6 44 0-14 2-28 8-38 18Z" />
        <path d="M52 14c14 4 24 12 28 24-12-6-24-8-36-8Z" />
        <path d="M104 10c12 6 18 16 18 28-8-8-18-12-30-14Z" />
      </g>
      <g fill="#eaf3ff" opacity="0.92">
        <path d="M0 0h176c-18 6-40 9-64 10-28 1-62 6-112 22Z" />
        <path d="M4 32c12-4 24-3 34 2-10 0-22 3-30 8Z" />
        <path d="M56 16c10 3 18 8 22 15-8-4-18-6-26-6Z" />
      </g>
    </svg>
  );
}
