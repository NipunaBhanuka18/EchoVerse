"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { TradeEvent, WorldSnapshot } from "@/lib/types";

export type StoryTone = "good" | "bad" | "info";
export interface StoryToast {
  id: number;
  text: string;
  tone: StoryTone;
}

const TOAST_MS = 4000;
const MAX_TOASTS = 3;

function describeTrade(t: TradeEvent, me: string, first: (id: string | null) => string): [string, StoryTone] | null {
  const name = first(me);
  const c = (v: number) => `${v.toFixed(1)}c`;
  if (t.buyer_id === me) {
    const seller = first(t.seller_id);
    switch (t.outcome) {
      case "stall":
        return t.qty > 0 ? [`${name} bought bread at the Market (${c(t.paid)})`, "good"] : [`${name} found no bread to buy`, "info"];
      case "fair":
        return [`${name} bought bread from ${seller} (${c(t.paid)})`, "good"];
      case "seller_defected":
        return [`${name} got gouged by ${seller}: ${c(t.surplus)} extra`, "bad"];
      case "buyer_defected":
        return [`${name} short-changed ${seller} by ${c(t.surplus)}`, "info"];
      case "deadlock":
        return [`${name} haggled with ${seller}. No deal`, "info"];
    }
  }
  if (t.seller_id === me) {
    const buyer = first(t.buyer_id);
    switch (t.outcome) {
      case "fair":
        return [`${name} sold bread to ${buyer}`, "good"];
      case "seller_defected":
        return [`${name} overcharged ${buyer} by ${c(t.surplus)}`, "info"];
      case "buyer_defected":
        return [`${name} was short-changed by ${buyer} (${c(t.surplus)})`, "bad"];
      case "deadlock":
        return [`${name} and ${buyer} couldn't agree on a price`, "info"];
    }
  }
  return null;
}

interface Seen {
  resident: string;
  tick: number;
  trade: number;
  hops: Set<string>;
  name: string | null;
}

/**
 * "Your Resident's Story": short-lived toasts. `push` is shared (nudge results use it too);
 * the watcher turns the visitor's own resident's trades, rumor hops and departure into lines.
 * Everything it reads is already in the stream, so it costs no requests.
 */
export function useStory(world: WorldSnapshot | null, residentId: string | null) {
  const [toasts, setToasts] = useState<StoryToast[]>([]);
  const seq = useRef(0);
  const timers = useRef(new Set<ReturnType<typeof setTimeout>>());

  const push = useCallback((text: string, tone: StoryTone = "info") => {
    const id = ++seq.current;
    setToasts((t) => [...t.slice(-(MAX_TOASTS - 1)), { id, text, tone }]);
    const timer = setTimeout(() => {
      timers.current.delete(timer);
      setToasts((t) => t.filter((x) => x.id !== id));
    }, TOAST_MS);
    timers.current.add(timer);
  }, []);

  useEffect(() => {
    const pending = timers.current;
    return () => pending.forEach(clearTimeout);
  }, []);

  const seen = useRef<Seen | null>(null);
  useEffect(() => {
    if (!world || !residentId) return;
    const names = new Map(world.agents.map((a) => [a.id, a.name.split(" ")[0]]));
    const first = (id: string | null) => (id ? (names.get(id) ?? "someone") : "the stalls");
    const hops = world.rumors.flatMap((r) => r.hops.map((h, i) => ({ key: `${r.id}:${i}`, h })));
    const me = world.agents.find((a) => a.id === residentId);
    const lastTrade = world.trades.length ? world.trades[world.trades.length - 1].id : 0;
    const s = seen.current;
    // (Re)baseline on a new resident or a timeline fork/reset: never replay old history as news.
    if (!s || s.resident !== residentId || world.clock.tick < s.tick) {
      seen.current = { resident: residentId, tick: world.clock.tick, trade: lastTrade, hops: new Set(hops.map((x) => x.key)), name: me?.name ?? null };
      return;
    }
    for (const t of world.trades) {
      if (t.id <= s.trade) continue;
      const line = describeTrade(t, residentId, first);
      if (line) push(...line);
    }
    for (const { key, h } of hops) {
      if (s.hops.has(key)) continue;
      s.hops.add(key);
      if (h.target === residentId) push(`${first(residentId)} heard a rumor from ${first(h.source)}`, "info");
      else if (h.source === residentId) push(`${first(residentId)} whispered a rumor to ${first(h.target)}`, "info");
    }
    if (s.name && !me) push(`${s.name.split(" ")[0]} has moved out of EchoVerse`, "bad");
    s.tick = world.clock.tick;
    s.trade = Math.max(s.trade, lastTrade);
    s.name = me?.name ?? null;
  }, [world, residentId, push]);

  return { toasts, push };
}
