"use client";

import { fmtClock } from "@/lib/theme";
import type { Headline } from "@/lib/types";

const KIND: Record<Headline["kind"], { label: string; rule: string; chip: string }> = {
  boycott: { label: "Boycott", rule: "bg-bad", chip: "bg-bad text-white dark:text-[#070709]" },
  inflation: { label: "Prices", rule: "bg-accent", chip: "bg-accent text-on-accent" },
  rumor: { label: "Gossip", rule: "bg-cobalt", chip: "bg-cobalt text-white dark:text-[#070709]" },
};

interface Props {
  headline: Headline;
  onInspect: () => void;
  onDismiss: () => void;
}

/** "The EchoVerse Gazette" breaking-news banner that drops over the top of the map. */
export default function GazetteBanner({ headline: h, onInspect, onDismiss }: Props) {
  const k = KIND[h.kind];
  return (
    <div className="pointer-events-none absolute inset-x-0 top-4 z-30 flex justify-center px-6">
      <article
        key={h.id}
        role="alert"
        className="gazette-drop pointer-events-auto w-full max-w-[640px] overflow-hidden rounded-xl border border-line bg-surface-solid shadow-[var(--shadow)]"
      >
        <div className={`h-1.5 ${k.rule}`} />
        <div className="px-4 pb-3 pt-2">
          <header className="flex items-center gap-2 border-b-2 border-double border-ink/60 pb-1">
            <span className={`rounded px-1.5 py-0.5 text-[9px] font-black uppercase tracking-[0.2em] ${k.chip}`}>
              Breaking · {k.label}
            </span>
            <span className="font-display text-[13px] font-bold uppercase tracking-[0.18em] text-ink">The EchoVerse Gazette</span>
            <span className="ml-auto text-[10px] text-ink-3 tabular-nums">{fmtClock(h.day, h.hour, h.minute)}</span>
          </header>
          <h2 className="font-display mt-1.5 text-[21px] font-black uppercase leading-tight tracking-tight text-ink">{h.headline}</h2>
          <p className="mt-0.5 text-[12.5px] leading-snug text-ink-2">{h.dek}</p>
          <div className="mt-2 flex justify-end gap-1.5">
            <button
              onClick={onDismiss}
              className="rounded-lg bg-surface-2 px-2.5 py-1 text-[11px] font-bold text-ink ring-1 ring-line transition hover:-translate-y-0.5"
            >
              Dismiss
            </button>
            <button
              onClick={onInspect}
              className="rounded-lg bg-ink px-2.5 py-1 text-[11px] font-bold text-bg transition hover:-translate-y-0.5"
            >
              Inspect →
            </button>
          </div>
        </div>
      </article>
    </div>
  );
}
