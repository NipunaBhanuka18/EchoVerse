"use client";

import { useEffect, useMemo, useState } from "react";
import GodModeDock from "@/components/GodModeDock";
import HudBar from "@/components/HudBar";
import RightPanel, { type Tab } from "@/components/RightPanel";
import TownCanvas from "@/components/TownCanvas";
import { useWorldStream } from "@/hooks/useWorldStream";
import { api } from "@/lib/api";
import type { TownMap } from "@/lib/types";

export default function Home() {
  const { world, status, motion } = useWorldStream();
  const [map, setMap] = useState<TownMap | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("pulse");

  useEffect(() => {
    if (status !== "live" || map) return;
    api.map().then(setMap).catch(() => {});
  }, [status, map]);

  const selected = useMemo(
    () => world?.agents.find((a) => a.id === selectedId) ?? null,
    [world?.agents, selectedId],
  );

  const select = (id: string | null) => {
    setSelectedId(id);
    if (id) setTab("inspector");
  };

  return (
    <main className="flex h-screen flex-col overflow-hidden">
      <HudBar world={world} status={status} />
      <div className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[65fr_35fr]">
        <section className="flex min-h-0 flex-col">
          <div className="relative min-h-0 flex-1 p-4">
            {world && (
              <TownCanvas
                map={map}
                agents={world.agents}
                bubbles={world.bubbles}
                motion={motion}
                selectedId={selectedId}
                onSelect={select}
                paused={world.paused}
                hour={world.clock.hour + world.clock.minute / 60}
              />
            )}
            {world?.active_shocks.length ? (
              <div className="pointer-events-none absolute left-6 top-6 flex flex-col gap-1">
                {world.active_shocks.map((s) => (
                  <span key={s.type} className="rounded-md bg-amber-500/15 px-2 py-1 text-xs font-medium text-amber-200 ring-1 ring-amber-400/30 backdrop-blur">
                    ⚡ {s.label}
                  </span>
                ))}
              </div>
            ) : null}
            {world?.paused && (
              <div className="pointer-events-none absolute inset-0 grid place-items-center">
                <span className="rounded-xl bg-black/60 px-4 py-2 text-sm font-semibold tracking-widest text-zinc-200">PAUSED</span>
              </div>
            )}
          </div>
          <GodModeDock selected={selected} activeShocks={world?.active_shocks ?? []} tick={world?.clock.tick ?? 0} />
        </section>
        {world ? (
          <RightPanel world={world} tab={tab} setTab={setTab} selected={selected} onSelect={select} />
        ) : (
          <aside className="grid place-items-center border-l border-white/5 text-sm text-zinc-500">
            {status === "offline" ? "Waiting for the backend at NEXT_PUBLIC_API_URL…" : "Connecting to the world stream…"}
          </aside>
        )}
      </div>
    </main>
  );
}
