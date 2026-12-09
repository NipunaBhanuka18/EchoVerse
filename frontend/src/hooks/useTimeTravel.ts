"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { HistoryTimeline, WorldSnapshot } from "@/lib/types";

const TICKS_PER_HOUR = 60;

/**
 * Owns the time-travel state: the checkpoint timeline, the historical snapshot
 * being previewed while scrubbing, and forking ("Resume From Here").
 *
 * The live world keeps streaming underneath; while `preview` is set the page
 * renders the past instead. Forking POSTs /replay, after which the backend
 * broadcasts a fresh `snapshot` on the stream and we drop back to live.
 */
export function useTimeTravel(liveTick: number | undefined) {
  const [timeline, setTimeline] = useState<HistoryTimeline | null>(null);
  const [previewTick, setPreviewTick] = useState<number | null>(null);
  const [preview, setPreview] = useState<WorldSnapshot | null>(null);
  const [forking, setForking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const cache = useRef(new Map<number, WorldSnapshot>());
  const want = useRef<number | null>(null);
  const lastTick = useRef(liveTick ?? 0);

  const refresh = useCallback(() => {
    api.history().then(setTimeline).catch(() => {});
  }, []);

  // A new checkpoint lands every game hour; markers can land any minute.
  const hourKey = liveTick === undefined ? -1 : Math.floor(liveTick / TICKS_PER_HOUR);
  useEffect(() => {
    if (hourKey >= 0) refresh();
  }, [hourKey, refresh]);
  useEffect(() => {
    const id = setInterval(refresh, 8000);
    return () => clearInterval(id);
  }, [refresh]);

  // The live clock jumped backwards (reset or fork by anyone): cached frames are stale.
  useEffect(() => {
    if (liveTick !== undefined && liveTick < lastTick.current) cache.current.clear();
    if (liveTick !== undefined) lastTick.current = liveTick;
  }, [liveTick]);

  const scrub = useCallback((tick: number) => {
    setPreviewTick(tick);
    want.current = tick;
    const hit = cache.current.get(tick);
    if (hit) {
      setPreview(hit);
      return;
    }
    api
      .historyAt(tick)
      .then((snap) => {
        cache.current.set(tick, snap);
        if (want.current === tick) setPreview(snap);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  const goLive = useCallback(() => {
    want.current = null;
    setPreviewTick(null);
    setPreview(null);
    setError(null);
  }, []);

  const resume = useCallback(async () => {
    if (previewTick === null) return;
    setForking(true);
    try {
      await api.replay(previewTick);
      cache.current.clear();
      goLive();
      refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setForking(false);
    }
  }, [previewTick, goLive, refresh]);

  return { timeline, previewTick, preview, scrub, goLive, resume, forking, error };
}
