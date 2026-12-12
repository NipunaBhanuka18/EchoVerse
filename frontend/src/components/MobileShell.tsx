"use client";

import { useCallback, useEffect, useState, type ReactNode, type RefObject } from "react";
import AgentInspector, { NudgeBar } from "./AgentInspector";
import Backdrop from "./Backdrop";
import EconomyChart from "./EconomyChart";
import GodModeDock from "./GodModeDock";
import { SCENARIOS, SPEEDS } from "./HudBar";
import ScenarioToast from "./ScenarioToast";
import StoryToasts from "./StoryToasts";
import TelemetryPopover from "./TelemetryPopover";
import SoundToggle from "./SoundToggle";
import ThemeToggle from "./ThemeToggle";
import TimelineScrubber from "./TimelineScrubber";
import TownCanvas from "./TownCanvas";
import TownPulseFeed from "./TownPulseFeed";
import TrustGraph from "./TrustGraph";
import type { useGazette } from "@/hooks/useGazette";
import { usePolling } from "@/hooks/usePolling";
import type { useScenario } from "@/hooks/useScenario";
import type { StoryToast } from "@/hooks/useStory";
import type { Theme } from "@/hooks/useTheme";
import type { useTimeTravel } from "@/hooks/useTimeTravel";
import type { ConnectionState, MotionFrames } from "@/hooks/useWorldStream";
import { api } from "@/lib/api";
import { exportTownSnapshot } from "@/lib/snapshot";
import { GOAL_META, ROLE_COLOR, ROLE_GLYPH, STEP_LABEL, fmtClock } from "@/lib/theme";
import type { AgentState, Effect, Headline, NudgeAction, TownMap, WorldSnapshot, XRayView } from "@/lib/types";

export type MobileTab = "inspector" | "feed" | "network" | "sandbox";

interface Props {
  live: WorldSnapshot | null;
  /** What the panels show: the live world, or a checkpoint while time-travelling. */
  world: WorldSnapshot | null;
  status: ConnectionState;
  map: TownMap | null;
  motion: RefObject<MotionFrames>;
  effects: RefObject<Effect[]>;
  theme: Theme;
  selected: AgentState | null;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  following: boolean;
  setFollow: (on: boolean) => void;
  xrayOn: boolean;
  onToggleXray: () => void;
  xray: XRayView | null;
  travel: ReturnType<typeof useTimeTravel>;
  scenario: ReturnType<typeof useScenario>;
  gazette: ReturnType<typeof useGazette>;
  /** Spotlights + follows the headline's resident and dismisses it; returns the headline. */
  onInspectHeadline: () => Headline | undefined;
  inspectorRefresh: number;
  toasts: StoryToast[];
  onNudge: (id: string, action: NudgeAction) => Promise<void>;
  residentId: string | null;
  tension: number;
  /** The welcome overlay (shared with desktop). */
  overlay: ReactNode;
  /** A speech bubble appeared on the map (voice blips). */
  onBubble?: (agentId: string, text: string) => void;
}

const TABS: { id: MobileTab; label: string }[] = [
  { id: "inspector", label: "Inspector" },
  { id: "feed", label: "Feed" },
  { id: "network", label: "Network" },
  { id: "sandbox", label: "Sandbox" },
];

const pill = "pointer-events-auto glass inline-flex h-9 items-center gap-1.5 rounded-full px-3 text-[12px] font-bold text-ink shadow-md transition active:scale-95";

/**
 * The < 768px app shell: one-row HUD, map in the upper 46dvh with thumb pills, and a
 * tabbed workspace filling the rest. The page never scrolls; only the active tab does.
 * Selecting a resident anywhere jumps to the Inspector so their spotlight is on screen.
 */
