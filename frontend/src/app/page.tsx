"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Backdrop from "@/components/Backdrop";
import GazetteBanner from "@/components/GazetteBanner";
import GodModeDock from "@/components/GodModeDock";
import HudBar from "@/components/HudBar";
import MobileShell from "@/components/MobileShell";
import RightPanel, { type Tab } from "@/components/RightPanel";
import ScenarioToast from "@/components/ScenarioToast";
import StoryToasts from "@/components/StoryToasts";
import TimelineScrubber from "@/components/TimelineScrubber";
import TownCanvas from "@/components/TownCanvas";
import WelcomeModal, { RESIDENT_KEY, WELCOME_KEY } from "@/components/WelcomeModal";
import XRayOverlay from "@/components/XRayOverlay";
import { useGazette } from "@/hooks/useGazette";
import { useIsMobile } from "@/hooks/useIsMobile";
import { usePolling } from "@/hooks/usePolling";
import { useScenario } from "@/hooks/useScenario";
import { useSoundCues } from "@/hooks/useSoundCues";
import { useStory } from "@/hooks/useStory";
import { useTheme } from "@/hooks/useTheme";
import { useTimeTravel } from "@/hooks/useTimeTravel";
import { useWorldStream } from "@/hooks/useWorldStream";
import { api, errorDetail } from "@/lib/api";
import { coinShower, uiClick, whisperWhoosh } from "@/lib/soundEngine";
import { fmtClock } from "@/lib/theme";
import type { NudgeAction, TownMap } from "@/lib/types";

