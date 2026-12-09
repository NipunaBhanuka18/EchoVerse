"use client";

import { useEffect, useRef } from "react";
import { GOAL_META } from "@/lib/theme";
import type { CognitionMeter, CognitionTrigger, CostComparison, LLMCallRecord, TelemetryReport } from "@/lib/types";

const TRIGGER: Record<CognitionTrigger, { label: string; cls: string }> = {
  encounter: { label: "Encounter", cls: "bg-stone-500/15 text-stone-700 dark:text-stone-300" },
  betrayal: { label: "Betrayal", cls: "bg-red-600/12 text-red-700 dark:text-red-300" },
  shock: { label: "God Mode", cls: "bg-amber-500/15 text-amber-800 dark:text-amber-300" },
  boycott: { label: "Boycott news", cls: "bg-orange-600/12 text-orange-800 dark:text-orange-300" },
};

function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl bg-surface-2 px-2.5 py-2 ring-1 ring-line">
      <div className="eyebrow !text-[9px] !tracking-[0.16em]">{label}</div>
      <div className="font-display text-[17px] leading-tight text-ink tabular-nums">{value}</div>
      {sub && <div className="text-[10px] text-ink-3">{sub}</div>}
    </div>
  );
}

function CallRow({ c }: { c: LLMCallRecord }) {
  const t = TRIGGER[c.trigger];
  const goal = c.nudged_goal ? GOAL_META[c.nudged_goal] : null;
  return (
    <li className="rounded-xl bg-surface-solid p-2.5 ring-1 ring-line">
      <div className="flex items-center gap-2 text-[11px]">
        <span className={`rounded-full px-2 py-0.5 font-bold ${t.cls}`}>{t.label}</span>
        <span className="truncate font-semibold text-ink">
          {c.speaker_name.split(" ")[0]}
          {c.partner_name ? <span className="font-normal text-ink-3"> → {c.partner_name.split(" ")[0]}</span> : null}
        </span>
        <span className="ml-auto shrink-0 text-ink-3 tabular-nums">
          D{c.day} {String(c.hour).padStart(2, "0")}:00
        </span>
      </div>
      <div className="mt-1.5 grid grid-cols-4 gap-1 text-[10.5px] tabular-nums text-ink-2">
        <span title={c.model}>
          <span className="text-ink-3">model </span>
          {c.tier}
        </span>
        <span>
          <span className="text-ink-3">lat </span>
          {c.latency_ms >= 1000 ? `${(c.latency_ms / 1000).toFixed(2)}s` : `${c.latency_ms.toFixed(0)}ms`}
        </span>
        <span>
          <span className="text-ink-3">tok </span>
          {c.prompt_tokens}/{c.output_tokens}
        </span>
        <span className="text-right">${c.cost_usd.toFixed(5)}</span>
      </div>
      {c.status === "error" ? (
        <div className="mt-1.5 truncate text-[10.5px] text-red-700 dark:text-red-300" title={c.error ?? ""}>
          ✕ {c.error} · served by mock brain
        </div>
      ) : (
        <div className="mt-1.5 flex items-center gap-1.5 text-[10.5px] text-ink-2">
          <span className="text-ink-3">BDI impact</span>
          {goal ? (
            <span className="rounded-md bg-accent/12 px-1.5 py-0.5 font-semibold text-accent-ink">
              {goal.icon} nudges “{goal.label}”
            </span>
          ) : (
            <span className="text-ink-3">no nudge ({c.action ?? "idle"})</span>
          )}
          {c.trust_delta !== null && (
            <span className="ml-auto tabular-nums">
              trust {c.trust_delta >= 0 ? "+" : ""}
              {c.trust_delta.toFixed(2)}
            </span>
          )}
        </div>
      )}
    </li>
  );
}

const usd = (v: number) => (v >= 100 ? `$${v.toFixed(0)}` : v >= 1 ? `$${v.toFixed(2)}` : `$${v.toFixed(4)}`);

