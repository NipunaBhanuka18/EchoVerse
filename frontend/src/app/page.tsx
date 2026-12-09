"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Backdrop from "@/components/Backdrop";
import GodModeDock from "@/components/GodModeDock";
import HudBar from "@/components/HudBar";
import RightPanel, { type Tab } from "@/components/RightPanel";
import ScenarioToast from "@/components/ScenarioToast";
import TimelineScrubber from "@/components/TimelineScrubber";
import TownCanvas from "@/components/TownCanvas";
import XRayOverlay from "@/components/XRayOverlay";
import { usePolling } from "@/hooks/usePolling";
import { useScenario } from "@/hooks/useScenario";
import { useTheme } from "@/hooks/useTheme";
import { useTimeTravel } from "@/hooks/useTimeTravel";
import { useWorldStream } from "@/hooks/useWorldStream";
import { api } from "@/lib/api";
import { fmtClock } from "@/lib/theme";
import type { TownMap } from "@/lib/types";

export default function Home() {
  const { world: live, status, motion, effects } = useWorldStream();
  const { theme } = useTheme();
  const travel = useTimeTravel(live?.clock.tick);
  const [map, setMap] = useState<TownMap | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("pulse");

  useEffect(() => {
    if (status !== "live" || map) return;
    api.map().then(setMap).catch(() => {});
  }, [status, map]);

  // While scrubbing, every panel shows the past; the meter stays live (real money is real).
  const past = travel.preview;
  const world = live && past ? { ...past, cognition: live.cognition } : live;

  const selected = useMemo(() => world?.agents.find((a) => a.id === selectedId) ?? null, [world?.agents, selectedId]);
  const tension = live
    ? Math.min(1, live.active_shocks.length * 0.35 + live.boycotts.length * 0.45 + (live.cognition.thinking.length ? 0.1 : 0))
    : 0;

  const select = useCallback((id: string | null) => {
    setSelectedId(id);
    if (id) setTab("inspector");
  }, []);
  const ui = useMemo(() => ({ select, setTab }), [select]);
  const scenario = useScenario(live, travel, ui);

  // X-Ray polls the selected agent's A* + BDI internals (live world only).
  const [xrayOn, setXrayOn] = useState(false);
  const xray = usePolling(() => api.xray(selectedId ?? ""), xrayOn && !!selectedId && !past, 400, selectedId);

  return (
    <main className="relative flex h-screen flex-col overflow-hidden bg-bg text-ink">
      <Backdrop tension={tension} />
      <HudBar world={live} status={status} onScenario={scenario.start} scenarioRunning={scenario.running} />
      <div className="relative z-10 mt-3 grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-[65fr_35fr]">
        <section className="flex min-h-0 flex-col">
          <div className={`glass relative mx-3 mb-2 min-h-0 flex-1 rounded-2xl p-3 lg:mr-0 ${past ? "ring-2 ring-ink/70" : ""}`}>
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
                boycotted={world.boycotts.map((b) => b.merchant_id)}
                frozen={!!past}
                xray={xrayOn && !past ? xray.data : null}
              />
            )}
            {world && !past && (
              <XRayOverlay
                enabled={xrayOn}
                onToggle={() => setXrayOn((v) => !v)}
                agentName={selected?.name ?? null}
                xray={xray.data?.agent_id === selectedId ? xray.data : null}
              />
            )}
            {scenario.toast && <ScenarioToast toast={scenario.toast} />}
            {(world?.active_shocks.length || world?.boycotts.length) ? (
              <div className="pointer-events-none absolute bottom-6 left-6 flex flex-col items-start gap-1.5">
                {world.active_shocks.map((s) => (
                  <span key={s.type} className="pop-in rounded-full bg-ink px-3 py-1 text-xs font-semibold text-bg shadow-lg">
                    <span className="text-accent-3">◆</span> {s.label}
                  </span>
                ))}
                {world.boycotts.map((b) => (
                  <span key={b.merchant_id} className="pop-in rounded-full bg-accent px-3 py-1 text-xs font-bold text-on-accent shadow-lg">
                    ⛔ Boycott: {b.merchant_name} · {Math.max(0, Math.ceil((b.expires_tick - world.clock.tick) / 60))}h left
                  </span>
                ))}
              </div>
            ) : null}
            {past ? (
              <div className="pointer-events-none absolute bottom-6 left-1/2 -translate-x-1/2">
                <span className="glass pop-in inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold text-ink">
                  <span className="text-accent">⟲</span> Viewing the past · {fmtClock(past.clock.day, past.clock.hour, past.clock.minute)}
                  <span className="text-ink-3">· live sim continues</span>
                </span>
              </div>
            ) : (
              live?.paused && (
                <div className="pointer-events-none absolute inset-0 grid place-items-center">
                  <span className="glass pop-in font-display rounded-2xl px-5 py-2.5 text-sm tracking-[0.3em] text-ink">❚❚ PAUSED</span>
                </div>
              )
            )}
          </div>
          {live && (
            <TimelineScrubber
              timeline={travel.timeline}
              liveClock={live.clock}
              previewTick={travel.previewTick}
              previewClock={past?.clock ?? null}
              forking={travel.forking}
              error={travel.error}
              onScrub={travel.scrub}
              onLive={travel.goLive}
              onResume={travel.resume}
            />
          )}
          <GodModeDock selected={selected} activeShocks={live?.active_shocks ?? []} tick={live?.clock.tick ?? 0} />
        </section>
        {world ? (
          <RightPanel
            world={world}
            tab={tab}
            setTab={setTab}
            selected={selected}
            onSelect={select}
            historyTick={past ? travel.previewTick : null}
          />
        ) : (
          <aside className="glass mb-3 mr-3 grid place-items-center rounded-2xl text-sm text-ink-3">
            {status === "offline" ? "Waiting for the backend at NEXT_PUBLIC_API_URL…" : "Connecting to the world stream…"}
          </aside>
        )}
      </div>
    </main>
  );
}
