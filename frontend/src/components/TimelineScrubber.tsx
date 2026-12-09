"use client";

import { useMemo, useRef, useState } from "react";
import { SERIES } from "./EconomyChart";
import { useTheme } from "@/hooks/useTheme";
import { TRUST_COLOR, fmtClock, fmtSigned } from "@/lib/theme";
import type { Clock, HistoryTimeline, MarkerKind, TimelineMarker } from "@/lib/types";

const W = 1000;
const H = 44;
const SPARK_TOP = 8;
const SPARK_BOTTOM = 30;

interface Props {
  timeline: HistoryTimeline | null;
  liveClock: Clock;
  previewTick: number | null;
  previewClock: Clock | null;
  forking: boolean;
  error: string | null;
  onScrub: (tick: number) => void;
  onLive: () => void;
  onResume: () => void;
}

const MARKER_META: Record<MarkerKind, { label: string; glyph: string }> = {
  shock: { label: "Shock", glyph: "◆" },
  betrayal: { label: "Betrayal", glyph: "│" },
  boycott: { label: "Boycott", glyph: "■" },
  fork: { label: "Fork", glyph: "●" },
  sandbox: { label: "Sandbox", glyph: "▲" },
};

/** HTML (not SVG) so shapes stay crisp while the track stretches horizontally. */
function MarkerShape({ m, left, color }: { m: TimelineMarker; left: string; color: string }) {
  const base = "pointer-events-none absolute -translate-x-1/2";
  switch (m.kind) {
    case "shock":
      return <span className={`${base} bottom-[3px] h-2 w-2 rotate-45 rounded-[1px]`} style={{ left, background: color }} />;
    case "boycott":
      return <span className={`${base} bottom-[3px] h-2 w-2 rounded-[2px]`} style={{ left, background: color }} />;
    case "sandbox":
      return (
        <span
          className={`${base} bottom-[3px] h-0 w-0 border-x-[5px] border-b-[8px] border-x-transparent`}
          style={{ left, borderBottomColor: color }}
        />
      );
    case "fork":
      return <span className={`${base} bottom-[2px] h-2.5 w-2.5 rounded-full bg-surface-solid`} style={{ left, boxShadow: `0 0 0 2px ${color}` }} />;
    default:
      return <span className={`${base} bottom-[2px] h-2.5 w-[1.5px] rounded-full`} style={{ left, background: color }} />;
  }
}