export default function MobileShell(p: Props) {
  const { live, world, selected, selectedId, travel } = p;
  const past = travel.preview;
  const [tab, setTab] = useState<MobileTab>("inspector");
  const [menu, setMenu] = useState(false);
  const [travelOpen, setTravelOpen] = useState(false);

  // Critical UX rule: any selection (map tap, feed, gazette, spawn) brings up the Inspector.
  useEffect(() => {
    if (selectedId) setTab("inspector");
  }, [selectedId]);
  const select = useCallback(
    (id: string | null) => {
      p.onSelect(id);
      if (id) setTab("inspector"); // also when re-tapping the already-selected resident
    },
    [p],
  );

  const network = usePolling(() => api.network(past ? travel.previewTick : null), tab === "network", past ? 60000 : 2000, past ? travel.previewTick : null);
  const own = p.residentId && live?.agents.some((a) => a.id === p.residentId) ? p.residentId : null;

  return (
    <main className="relative flex h-dvh flex-col overflow-hidden bg-bg text-ink">
      <Backdrop tension={p.tension} />
      <MobileHud world={live} status={p.status} menuOpen={menu} onMenu={() => setMenu((m) => !m)} />

      {/* ── Map: upper 46dvh ── */}
      <div className={`relative z-10 h-[46dvh] w-full shrink-0 px-2 pt-2 ${past ? "[&_canvas]:ring-2 [&_canvas]:ring-ink/70" : ""}`}>
        {world && (
          <TownCanvas
            map={p.map}
            agents={world.agents}
            bubbles={world.bubbles}
            motion={p.motion}
            effects={p.effects}
            selectedId={selectedId}
            onSelect={select}
            paused={world.paused}
            hour={world.clock.hour + world.clock.minute / 60}
            theme={p.theme}
            boycotted={world.boycotts.map((b) => b.merchant_id)}
            frozen={!!past}
            xray={p.xrayOn && !past ? p.xray : null}
            followId={p.following && !past ? selectedId : null}
            onBubble={p.onBubble}
          />
        )}

        {/* top-left: clock + world status */}
        {world && (
          <div className="pointer-events-none absolute left-3 top-3 flex max-w-[55%] flex-col items-start gap-1">
            <span className="glass rounded-full px-2.5 py-1 font-mono text-[11px] font-semibold tabular-nums text-ink">
              {past && <span className="text-accent-ink">⟲ </span>}
              {fmtClock(world.clock.day, world.clock.hour, world.clock.minute)}
            </span>
            {world.active_shocks.map((s) => (
              <span key={s.type} className="pop-in max-w-full truncate rounded-full bg-ink px-2.5 py-0.5 text-[10px] font-semibold text-bg">
                <span className="text-accent-3">◆</span> {s.label}
              </span>
            ))}
            {world.boycotts.map((b) => (
              <span key={b.merchant_id} className="pop-in max-w-full truncate rounded-full bg-accent px-2.5 py-0.5 text-[10px] font-bold text-on-accent">
                ⛔ {b.merchant_name.split(" ")[0]} · {Math.max(0, Math.ceil((b.expires_tick - world.clock.tick) / 60))}h
              </span>
            ))}
          </div>
        )}

        {/* top-right: Follow Spotlight */}
        {world && !past && (
          <button
            onClick={() => {
              if (selectedId) p.setFollow(!p.following);
              else if (own) {
                select(own);
                p.setFollow(true);
              }
            }}
            disabled={!selectedId && !own}
            aria-pressed={p.following && !!selectedId}
            className={`${pill} absolute right-3 top-3 disabled:opacity-50 ${p.following && selectedId ? "!bg-accent !text-on-accent" : ""}`}
          >
            {p.following && selectedId ? "◉ Following" : "◎ Follow"}
          </button>
        )}

        {/* bottom-right: X-Ray */}
        {world && !past && (
          <button onClick={p.onToggleXray} aria-pressed={p.xrayOn} className={`${pill} absolute bottom-3 right-3 ${p.xrayOn ? "!bg-accent !text-on-accent" : ""}`}>
            <span aria-hidden>⌖</span> X-Ray
          </button>
        )}

        {/* bottom-left (kept clear for them): "Your Resident's Story" */}
        <div className="pointer-events-none absolute bottom-3 left-3 right-28">
          <StoryToasts toasts={past ? [] : p.toasts} narrow />
        </div>

        {/* Gazette: compact breaking-news strip (above every map pill) */}
        {p.gazette.headline && !past && (
          <div role="alert" className="pop-in absolute inset-x-3 top-14 z-30 rounded-xl border border-line bg-surface-solid p-2.5 shadow-[var(--shadow)]">
            <div className="eyebrow !text-[9px]">The EchoVerse Gazette · breaking</div>
            <p className="font-display mt-0.5 line-clamp-2 text-[14px] font-bold uppercase leading-tight text-ink">{p.gazette.headline.headline}</p>
            <div className="mt-1.5 flex justify-end gap-1.5">
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  p.gazette.dismiss();
                }}
                className="min-h-9 rounded-lg bg-surface-2 px-3 text-[12px] font-bold text-ink ring-1 ring-line active:scale-95"
              >
                Dismiss
              </button>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  const h = p.onInspectHeadline(); // selects + follows the subject, dismisses the banner
                  if (h) setTab(h.subject_id ? "inspector" : h.kind === "inflation" ? "sandbox" : "network");
                }}
                className="min-h-9 rounded-lg bg-ink px-3 text-[12px] font-bold text-bg active:scale-95"
              >
                Inspect →
              </button>
            </div>
          </div>
        )}

        {past ? (
          <button
            onClick={travel.goLive}
            className="pop-in glass absolute bottom-14 left-1/2 -translate-x-1/2 rounded-full px-3 py-1.5 text-[11px] font-semibold text-ink"
          >
            <span className="text-accent-ink">⟲</span> Viewing the past · <u>back to live</u>
          </button>
        ) : (
          live?.paused && (
            <div className="pointer-events-none absolute inset-0 grid place-items-center">
              <span className="glass pop-in font-display rounded-2xl px-4 py-2 text-xs tracking-[0.3em] text-ink">❚❚ PAUSED</span>
            </div>
          )
        )}
      </div>

      {/* ── Workspace: the rest of the screen ── */}
      <section className="glass relative z-10 mx-2 mb-2 mt-2 flex min-h-0 flex-1 flex-col overflow-hidden rounded-2xl">
        <nav role="tablist" aria-label="Workspace" className="m-1.5 grid shrink-0 grid-cols-4 gap-1 rounded-xl bg-surface-2 p-1 ring-1 ring-line">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={`truncate rounded-lg px-1 py-2 text-[12px] font-semibold transition-colors ${tab === t.id ? "bg-ink text-bg shadow-md" : "text-ink-2"}`}
            >
              {t.id === "inspector" && selected ? `◉ ${selected.name.split(" ")[0]}` : t.label}
            </button>
          ))}
        </nav>

        <div role="tabpanel" className="min-h-0 flex-1 overflow-y-auto overscroll-contain">
          {!world ? (
            <p className="p-6 text-center text-sm text-ink-3">
              {p.status === "offline" ? "Waiting for the backend…" : "Connecting to the world stream…"}
            </p>
          ) : tab === "inspector" ? (
            selected ? (
              <div className="space-y-2 p-2">
                <Spotlight agent={selected} bread={world.market.prices.bread} mine={selected.id === p.residentId} />
                {!past && <NudgeBar agentId={selected.id} onNudge={p.onNudge} />}
                <AgentInspector
                  compact
                  agent={selected}
                  agents={world.agents}
                  rumors={world.rumors}
                  bread={{ price: world.market.prices.bread, base: world.market.base_prices.bread }}
                  onSelect={select}
                  following={p.following}
                  onFollow={() => p.setFollow(!p.following)}
                  onStep={() => {}}
                  refreshKey={p.inspectorRefresh}
                />
              </div>
            ) : (
              <AgentInspector
                agent={null}
                agents={world.agents}
                rumors={world.rumors}
                bread={{ price: world.market.prices.bread, base: world.market.base_prices.bread }}
                onSelect={select}
                following={false}
                onFollow={() => {}}
                onStep={() => {}}
              />
            )
          ) : tab === "feed" ? (
            <TownPulseFeed
              posts={world.posts}
              conversations={world.conversations}
              trades={world.trades}
              agents={world.agents}
              thinking={world.cognition.thinking}
              onSelect={select}
            />
          ) : tab === "network" ? (
            <TrustGraph network={network.data} error={network.error} selectedId={selectedId} onSelect={select} />
          ) : (
            <div className="pb-2">
              {past ? (
                <p className="px-3 pt-3 text-[12px] text-ink-3">God Mode acts on the live town. Go back to live to use it.</p>
              ) : (
                <GodModeDock
                  variant="panel"
                  selected={selected}
                  activeShocks={live?.active_shocks ?? []}
                  tick={live?.clock.tick ?? 0}
                  market={live?.market ?? null}
                />
              )}
              <div className="px-2">
                <EconomyChart history={world.history} market={world.market} trades={world.trades} />
              </div>
            </div>
          )}
        </div>

        {p.scenario.toast && <ScenarioToast toast={p.scenario.toast} placement="inset-x-2 bottom-2" />}
      </section>

      {/* ⋯ drawer: secondary actions */}
      {menu && (
        <MoreMenu
          world={live}
          onClose={() => setMenu(false)}
          onTimeTravel={() => {
            setMenu(false);
            setTravelOpen(true);
          }}
          onScenario={(n) => {
            setMenu(false);
            p.scenario.start(n);
          }}
          scenarioRunning={p.scenario.running}
        />
      )}

      {/* Time-travel bottom sheet */}
      {travelOpen && live && (
        <div className="popover-in fixed inset-x-0 bottom-0 z-40 pb-1" style={{ transformOrigin: "bottom center" }}>
          <div className="mx-3 mb-1 flex items-center justify-between">
            <span className="glass rounded-full px-3 py-1 text-[11px] font-bold text-ink">⟲ Time travel</span>
            <button onClick={() => setTravelOpen(false)} className={pill.replace("pointer-events-auto ", "")}>
              Close
            </button>
          </div>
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
        </div>
      )}

      {p.overlay}
    </main>
  );
}

