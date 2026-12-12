"use client";

import { useCallback, useEffect, useRef } from "react";
import { coinChime, installAutoUnlock, newsChime, voiceBlips, type VoicePriority } from "@/lib/soundEngine";
import type { Headline, WorldSnapshot } from "@/lib/types";

/** Town chatter only gets a voice within this many tiles of the resident in focus. */
const NEARBY_TILES = 9;

/**
 * Turns live world events into cozy audio cues. Presentational only: it reads
 * the stream, never writes to it. Returns the `onBubble` handler for the canvas.
 */
export function useSoundCues(
  live: WorldSnapshot | null,
  { residentId, focusId, headline }: { residentId: string | null; focusId: string | null; headline: Headline | null },
) {
  useEffect(installAutoUnlock, []);

  const ctx = useRef({ live, residentId, focusId });
  ctx.current = { live, residentId, focusId };

  const onBubble = useCallback((agentId: string, text: string) => {
    const { live, residentId, focusId } = ctx.current;
    const who = live?.agents.find((a) => a.id === agentId);
    if (!who) return;
    let priority: VoicePriority = "chatter";
    if (agentId === residentId) priority = "mine";
    else if (agentId === focusId) priority = "focus";
    else {
      const anchor = live?.agents.find((a) => a.id === (focusId ?? residentId));
      if (anchor && Math.hypot(anchor.x - who.x, anchor.y - who.y) > NEARBY_TILES) return;
    }
    voiceBlips(agentId, who.role, text, priority);
  }, []);

  // Market trades: a bright chime when it's your / the focused resident's, a faint one otherwise.
  const lastTrade = useRef<number | null>(null);
  useEffect(() => {
    if (!live) return;
    const newest = live.trades.at(-1)?.id ?? 0;
    const prev = lastTrade.current;
    lastTrade.current = newest;
    if (prev === null || newest <= prev) return; // first snapshot, or reset / fork: no replay
    const fresh = live.trades.filter((t) => t.id > prev && t.outcome !== "deadlock" && t.outcome !== "stall");
    if (!fresh.length) return;
    const mine = fresh.some((t) => [t.buyer_id, t.seller_id].some((id) => id && (id === residentId || id === focusId)));
    coinChime(!mine);
  }, [live, residentId, focusId]);

  // A new front page.
  const lastHeadline = useRef<number | null>(null);
  useEffect(() => {
    if (!headline || headline.id === lastHeadline.current) return;
    lastHeadline.current = headline.id;
    newsChime();
  }, [headline]);

  return { onBubble };
}