export default function Home() {
  const { world: live, status, motion, effects, patchAgent } = useWorldStream();
  const { theme } = useTheme();
  const travel = useTimeTravel(live?.clock.tick);
  const [map, setMap] = useState<TownMap | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("pulse");

  useEffect(() => {
    if (map) return;
    api.map().then(setMap).catch(() => {});
  }, [status, map]);

  // While scrubbing, every panel shows the past; the meter stays live (real money is real).
  const past = travel.preview;
  const world = live && past ? { ...past, cognition: live.cognition } : live;

  const selected = useMemo(() => world?.agents.find((a) => a.id === selectedId) ?? null, [world?.agents, selectedId]);
  const tension = live
    ? Math.min(1, live.active_shocks.length * 0.35 + live.boycotts.length * 0.45 + (live.cognition.thinking.length ? 0.1 : 0))
    : 0;

  const [follow, setFollow] = useState(false);
  const select = useCallback((id: string | null) => {
    setSelectedId(id);
    if (id) setTab("inspector");
    else setFollow(false);
  }, []);
  // Visitor-initiated selection (map, lists, graph) gets a soft click; scenario choreography stays silent.
  const pick = useCallback(
    (id: string | null) => {
      if (id) uiClick();
      select(id);
    },
    [select],
  );
  // Spectator mode: Prev / Next cycle through residents (and keep following if locked).
  const ids = useMemo(() => (live?.agents ?? []).map((a) => a.id).sort(), [live?.agents]);
  const step = useCallback(
    (dir: -1 | 1) => {
      if (!ids.length) return;
      const i = selectedId ? ids.indexOf(selectedId) : -1;
      pick(ids[(i + dir + ids.length) % ids.length]);
    },
    [ids, selectedId, pick],
  );
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFollow(false);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
  // The visitor's own resident (this tab session): their story streams in as toasts.
  const [residentId, setResidentId] = useState<string | null>(null);
  useEffect(() => {
    try {
      setResidentId(sessionStorage.getItem(RESIDENT_KEY));
    } catch {
      /* storage blocked */
    }
  }, []);
  const story = useStory(live, residentId);

  // First visit this session: resolve before showing the dashboard so it never flashes at full opacity pre-hydration.
  const [welcome, setWelcome] = useState<"pending" | "open" | "closed">("pending");
  useEffect(() => {
    try {
      setWelcome(sessionStorage.getItem(WELCOME_KEY) ? "closed" : "open");
    } catch {
      setWelcome("open"); // storage blocked: still greet the visitor
    }
  }, []);
  const closeWelcome = useCallback(() => {
    try {
      sessionStorage.setItem(WELCOME_KEY, "1");
    } catch {
      /* storage blocked: the overlay simply returns on refresh */
    }
    setWelcome("closed");
  }, []);
  // The newcomer is spotlighted while the logo reveal is still playing over the town.
  const { goLive } = travel;
  const spotlight = useCallback(
    (id: string) => {
      goLive();
      select(id);
      setFollow(true);
      setResidentId(id);
      try {
        sessionStorage.setItem(RESIDENT_KEY, id);
      } catch {
        /* storage blocked: the story feed lasts until refresh */
      }
    },
    [goLive, select],
  );

  const { push } = story;
  const [inspectorRefresh, setInspectorRefresh] = useState(0);
  const nudge = useCallback(
    async (id: string, action: NudgeAction) => {
      uiClick();
      try {
        const ack = await api.nudge(id, action);
        if (ack.applied) {
          if (action === "stimulus") coinShower();
          else if (action === "rumor") whisperWhoosh();
        }
        // Show the re-decided intention / new wallet at once, then re-fetch the full detail.
        patchAgent(ack.agent);
        setInspectorRefresh((n) => n + 1);
        // The story feed already narrates your own resident's whisper (from the rumor hop).
        if (!(ack.applied && action === "rumor" && id === residentId)) push(ack.message, ack.applied ? "good" : "info");
      } catch (e) {
        push(errorDetail(e), "bad");
      }
    },
    [push, residentId, patchAgent],
  );

  const gazette = useGazette(live);
  const { onBubble } = useSoundCues(past ? null : live, {
    residentId,
    focusId: selectedId,
    headline: past ? null : gazette.headline,
  });
  // Gazette "Inspect": spotlight the story's resident (or open the panel the story is about).
  const inspectHeadline = useCallback(() => {
    const h = gazette.headline;
    if (!h) return;
    if (h.subject_id) {
      select(h.subject_id);
      setFollow(true);
    }
    gazette.dismiss();
    return h;
  }, [gazette, select]);
  const ui = useMemo(() => ({ select, setTab }), [select]);
  const scenario = useScenario(live, travel, ui);

  // X-Ray polls the selected agent's A* + BDI internals (live world only).
  const [xrayOn, setXrayOn] = useState(false);
  const xray = usePolling(() => api.xray(selectedId ?? ""), xrayOn && !!selectedId && !past, 400, selectedId);

  const overlay = welcome === "open" ? <WelcomeModal onSpawned={spotlight} onClose={closeWelcome} /> : null;

  // < 768px: the app-like mobile shell (same state, different layout); desktop below is unchanged.
  const mobile = useIsMobile();
  if (welcome === "pending") {
    return <main className="h-screen w-screen overflow-hidden bg-bg" aria-busy="true" />;
  }
  if (mobile) {
    return (
      <MobileShell
        live={live}
        world={world}
        status={status}
        map={map}
        motion={motion}
        effects={effects}
        theme={theme}
        selected={selected}
        selectedId={selectedId}
        onSelect={pick}
        following={follow}
        setFollow={setFollow}
        xrayOn={xrayOn}
        onToggleXray={() => setXrayOn((v) => !v)}
        xray={xray.data?.agent_id === selectedId ? xray.data : null}
        travel={travel}
        scenario={scenario}
        gazette={gazette}
        onInspectHeadline={inspectHeadline}
        inspectorRefresh={inspectorRefresh}
        toasts={story.toasts}
        onNudge={nudge}
        residentId={residentId}
        tension={tension}
        overlay={overlay}
        onBubble={onBubble}
      />
    );
  }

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
                onSelect={pick}
                paused={world.paused}
                hour={world.clock.hour + world.clock.minute / 60}
                theme={theme}
                boycotted={world.boycotts.map((b) => b.merchant_id)}
                frozen={!!past}
                xray={xrayOn && !past ? xray.data : null}
                followId={follow && !past ? selectedId : null}
                onBubble={onBubble}
              />
            )}
            {gazette.headline && !past && (
              <GazetteBanner
                headline={gazette.headline}
                onDismiss={gazette.dismiss}
                onInspect={() => {
                  const h = inspectHeadline();
                  if (h) setTab(h.subject_id ? "inspector" : h.kind === "inflation" ? "economy" : "network");
                }}
              />
            )}
            {world && !past && (
              <XRayOverlay
                enabled={xrayOn}
                onToggle={() => setXrayOn((v) => !v)}
                agentName={selected?.name ?? null}
                xray={xray.data?.agent_id === selectedId ? xray.data : null}
                pushed={!!gazette.headline}
              />
            )}
            {scenario.toast && <ScenarioToast toast={scenario.toast} pushed={!!gazette.headline && !past} />}
            {world && (
              <div className="pointer-events-none absolute bottom-6 left-6 flex flex-col items-start gap-1.5">
                <StoryToasts toasts={past ? [] : story.toasts} />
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
            )}
            {past ? (
              <div className="pointer-events-none absolute bottom-6 left-1/2 -translate-x-1/2">
                <span className="glass pop-in inline-flex items-center gap-2 rounded-full px-4 py-1.5 text-xs font-semibold text-ink">
                  <span className="text-accent-ink">⟲</span> Viewing the past · {fmtClock(past.clock.day, past.clock.hour, past.clock.minute)}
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
          <GodModeDock
            selected={selected}
            activeShocks={live?.active_shocks ?? []}
            tick={live?.clock.tick ?? 0}
            market={live?.market ?? null}
          />
        </section>
        {world ? (
          <RightPanel
            world={world}
            tab={tab}
            setTab={setTab}
            selected={selected}
            onSelect={pick}
            historyTick={past ? travel.previewTick : null}
            following={follow && !!selectedId}
            onFollow={() => setFollow((f) => !f)}
            onStep={step}
            onNudge={nudge}
            refreshKey={inspectorRefresh}
          />
        ) : (
          <aside className="glass mb-3 mr-3 grid place-items-center rounded-2xl text-sm text-ink-3">
            {status === "offline" ? "Waiting for the backend at NEXT_PUBLIC_API_URL…" : "Connecting to the world stream…"}
          </aside>
        )}
      </div>
      {overlay}
    </main>
  );
}