/** Mobile Inspector headline: who, what they're doing, and the numbers that matter. */
function Spotlight({ agent, bread, mine }: { agent: AgentState; bread: number; mine: boolean }) {
  const intent = agent.bdi.intention;
  const goal = intent ? GOAL_META[intent.goal] : null;
  const step = intent && intent.status === "active" ? intent.plan[intent.step] : null;
  const color = ROLE_COLOR[agent.role];
  return (
    <div
      className="rounded-2xl p-3 ring-1 ring-line"
      style={{ background: `linear-gradient(135deg, color-mix(in srgb, ${color} 24%, var(--surface-solid)), var(--surface-solid) 72%)` }}
    >
      <div className="flex items-center gap-2.5">
        <div className="grid h-10 w-10 shrink-0 place-items-center rounded-xl text-lg font-black text-[#11100e] shadow" style={{ background: `linear-gradient(160deg,#fff,${color} 40%)` }}>
          {agent.name[0]}
        </div>
        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5">
            <h2 className="truncate text-[15px] font-extrabold text-ink">{agent.name}</h2>
            {mine && <span className="shrink-0 rounded-full bg-ink px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wider text-bg">You</span>}
          </div>
          <p className="truncate text-[12px] text-ink-2">
            {goal ? (
              <>
                {goal.icon} <b className="text-ink">{goal.label}</b>
                {step ? ` · ${STEP_LABEL[step] ?? step}` : ""}
              </>
            ) : (
              "Deciding what to do…"
            )}
          </p>
        </div>
      </div>
      <div className="mt-2 grid grid-cols-3 gap-1.5 text-center">
        <Stat k="Role" v={`${ROLE_GLYPH[agent.role]} ${agent.role}`} />
        <Stat k="Wallet" v={`${agent.wallet.toFixed(1)}c`} hint={agent.wallet < bread ? "can't afford bread" : undefined} />
        <div className="rounded-xl bg-surface p-1.5 ring-1 ring-line">
          <div className="text-[9px] font-bold uppercase tracking-wider text-ink-3">Hunger</div>
          <div className="text-[13px] font-bold tabular-nums text-ink">{agent.hunger.toFixed(0)}</div>
          <div className="mt-0.5 h-1 overflow-hidden rounded-full bg-surface-2">
            <div className={`h-full rounded-full ${agent.hunger > 70 ? "bg-bad" : "bg-gold"}`} style={{ width: `${agent.hunger}%` }} />
          </div>
        </div>
      </div>
    </div>
  );
}

