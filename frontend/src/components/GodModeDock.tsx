"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { ActiveShock, AgentState, ShockType } from "@/lib/types";

const SHOCKS: { type: ShockType; label: string; hint: string; tone: string }[] = [
  { type: "DROUGHT", label: "☀ Drought", hint: "Farm output −50% for 2 days", tone: "hover:bg-amber-500/20 hover:ring-amber-400/50" },
  { type: "GOLD_RUSH", label: "✦ Gold Rush", hint: "Ore demand ×3, miner wages ×2", tone: "hover:bg-yellow-400/20 hover:ring-yellow-300/50" },
  { type: "TAX_HIKE", label: "⚖ Tax Hike", hint: "Wage tax 5% → 25% for 2 days", tone: "hover:bg-rose-500/20 hover:ring-rose-400/50" },
  { type: "STIMULUS", label: "💰 Stimulus", hint: "+50 coins to every wallet", tone: "hover:bg-emerald-500/20 hover:ring-emerald-400/50" },
];

interface Props {
  selected: AgentState | null;
  activeShocks: ActiveShock[];
  tick: number;
}

export default function GodModeDock({ selected, activeShocks, tick }: Props) {
  const [rumor, setRumor] = useState("");
  const [toast, setToast] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  const fire = async (type: ShockType, message?: string) => {
    setBusy(true);
    try {
      const ack = await api.godMode({
        type,
        ...(message ? { message } : {}),
        ...(type === "CUSTOM_RUMOR" && selected ? { target_agent_id: selected.id } : {}),
      });
      setToast({ ok: true, text: ack.shock.label });
      if (type === "CUSTOM_RUMOR") setRumor("");
    } catch (e) {
      setToast({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(false);
      setTimeout(() => setToast(null), 3500);
    }
  };

  return (
    <div className="border-t border-white/5 bg-zinc-950/80 px-4 py-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="mr-1 text-xs font-semibold uppercase tracking-wider text-zinc-500">God Mode</span>
        {SHOCKS.map((s) => {
          const active = activeShocks.find((a) => a.type === s.type);
          return (
            <button
              key={s.type}
              disabled={busy}
              title={s.hint}
              onClick={() => fire(s.type)}
              className={`rounded-lg bg-zinc-900 px-3 py-1.5 text-sm font-medium text-zinc-200 ring-1 ring-white/10 transition disabled:opacity-50 ${s.tone} ${active ? "ring-2 ring-sky-400/70" : ""}`}
            >
              {s.label}
              {active?.expires_tick != null && (
                <span className="ml-1.5 text-[10px] text-sky-300">{Math.ceil((active.expires_tick - tick) / 60)}h</span>
              )}
            </button>
          );
        })}

        <form
          className="ml-auto flex min-w-[320px] flex-1 items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (rumor.trim().length >= 3) fire("CUSTOM_RUMOR", rumor.trim());
          }}
        >
          <input
            value={rumor}
            onChange={(e) => setRumor(e.target.value)}
            maxLength={200}
            placeholder={selected ? `Whisper a rumor to ${selected.name.split(" ")[0]}…` : "Whisper a rumor (select a resident, or it goes to the Herald)…"}
            className="flex-1 rounded-lg bg-zinc-900 px-3 py-1.5 text-sm text-zinc-100 placeholder-zinc-500 outline-none ring-1 ring-white/10 focus:ring-violet-400/60"
          />
          <button
            type="submit"
            disabled={busy || rumor.trim().length < 3}
            className="rounded-lg bg-violet-600 px-3 py-1.5 text-sm font-semibold text-white transition hover:bg-violet-500 disabled:opacity-40"
          >
            🤫 Whisper
          </button>
        </form>
      </div>
      {toast && (
        <div className={`mt-2 text-xs ${toast.ok ? "text-emerald-300" : "text-rose-300"}`}>
          {toast.ok ? "⚡ Unleashed: " : "✕ "}
          {toast.text}
        </div>
      )}
    </div>
  );
}
