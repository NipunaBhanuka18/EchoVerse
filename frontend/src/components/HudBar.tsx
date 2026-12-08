"use client";

import { useRef } from "react";
import ThemeToggle from "./ThemeToggle";
import type { ConnectionState } from "@/hooks/useWorldStream";
import { api } from "@/lib/api";
import { fmtClock } from "@/lib/theme";
import type { WorldSnapshot } from "@/lib/types";

const SPEEDS = [0.5, 1, 2, 4, 8];

function PriceTicker({ icon, label, price, base }: { icon: string; label: string; price: number; base: number }) {
  const prev = useRef(price);
  const dir = price > prev.current + 1e-6 ? "up" : price < prev.current - 1e-6 ? "down" : "flat";
  prev.current = price;
  const infl = price / base - 1;
  const tone =
    infl > 0.15
      ? "text-rose-600 dark:text-rose-400 bg-rose-500/10"
      : infl < -0.15
        ? "text-emerald-700 dark:text-emerald-400 bg-emerald-500/10"
        : "text-ink-2 bg-surface-2";
  return (
    <div className="flex items-center gap-2 rounded-xl bg-surface-2 px-3 py-1.5 ring-1 ring-line tabular-nums">
      <span className="text-base">{icon}</span>
      <div className="leading-tight">
        <div className="text-[10px] font-semibold uppercase tracking-wider text-ink-3">{label}</div>
        <div className="font-bold text-ink">{price.toFixed(2)}c</div>
      </div>
      <span className={`rounded-md px-1.5 py-0.5 text-[11px] font-semibold ${tone}`} title="vs. base price">
        {dir === "up" ? "▲" : dir === "down" ? "▼" : "•"} {infl >= 0 ? "+" : ""}
        {(infl * 100).toFixed(0)}%
      </span>
    </div>
  );
}

export default function HudBar({ world, status }: { world: WorldSnapshot | null; status: ConnectionState }) {
  const cog = world?.cognition;
  const live = cog?.effective_mode === "gemini";
  const night = world ? world.clock.hour < 6 || world.clock.hour >= 20 : false;

  return (
    <header className="glass relative z-20 mx-3 mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl px-4 py-2.5">
      <div className="flex items-center gap-2.5">
        <div className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-cyan-400 via-violet-500 to-amber-400 text-lg font-black text-white shadow-lg shadow-violet-500/30">
          ◈
        </div>
        <div className="leading-tight">
          <div className="text-[15px] font-extrabold tracking-tight text-ink">
            Echo<span className="bg-gradient-to-r from-cyan-500 to-violet-500 bg-clip-text text-transparent">Verse</span>
          </div>
          <div className="flex items-center gap-1.5 text-[10px] font-medium uppercase tracking-wider text-ink-3">
            <span
              className={`h-1.5 w-1.5 rounded-full ${status === "live" ? "bg-emerald-400 shadow-[0_0_8px] shadow-emerald-400" : status === "connecting" ? "pulse-soft bg-amber-400" : "bg-rose-500"}`}
            />
            {status}
          </div>
        </div>
      </div>

      {world ? (
        <>
          <div className="flex items-center gap-2 rounded-xl bg-surface-2 px-3 py-1.5 font-mono text-sm font-semibold text-ink ring-1 ring-line tabular-nums">
            <span>{night ? "🌙" : "☀️"}</span>
            {fmtClock(world.clock.day, world.clock.hour, world.clock.minute)}
          </div>
          <PriceTicker icon="🍞" label="Bread" price={world.market.prices.bread} base={world.market.base_prices.bread} />
          <PriceTicker icon="💎" label="Ore" price={world.market.prices.ore} base={world.market.base_prices.ore} />

          <div className="ml-auto flex flex-wrap items-center gap-2">
            <span
              className={`rounded-full px-3 py-1 text-[11px] font-bold tracking-wide ring-1 ${live ? "bg-violet-500/15 text-violet-700 ring-violet-500/40 dark:text-violet-300" : "bg-cyan-500/10 text-cyan-700 ring-cyan-500/30 dark:text-cyan-300"}`}
              title={cog?.fallback_reason ?? (live ? `${cog?.model_fast} / ${cog?.model_smart}` : "Deterministic templates, $0")}
            >
              {live ? "✦" : "◇"} BRAIN: {cog?.effective_mode.toUpperCase()}
              {cog?.fallback_reason ? " · fallback" : ""}
            </span>
            {cog && cog.llm_errors > 0 && (
              <span
                className="pop-in rounded-full bg-rose-500/15 px-3 py-1 text-[11px] font-bold text-rose-700 ring-1 ring-rose-500/40 dark:text-rose-300"
                title={cog.last_error ?? "LLM calls are failing; decisions fall back to the mock brain."}
              >
                ⚠ {cog.llm_errors} LLM error{cog.llm_errors === 1 ? "" : "s"} · using mock
              </span>
            )}
            <span
              className="rounded-full bg-surface-2 px-3 py-1 font-mono text-[11px] font-semibold text-ink-2 ring-1 ring-line tabular-nums"
              title={`Mock decisions: ${cog?.mock_decisions_count} · Tokens in/out: ${cog?.prompt_tokens}/${cog?.output_tokens} · In flight: ${cog?.inflight} · Gated (cooldown/budget): ${cog?.gated_by_cooldown}/${cog?.gated_by_budget} · Errors: ${cog?.llm_errors}`}
            >
              Calls: <span className="text-ink">{cog?.llm_calls_count}</span>/{cog?.call_budget} | Est. Cost:{" "}
              <span className="text-emerald-600 dark:text-emerald-400">${cog?.estimated_cost_usd.toFixed(4)}</span>
            </span>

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
                className="rounded-full px-3 py-1 text-xs font-semibold text-ink-3 transition hover:bg-rose-500/15 hover:text-rose-600 dark:hover:text-rose-300"
                onClick={() => confirm("Reset the town to day 1?") && api.control("reset")}
              >
                ↺ Reset
              </button>
            </div>
            <ThemeToggle />
          </div>
        </>
      ) : (
        <div className="ml-auto flex items-center gap-3 text-sm text-ink-3">
          {status === "offline" ? "Backend offline — start it with `uv run uvicorn app.main:app`" : "Connecting…"}
          <ThemeToggle />
        </div>
      )}
    </header>
  );
}
