"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { usePolling } from "./usePolling";
import type { Tab } from "@/components/RightPanel";
import { api } from "@/lib/api";
import { fmtClock, fmtSigned } from "@/lib/theme";
import type { ScenarioAck, ScenarioName, WorldSnapshot } from "@/lib/types";

type Phase =
  | "cartel_watch"
  | "cartel_done"
  | "drought_surge"
  | "drought_rewind"
  | "drought_fork"
  | "drought_stimulus"
  | "drought_done";

export interface ScenarioAction {
  label: string;
  onClick: () => void;
  primary?: boolean;
}

export interface ScenarioToastModel {
  title: string;
  step: string;
  body: string;
  detail?: string;
  actions: ScenarioAction[];
}

interface Travel {
  previewTick: number | null;
  scrub: (tick: number) => void;
  resume: () => Promise<void>;
  goLive: () => void;
}

const SURGE_RATIO = 1.5;
const SURGE_MAX_TICKS = 12 * 60; // give up waiting for +50% after 12 game hours
const clockAt = (tick: number) => {
  const m = 6 * 60 + tick;
  return fmtClock(1 + Math.floor(m / 1440), Math.floor(m / 60) % 24, m % 60);
};

/**
 * Choreographs the two guided showcase scenarios. The backend does the
 * deterministic setup (`POST /scenarios/{name}`); this hook watches the live
 * world and the time-travel state to advance the story, and produces the toast.
 */
