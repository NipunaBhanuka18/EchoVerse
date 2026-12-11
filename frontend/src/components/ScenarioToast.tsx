"use client";

import type { ScenarioToastModel } from "@/hooks/useScenario";

export default function ScenarioToast({
  toast,
  pushed = false,
  placement,
}: {
  toast: ScenarioToastModel;
  pushed?: boolean;
  /** Replaces the desktop position/width classes (mobile). */
  placement?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      key={toast.step}
      className={`spring-in absolute z-20 ${placement ?? `left-6 ${pushed ? "top-[150px]" : "top-6"} w-[330px]`} rounded-2xl border border-line bg-surface-solid p-3 shadow-[var(--shadow)]`}
    >
      <div className="flex items-center gap-2">
        <span className="h-2 w-2 rounded-full bg-accent pulse-soft" />
        <span className="eyebrow">Guided scenario</span>
        {toast.step && <span className="ml-auto text-[10px] text-ink-3">{toast.step}</span>}
      </div>
      <div className="font-display mt-1 text-[15px] text-ink">{toast.title}</div>
      <p className="mt-1 text-[12px] leading-snug text-ink-2">{toast.body}</p>
      {toast.detail && <p className="mt-1.5 rounded-lg bg-surface-2 px-2 py-1 text-[11px] tabular-nums text-ink ring-1 ring-line">{toast.detail}</p>}
      <div className="mt-2 flex flex-wrap justify-end gap-1.5">
        {toast.actions.map((a) => (
          <button
            key={a.label}
            onClick={a.onClick}
            className={`rounded-lg px-2.5 py-1 text-[11px] font-bold transition hover:-translate-y-0.5 ${a.primary ? "bg-accent text-on-accent" : "bg-surface-2 text-ink ring-1 ring-line"}`}
          >
            {a.label}
          </button>
        ))}
      </div>
    </div>
  );
}
