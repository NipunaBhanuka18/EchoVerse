"use client";

import { useEffect, useRef, useState } from "react";

/**
 * Poll a JSON endpoint only while `active` (e.g. a tab or popover is open).
 * Out-of-order responses are dropped; errors keep the last good value.
 * Changing `key` restarts polling with an immediate fetch.
 */
export function usePolling<T>(fetcher: () => Promise<T>, active: boolean, intervalMs = 2000, key: unknown = null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(fetcher);
  latest.current = fetcher;

  useEffect(() => {
    if (!active) return;
    let seq = 0;
    let alive = true;
    const tick = () => {
      const mine = ++seq;
      latest
        .current()
        .then((d) => {
          if (alive && mine === seq) {
            setData(d);
            setError(null);
          }
        })
        .catch((e: Error) => alive && setError(e.message));
    };
    tick();
    const id = setInterval(tick, intervalMs);
    return () => {
      alive = false;
      clearInterval(id);
    };
  }, [active, intervalMs, key]); // a new `key` (e.g. a scrubbed tick) refetches immediately

  return { data, error };
}
