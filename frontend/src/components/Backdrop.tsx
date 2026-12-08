"use client";

import { useTheme } from "@/hooks/useTheme";

/**
 * Abstract animated geometry behind every panel. Transform/opacity-only CSS
 * animations (GPU-composited, no layout), disabled under prefers-reduced-motion.
 */
export default function Backdrop() {
  const { theme } = useTheme();
  return (
    <div aria-hidden className="pointer-events-none fixed inset-0 -z-0 overflow-hidden">
      {theme === "dark" ? (
        <>
          {/* Neon mesh blobs */}
          <div className="drift-a absolute -left-[10%] -top-[15%] h-[55vh] w-[55vh] rounded-full bg-cyan-500/20 blur-[90px]" />
          <div className="drift-b absolute right-[-8%] top-[20%] h-[60vh] w-[60vh] rounded-full bg-violet-600/25 blur-[100px]" />
          <div className="drift-a absolute bottom-[-20%] left-[30%] h-[50vh] w-[50vh] rounded-full bg-amber-400/10 blur-[110px] [animation-delay:-14s]" />
          {/* Fine geometric grid */}
          <svg className="absolute inset-0 h-full w-full opacity-[0.07]">
            <defs>
              <pattern id="grid-dark" width="44" height="44" patternUnits="userSpaceOnUse">
                <path d="M44 0H0V44" fill="none" stroke="#a5b4fc" strokeWidth="0.6" />
              </pattern>
            </defs>
            <rect width="100%" height="100%" fill="url(#grid-dark)" />
          </svg>
          <svg className="spin-slow absolute -right-24 -bottom-24 h-[420px] w-[420px] opacity-20" viewBox="0 0 200 200">
            <polygon points="100,10 178,55 178,145 100,190 22,145 22,55" fill="none" stroke="#22d3ee" strokeWidth="0.8" />
            <polygon points="100,40 152,70 152,130 100,160 48,130 48,70" fill="none" stroke="#a78bfa" strokeWidth="0.8" />
          </svg>
        </>
      ) : (
        <>
          <div className="drift-b absolute -left-[8%] top-[-12%] h-[48vh] w-[48vh] rounded-full bg-sky-300/30 blur-[80px]" />
          <div className="drift-a absolute right-[-6%] bottom-[-10%] h-[52vh] w-[52vh] rounded-full bg-rose-300/25 blur-[90px]" />
          <svg className="absolute inset-0 h-full w-full opacity-[0.5]" viewBox="0 0 1600 900" preserveAspectRatio="xMidYMid slice">
            <g className="drift-a" style={{ transformOrigin: "200px 700px" }}>
              <circle cx="200" cy="720" r="70" fill="#fde68a" opacity="0.55" />
            </g>
            <g className="drift-b" style={{ transformOrigin: "1380px 160px" }}>
              <rect x="1320" y="100" width="120" height="120" rx="26" fill="#c4b5fd" opacity="0.45" transform="rotate(18 1380 160)" />
            </g>
            <g className="drift-a" style={{ transformOrigin: "820px 80px", animationDelay: "-9s" }}>
              <polygon points="820,20 880,130 760,130" fill="#99f6e4" opacity="0.5" />
            </g>
            <g className="drift-b" style={{ transformOrigin: "1480px 760px", animationDelay: "-20s" }}>
              <circle cx="1480" cy="760" r="46" fill="none" stroke="#fb7185" strokeWidth="10" opacity="0.35" />
            </g>
            <g className="spin-slow" style={{ transformOrigin: "90px 120px" }}>
              <rect x="50" y="80" width="80" height="80" rx="8" fill="none" stroke="#38bdf8" strokeWidth="6" opacity="0.3" />
            </g>
          </svg>
        </>
      )}
    </div>
  );
}
