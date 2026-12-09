"use client";

import { GOAL_META, STEP_LABEL } from "@/lib/theme";
import type { IntentionGoal, XRayView } from "@/lib/types";

interface Props {
  enabled: boolean;
  onToggle: () => void;
  agentName: string | null;
  xray: XRayView | null;
  /** Move down while the Gazette banner occupies the top of the map. */
  pushed?: boolean;
}

/** Toggle chip + readout for the X-Ray mode (classical search & BDI internals). */
export default function XRayOverlay({ enabled, onToggle, agentName, xray, pushed = false }: Props) {
  const utilities = Object.entries(xray?.utilities ?? {}).sort((a, b) => b[1] - a[1]) as [IntentionGoal, number][];
  const top = utilities[0]?.[1] ?? 1;
  const intent = xray?.intention;

  return (
    <div className={`absolute right-6 z-10 flex w-[244px] flex-col items-end gap-2 ${pushed ? "top-[150px]" : "top-6"}`}>
      <button
        onClick={onToggle}
        aria-pressed={enabled}
        className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-[11px] font-bold tracking-wide shadow-md ring-1 transition hover:-translate-y-0.5 ${enabled ? "bg-accent text-on-accent ring-transparent" : "bg-surface-solid text-ink ring-line"}`}
        title="Overlay the selected resident's live A* search and BDI utilities"
      >
        <span aria-hidden>⌖</span> X-Ray: A* &amp; BDI
      </button>

      {enabled && (
        <div className="pop-in w-full rounded-xl border border-line bg-surface-solid/95 p-2.5 text-[11px] text-ink shadow-lg">
          {!agentName ? (
            <p className="text-ink-3">Click a resident to see the A* route they are walking and how their BDI mind scores each option.</p>
          ) : (
            <>
              <div className="mb-1 flex items-baseline justify-between">
                <span className="font-display text-[13px]">{agentName}</span>
                <span className="eyebrow !text-[9px]">tick {xray?.tick ?? "…"}</span>
              </div>
              <div className="eyebrow mb-1 !text-[9px] !tracking-[0.16em]">A* search</div>
              {xray && xray.path.length > 1 ? (
                <div className="grid grid-cols-3 gap-1 tabular-nums">
                  <span>
                    <b className="text-accent-ink">{xray.path.length - 1}</b> steps
                  </span>
                  <span>
                    <b>{xray.explored.length}</b> explored
                  </span>
                  <span>
                    <b>{xray.frontier.length}</b> frontier
                  </span>
                  <span className="col-span-3 text-ink-3">
                    route cost {xray.path_cost.toFixed(1)} · goal ({xray.goal?.join(", ")})
                  </span>
                </div>
              ) : (
                <p className="text-ink-3">Not walking right now: no route to search.</p>
              )}

              <div className="eyebrow mb-1 mt-2 !text-[9px] !tracking-[0.16em]">BDI deliberation</div>
              {intent && (
                <p className="mb-1 text-ink-2">
                  {GOAL_META[intent.goal].icon} <b className="text-ink">{GOAL_META[intent.goal].label}</b> ·{" "}
                  {intent.plan.map((s, i) => (
                    <span key={i} className={i === intent.step ? "font-semibold text-accent-ink" : i < intent.step ? "text-ink-3 line-through" : ""}>
                      {i ? " → " : ""}
                      {STEP_LABEL[s] ?? s}
                    </span>
                  ))}
                </p>
              )}
              <ul className="space-y-0.5">
                {utilities.map(([goal, u]) => (
                  <li key={goal} className="flex items-center gap-1.5">
                    <span className="w-[70px] truncate text-ink-2">{GOAL_META[goal].label}</span>
                    <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2">
                      <span
                        className={`block h-full rounded-full ${goal === intent?.goal ? "bg-accent" : "bg-ink-3"}`}
                        style={{ width: `${Math.max(2, (u / Math.max(top, 0.01)) * 100)}%` }}
                      />
                    </span>
                    <span className="w-8 text-right tabular-nums">{u.toFixed(2)}</span>
                  </li>
                ))}
              </ul>
              <p className="mt-1.5 text-[10px] text-ink-3">Classical search and utility scoring, $0. The LLM only adds a nudge.</p>
            </>
          )}
        </div>
      )}
    </div>
  );
}
