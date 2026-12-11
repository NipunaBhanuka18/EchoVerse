"use client";

import { useSyncExternalStore } from "react";

/** Below Tailwind's `md` breakpoint (768px): the app-like mobile shell. */
const QUERY = "(max-width: 767.98px)";

function subscribe(onChange: () => void) {
  const mq = window.matchMedia(QUERY);
  mq.addEventListener("change", onChange);
  return () => mq.removeEventListener("change", onChange);
}

/** Hydration-safe: the static prerender (and first client pass) is desktop, then the real width. */
export function useIsMobile(): boolean {
  return useSyncExternalStore(
    subscribe,
    () => window.matchMedia(QUERY).matches,
    () => false,
  );
}
