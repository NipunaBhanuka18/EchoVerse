"use client";

import { useEffect, useMemo, useRef } from "react";
import { useTheme } from "@/hooks/useTheme";

/**
 * Editorial backdrop behind every panel.
 *
 * Dark  — amber/tangerine topographic contours + organic shapes on deep obsidian.
 * Light — bold Bauhaus paper-cut geometry (orange, gold, emerald, cobalt, rose) on porcelain.
 *
 * Interaction without React re-renders: pointer position is written to CSS
 * variables (--mx/--my in [-1, 1]) from a rAF-throttled listener, and each
 * layer translates by a different depth (parallax). `tension` (0..1, from
 * world state) swells the contours and warms the accent layer. Everything is
 * transform/opacity only and disabled under prefers-reduced-motion.
 */

const VB_W = 1600;
const VB_H = 900;

interface Hill {
  cx: number;
  cy: number;
  levels: number;
  step: number;
  seed: number;
}

const HILLS: Hill[] = [
  { cx: 250, cy: 230, levels: 10, step: 34, seed: 1.3 },
  { cx: 1390, cy: 730, levels: 12, step: 36, seed: 4.1 },
  { cx: 1210, cy: 110, levels: 6, step: 30, seed: 2.2 },
  { cx: 560, cy: 860, levels: 5, step: 40, seed: 5.6 },
];

/** A smooth, closed, organically wobbling ring (deterministic → SSR-safe). */
function contourPath(cx: number, cy: number, r: number, seed: number): string {
  const n = 40;
  const pts: [number, number][] = [];
  for (let i = 0; i < n; i++) {
    const t = (i / n) * Math.PI * 2;
    const k = 1 + 0.09 * Math.sin(3 * t + seed) + 0.05 * Math.sin(5 * t + seed * 1.7) + 0.035 * Math.sin(2 * t - seed * 0.6);
    pts.push([cx + Math.cos(t) * r * k, cy + Math.sin(t) * r * k * 0.8]);
  }
  const mid = (a: [number, number], b: [number, number]) => `${((a[0] + b[0]) / 2).toFixed(1)},${((a[1] + b[1]) / 2).toFixed(1)}`;
  let d = `M${mid(pts[n - 1], pts[0])}`;
  for (let i = 0; i < n; i++) d += `Q${pts[i][0].toFixed(1)},${pts[i][1].toFixed(1)} ${mid(pts[i], pts[(i + 1) % n])}`;
  return `${d}Z`;
}

function useContours() {
  return useMemo(
    () =>
      HILLS.flatMap((h, hi) =>
        Array.from({ length: h.levels }, (_, i) => ({
          key: `${hi}-${i}`,
          d: contourPath(h.cx, h.cy, h.step * (i + 1), h.seed + i * 0.35),
          index: i,
          major: i % 4 === 3,
        })),
      ),
    [],
  );
}

const depth = (px: number) => ({
  transform: `translate3d(calc(var(--mx, 0) * ${px}px), calc(var(--my, 0) * ${px * 0.7}px), 0)`,
  transition: "transform 1.4s cubic-bezier(.2,.8,.2,1)",
});

