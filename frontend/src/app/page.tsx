"use client";

import { useEffect, useMemo, useState } from "react";
import Backdrop from "@/components/Backdrop";
import GodModeDock from "@/components/GodModeDock";
import HudBar from "@/components/HudBar";
import RightPanel, { type Tab } from "@/components/RightPanel";
import TownCanvas from "@/components/TownCanvas";
import { useTheme } from "@/hooks/useTheme";
import { useWorldStream } from "@/hooks/useWorldStream";
import { api } from "@/lib/api";
import type { TownMap } from "@/lib/types";

export default function Home() {
  const { world, status, motion, effects } = useWorldStream();
  const { theme } = useTheme();
  const [map, setMap] = useState<TownMap | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("pulse");

  useEffect(() => {
    if (status !== "live" || map) return;
    api.map().then(setMap).catch(() => {});
  }, [status, map]);

  const selected = useMemo(() => world?.agents.find((a) => a.id === selectedId) ?? null, [world?.agents, selectedId]);

  const select = (id: string | null) => {
    setSelectedId(id);
    if (id) setTab("inspector");
  };

  return (
    <main className="relative flex h-screen flex-col overflow-hidden bg-bg text-ink">
      <Backdrop />
      <HudBar world={world} status={status} />
      <div className="relative z-10 mt-3 grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-[65fr_35fr]">
        <section className="flex min-h-0 flex-col">
          <div className="glass relative mx-3 mb-3 min-h-0 flex-1 rounded-2xl p-3 lg:mr-0">
            {world && (
              <TownCanvas
                map={map}
                agents={world.agents}
                bubbles={world.bubbles}
                motion={motion}
                effects={effects}
                selectedId={selectedId}
                onSelect={select}
                paused={world.paused}
                hour={world.clock.hour + world.clock.minute / 60}
                theme={theme}
              />
            )}
            {world?.active_shocks.length ? (
              <div className="pointer-events-none absolute bottom-6 left-6 flex flex-col gap-1.5">
                {world.active_shocks.map((s) => (
                  <span
                    key={s.type}
                    className="pop-in rounded-full bg-gradient-to-r from-amber-400 to-rose-500 px-3 py-1 text-xs font-bold text-white shadow-lg shadow-rose-500/30"
                  >
                    ⚡ {s.label}
                  </span>
                ))}
              </div>
            ) : null}
            {world?.paused && (
              <div className="pointer-events-none absolute inset-0 grid place-items-center">
                <span className="glass pop-in rounded-2xl px-5 py-2.5 text-sm font-black tracking-[0.3em] text-ink">❚❚ PAUSED</span>
              </div>
            )}
          </div>
          <GodModeDock selected={selected} activeShocks={world?.active_shocks ?? []} tick={world?.clock.tick ?? 0} />
        </section>
        {world ? (
          <RightPanel world={world} tab={tab} setTab={setTab} selected={selected} onSelect={select} />
        ) : (
          <aside className="glass mb-3 mr-3 grid place-items-center rounded-2xl text-sm text-ink-3">
            {status === "offline" ? "Waiting for the backend at NEXT_PUBLIC_API_URL…" : "Connecting to the world stream…"}
          </aside>
        )}
      </div>
    </main>
  );
}
