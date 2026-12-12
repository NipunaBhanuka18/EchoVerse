"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import TelemetryPopover from "./TelemetryPopover";
import SoundToggle from "./SoundToggle";
import ThemeToggle from "./ThemeToggle";
import { usePolling } from "@/hooks/usePolling";
import type { ConnectionState } from "@/hooks/useWorldStream";
import { api } from "@/lib/api";
import { exportTownSnapshot } from "@/lib/snapshot";
import { fmtClock } from "@/lib/theme";
import type { ScenarioName, WorldSnapshot } from "@/lib/types";

export const SPEEDS = [0.5, 1, 2, 4, 8];

function PriceTicker({ icon, label, price, base }: { icon: string; label: string; price: number; base: number }) {
  const prev = useRef(price);
  const dir = price > prev.current + 1e-6 ? "up" : price < prev.current - 1e-6 ? "down" : "flat";
  prev.current = price;
  const infl = price / base - 1;
  const tone =
    infl > 0.15
      ? "text-red-700 dark:text-red-300 bg-red-600/10"
      : infl < -0.15
        ? "text-emerald-800 dark:text-emerald-300 bg-emerald-600/10"
        : "text-ink-2 bg-surface-solid";
  return (
    <div className="flex items-center gap-2 rounded-xl bg-surface-2 px-3 py-1.5 ring-1 ring-line tabular-nums">
      <span className="text-base">{icon}</span>
      <div className="leading-tight">
        <div className="eyebrow !text-[9px] !tracking-[0.16em]">{label}</div>
        <div className="font-semibold text-ink">{price.toFixed(2)}c</div>
      </div>
      <span className={`rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${tone}`} title="vs. base price">
        {dir === "up" ? "▲" : dir === "down" ? "▼" : "•"} {infl >= 0 ? "+" : ""}
        {(infl * 100).toFixed(0)}%
      </span>
    </div>
  );
}

export const SCENARIOS: { name: ScenarioName; title: string; blurb: string; icon: string }[] = [
  {
    name: "bread_cartel",
    icon: "⛔",
    title: "The Bread Cartel & Boycott",
    blurb: "A greedy merchant defects, a rumor spreads, trust collapses, and the town boycotts him.",
  },
  {
    name: "drought_fork",
    icon: "⑂",
    title: "Drought Shock & Time-Travel Fork",
    blurb: "Prices surge in a drought. Rewind, fork reality, and try a Stimulus instead.",
  },
];