/** Gated cognition vs. a naive loop that asks an LLM for every agent on every tick. */
function Savings({ s }: { s: CostComparison }) {
  const pct = Math.max(0, Math.min(100, s.cost_saved_pct));
  return (
    <div className="mt-3 rounded-xl bg-surface-2 p-2.5 ring-1 ring-line">
      <div className="flex items-baseline justify-between">
        <span className="eyebrow">Cost saved vs. naive every-tick LLM</span>
        <span className="font-display text-[22px] leading-none text-accent-ink tabular-nums">{pct.toFixed(pct >= 99.995 ? 0 : 2)}%</span>
      </div>
      <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-surface-solid ring-1 ring-line" aria-hidden>
        <div className="h-full rounded-full bg-accent" style={{ width: `${pct}%` }} />
      </div>
      <dl className="mt-2 grid grid-cols-[1fr_auto] gap-x-3 gap-y-1 text-[11px] tabular-nums">
        <dt className="text-ink-2">
          Deterministic engine ticks <span className="text-ink-3">× {s.agents} agents</span>
        </dt>
        <dd className="text-right text-ink">
          {s.engine_ticks.toLocaleString()} · <b>$0.00</b>
        </dd>
        <dt className="text-ink-2">
          Gated cognition <span className="text-ink-3">({s.live_calls} live Gemini)</span>
        </dt>
        <dd className="text-right text-ink">
          {s.cognition_requests.toLocaleString()} · <b>{usd(s.actual_cost_usd)}</b>
        </dd>
        <dt className="text-ink-2">Naive loop: 1 LLM call / agent / tick</dt>
        <dd className="text-right text-ink">
          {s.naive_calls.toLocaleString()} · <b>{usd(s.naive_cost_usd)}</b>
        </dd>
      </dl>
      <p className="mt-1.5 text-[10px] text-ink-3">
        {s.calls_avoided_pct.toFixed(2)}% of calls avoided. Naive cost uses {s.per_call_basis === "measured" ? "your measured" : "a reference"}{" "}
        {usd(s.per_call_usd)} per call.
      </p>
    </div>
  );
}

interface Props {
  report: TelemetryReport | null;
  meter: CognitionMeter;
  error: string | null;
  onClose: () => void;
}

export default function TelemetryPopover({ report, meter, error, onClose }: Props) {
  const ref = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    const onDown = (e: PointerEvent) => {
      const el = ref.current;
      const t = e.target as HTMLElement | null;
      if (el && t && !el.contains(t) && !t.closest("[data-telemetry-trigger]")) onClose();
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onDown);
    };
  }, [onClose]);

  const m = report?.meter ?? meter;
  const calls = report?.calls ?? [];
  const ok = calls.filter((c) => c.status === "ok");
  const avgLatency = ok.length ? ok.reduce((s, c) => s + c.latency_ms, 0) / ok.length : 0;

  return (
    <div
      ref={ref}
      role="dialog"
      aria-label="Neural telemetry"
      className="popover-in absolute right-0 top-full z-50 mt-2 w-[420px] max-w-[calc(100vw-1.5rem)] rounded-2xl border border-line bg-surface-solid p-3 shadow-[var(--shadow)]"
    >
      <div className="mb-2 flex items-baseline justify-between">
        <div>
          <div className="eyebrow">Neural Telemetry</div>
          <div className="font-display text-[15px] text-ink">
            {m.effective_mode === "gemini" ? "Live Gemini cognition" : "Mock brain · $0"}
          </div>
        </div>
        <button onClick={onClose} className="rounded-full px-2 py-0.5 text-sm text-ink-3 hover:text-ink" aria-label="Close telemetry">
          ✕
        </button>
      </div>
      <div className="mb-2 text-[10.5px] text-ink-3">
        fast <span className="font-mono text-ink-2">{m.model_fast}</span> · smart <span className="font-mono text-ink-2">{m.model_smart}</span>
        {m.fallback_reason ? <div className="text-amber-700 dark:text-amber-300">{m.fallback_reason}</div> : null}
      </div>

      <div className="grid grid-cols-4 gap-1.5">
        <Stat label="Calls" value={`${m.llm_calls_count}`} sub={`of ${m.call_budget}`} />
        <Stat label="Cost" value={`$${m.estimated_cost_usd.toFixed(4)}`} sub="estimated" />
        <Stat label="Latency" value={avgLatency ? `${(avgLatency / 1000).toFixed(2)}s` : "–"} sub={`avg of ${ok.length}`} />
        <Stat label="Errors" value={`${m.llm_errors}`} sub={`${m.inflight} in flight`} />
      </div>
      <div className="mt-1.5 flex justify-between text-[10.5px] text-ink-3 tabular-nums">
        <span>
          Tokens {m.prompt_tokens.toLocaleString()} in / {m.output_tokens.toLocaleString()} out
        </span>
        <span>
          Gated {m.gated_by_cooldown} cooldown · {m.gated_by_budget} budget · {m.mock_decisions_count} mock
        </span>
      </div>

      {report?.savings && <Savings s={report.savings} />}

      <div className="eyebrow mb-1.5 mt-3">Recent calls</div>
      {error && !report ? (
        <p className="py-4 text-center text-xs text-ink-3">Telemetry unavailable: {error}</p>
      ) : calls.length === 0 ? (
        <p className="rounded-xl bg-surface-2 px-3 py-4 text-center text-xs text-ink-3 ring-1 ring-line">
          {m.effective_mode === "gemini"
            ? "No live calls yet. They fire on encounters, betrayals, God Mode shocks and boycott news."
            : "The mock brain answers every encounter deterministically for $0. Set BRAIN_MODE=gemini to log live calls here."}
        </p>
      ) : (
        <ul className="max-h-[36vh] space-y-1.5 overflow-y-auto pr-1">
          {calls.map((c) => (
            <CallRow key={c.id} c={c} />
          ))}
        </ul>
      )}
    </div>
  );
}