export function useScenario(
  live: WorldSnapshot | null,
  travel: Travel,
  ui: { select: (id: string | null) => void; setTab: (t: Tab) => void },
) {
  const [ack, setAck] = useState<ScenarioAck | null>(null);
  const [phase, setPhase] = useState<Phase | null>(null);
  const [startPrice, setStartPrice] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const network = usePolling(api.network, phase === "cartel_watch" || phase === "cartel_done", 2000);

  const stop = useCallback(() => {
    setAck(null);
    setPhase(null);
    setError(null);
    api.control("speed", 1).catch(() => {});
  }, []);

  const start = useCallback(
    async (name: ScenarioName) => {
      setError(null);
      try {
        travel.goLive(); // scenarios act on the live world
        const a = await api.scenario(name);
        setAck(a);
        setStartPrice(live?.market.prices.bread ?? 4);
        await api.control("resume");
        await api.control("speed", 4);
        if (name === "bread_cartel") {
          setPhase("cartel_watch");
          if (a.focus_agent_id) ui.select(a.focus_agent_id);
          ui.setTab("network");
        } else {
          setPhase("drought_surge");
          ui.setTab("economy");
        }
      } catch (e) {
        setError((e as Error).message);
      }
    },
    [live?.market.prices.bread, travel, ui],
  );

  // Advance the story from what the world is doing.
  useEffect(() => {
    if (!live || !ack || !phase) return;
    const droughtActive = live.active_shocks.some((s) => s.type === "DROUGHT");
    if (phase === "cartel_watch" && live.boycotts.some((b) => b.merchant_id === ack.focus_agent_id)) {
      setPhase("cartel_done");
      api.control("speed", 1).catch(() => {});
    } else if (phase === "drought_surge") {
      const surged = live.market.prices.bread >= startPrice * SURGE_RATIO;
      if (surged || live.clock.tick - ack.started_tick >= SURGE_MAX_TICKS) {
        setPhase("drought_rewind");
        api.control("speed", 1).catch(() => {});
      }
    } else if (phase === "drought_rewind" || phase === "drought_fork") {
      if (travel.previewTick === null && !droughtActive) setPhase("drought_stimulus"); // forked before the drought
      else if (travel.previewTick !== null && travel.previewTick <= ack.started_tick) setPhase("drought_fork");
      else if (phase === "drought_fork" && travel.previewTick === null) setPhase("drought_rewind");
    }
  }, [live, ack, phase, startPrice, travel.previewTick]);

  const toast = useMemo<ScenarioToastModel | null>(() => {
    if (error) return { title: "Scenario failed", step: "", body: error, actions: [{ label: "Dismiss", onClick: stop }] };
    if (!ack || !phase || !live) return null;
    const focus = live.agents.find((a) => a.id === ack.focus_agent_id);
    const first = focus?.name.split(" ")[0] ?? "the merchant";
    switch (phase) {
      case "cartel_watch": {
        const node = network.data?.nodes.find((n) => n.id === ack.focus_agent_id);
        const cheats = live.trades.filter((t) => t.seller_id === ack.focus_agent_id && t.outcome === "seller_defected" && t.tick >= ack.started_tick).length;
        return {
          title: ack.title,
          step: "Step 1 of 2 · watching at 4×",
          body: `${first} is now DEFECTing in trades and a hoarding rumor is spreading. Watch his node in the Network tab turn red.`,
          detail: node
            ? `Reputation ${fmtSigned(node.reputation)} · distrusted by ${node.distrusted_by} · ${cheats} betrayal${cheats === 1 ? "" : "s"} so far · boycott at < −0.18 (≥3 villagers)`
            : `${cheats} betrayals so far…`,
          actions: [
            { label: "Open Network", onClick: () => ui.setTab("network") },
            { label: "Stop", onClick: stop },
          ],
        };
      }
      case "cartel_done": {
        const b = live.boycotts.find((x) => x.merchant_id === ack.focus_agent_id);
        return {
          title: ack.title,
          step: "Step 2 of 2 · emergent coalition",
          body: `⛔ The town has declared a Trade Boycott against ${focus?.name ?? "the merchant"}. Nobody will bargain with him for 24 hours, and the Herald is reporting it.`,
          detail: b ? `${b.supporters} villagers · community trust ${fmtSigned(b.avg_trust)}` : undefined,
          actions: [
            { label: "Read the news", onClick: () => ui.setTab("pulse"), primary: true },
            { label: "Done", onClick: stop },
          ],
        };
      }
      case "drought_surge": {
        const change = live.market.prices.bread / startPrice - 1;
        return {
          title: ack.title,
          step: "Step 1 of 3 · drought at 4×",
          body: "Farm output is halved. Bread prices are climbing; watch the Economy tab.",
          detail: `Bread ${startPrice.toFixed(2)}c → ${live.market.prices.bread.toFixed(2)}c (${change >= 0 ? "+" : ""}${(change * 100).toFixed(0)}%)`,
          actions: [{ label: "Stop", onClick: stop }],
        };
      }
      case "drought_rewind": {
        const change = live.market.prices.bread / startPrice - 1;
        const fork = ack.fork_tick;
        return {
          title: ack.title,
          step: "Step 2 of 3 · rewind time",
          body: `Bread is ${change >= 0 ? "up" : "down"} ${Math.abs(change * 100).toFixed(0)}%. What if we had acted differently? Scrub the timeline back to before the drought.`,
          detail: fork !== null ? `Drought hit at ${clockAt(ack.started_tick)}. Last checkpoint before it: ${clockAt(fork)}.` : undefined,
          actions: [
            ...(fork !== null ? [{ label: `⟲ Rewind to ${clockAt(fork)}`, onClick: () => travel.scrub(fork), primary: true }] : []),
            { label: "Stop", onClick: stop },
          ],
        };
      }
      case "drought_fork":
        return {
          title: ack.title,
          step: "Step 2 of 3 · fork reality",
          body: "You are looking at the town before the drought. Resume From Here to discard that future and start a new timeline.",
          actions: [
            { label: "⑂ Resume From Here", onClick: () => void travel.resume(), primary: true },
            { label: "Stop", onClick: stop },
          ],
        };
      case "drought_stimulus":
        return {
          title: ack.title,
          step: "Step 3 of 3 · a different choice",
          body: "New timeline: the drought never happened. Send every resident a Stimulus check instead and compare the bread chart.",
          actions: [
            {
              label: "💰 Send Stimulus",
              primary: true,
              onClick: () =>
                api
                  .godMode({ type: "STIMULUS" })
                  .then(() => {
                    setPhase("drought_done");
                    ui.setTab("economy");
                  })
                  .catch((e: Error) => setError(e.message)),
            },
            { label: "Stop", onClick: stop },
          ],
        };
      case "drought_done":
        return {
          title: ack.title,
          step: "Complete",
          body: "Stimulus delivered in the forked timeline. The ● marker on the scrubber shows where reality split.",
          actions: [{ label: "Done", onClick: stop, primary: true }],
        };
    }
  }, [error, ack, phase, live, network.data, startPrice, stop, travel, ui]);

  return { start, stop, toast, running: phase !== null };
}