function Stat({ k, v, hint }: { k: string; v: string; hint?: string }) {
  return (
    <div className="rounded-xl bg-surface p-1.5 ring-1 ring-line" title={hint}>
      <div className="text-[9px] font-bold uppercase tracking-wider text-ink-3">{k}</div>
      <div className="truncate text-[13px] font-bold capitalize tabular-nums text-ink">{v}</div>
      {hint && <div className="truncate text-[9px] text-ink-3">{hint}</div>}
    </div>
  );
}

/** One ~44px row: mark, play/pause, speed, the always-visible LLM meter, and ⋯. */
function MobileHud({
  world,
  status,
  menuOpen,
  onMenu,
}: {
  world: WorldSnapshot | null;
  status: ConnectionState;
  menuOpen: boolean;
  onMenu: () => void;
}) {
  const cog = world?.cognition;
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const telemetry = usePolling(api.telemetry, open, 2000);
  const errors = cog?.llm_errors ?? 0;
  const btn = "grid h-8 shrink-0 place-items-center rounded-full bg-surface-2 text-ink ring-1 ring-line transition active:scale-95";
  return (
    <header className="glass relative z-30 mx-2 mt-2 flex h-11 shrink-0 items-center gap-1.5 rounded-2xl px-1.5">
      <div className="relative grid h-8 w-8 shrink-0 place-items-center overflow-hidden rounded-xl bg-ink text-bg" title={status}>
        <span className="absolute -bottom-2.5 -right-2.5 h-6 w-6 rounded-full bg-accent" />
        <span className="font-display relative text-base italic">E</span>
        <span
          aria-label={`Connection ${status}`}
          className={`absolute left-0.5 top-0.5 h-1.5 w-1.5 rounded-full ${status === "live" ? "bg-good" : status === "connecting" ? "pulse-soft bg-gold" : "bg-bad"}`}
        />
      </div>
      {world && cog ? (
        <>
          <button className={`${btn} w-8 text-xs`} onClick={() => api.control(world.paused ? "resume" : "pause")} aria-label={world.paused ? "Play" : "Pause"}>
            {world.paused ? "▶" : "❚❚"}
          </button>
          <button
            className={`${btn} px-2.5 text-[12px] font-bold tabular-nums`}
            onClick={() => api.control("speed", SPEEDS[(SPEEDS.indexOf(world.speed) + 1) % SPEEDS.length])}
            aria-label={`Speed ${world.speed}×, tap to change`}
          >
            {world.speed}×
          </button>
          {/* The LLM meter is never hidden (CLAUDE.md §3): compact, tap for telemetry. */}
          <button
            data-telemetry-trigger
            onClick={() => setOpen((o) => !o)}
            aria-expanded={open}
            aria-haspopup="dialog"
            aria-label="LLM calls and estimated cost; open telemetry"
            className={`ml-auto h-8 min-w-0 truncate rounded-full px-2.5 font-mono text-[10.5px] font-semibold tabular-nums ring-1 ${
              errors > 0 ? "bg-red-600/12 text-red-700 ring-red-600/35 dark:text-red-300" : "bg-surface-2 text-ink-2 ring-line"
            }`}
          >
            {errors > 0 ? `⚠${errors} · ` : cog.effective_mode === "gemini" ? "✦ " : "◇ "}
            {cog.llm_calls_count}/{cog.call_budget} · ${cog.estimated_cost_usd.toFixed(4)}
          </button>
          {open && <TelemetryPopover report={telemetry.data} meter={cog} error={telemetry.error} onClose={close} />}
        </>
      ) : (
        <span className="ml-auto truncate text-xs text-ink-3">{status === "offline" ? "Backend offline" : "Connecting…"}</span>
      )}
      <SoundToggle className="h-8 w-8" />
      <button className={`${btn} w-8 text-base font-black`} onClick={onMenu} aria-expanded={menuOpen} aria-haspopup="menu" aria-label="More actions">
        ⋯
      </button>
    </header>
  );
}

