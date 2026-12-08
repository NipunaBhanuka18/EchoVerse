"use client";

import AgentInspector from "./AgentInspector";
import EconomyChart from "./EconomyChart";
import TownPulseFeed from "./TownPulseFeed";
import type { AgentState, WorldSnapshot } from "@/lib/types";

export type Tab = "pulse" | "inspector" | "economy";

interface Props {
  world: WorldSnapshot;
  tab: Tab;
  setTab: (t: Tab) => void;
  selected: AgentState | null;
  onSelect: (id: string) => void;
}

export default function RightPanel({ world, tab, setTab, selected, onSelect }: Props) {
  const thinking = world.cognition.thinking.length;
  const tabs: { id: Tab; label: string; badge?: string }[] = [
    { id: "pulse", label: "Town Pulse", badge: thinking ? "✦" : undefined },
    { id: "inspector", label: selected ? selected.name.split(" ")[0] : "Inspector" },
    { id: "economy", label: "Economy" },
  ];
  return (
    <aside className="glass relative z-10 mb-3 mr-3 flex min-h-0 flex-col overflow-hidden rounded-2xl">
      <nav className="relative m-2 grid grid-cols-3 gap-1 rounded-xl bg-surface-2 p-1 ring-1 ring-line" role="tablist">
        {/* Sliding highlight */}
        <span
          aria-hidden
          className="absolute inset-y-1 left-1 rounded-lg bg-gradient-to-r from-cyan-500 to-violet-500 shadow-md shadow-violet-500/25 transition-transform duration-500 [transition-timing-function:cubic-bezier(.34,1.56,.64,1)]"
          style={{ width: "calc((100% - 0.5rem - 0.5rem) / 3)", transform: `translateX(calc(${tabs.findIndex((t) => t.id === tab)} * (100% + 0.25rem)))` }}
        />
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`relative z-10 truncate rounded-lg px-3 py-1.5 text-[13px] font-bold transition-colors ${tab === t.id ? "text-white" : "text-ink-2 hover:text-ink"}`}
          >
            {t.id === "inspector" && selected ? "👤 " : ""}
            {t.label}
            {t.badge && <span className="pulse-soft ml-1 text-violet-400">{t.badge}</span>}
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
          />
        )}
        {tab === "economy" && <EconomyChart history={world.history} market={world.market} trades={world.trades} />}
      </div>
    </aside>
  );
}
