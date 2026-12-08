"use client";

import { useTheme } from "@/hooks/useTheme";

/** Sun ⇄ Moon morph: the sun's rays retract and a crescent mask slides in. */
export default function ThemeToggle() {
  const { theme, toggle } = useTheme();
  const dark = theme === "dark";
  return (
    <button
      onClick={toggle}
      aria-label={dark ? "Switch to daylight mode" : "Switch to midnight mode"}
      title={dark ? "Daylight mode" : "Midnight mode"}
      className="group relative grid h-9 w-9 place-items-center rounded-full bg-surface-2 ring-1 ring-line transition hover:scale-105 active:scale-95"
    >
      <svg viewBox="0 0 24 24" className="h-5 w-5 overflow-visible">
        <defs>
          <mask id="moon-mask">
            <rect x="0" y="0" width="24" height="24" fill="white" />
            <circle
              cx={dark ? 17 : 30}
              cy={dark ? 7 : -6}
              r="6"
              fill="black"
              style={{ transition: "cx .5s cubic-bezier(.34,1.56,.64,1), cy .5s cubic-bezier(.34,1.56,.64,1)" }}
            />
          </mask>
        </defs>
        <circle
          cx="12"
          cy="12"
          r={dark ? 8 : 5}
          mask="url(#moon-mask)"
          fill={dark ? "#c4b5fd" : "#f59e0b"}
          style={{ transition: "r .5s cubic-bezier(.34,1.56,.64,1), fill .4s" }}
        />
        <g
          stroke="#f59e0b"
          strokeWidth="2"
          strokeLinecap="round"
          style={{
            transformOrigin: "12px 12px",
            transform: dark ? "rotate(-90deg) scale(0)" : "rotate(0deg) scale(1)",
            opacity: dark ? 0 : 1,
            transition: "transform .5s cubic-bezier(.34,1.56,.64,1), opacity .3s",
          }}
        >
          {[0, 45, 90, 135, 180, 225, 270, 315].map((a) => (
            <line key={a} x1="12" y1="1.5" x2="12" y2="4" transform={`rotate(${a} 12 12)`} />
          ))}
        </g>
      </svg>
    </button>
  );
}
