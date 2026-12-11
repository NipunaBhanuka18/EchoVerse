"use client";

import AgentInspector from "./AgentInspector";
import EconomyChart from "./EconomyChart";
import TownPulseFeed from "./TownPulseFeed";
import TrustGraph from "./TrustGraph";
import { usePolling } from "@/hooks/usePolling";
import { api } from "@/lib/api";
import type { AgentState, NudgeAction, WorldSnapshot } from "@/lib/types";

export type Tab = "pulse" | "inspector" | "economy" | "network";

interface Props {
  world: WorldSnapshot;
  tab: Tab;
  setTab: (t: Tab) => void;
  selected: AgentState | null;
  onSelect: (id: string) => void;
  /** Checkpoint tick being viewed in time travel (null = live). */
  historyTick: number | null;
  following: boolean;
  onFollow: () => void;
  onStep: (dir: -1 | 1) => void;
  onNudge: (id: string, action: NudgeAction) => Promise<void>;
  refreshKey: number;
}

export default function RightPanel({ world, tab, setTab, selected, onSelect, historyTick, following, onFollow, onStep, onNudge, refreshKey }: Props) {
  const thinking = world.cognition.thinking.length;
  // While scrubbing, the graph is the one from that checkpoint (static → poll slowly).
  const network = usePolling(() => api.network(historyTick), tab === "network", historyTick === null ? 2000 : 60000, historyTick);
  const tabs: { id: Tab; label: string; badge?: string }[] = [
    { id: "pulse", label: "Town Pulse", badge: thinking ? "✦" : undefined },
    { id: "inspector", label: selected ? selected.name.split(" ")[0] : "Inspector" },
    { id: "economy", label: "Economy" },
    { id: "network", label: "Network", badge: world.boycotts.length ? "⛔" : undefined },
  ];
  const active = tabs.findIndex((t) => t.id === tab);
  return (
    <aside className="glass relative z-10 mb-3 mr-3 flex min-h-0 flex-col overflow-hidden rounded-2xl">
      <nav className="relative m-2 grid grid-cols-4 gap-1 rounded-xl bg-surface-2 p-1 ring-1 ring-line" role="tablist">
        {/* Sliding highlight */}
        <span
          aria-hidden
          className="absolute inset-y-1 left-1 rounded-lg bg-ink shadow-md transition-transform duration-500 [transition-timing-function:cubic-bezier(.34,1.56,.64,1)]"
          style={{ width: "calc((100% - 0.5rem - 0.75rem) / 4)", transform: `translateX(calc(${active} * (100% + 0.25rem)))` }}
        />
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`relative z-10 truncate rounded-lg px-2 py-1.5 text-[12.5px] font-semibold transition-colors ${tab === t.id ? "text-bg" : "text-ink-2 hover:text-ink"}`}
          >
            {t.id === "inspector" && selected ? "◉ " : ""}
            {t.label}
            {t.badge && <span className={`pulse-soft ml-1 ${tab === t.id ? "text-bg" : "text-accent-ink"}`}>{t.badge}</span>}
          </button>
        ))}
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {tab === "pulse" && (
          <TownPulseFeed
            posts={world.posts}
            conversations={world.conversations}
            trades={world.trades}
            agents={world.agents}
            thinking={world.cognition.thinking}
            onSelect={onSelect}
          />
        )}
        {tab === "inspector" && (
          <AgentInspector
            agent={selected}
            agents={world.agents}
            rumors={world.rumors}
            bread={{ price: world.market.prices.bread, base: world.market.base_prices.bread }}
            onSelect={onSelect}
            following={following}
            onFollow={onFollow}
            onStep={onStep}
            onNudge={historyTick === null ? onNudge : undefined}
            refreshKey={refreshKey}
          />
        )}
        {tab === "economy" && <EconomyChart history={world.history} market={world.market} trades={world.trades} />}
        {tab === "network" && (
          <TrustGraph network={network.data} error={network.error} selectedId={selected?.id ?? null} onSelect={onSelect} />
        )}
      </div>
    </aside>
  );
}