export default function Backdrop({ tension = 0 }: { tension?: number }) {
  const { theme } = useTheme();
  const root = useRef<HTMLDivElement>(null);
  const contours = useContours();
  const t = Math.max(0, Math.min(1, tension));

  useEffect(() => {
    let raf = 0;
    let x = 0;
    let y = 0;
    const onMove = (e: PointerEvent) => {
      x = (e.clientX / window.innerWidth) * 2 - 1;
      y = (e.clientY / window.innerHeight) * 2 - 1;
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        root.current?.style.setProperty("--mx", x.toFixed(3));
        root.current?.style.setProperty("--my", y.toFixed(3));
      });
    };
    window.addEventListener("pointermove", onMove, { passive: true });
    return () => {
      window.removeEventListener("pointermove", onMove);
      cancelAnimationFrame(raf);
    };
  }, []);

  return (
    <div ref={root} aria-hidden className="pointer-events-none fixed inset-0 -z-0 overflow-hidden">
      {theme === "dark" ? (
        <>
          {/* Warm light pooling on obsidian */}
          <div className="parallax absolute inset-0" style={depth(-10)}>
            <div
              className="drift-a absolute -left-[12%] -top-[18%] h-[60vh] w-[60vh] rounded-full bg-[#ff7a2f] blur-[120px]"
              style={{ opacity: 0.07 + t * 0.1, transition: "opacity 1.2s ease" }}
            />
            <div className="drift-b absolute right-[-10%] bottom-[-20%] h-[70vh] w-[70vh] rounded-full bg-[#fbbf24] opacity-[0.06] blur-[130px]" />
          </div>

          {/* Topographic contours */}
          <div className="parallax absolute inset-0" style={depth(14)}>
            <svg className="h-full w-full" viewBox={`0 0 ${VB_W} ${VB_H}`} preserveAspectRatio="xMidYMid slice">
              <g
                className="contour-breathe"
                style={{ transformOrigin: "50% 50%", transformBox: "fill-box" }}
              >
                <g style={{ transform: `scale(${1 + t * 0.05})`, transformOrigin: "800px 450px", transition: "transform 2s ease" }}>
                  {contours.map((c) => (
                    <path
                      key={c.key}
                      d={c.d}
                      fill="none"
                      stroke={c.major ? "#ff7a2f" : "#fbbf24"}
                      strokeOpacity={c.major ? 0.26 + t * 0.2 : 0.07}
                      strokeWidth={c.major ? 1.1 : 0.8}
                    />
                  ))}
                </g>
              </g>
              {/* Survey marks at the summits */}
              {HILLS.map((h, i) => (
                <g key={i} stroke="#faf8f5" strokeOpacity="0.22" strokeWidth="1">
                  <line x1={h.cx - 7} y1={h.cy} x2={h.cx + 7} y2={h.cy} />
                  <line x1={h.cx} y1={h.cy - 7} x2={h.cx} y2={h.cy + 7} />
                </g>
              ))}
            </svg>
          </div>

          {/* Organic geometry */}
          <div className="parallax absolute inset-0" style={depth(28)}>
            <svg className="h-full w-full" viewBox={`0 0 ${VB_W} ${VB_H}`} preserveAspectRatio="xMidYMid slice">
              <g className="spin-slow" style={{ transformOrigin: "1450px 180px" }}>
                <circle cx="1450" cy="180" r="120" fill="none" stroke="#fbbf24" strokeOpacity="0.25" strokeDasharray="2 7" />
              </g>
              <path d="M90 760 C 190 640, 330 700, 360 820 S 230 960, 90 760 Z" fill="#14110f" fillOpacity="0.9" />
              <path d="M90 760 C 190 640, 330 700, 360 820" fill="none" stroke="#ff7a2f" strokeOpacity="0.55" />
              <circle cx="760" cy="70" r="5" fill="#ff7a2f" fillOpacity={0.5 + t * 0.4} />
              <circle cx="1530" cy="560" r="3" fill="#10b981" fillOpacity="0.6" />
            </svg>
          </div>
        </>
      ) : (
        <>
          {/* Faint contour paper */}
          <div className="parallax absolute inset-0" style={depth(8)}>
            <svg className="h-full w-full" viewBox={`0 0 ${VB_W} ${VB_H}`} preserveAspectRatio="xMidYMid slice">
              <g style={{ transform: `scale(${1 + t * 0.04})`, transformOrigin: "800px 450px", transition: "transform 2s ease" }}>
                {contours.map((c) => (
                  <path key={c.key} d={c.d} fill="none" stroke="#11100e" strokeOpacity={c.major ? 0.07 : 0.035} strokeWidth="0.9" />
                ))}
              </g>
            </svg>
          </div>

          {/* Bauhaus paper-cut shapes */}
          <div className="parallax absolute inset-0" style={depth(22)}>
            <svg
              className="h-full w-full"
              viewBox={`0 0 ${VB_W} ${VB_H}`}
              preserveAspectRatio="xMidYMid slice"
              style={{ filter: "drop-shadow(0 8px 12px rgba(17,16,14,0.16))" }}
            >
              {/* burnt-orange half-disc, bottom-left */}
              <path d="M-40 900 A 300 300 0 0 1 560 900 Z" fill="#ea580c" fillOpacity="0.85" />
              {/* gold sun, top-right */}
              <circle cx="1530" cy="70" r="210" fill="#fbbf24" fillOpacity="0.85" />
              {/* emerald quarter, bottom-right */}
              <path d="M1600 900 L1600 600 A 300 300 0 0 0 1300 900 Z" fill="#059669" fillOpacity="0.8" />
              {/* cobalt dot + rose ring */}
              <g className="drift-b" style={{ transformOrigin: "120px 160px" }}>
                <circle cx="120" cy="160" r="46" fill="#2563eb" fillOpacity="0.85" />
              </g>
              <circle cx="1430" cy="250" r="70" fill="none" stroke="#e11d48" strokeOpacity="0.9" strokeWidth="6" />
              {/* striped paper strip */}
              <g transform="rotate(-18 820 60)" fillOpacity="0.5">
                {Array.from({ length: 7 }, (_, i) => (
                  <rect key={i} x={760 + i * 18} y={20} width={8} height={90} fill="#e11d48" />
                ))}
              </g>
              {/* dot grid */}
              <g fill="#11100e" fillOpacity="0.3">
                {Array.from({ length: 30 }, (_, i) => (
                  <circle key={i} cx={1180 + (i % 6) * 18} cy={720 + Math.floor(i / 6) * 18} r="1.6" />
                ))}
              </g>
            </svg>
          </div>

          {/* Accent tile that reacts to tension */}
          <div className="parallax absolute inset-0" style={depth(36)}>
            <svg className="h-full w-full" viewBox={`0 0 ${VB_W} ${VB_H}`} preserveAspectRatio="xMidYMid slice">
              <g
                style={{
                  transform: `rotate(${12 + t * 30}deg)`,
                  transformOrigin: "300px 560px",
                  transition: "transform 1.8s cubic-bezier(.34,1.56,.64,1)",
                }}
              >
                <rect x="270" y="530" width="60" height="60" fill="#2563eb" fillOpacity={0.55 + t * 0.35} />
              </g>
            </svg>
          </div>
        </>
      )}
    </div>
  );
}
