"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import type { Headline, WorldSnapshot } from "@/lib/types";

const SHOW_MS = 14000;

/**
 * Front-page banner state. Only headlines that arrive *live* are shown (not the
 * back-catalogue in a fresh snapshot), newest first, auto-hidden after 14 s.
 */
export function useGazette(live: WorldSnapshot | null) {
  const [shown, setShown] = useState<Headline | null>(null);
  const seen = useRef<number | null>(null);
  const lastTick = useRef(0);

  useEffect(() => {
    if (!live) return;
    const newest = live.headlines.at(-1);
    // First snapshot, or the clock jumped back (reset / fork): baseline, don't replay old news.
    const jumpedBack = live.clock.tick < lastTick.current;
    if (seen.current === null || jumpedBack) {
      seen.current = newest?.id ?? 0;
      lastTick.current = live.clock.tick;
      if (jumpedBack) setShown(null); // that news belongs to an abandoned timeline
      return;
    }
    lastTick.current = live.clock.tick;
    if (newest && newest.id > seen.current) {
      seen.current = newest.id;
      setShown(newest);
    }
  }, [live]);

  useEffect(() => {
    if (!shown) return;
    const t = setTimeout(() => setShown(null), SHOW_MS);
    return () => clearTimeout(t);
  }, [shown]);

  const dismiss = useCallback(() => setShown(null), []);
  return { headline: shown, dismiss };
}
