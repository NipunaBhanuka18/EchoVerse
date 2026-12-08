"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { ActiveShock, AgentState, ShockType } from "@/lib/types";

const SHOCKS: { type: ShockType; label: string; icon: string; hint: string; grad: string }[] = [
  { type: "DROUGHT", label: "Drought", icon: "☀", hint: "Farm output −50% for 2 days", grad: "from-amber-400 to-orange-500" },
  { type: "GOLD_RUSH", label: "Gold Rush", icon: "✦", hint: "Ore demand ×3, miner wages ×2", grad: "from-yellow-300 to-amber-500" },
  { type: "TAX_HIKE", label: "Tax Hike", icon: "⚖", hint: "Wage tax 5% → 25% for 2 days", grad: "from-rose-400 to-pink-600" },
  { type: "STIMULUS", label: "Stimulus", icon: "💰", hint: "+50 coins to every wallet", grad: "from-emerald-400 to-teal-500" },
];

interface Props {
  selected: AgentState | null;
  activeShocks: ActiveShock[];
  tick: number;
}

export default function GodModeDock({ selected, activeShocks, tick }: Props) {
  const [rumor, setRumor] = useState("");
  const [toast, setToast] = useState<{ ok: boolean; text: string; key: number } | null>(null);
  const [busy, setBusy] = useState(false);

  const fire = async (type: ShockType, message?: string) => {
    setBusy(true);
    try {
      const ack = await api.godMode({
        type,
        ...(message ? { message } : {}),
        ...(type === "CUSTOM_RUMOR" && selected ? { target_agent_id: selected.id } : {}),
      });
      setToast({ ok: true, text: ack.shock.label, key: Date.now() });
      if (type === "CUSTOM_RUMOR") setRumor("");
    } catch (e) {
      setToast({ ok: false, text: (e as Error).message, key: Date.now() });
    } finally {
      setBusy(false);
      setTimeout(() => setToast(null), 3500);
    }
  };

  return (
    // pl-16 keeps the label clear of the Next.js dev indicator in the bottom-left corner.
    <div className="glass relative z-10 mx-3 mb-3 rounded-2xl py-2.5 pl-16 pr-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="mr-1 bg-gradient-to-r from-amber-500 to-rose-500 bg-clip-text text-[11px] font-black uppercase tracking-[0.2em] text-transparent">
          God Mode
        </span>
        {SHOCKS.map((s) => {
          const active = activeShocks.find((a) => a.type === s.type);
          return (
            <button
              key={s.type}
              disabled={busy}
              title={s.hint}
              onClick={() => fire(s.type)}
              className={`group relative flex items-center gap-1.5 overflow-hidden rounded-xl bg-surface-2 px-3 py-1.5 text-sm font-semibold text-ink ring-1 ring-line transition-all hover:-translate-y-0.5 hover:shadow-lg active:translate-y-0 disabled:opacity-50 ${active ? "ring-2 ring-accent" : ""}`}
            >
              <span
                className={`absolute inset-0 bg-gradient-to-br ${s.grad} opacity-0 transition-opacity group-hover:opacity-15 ${active ? "opacity-20" : ""}`}
              />
              <span className={`relative grid h-6 w-6 place-items-center rounded-lg bg-gradient-to-br ${s.grad} text-xs text-white shadow`}>
                {s.icon}
              </span>
              <span className="relative">{s.label}</span>
              {active?.expires_tick != null && (
                <span className="relative rounded-md bg-accent/15 px-1.5 text-[10px] font-bold text-accent">
                  {Math.ceil((active.expires_tick - tick) / 60)}h
                </span>
              )}
            </button>
          );
        })}

        <form
          className="ml-auto flex min-w-[300px] flex-1 items-center gap-2"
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
            className="flex-1 rounded-xl bg-surface-2 px-3 py-1.5 text-sm text-ink placeholder-ink-3 outline-none ring-1 ring-line transition focus:ring-2 focus:ring-accent-2"
          />
          <button
            type="submit"
            disabled={busy || rumor.trim().length < 3}
            className="rounded-xl bg-gradient-to-r from-violet-500 to-fuchsia-500 px-3.5 py-1.5 text-sm font-bold text-white shadow-md shadow-violet-500/30 transition hover:-translate-y-0.5 hover:shadow-lg disabled:translate-y-0 disabled:opacity-40"
          >
            🤫 Whisper
          </button>
        </form>
      </div>
      {toast && (
        <div key={toast.key} className={`spring-in mt-2 text-xs font-medium ${toast.ok ? "text-emerald-600 dark:text-emerald-300" : "text-rose-600 dark:text-rose-300"}`}>
          {toast.ok ? "⚡ Unleashed: " : "✕ "}
          {toast.text}
        </div>
      )}
    </div>
  );
}
