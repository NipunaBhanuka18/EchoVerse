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
  const tabs: { id: Tab; label: string }[] = [
    { id: "pulse", label: `Town Pulse · ${world.posts.length}` },
    { id: "inspector", label: selected ? `👤 ${selected.name.split(" ")[0]}` : "Agent Inspector" },
    { id: "economy", label: "Economy" },
  ];
  return (
    <aside className="flex min-h-0 flex-col border-l border-white/5 bg-zinc-950/60">
      <nav className="flex gap-1 border-b border-white/5 p-2" role="tablist">
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`flex-1 truncate rounded-lg px-3 py-1.5 text-sm font-medium transition ${tab === t.id ? "bg-zinc-800 text-zinc-50" : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200"}`}
          >
            {t.label}
          </button>
        ))}
      </nav>
      <div className="min-h-0 flex-1 overflow-y-auto">
        {tab === "pulse" && <TownPulseFeed posts={world.posts} onSelect={onSelect} />}
        {tab === "inspector" && (
          <AgentInspector agent={selected} agents={world.agents} rumors={world.rumors} onSelect={onSelect} />
        )}
        {tab === "economy" && <EconomyChart history={world.history} market={world.market} />}
      </div>
    </aside>
  );
}
