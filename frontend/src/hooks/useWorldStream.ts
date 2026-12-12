"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { streamUrl } from "@/lib/api";
import type { AgentState, Effect, WorldDelta, WorldSnapshot } from "@/lib/types";

const MAX_POSTS = 200;
const MAX_LOG = 150;
const MAX_HISTORY = 24 * 14;

export type Positions = Map<string, { x: number; y: number }>;

/** Positions from the last two frames, for smooth interpolation on the canvas. */
export interface MotionFrames {
  prev: Positions;
  curr: Positions;
  at: number; // performance.now() when `curr` arrived
  interval: number; // smoothed ms between frames
}

export type ConnectionState = "connecting" | "live" | "offline";

function positionsOf(agents: { id: string; x: number; y: number }[]): Positions {
  return new Map(agents.map((a) => [a.id, { x: a.x, y: a.y }]));
}

export function useWorldStream() {
  const [world, setWorld] = useState<WorldSnapshot | null>(null);
  const [status, setStatus] = useState<ConnectionState>("connecting");
  const motion = useRef<MotionFrames>({ prev: new Map(), curr: new Map(), at: 0, interval: 150 });
  // Particle cues bypass React state entirely: the canvas drains this queue each frame.
  const effects = useRef<Effect[]>([]);

  const pushMotion = useCallback((pos: Positions, reset: boolean) => {
    const m = motion.current;
    const now = performance.now();
    if (!reset && m.at > 0) {
      const dt = Math.min(1000, Math.max(16, now - m.at));
      m.interval = m.interval * 0.8 + dt * 0.2;
    }
    m.prev = reset ? pos : m.curr;
    m.curr = pos;
    m.at = now;
  }, []);

  useEffect(() => {
    let es: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let closed = false;
    let hasWorld = false;

    const connect = (isRetry: boolean) => {
      if (!isRetry) setStatus("connecting");
      es = new EventSource(streamUrl());

      es.addEventListener("snapshot", (e) => {
        const snap = JSON.parse((e as MessageEvent).data) as WorldSnapshot;
        hasWorld = true;
        setStatus("live");
        setWorld((prev) => {
          if (!prev || snap.clock.tick < prev.clock.tick) {
            pushMotion(positionsOf(snap.agents), true);
            effects.current = [];
            return snap;
          }
          if (snap.clock.tick === prev.clock.tick) {
            // Duplicate snapshot on reconnect for the same tick: keep current UI state untouched.
            return prev;
          }
          // Reconnect to a slightly newer tick of the same world: preserve accumulated logs/history.
          pushMotion(positionsOf(snap.agents), snap.clock.tick - prev.clock.tick > 3);
          return {
            ...snap,
            history: prev.history.length > snap.history.length ? prev.history : snap.history,
            posts: prev.posts.length > snap.posts.length ? prev.posts : snap.posts,
            conversations: prev.conversations.length > snap.conversations.length ? prev.conversations : snap.conversations,
            trades: prev.trades.length > snap.trades.length ? prev.trades : snap.trades,
            headlines: prev.headlines.length > snap.headlines.length ? prev.headlines : snap.headlines,
          };
        });
      });

      es.addEventListener("delta", (e) => {
        const d = JSON.parse((e as MessageEvent).data) as WorldDelta;
        pushMotion(positionsOf(d.agents), false);
        if (d.effects.length && !document.hidden) {
          effects.current.push(...d.effects);
          if (effects.current.length > 120) effects.current.splice(0, effects.current.length - 120);
        }
        setStatus((s) => (s === "live" ? s : "live"));
        setWorld((w) => {
          if (!w) return w;
          const frames = new Map(d.agents.map((f) => [f.id, f]));
          const agents: AgentState[] = w.agents.map((a) => {
            const f = frames.get(a.id);
            if (!f) return a;
            const { intention, ...rest } = f;
            // Keep the full intention object from the last snapshot/detail poll; only its goal streams.
            const bdi =
              a.bdi.intention?.goal === intention || !intention
                ? a.bdi
                : { ...a.bdi, intention: a.bdi.intention ? { ...a.bdi.intention, goal: intention } : null };
            return { ...a, ...rest, bdi };
          });
          return {
            ...w,
            clock: d.clock,
            paused: d.paused,
            speed: d.speed,
            agents,
            market: d.market,
            history: d.new_points.length ? [...w.history, ...d.new_points].slice(-MAX_HISTORY) : w.history,
            posts: d.new_posts.length ? [...w.posts, ...d.new_posts].slice(-MAX_POSTS) : w.posts,
            conversations: d.new_conversations.length
              ? [...w.conversations, ...d.new_conversations].slice(-MAX_LOG)
              : w.conversations,
            trades: d.new_trades.length ? [...w.trades, ...d.new_trades].slice(-MAX_LOG) : w.trades,
            headlines: d.new_headlines.length ? [...w.headlines, ...d.new_headlines].slice(-20) : w.headlines,
            bubbles: d.bubbles,
            rumors: d.rumors,
            active_shocks: d.active_shocks,
            boycotts: d.boycotts,
            cognition: d.cognition,
          };
        });
      });

      es.onerror = () => {
        es?.close();
        if (closed) return;
        // During initial Render cold-start before a snapshot arrives, report offline cleanly
        // without flickering back to "connecting" on every 2s retry.
        if (!hasWorld) setStatus("offline");
        retry = setTimeout(() => connect(true), 2000);
      };
    };

    connect(false);
    return () => {
      closed = true;
      clearTimeout(retry);
      es?.close();
    };
  }, [pushMotion]);

  /** Swap in a fresh copy of one resident (e.g. a nudge reply), so the UI updates before the next poll. */
  const patchAgent = useCallback((agent: AgentState) => {
    setWorld((w) => (w ? { ...w, agents: w.agents.map((a) => (a.id === agent.id ? agent : a)) } : w));
  }, []);

  return { world, status, motion, effects, patchAgent };
}
