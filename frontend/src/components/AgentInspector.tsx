"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { ROLE_COLOR, ROLE_GLYPH } from "@/lib/theme";
import type { AgentState, Rumor } from "@/lib/types";

function Bar({ label, value, invert }: { label: string; value: number; invert?: boolean }) {
  const bad = invert ? value > 70 : value < 30;
  return (
    <div>
      <div className="mb-1 flex justify-between text-xs">
        <span className="text-zinc-400">{label}</span>
        <span className="tabular-nums text-zinc-200">{value.toFixed(0)}/100</span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-zinc-800">
        <div
          className={`h-full rounded-full transition-all duration-300 ${bad ? "bg-rose-500" : "bg-emerald-500"}`}
          style={{ width: `${Math.max(0, Math.min(100, value))}%` }}
        />
      </div>
    </div>
  );
}

interface Props {
  agent: AgentState | null;
  agents: AgentState[];
  rumors: Rumor[];
  onSelect: (id: string) => void;
}

export default function AgentInspector({ agent, agents, rumors, onSelect }: Props) {
  // Memories / trust / inventory aren't in the per-tick stream: poll the detail endpoint.
  const [detail, setDetail] = useState<AgentState | null>(null);
  const id = agent?.id;

  useEffect(() => {
    if (!id) return;
    let alive = true;
    const load = () => api.agent(id).then((a) => alive && setDetail(a)).catch(() => {});
    load();
    const t = setInterval(load, 1500);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [id]);

  if (!agent) {
    return (
      <div className="grid gap-2 p-3">
        <p className="px-1 pb-1 text-sm text-zinc-500">Click a resident on the map — or pick one here.</p>
        {agents.map((a) => (
          <button
            key={a.id}
            onClick={() => onSelect(a.id)}
            className="flex items-center gap-3 rounded-lg bg-zinc-900/60 px-3 py-2 text-left ring-1 ring-white/5 hover:bg-zinc-800"
          >
            <span className="h-3 w-3 rounded-full" style={{ background: ROLE_COLOR[a.role] }} />
            <span className="text-sm text-zinc-200">{a.name}</span>
            <span className="text-xs text-zinc-500">{a.role}</span>
            <span className="ml-auto text-xs text-zinc-500">{a.activity}</span>
          </button>
        ))}
      </div>
    );
  }

  const d = detail?.id === agent.id ? detail : null;
  const names = new Map(agents.map((a) => [a.id, a.name]));
  const trust = Object.entries(d?.trust ?? {}).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 5);
  const rumorText = new Map(rumors.map((r) => [r.id, r.text]));

  return (
    <div className="space-y-4 p-4">
      <div className="flex items-start gap-3">
        <div
          className="grid h-12 w-12 shrink-0 place-items-center rounded-full text-xl font-bold text-zinc-950"
          style={{ background: ROLE_COLOR[agent.role] }}
        >
          {agent.name[0]}
        </div>
        <div className="min-w-0">
          <h2 className="truncate text-lg font-semibold text-zinc-50">{agent.name}</h2>
          <p className="text-sm text-zinc-400">
            {ROLE_GLYPH[agent.role]} {agent.role} · <span className="italic">{agent.personality.temperament}</span> ·{" "}
            {agent.personality.traits.join(", ")}
          </p>
          <p className="mt-1 text-xs text-zinc-500">{agent.personality.bio}</p>
        </div>
      </div>

      <div className="grid grid-cols-3 gap-2 text-center">
        {[
          ["Wallet", `${agent.wallet.toFixed(1)}c`],
          ["Doing", agent.activity],
          ["Mood", agent.mood],
        ].map(([k, v]) => (
          <div key={k} className="rounded-lg bg-zinc-900 p-2 ring-1 ring-white/5">
            <div className="text-[10px] uppercase tracking-wider text-zinc-500">{k}</div>
            <div className="truncate text-sm font-semibold text-zinc-100 tabular-nums">{v}</div>
          </div>
        ))}
      </div>

      <div className="space-y-2.5">
        <Bar label="Hunger" value={agent.hunger} invert />
        <Bar label="Energy" value={agent.energy} />
      </div>

      <section>
        <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">Inventory</h3>
        <div className="flex gap-2 text-sm text-zinc-200">
          <span className="rounded-md bg-zinc-900 px-2 py-1 ring-1 ring-white/5">🍞 {d?.inventory.bread ?? "–"}</span>
          <span className="rounded-md bg-zinc-900 px-2 py-1 ring-1 ring-white/5">⛏ {d?.inventory.ore ?? "–"}</span>
        </div>
      </section>

      {d && d.known_rumors.length > 0 && (
        <section>
          <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">Rumors heard</h3>
          <ul className="space-y-1 text-sm text-violet-300">
            {d.known_rumors.map((r) => (
              <li key={r}>“{rumorText.get(r) ?? r}”</li>
            ))}
          </ul>
        </section>
      )}

      <section>
        <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">Relationships</h3>
        {trust.length === 0 ? (
          <p className="text-xs text-zinc-500">Hasn&apos;t met anyone yet.</p>
        ) : (
          <ul className="space-y-1">
            {trust.map(([oid, v]) => (
              <li key={oid} className="flex items-center gap-2 text-sm">
                <button className="truncate text-zinc-300 hover:underline" onClick={() => onSelect(oid)}>
                  {names.get(oid) ?? oid}
                </button>
                <span className={`ml-auto tabular-nums ${v >= 0 ? "text-emerald-400" : "text-rose-400"}`}>
                  {v >= 0 ? "+" : ""}
                  {v.toFixed(2)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section>
        <h3 className="mb-1.5 text-xs font-semibold uppercase tracking-wider text-zinc-500">Recent memories</h3>
        {!d || d.memories.length === 0 ? (
          <p className="text-xs text-zinc-500">No memories yet.</p>
        ) : (
          <ul className="space-y-1.5 border-l border-white/10 pl-3">
            {[...d.memories].reverse().map((m, i) => (
              <li key={i} className="text-xs leading-snug text-zinc-300">
                {m}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