function ScenarioMenu({ onStart, running }: { onStart: (n: ScenarioName) => void; running: boolean }) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("pointerdown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("pointerdown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);
  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="menu"
        className={`rounded-full px-3 py-1 text-[11px] font-bold ring-1 transition hover:-translate-y-0.5 ${running ? "bg-accent text-on-accent ring-transparent" : "bg-ink text-bg ring-transparent"}`}
      >
        {running ? "● Scenario running" : "Scenarios"} ▾
      </button>
      {open && (
        <div role="menu" className="popover-in absolute right-0 top-full z-50 mt-2 w-[300px] rounded-2xl border border-line bg-surface-solid p-1.5 shadow-[var(--shadow)]">
          <div className="eyebrow px-2 pb-1 pt-1.5">1-click guided showcases</div>
          {SCENARIOS.map((sc) => (
            <button
              key={sc.name}
              role="menuitem"
              onClick={() => {
                setOpen(false);
                onStart(sc.name);
              }}
              className="flex w-full gap-2.5 rounded-xl px-2 py-2 text-left transition hover:bg-surface-2"
            >
              <span className="grid h-8 w-8 shrink-0 place-items-center rounded-lg bg-accent/12 text-accent-ink">{sc.icon}</span>
              <span>
                <span className="font-display block text-[13px] text-ink">{sc.title}</span>
                <span className="block text-[11px] leading-snug text-ink-3">{sc.blurb}</span>
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

/** 1-click Town Snapshot: downloads the live map as echoverse-snapshot.png. */
function SnapshotButton() {
  const [state, setState] = useState<"idle" | "done" | "error">("idle");
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  useEffect(() => () => clearTimeout(timer.current), []);
  const shoot = async () => {
    try {
      await exportTownSnapshot();
      setState("done");
    } catch {
      setState("error");
    }
    clearTimeout(timer.current);
    timer.current = setTimeout(() => setState("idle"), 1600);
  };
  const label = state === "done" ? "Snapshot saved" : state === "error" ? "Snapshot failed" : "Download a PNG snapshot of the town";
  return (
    <button
      onClick={shoot}
      aria-label={label}
      title={state === "idle" ? "Town snapshot (PNG)" : label}
      className="grid h-9 w-9 place-items-center rounded-full bg-surface-2 text-ink-2 ring-1 ring-line transition hover:scale-105 hover:text-ink active:scale-95"
    >
      {state === "idle" ? (
        <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
          <path d="M4 8h3l1.5-2h7L17 8h3a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1z" />
          <circle cx="12" cy="13" r="3.5" />
        </svg>
      ) : (
        <span aria-hidden className={`pop-in text-sm font-bold ${state === "done" ? "text-ink" : "text-ink-3"}`}>
          {state === "done" ? "✓" : "!"}
        </span>
      )}
    </button>
  );
}

interface HudProps {
  world: WorldSnapshot | null;
  status: ConnectionState;
  onScenario: (n: ScenarioName) => void;
  scenarioRunning: boolean;
}

export default function HudBar({ world, status, onScenario, scenarioRunning }: HudProps) {
  const cog = world?.cognition;
  const live = cog?.effective_mode === "gemini";
  const night = world ? world.clock.hour < 6 || world.clock.hour >= 20 : false;
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const telemetry = usePolling(api.telemetry, open, 2000);

  return (
    <header className="glass relative z-30 mx-3 mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl px-4 py-2.5">
      <div className="flex items-center gap-2.5">
        <div className="relative grid h-9 w-9 place-items-center overflow-hidden rounded-xl bg-ink text-bg">
          <span className="absolute -bottom-3 -right-3 h-7 w-7 rounded-full bg-accent" />
          <span className="font-display relative text-lg italic">E</span>
        </div>
        <div className="leading-tight">
          <div className="font-display text-[17px] tracking-tight text-ink">
            Echo<span className="italic text-accent-ink">Verse</span>
          </div>
          <div className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-[0.18em] text-ink-3">
            <span
              className={`h-1.5 w-1.5 rounded-full ${status === "live" ? "bg-emerald-500" : status === "connecting" ? "pulse-soft bg-amber-500" : "bg-red-600"}`}
            />
            {status}
          </div>
        </div>
      </div>

      {world ? (
        <>
          <div className="flex items-center gap-2 rounded-xl bg-surface-2 px-3 py-1.5 font-mono text-sm font-semibold text-ink ring-1 ring-line tabular-nums">
            <span>{night ? "☾" : "☼"}</span>
            {fmtClock(world.clock.day, world.clock.hour, world.clock.minute)}
          </div>
          <PriceTicker icon="🍞" label="Bread" price={world.market.prices.bread} base={world.market.base_prices.bread} />
          <PriceTicker icon="💎" label="Ore" price={world.market.prices.ore} base={world.market.base_prices.ore} />

          <div className="ml-auto flex flex-wrap items-center gap-2">
            <ScenarioMenu onStart={onScenario} running={scenarioRunning} />
            <span
              className={`rounded-full px-3 py-1 text-[11px] font-bold tracking-wide ring-1 ${live ? "bg-accent/12 text-accent-ink ring-accent/40" : "bg-surface-2 text-ink-2 ring-line"}`}
              title={cog?.fallback_reason ?? (live ? `${cog?.model_fast} / ${cog?.model_smart}` : "Deterministic templates, $0")}
            >
              {live ? "✦" : "◇"} BRAIN: {cog?.effective_mode.toUpperCase()}
              {cog?.fallback_reason ? " · fallback" : ""}
            </span>
            {cog && cog.llm_errors > 0 && (
              <span
                className="pop-in rounded-full bg-red-600/12 px-3 py-1 text-[11px] font-bold text-red-700 ring-1 ring-red-600/35 dark:text-red-300"
                title={cog.last_error ?? "LLM calls are failing; decisions fall back to the mock brain."}
              >
                ⚠ {cog.llm_errors} LLM error{cog.llm_errors === 1 ? "" : "s"} · using mock
              </span>
            )}
            <div className="relative">
              <button
                data-telemetry-trigger
                onClick={() => setOpen((o) => !o)}
                aria-expanded={open}
                aria-haspopup="dialog"
                className={`rounded-full px-3 py-1 font-mono text-[11px] font-semibold ring-1 tabular-nums transition hover:ring-accent/50 ${open ? "bg-surface-solid text-ink ring-accent/60" : "bg-surface-2 text-ink-2 ring-line"}`}
                title="Open neural telemetry"
              >
                Calls: <span className="text-ink">{cog?.llm_calls_count}</span>/{cog?.call_budget} | Est. Cost:{" "}
                <span className="text-emerald-800 dark:text-emerald-300">${cog?.estimated_cost_usd.toFixed(4)}</span>
                <span className="ml-1 text-ink-3">{open ? "▴" : "▾"}</span>
              </button>
              {open && cog && <TelemetryPopover report={telemetry.data} meter={cog} error={telemetry.error} onClose={close} />}
            </div>

            <div className="flex items-center gap-0.5 rounded-full bg-surface-2 p-1 ring-1 ring-line">
              <button
                className="rounded-full px-3 py-1 text-xs font-semibold text-ink transition hover:bg-accent/15"
                onClick={() => api.control(world.paused ? "resume" : "pause")}
              >
                {world.paused ? "▶ Play" : "❚❚ Pause"}
              </button>
              <select
                className="rounded-full bg-transparent px-2 py-1 text-xs font-semibold text-ink outline-none hover:bg-accent/15"
                value={world.speed}
                onChange={(e) => api.control("speed", Number(e.target.value))}
                aria-label="Simulation speed"
              >
                {SPEEDS.map((s) => (
                  <option key={s} value={s} className="bg-surface-solid text-ink">
                    {s}×
                  </option>
                ))}
              </select>
              <button
                className="rounded-full px-3 py-1 text-xs font-semibold text-ink-3 transition hover:bg-red-600/12 hover:text-red-700 dark:hover:text-red-300"
                onClick={() => confirm("Reset the town to day 1?") && api.control("reset")}
              >
                ↺ Reset
              </button>
            </div>
            <SnapshotButton />
            <SoundToggle />
            <ThemeToggle />
          </div>
        </>
      ) : (
        <div className="ml-auto flex items-center gap-3 text-sm text-ink-3">
          {status === "offline" ? "Backend offline — start it with `uv run uvicorn app.main:app`" : "Connecting…"}
          <SoundToggle />
          <ThemeToggle />
        </div>
      )}
    </header>
  );
}
