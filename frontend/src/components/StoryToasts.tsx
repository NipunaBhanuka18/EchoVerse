"use client";

import type { StoryToast } from "@/hooks/useStory";

const DOT: Record<StoryToast["tone"], string> = { good: "bg-good", bad: "bg-bad", info: "bg-accent" };

/** "Your Resident's Story": subtle floating pills (presentational; `useStory` owns the queue). */
export default function StoryToasts({ toasts, narrow = false }: { toasts: StoryToast[]; narrow?: boolean }) {
  return (
    <div role="status" aria-live="polite" className="flex flex-col items-start gap-1.5">
      {toasts.map((t) => (
        <span
          key={t.id}
          className={`glass pop-in inline-flex ${narrow ? "max-w-full" : "max-w-[22rem]"} items-center gap-2 rounded-full px-3 py-1.5 text-xs font-semibold text-ink`}
        >
          <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${DOT[t.tone]}`} />
          <span className="truncate">{t.text}</span>
        </span>
      ))}
    </div>
  );
}