export default function TimelineScrubber({
  timeline, liveClock, previewTick, previewClock, forking, error, onScrub, onLive, onResume,
}: Props) {
  const { theme } = useTheme();
  const track = useRef<SVGSVGElement>(null);
  const [hover, setHover] = useState<number | null>(null);
  const dragging = useRef(false);

  const frames = useMemo(() => timeline?.frames ?? [], [timeline]);
  const t0 = frames[0]?.tick ?? 0;
  const t1 = Math.max(liveClock.tick, t0 + 1);
  const x = (tick: number) => ((tick - t0) / (t1 - t0)) * W;

  const markerColor: Record<MarkerKind, string> = {
    shock: "var(--accent-3)",
    betrayal: TRUST_COLOR[theme].betrayal,
    boycott: "var(--accent)",
    fork: "var(--ink)",
    sandbox: "var(--cobalt)",
  };

  const spark = useMemo(() => {
    if (frames.length < 2) return "";
    const vals = frames.map((f) => f.bread_price);
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const span = hi - lo || 1;
    return frames
      .map((f, i) => `${i ? "L" : "M"}${x(f.tick).toFixed(1)},${(SPARK_BOTTOM - ((f.bread_price - lo) / span) * (SPARK_BOTTOM - SPARK_TOP)).toFixed(1)}`)
      .join("");
    // x depends on t0/t1, which derive from frames + live tick
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [frames, t0, t1]);

  const nearest = (clientX: number): number | null => {
    const el = track.current;
    if (!el || !frames.length) return null;
    const r = el.getBoundingClientRect();
    const tick = t0 + ((clientX - r.left) / r.width) * (t1 - t0);
    let best = frames[0];
    for (const f of frames) if (Math.abs(f.tick - tick) < Math.abs(best.tick - tick)) best = f;
    return frames.indexOf(best);
  };

  const scrubTo = (i: number | null) => {
    if (i === null) return;
    const f = frames[i];
    if (f && f.tick !== previewTick) onScrub(f.tick);
  };

  const idx = previewTick === null ? -1 : frames.findIndex((f) => f.tick === previewTick);
  const hf = hover !== null ? frames[hover] : null;
  const hoverMarkers = hf ? (timeline?.markers ?? []).filter((m) => m.tick >= hf.tick && m.tick < hf.tick + 60) : [];
  const previewing = previewTick !== null;

  return (
    <div className="glass relative z-10 mx-3 mb-2 rounded-2xl py-2 pl-16 pr-3">
      <div className="flex items-center gap-3">
        <div className="w-[150px] shrink-0 leading-tight">
          <div className="eyebrow">Time Travel</div>
          <div className="font-display text-[13px] text-ink">
            {previewing && previewClock ? (
              <span>
                Viewing <span className="tabular-nums">{fmtClock(previewClock.day, previewClock.hour, previewClock.minute)}</span>
              </span>
            ) : (
              <span className="inline-flex items-center gap-1.5">
                <span className="pulse-soft h-1.5 w-1.5 rounded-full bg-accent" /> Live
                <span className="text-ink-3 tabular-nums">· {frames.length}/{timeline?.capacity ?? 240}h</span>
              </span>
            )}
          </div>
        </div>

        <div className="relative min-w-0 flex-1">
          <svg
            ref={track}
            viewBox={`0 0 ${W} ${H}`}
            preserveAspectRatio="none"
            className="block h-11 w-full cursor-pointer touch-none select-none overflow-visible rounded-lg"
            role="slider"
            tabIndex={0}
            aria-label="Simulation history. Arrow keys step one game hour; Escape returns to live."
            aria-valuemin={0}
            aria-valuemax={Math.max(0, frames.length - 1)}
            aria-valuenow={idx >= 0 ? idx : frames.length - 1}
            aria-valuetext={previewClock ? fmtClock(previewClock.day, previewClock.hour, previewClock.minute) : "Live"}
            onPointerDown={(e) => {
              dragging.current = true;
              e.currentTarget.setPointerCapture(e.pointerId);
              scrubTo(nearest(e.clientX));
            }}
            onPointerMove={(e) => {
              const i = nearest(e.clientX);
              setHover(i);
              if (dragging.current) scrubTo(i);
            }}
            onPointerUp={() => (dragging.current = false)}
            onPointerLeave={() => setHover(null)}
            onKeyDown={(e) => {
              if (!frames.length) return;
              const cur = idx >= 0 ? idx : frames.length;
              if (e.key === "ArrowLeft") scrubTo(Math.max(0, cur - 1));
              else if (e.key === "ArrowRight") cur + 1 >= frames.length ? onLive() : scrubTo(cur + 1);
              else if (e.key === "Home") scrubTo(0);
              else if (e.key === "End" || e.key === "Escape") onLive();
              else return;
              e.preventDefault();
            }}
          >
            <rect x={0} y={0} width={W} height={H} rx={8} fill="var(--surface-2)" />
            {/* Day boundaries */}
            {frames
              .filter((f) => f.hour === 0)
              .map((f) => (
                <line key={`d${f.tick}`} x1={x(f.tick)} x2={x(f.tick)} y1={2} y2={H - 2} stroke="var(--chart-grid)" strokeWidth={1} vectorEffect="non-scaling-stroke" />
              ))}
            {spark && (
              <path d={spark} fill="none" stroke={SERIES[theme].bread} strokeWidth={1.5} vectorEffect="non-scaling-stroke" strokeLinejoin="round" />
            )}
            {/* Live head */}
            <line x1={W - 1} x2={W - 1} y1={2} y2={H - 2} stroke="var(--accent)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
            {hf && <line x1={x(hf.tick)} x2={x(hf.tick)} y1={2} y2={H - 2} stroke="var(--chart-axis)" strokeWidth={1} vectorEffect="non-scaling-stroke" />}
            {previewing && idx >= 0 && (
              <g>
                <rect x={x(frames[idx].tick)} y={0} width={W - x(frames[idx].tick)} height={H} fill="var(--ink)" fillOpacity={0.06} />
                <line x1={x(frames[idx].tick)} x2={x(frames[idx].tick)} y1={0} y2={H} stroke="var(--ink)" strokeWidth={2} vectorEffect="non-scaling-stroke" />
              </g>
            )}
          </svg>
          <div className="pointer-events-none absolute inset-0 overflow-hidden rounded-lg">
            {frames
              .filter((f) => f.hour === 0)
              .map((f) => (
                <span key={`l${f.tick}`} className="absolute top-0.5 pl-1 text-[9px] text-ink-3" style={{ left: `${(x(f.tick) / W) * 100}%` }}>
                  D{f.day}
                </span>
              ))}
            {(timeline?.markers ?? []).map((m, i) => (
              <MarkerShape key={i} m={m} left={`${(x(m.tick) / W) * 100}%`} color={markerColor[m.kind]} />
            ))}
          </div>
          {previewing && idx >= 0 && (
            <span
              className="pointer-events-none absolute -top-1 h-3 w-3 -translate-x-1/2 rotate-45 rounded-[3px] bg-ink ring-2 ring-[var(--surface-solid)]"
              style={{ left: `${(x(frames[idx].tick) / W) * 100}%` }}
            />
          )}
          {hf && (
            <div
              className="pointer-events-none absolute bottom-full z-30 mb-2 w-max max-w-[260px] rounded-lg bg-surface-solid px-2.5 py-1.5 text-[11px] text-ink shadow-lg ring-1 ring-line"
              style={{ left: `${(x(hf.tick) / W) * 100}%`, transform: `translateX(${hover! > frames.length / 2 ? "-100%" : "0"})` }}
            >
              <div className="font-semibold">
                Day {hf.day} · {String(hf.hour).padStart(2, "0")}:00
              </div>
              <div className="flex items-center gap-1.5 tabular-nums text-ink-2">
                <span className="h-2 w-2 rounded-full" style={{ background: SERIES[theme].bread }} />
                Bread {hf.bread_price.toFixed(2)}c · trust {fmtSigned(hf.mean_trust)}
                {hf.boycotts ? ` · ${hf.boycotts} boycott` : ""}
              </div>
              {hoverMarkers.slice(0, 4).map((m, i) => (
                <div key={i} className="truncate text-ink-2">
                  <span style={{ color: markerColor[m.kind] }}>{MARKER_META[m.kind].glyph}</span> {m.label}
                </div>
              ))}
              {hoverMarkers.length > 4 && <div className="text-ink-3">+{hoverMarkers.length - 4} more</div>}
            </div>
          )}
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {previewing ? (
            <>
              <button
                onClick={onLive}
                className="rounded-xl bg-surface-2 px-3 py-1.5 text-xs font-semibold text-ink ring-1 ring-line transition hover:-translate-y-0.5"
              >
                ⟶ Back to Live
              </button>
              <button
                onClick={onResume}
                disabled={forking || idx < 0}
                className="rounded-xl bg-accent px-3 py-1.5 text-xs font-bold text-on-accent shadow-[var(--glow)] transition hover:-translate-y-0.5 disabled:opacity-50"
                title="Restore this checkpoint and fork a new timeline (the later future is discarded)"
              >
                {forking ? "Forking…" : "⑂ Resume From Here"}
              </button>
            </>
          ) : (
            <div className="hidden items-center gap-2.5 text-[10px] text-ink-3 xl:flex" aria-label="Marker legend">
              {(Object.keys(MARKER_META) as MarkerKind[]).map((k) => (
                <span key={k} className="inline-flex items-center gap-1">
                  <span style={{ color: markerColor[k] }}>{MARKER_META[k].glyph}</span>
                  {MARKER_META[k].label}
                </span>
              ))}
            </div>
          )}
        </div>
      </div>
      {error && <div className="mt-1 text-[11px] text-rose-700 dark:text-rose-300">✕ {error}</div>}
    </div>
  );
}