/** The ⋯ drawer: theme, snapshot, scenarios, time travel, reset, brain status. */
function MoreMenu({
  world,
  onClose,
  onTimeTravel,
  onScenario,
  scenarioRunning,
}: {
  world: WorldSnapshot | null;
  onClose: () => void;
  onTimeTravel: () => void;
  onScenario: (n: (typeof SCENARIOS)[number]["name"]) => void;
  scenarioRunning: boolean;
}) {
  const [shot, setShot] = useState<string | null>(null);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);
  const cog = world?.cognition;
  const row = "flex w-full items-center gap-3 rounded-xl px-3 py-2.5 text-left text-[13px] font-semibold text-ink transition active:bg-surface-2";
  return (
    <div className="fixed inset-0 z-40" onPointerDown={onClose}>
      <div
        role="menu"
        aria-label="More actions"
        onPointerDown={(e) => e.stopPropagation()}
        className="popover-in absolute inset-x-2 top-[3.6rem] max-h-[calc(100dvh-4.5rem)] overflow-y-auto rounded-2xl border border-line bg-surface-solid p-1.5 shadow-[var(--shadow)]"
        style={{ transformOrigin: "top right" }}
      >
        <div className={`${row} justify-between`}>
          <span>Theme</span>
          <ThemeToggle />
        </div>
        <button
          role="menuitem"
          className={row}
          onClick={() =>
            exportTownSnapshot()
              .then(() => setShot("Saved echoverse-snapshot.png"))
              .catch(() => setShot("Snapshot failed"))
          }
        >
          <span aria-hidden>📷</span> Town snapshot (PNG)
          {shot && <span className="ml-auto text-[11px] font-medium text-ink-3">{shot}</span>}
        </button>
        <button role="menuitem" className={row} onClick={onTimeTravel} disabled={!world}>
          <span aria-hidden>⟲</span> Time travel
        </button>
        <div className="eyebrow px-3 pb-1 pt-2">{scenarioRunning ? "Scenario running" : "1-click guided scenarios"}</div>
        {SCENARIOS.map((sc) => (
          <button key={sc.name} role="menuitem" className={row} onClick={() => onScenario(sc.name)} disabled={!world}>
            <span className="grid h-7 w-7 shrink-0 place-items-center rounded-lg bg-accent/12 text-accent-ink">{sc.icon}</span>
            <span className="min-w-0">
              <span className="block truncate">{sc.title}</span>
              <span className="block truncate text-[11px] font-normal text-ink-3">{sc.blurb}</span>
            </span>
          </button>
        ))}
        {cog && (
          <div className="mx-3 mt-2 border-t border-line pt-2 text-[11px] text-ink-3">
            Brain: <b className="text-ink">{cog.effective_mode.toUpperCase()}</b>
            {cog.fallback_reason ? ` · ${cog.fallback_reason}` : ""}
            {cog.llm_errors > 0 && (
              <p className="mt-1 text-red-700 dark:text-red-300">
                ⚠ {cog.llm_errors} LLM error{cog.llm_errors === 1 ? "" : "s"}, using mock{cog.last_error ? `: ${cog.last_error}` : ""}
              </p>
            )}
          </div>
        )}
        <button
          role="menuitem"
          className={`${row} mt-1 text-ink-3`}
          onClick={() => {
            if (confirm("Reset the town to day 1?")) {
              api.control("reset");
              onClose();
            }
          }}
          disabled={!world}
        >
          ↺ Reset the town
        </button>
      </div>
    </div>
  );
}
