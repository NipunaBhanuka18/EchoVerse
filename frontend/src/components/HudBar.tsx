"use client";

import { useRef } from "react";
import type { ConnectionState } from "@/hooks/useWorldStream";
import { api } from "@/lib/api";
import { fmtClock } from "@/lib/theme";
import type { WorldSnapshot } from "@/lib/types";

const SPEEDS = [0.5, 1, 2, 4, 8];

function PriceTicker({ label, price, base }: { label: string; price: number; base: number }) {
  const prev = useRef(price);
  const dir = price > prev.current + 1e-6 ? "up" : price < prev.current - 1e-6 ? "down" : "flat";
  prev.current = price;
  const infl = price / base - 1;
  return (
    <div className="flex items-baseline gap-1.5 tabular-nums">
      <span className="text-xs text-zinc-400">{label}</span>
      <span className="font-semibold text-zinc-100">{price.toFixed(2)}c</span>
      <span
        className={`text-xs ${infl > 0.15 ? "text-rose-400" : infl < -0.15 ? "text-emerald-400" : "text-zinc-400"}`}
        title="vs. base price"
      >
        {dir === "up" ? "▲" : dir === "down" ? "▼" : "•"} {infl >= 0 ? "+" : ""}
        {(infl * 100).toFixed(0)}%
      </span>
    </div>
  );
}

export default function HudBar({ world, status }: { world: WorldSnapshot | null; status: ConnectionState }) {
  const cog = world?.cognition;
  const live = cog?.effective_mode === "gemini";

  return (
    <header className="flex flex-wrap items-center gap-x-6 gap-y-2 border-b border-white/5 bg-zinc-950/80 px-5 py-3 backdrop-blur">
      <div className="flex items-center gap-2">
        <span className="text-lg font-bold tracking-tight text-zinc-50">
          Echo<span className="text-sky-400">Verse</span>
        </span>
        <span
          className={`h-2 w-2 rounded-full ${status === "live" ? "bg-emerald-400" : status === "connecting" ? "bg-amber-400 animate-pulse" : "bg-rose-500"}`}
          title={`stream: ${status}`}
        />
      </div>

      {world ? (
        <>
          <div className="font-mono text-sm text-zinc-200 tabular-nums">
            {fmtClock(world.clock.day, world.clock.hour, world.clock.minute)}
          </div>
          <PriceTicker label="🍞 Bread" price={world.market.prices.bread} base={world.market.base_prices.bread} />
          <PriceTicker label="⛏ Ore" price={world.market.prices.ore} base={world.market.base_prices.ore} />

          <div className="ml-auto flex items-center gap-3">
            <span
              className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${live ? "bg-violet-500/20 text-violet-300 ring-1 ring-violet-400/40" : "bg-zinc-700/40 text-zinc-300 ring-1 ring-white/10"}`}
              title={cog?.fallback_reason ?? (live ? `${cog?.model_fast} / ${cog?.model_smart}` : "Deterministic templates, $0")}
            >
              BRAIN: {cog?.effective_mode.toUpperCase()}
              {cog?.fallback_reason ? " (fallback)" : ""}
            </span>
            <span
              className="rounded-md bg-zinc-900 px-2.5 py-1 font-mono text-xs text-zinc-300 ring-1 ring-white/10 tabular-nums"
              title={`Mock decisions: ${cog?.mock_decisions_count} · Tokens in/out: ${cog?.prompt_tokens}/${cog?.output_tokens} · In flight: ${cog?.inflight} · Gated (cooldown/budget): ${cog?.gated_by_cooldown}/${cog?.gated_by_budget} · Errors: ${cog?.llm_errors}`}
            >
              Calls: {cog?.llm_calls_count}/{cog?.call_budget} | Est. Cost: ${cog?.estimated_cost_usd.toFixed(4)}
            </span>

            <div className="flex items-center gap-1 rounded-lg bg-zinc-900 p-1 ring-1 ring-white/10">
              <button
                className="rounded-md px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-white/10"
                onClick={() => api.control(world.paused ? "resume" : "pause")}
              >
                {world.paused ? "▶ Resume" : "⏸ Pause"}
              </button>
              <select
                className="rounded-md bg-transparent px-1.5 py-1 text-xs text-zinc-200 outline-none hover:bg-white/10"
                value={world.speed}
                onChange={(e) => api.control("speed", Number(e.target.value))}
                aria-label="Simulation speed"
              >
                {SPEEDS.map((s) => (
                  <option key={s} value={s} className="bg-zinc-900">
                    {s}×
                  </option>
                ))}
              </select>
              <button
                className="rounded-md px-2.5 py-1 text-xs font-medium text-zinc-400 hover:bg-rose-500/20 hover:text-rose-300"
                onClick={() => confirm("Reset the town to day 1?") && api.control("reset")}
              >
                ↺ Reset
              </button>
            </div>
          </div>
        </>
      ) : (
        <div className="text-sm text-zinc-500">
          {status === "offline" ? "Backend offline — start it with `uv run uvicorn app.main:app`" : "Connecting…"}
        </div>
      )}
    </header>
  );
}
