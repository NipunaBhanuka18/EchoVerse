"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { API_URL } from "@/lib/api";
import type { AgentState, WorldDelta, WorldSnapshot } from "@/lib/types";

const MAX_POSTS = 200;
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

    const connect = () => {
      setStatus("connecting");
      es = new EventSource(`${API_URL}/api/v1/stream`);
      es.onopen = () => setStatus("live");

      es.addEventListener("snapshot", (e) => {
        const snap = JSON.parse((e as MessageEvent).data) as WorldSnapshot;
        pushMotion(positionsOf(snap.agents), true);
        setWorld(snap);
        setStatus("live");
      });

      es.addEventListener("delta", (e) => {
        const d = JSON.parse((e as MessageEvent).data) as WorldDelta;
        pushMotion(positionsOf(d.agents), false);
        setWorld((w) => {
          if (!w) return w;
          const frames = new Map(d.agents.map((f) => [f.id, f]));
          const agents: AgentState[] = w.agents.map((a) => {
            const f = frames.get(a.id);
            return f ? { ...a, ...f } : a;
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
            bubbles: d.bubbles,
            active_shocks: d.active_shocks,
            cognition: d.cognition,
          };
        });
      });

      es.onerror = () => {
        es?.close();
        if (closed) return;
        setStatus("offline");
        retry = setTimeout(connect, 2000);
      };
    };

    connect();
    return () => {
      closed = true;
      clearTimeout(retry);
      es?.close();
    };
  }, [pushMotion]);

  return { world, status, motion };
}
