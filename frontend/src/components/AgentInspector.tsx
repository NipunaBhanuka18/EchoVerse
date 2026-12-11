"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { GOAL_META, ROLE_COLOR, ROLE_GLYPH, STEP_LABEL, moodStyle } from "@/lib/theme";
import type { AgentState, NudgeAction, Rumor } from "@/lib/types";

function Meter({ label, value, grad, hint }: { label: string; value: number; grad: string; hint?: string }) {
  const pct = Math.max(0, Math.min(100, value * 100));
  return (
    <div title={hint}>
      <div className="mb-1 flex justify-between text-[11px] font-semibold">
        <span className="text-ink-2">{label}</span>
        <span className="tabular-nums text-ink">{value.toFixed(2)}</span>
      </div>
      <div className="h-2.5 overflow-hidden rounded-full bg-surface-2 ring-1 ring-line">
        <div
          className={`bar-shimmer h-full rounded-full bg-gradient-to-r ${grad} transition-[width] duration-500 ease-out`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}

function Section({ title, children, accent }: { title: string; children: React.ReactNode; accent: string }) {
  return (
    <section className="rounded-2xl bg-surface-2 p-3 ring-1 ring-line">
      <h3 className="mb-2 flex items-center gap-2 text-[11px] font-black uppercase tracking-[0.16em] text-ink-2">
        <span className={`h-2 w-2 rounded-full ${accent}`} />
        {title}
      </h3>
      {children}
    </section>
  );
}

interface Props {
  agent: AgentState | null;
  agents: AgentState[];
  rumors: Rumor[];
  bread: { price: number; base: number };
  onSelect: (id: string) => void;
  /** Spectator mode: the canvas camera locks onto this resident. */
  following: boolean;
  onFollow: () => void;
  onStep: (dir: -1 | 1) => void;
  /** Live world only: visitor nudges (absent while viewing the past). */
  onNudge?: (id: string, action: NudgeAction) => Promise<void>;
  /** Mobile: the spotlight card above already shows identity, stats and nudges. */
  compact?: boolean;
  /** Bump to re-fetch the detail now (e.g. right after a nudge) instead of on the next poll. */
  refreshKey?: number;
}

const NUDGES: { id: NudgeAction; icon: string; label: string; hint: string }[] = [
  { id: "market", icon: "🧺", label: "Go to Market", hint: "Send them to the stalls to trade for bread" },
  { id: "rumor", icon: "🤫", label: "Whisper Rumor", hint: "They whisper a rumor to the nearest resident" },
  { id: "stimulus", icon: "🪙", label: "Stimulus (+50c)", hint: "50 coins from the town treasury" },
];

/** "Resident Nudges": tiny visitor levers. The engine decides if and how they happen. */
export function NudgeBar({ agentId, onNudge }: { agentId: string; onNudge: NonNullable<Props["onNudge"]> }) {
  const [busy, setBusy] = useState<NudgeAction | null>(null);
  const run = async (action: NudgeAction) => {
    setBusy(action);
    try {
      await onNudge(agentId, action);
    } finally {
      setBusy(null);
    }
  };
  return (
    <div className="rounded-2xl bg-surface-2 p-2.5 ring-1 ring-line">
      <div className="eyebrow mb-1.5 px-0.5">Resident nudges</div>
      <div className="flex flex-wrap gap-1.5">
        {NUDGES.map((n) => (
          <button
            key={n.id}
            onClick={() => run(n.id)}
            disabled={busy !== null}
            title={n.hint}
            className="inline-flex items-center gap-1.5 rounded-full bg-surface-solid px-3 py-1.5 text-[12px] font-semibold text-ink ring-1 ring-line transition hover:-translate-y-0.5 hover:ring-accent/50 active:scale-95 disabled:cursor-wait disabled:opacity-60"
          >
            <span aria-hidden className={busy === n.id ? "pulse-soft" : ""}>
              {n.icon}
            </span>
            {n.label}
          </button>
        ))}
      </div>
    </div>
  );
}

function SpectatorBar({ following, onFollow, onStep }: Pick<Props, "following" | "onFollow" | "onStep">) {
  const btn = "rounded-lg px-2.5 py-1 text-[11px] font-bold ring-1 transition hover:-translate-y-0.5";
  return (
    <div className="flex items-center gap-1.5">
      <button className={`${btn} bg-surface-solid text-ink ring-line`} onClick={() => onStep(-1)} aria-label="Previous resident">
        ◀ Prev
      </button>
      <button
        onClick={onFollow}
        aria-pressed={following}
        title={following ? "Stop following (Esc)" : "Lock the camera onto this resident"}
        className={`${btn} flex-1 ${following ? "bg-accent text-on-accent ring-transparent shadow-[var(--glow)]" : "bg-surface-solid text-ink ring-line"}`}
      >
        {following ? "◉ Following · locked" : "◎ Follow"}
      </button>
      <button className={`${btn} bg-surface-solid text-ink ring-line`} onClick={() => onStep(1)} aria-label="Next resident">
        Next ▶
      </button>
    </div>
  );
}

export default function AgentInspector({ agent, agents, rumors, bread, onSelect, following, onFollow, onStep, onNudge, compact = false, refreshKey = 0 }: Props) {
  // The BDI stack, memories and inventory aren't in the per-tick stream: poll the detail endpoint.
  const [detail, setDetail] = useState<AgentState | null>(null);
  const id = agent?.id;

  useEffect(() => {
    if (!id) return;
    let alive = true;
    const load = () => api.agent(id).then((a) => alive && setDetail(a)).catch(() => {});
    load();
    const t = setInterval(load, 1000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, [id, refreshKey]);

  if (!agent) {
    return (
      <div className="grid gap-1.5 p-3">
        <p className="px-1 pb-1 text-sm text-ink-3">Click a resident on the map — or pick one here.</p>
        {agents.map((a) => {
          const m = moodStyle(a.mood);
          return (
            <button
              key={a.id}
              onClick={() => onSelect(a.id)}
              className="spring-in flex items-center gap-3 rounded-xl bg-surface-2 px-3 py-2 text-left ring-1 ring-line transition hover:-translate-y-0.5 hover:ring-accent/40"
            >
              <span className="h-3 w-3 rounded-full" style={{ background: ROLE_COLOR[a.role] }} />
              <span className="text-sm font-semibold text-ink">{a.name}</span>
              <span className="text-xs text-ink-3">{a.role}</span>
              <span className={`ml-auto rounded-full px-2 py-0.5 text-[10px] font-bold ring-1 ${m.cls}`}>
                {m.emoji} {m.label}
              </span>
            </button>
          );
        })}
      </div>
    );
  }

  const d = detail?.id === agent.id ? detail : null;
  const mind = d?.bdi ?? agent.bdi;
  const names = new Map(agents.map((a) => [a.id, a.name]));
  const trust = Object.entries(mind.beliefs.trust_scores).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 6);
  const rumorText = new Map(rumors.map((r) => [r.id, r.text]));
  const intent = mind.intention;
  const goal = intent ? GOAL_META[intent.goal] : null;
  const perceived = mind.beliefs.perceived_bread_price;
  const gap = perceived / bread.price - 1;
  const m = moodStyle(agent.mood);
  const color = ROLE_COLOR[agent.role];

  return (
    <div key={agent.id} className="spring-in space-y-3 p-3">
      {!compact && <SpectatorBar following={following} onFollow={onFollow} onStep={onStep} />}
      {!compact && onNudge && (agent.id.startsWith("v") || following) && <NudgeBar agentId={agent.id} onNudge={onNudge} />}
      {/* Identity */}
      <div hidden={compact} className="relative overflow-hidden rounded-2xl p-4 ring-1 ring-line" style={{ background: `linear-gradient(135deg, color-mix(in srgb, ${color} 26%, var(--surface-solid)), var(--surface-solid) 70%)` }}>
        <div className="flex items-start gap-3">
          <div className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl text-2xl font-black text-[#11100e] shadow-lg" style={{ background: `linear-gradient(160deg,#fff,${color} 40%)` }}>
            {agent.name[0]}
          </div>
          <div className="min-w-0">
            <h2 className="truncate text-lg font-extrabold text-ink">{agent.name}</h2>
            <p className="text-[12px] font-medium text-ink-2">
              {ROLE_GLYPH[agent.role]} {agent.role} · <i>{agent.personality.temperament}</i> · {agent.personality.traits.join(", ")}
            </p>
            <p className="mt-1 text-[11px] text-ink-3">{agent.personality.bio}</p>
          </div>
        </div>
        <div className="mt-3 grid grid-cols-4 gap-2 text-center">
          {[
            ["Wallet", `${agent.wallet.toFixed(1)}c`],
            ["Doing", agent.activity],
            ["Greed", agent.personality.greed.toFixed(2)],
            ["Pocket", `${d?.inventory.bread ?? "–"}🍞`],
          ].map(([k, v]) => (
            <div key={k} className="rounded-xl bg-surface p-1.5 ring-1 ring-line">
              <div className="text-[9px] font-bold uppercase tracking-wider text-ink-3">{k}</div>
              <div className="truncate text-[13px] font-bold text-ink tabular-nums">{v}</div>
            </div>
          ))}
        </div>
        <div className="mt-2 flex items-center gap-2">
          <span className={`rounded-full px-2 py-0.5 text-[11px] font-bold ring-1 ${m.cls}`}>
            {m.emoji} {m.label}
          </span>
          <div className="flex flex-1 items-center gap-1.5 text-[10px] text-ink-3">
            Hunger
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2">
              <div className={`h-full rounded-full ${agent.hunger > 70 ? "bg-rose-500" : "bg-amber-400"}`} style={{ width: `${agent.hunger}%` }} />
            </div>
            Energy
            <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2">
              <div className={`h-full rounded-full ${agent.energy < 25 ? "bg-rose-500" : "bg-emerald-500"}`} style={{ width: `${agent.energy}%` }} />
            </div>
          </div>
        </div>
      </div>

      {/* Intention */}
      <Section title="Intention · committed plan" accent="bg-accent">
        {intent && goal ? (
          <>
            <div className="flex items-center gap-2">
              <span className={`grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br ${goal.tone} text-lg text-white shadow`}>{goal.icon}</span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2 text-sm font-extrabold text-ink">
                  {goal.label}
                  {intent.source === "cognition" && (
                    <span className="rounded-full bg-accent/15 px-1.5 py-0.5 text-[9px] font-bold text-accent-ink">nudged by cognition</span>
                  )}
                </div>
                <div className="truncate text-[11px] text-ink-2">{intent.reason}</div>
              </div>
              <span className="rounded-lg bg-surface px-2 py-1 font-mono text-[11px] font-bold text-ink ring-1 ring-line" title="Utility of the winning option">
                u={intent.utility.toFixed(2)}
              </span>
            </div>
            <ol className="mt-3 flex flex-wrap items-center gap-1">
              {intent.plan.map((s, i) => {
                const done = i < intent.step || intent.status === "done";
                const cur = i === intent.step && intent.status === "active";
                return (
                  <li key={i} className="flex items-center gap-1">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ring-1 transition ${done ? "bg-emerald-500/15 text-emerald-700 ring-emerald-500/30 dark:text-emerald-300" : cur ? "pulse-soft bg-accent/15 text-accent-ink ring-accent/50" : "bg-surface text-ink-3 ring-line"}`}
                    >
                      {done ? "✓ " : cur ? "▸ " : ""}
                      {STEP_LABEL[s] ?? s}
                    </span>
                    {i < intent.plan.length - 1 && <span className="text-ink-3">›</span>}
                  </li>
                );
              })}
            </ol>
          </>
        ) : (
          <p className="text-xs text-ink-3">Deliberating…</p>
        )}
      </Section>

      {/* Desires */}
      <Section title="Desires · weighted utilities" accent="bg-accent-2">
        <div className="space-y-2.5">
          <Meter label="❤️ Survival" value={mind.desires.survival} grad="from-red-400 via-orange-400 to-red-500" hint="Driven by hunger and fatigue" />
          <Meter label="💰 Wealth" value={mind.desires.wealth} grad="from-amber-300 via-yellow-400 to-amber-500" hint="Greed, poverty and perceived inflation" />
          <Meter label="⭐ Reputation" value={mind.desires.reputation} grad="from-stone-400 via-amber-200 to-stone-500" hint="Temperament + grievances to air" />
        </div>
      </Section>

      {/* Beliefs */}
      <Section title="Beliefs · what they think is true" accent="bg-amber-400">
        <div className="flex items-center justify-between rounded-xl bg-surface px-3 py-2 ring-1 ring-line">
          <span className="text-[12px] text-ink-2">🍞 Believed bread price</span>
          <span className="text-sm font-bold tabular-nums text-ink">
            {perceived.toFixed(2)}c
            <span className={`ml-1.5 text-[10px] font-bold ${Math.abs(gap) < 0.1 ? "text-ink-3" : gap > 0 ? "text-rose-600 dark:text-rose-400" : "text-emerald-600 dark:text-emerald-400"}`}>
              {Math.abs(gap) < 0.1 ? "≈ accurate" : `${gap > 0 ? "+" : ""}${(gap * 100).toFixed(0)}% vs real`}
            </span>
          </span>
        </div>

        <div className="mt-2.5">
          <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-ink-3">Known cheats</div>
          <div className="flex flex-wrap gap-1">
            {mind.beliefs.known_hoarders.length ? (
              mind.beliefs.known_hoarders.map((h) => (
                <button key={h} onClick={() => onSelect(h)} className="pop-in rounded-full bg-rose-500/15 px-2 py-0.5 text-[11px] font-bold text-rose-700 ring-1 ring-rose-500/30 hover:underline dark:text-rose-300">
                  ⚠ {names.get(h) ?? h}
                </button>
              ))
            ) : (
              <span className="text-[11px] text-ink-3">Nobody — yet.</span>
            )}
          </div>
        </div>

        <div className="mt-2.5">
          <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-ink-3">Active rumors</div>
          <div className="flex flex-wrap gap-1">
            {mind.beliefs.active_rumors.length ? (
              mind.beliefs.active_rumors.map((r) => (
                <span key={r} className="pop-in rounded-full bg-fuchsia-900/10 px-2 py-0.5 text-[11px] font-semibold text-fuchsia-900 ring-1 ring-fuchsia-900/20 dark:bg-fuchsia-300/10 dark:text-fuchsia-200">
                  🤫 “{rumorText.get(r) ?? r}”
                </span>
              ))
            ) : (
              <span className="text-[11px] text-ink-3">Hasn&apos;t heard any.</span>
            )}
          </div>
        </div>

        <div className="mt-2.5">
          <div className="mb-1 text-[10px] font-bold uppercase tracking-wider text-ink-3">Trust</div>
          {trust.length === 0 ? (
            <p className="text-[11px] text-ink-3">Hasn&apos;t formed opinions yet.</p>
          ) : (
            <ul className="space-y-1">
              {trust.map(([oid, v]) => (
                <li key={oid} className="grid grid-cols-[1fr_96px_40px] items-center gap-2 text-[12px]">
                  <button className="truncate text-left text-ink-2 hover:underline" onClick={() => onSelect(oid)}>
                    {names.get(oid) ?? oid}
                  </button>
                  {/* Diverging bar around a neutral midpoint */}
                  <div className="relative h-2 rounded-full bg-surface ring-1 ring-line">
                    <span className="absolute left-1/2 top-0 h-full w-px bg-ink-3/50" />
                    <span
                      className={`absolute top-0 h-full rounded-full ${v >= 0 ? "bg-emerald-500" : "bg-rose-500"}`}
                      style={v >= 0 ? { left: "50%", width: `${v * 50}%` } : { right: "50%", width: `${-v * 50}%` }}
                    />
                  </div>
                  <span className={`text-right font-bold tabular-nums ${v >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-rose-600 dark:text-rose-400"}`}>
                    {v >= 0 ? "+" : ""}
                    {v.toFixed(2)}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </Section>

      {/* Memories */}
      <Section title="Recent memories" accent="bg-ink-3">
        {!d || d.memories.length === 0 ? (
          <p className="text-[11px] text-ink-3">No memories yet.</p>
        ) : (
          <ul className="space-y-1.5 border-l-2 border-accent/40 pl-3">
            {[...d.memories].reverse().map((mm, i) => (
              <li key={`${i}-${mm}`} className="text-[11px] leading-snug text-ink-2">
                {mm}
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
  );
}
