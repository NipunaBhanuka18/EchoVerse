"use client";

import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api";
import type { AgentState, MarketState, SandboxCommand } from "@/lib/types";

interface Props {
  market: MarketState;
  selected: AgentState | null;
  hikeActive: boolean;
  onResult: (ok: boolean, text: string) => void;
  /** Render the panel in place instead of as a popover (mobile). */
  inline?: boolean;
}

/** God Mode → "Sandbox Tuning": live policy levers (all money moves through the treasury). */
export default function SandboxPopover({ market, selected, hikeActive, onResult, inline = false }: Props) {
  const [open, setOpen] = useState(false);
  const [tax, setTax] = useState(Math.round(market.tax_rate * 100));
  const [bread, setBread] = useState(market.base_prices.bread);
  const [amount, setAmount] = useState(50);
  const [busy, setBusy] = useState(false);
  const ref = useRef<HTMLDivElement>(null);

  // Re-sync the sliders with the world each time the popover opens.
  useEffect(() => {
    if (!open) return;
    setTax(Math.round(market.tax_rate * 100));
    setBread(market.base_prices.bread);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: PointerEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("pointerdown", onDown);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("pointerdown", onDown);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const send = async (cmd: SandboxCommand) => {
    setBusy(true);
    try {
      const ack = await api.sandbox(cmd);
      onResult(true, ack.applied.join(" · "));
    } catch (e) {
      onResult(false, (e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const label = "eyebrow !text-[9px] !tracking-[0.16em]";
  const apply = "rounded-lg bg-ink px-2.5 py-1 text-[11px] font-bold text-bg transition hover:-translate-y-0.5 disabled:opacity-40";

  const body = (
    <>
      <div>
        <div className="eyebrow">Sandbox Tuning</div>
        <p className="text-[11px] text-ink-3">Live policy levers. Every coin moves through the treasury ({market.treasury.toFixed(0)}c).</p>
      </div>

      <section>
        <div className="flex items-baseline justify-between">
          <span className={label}>Base tax rate</span>
          <span className="font-display text-[15px] text-ink tabular-nums">{tax}%</span>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="range" min={0} max={50} step={1} value={tax}
            onChange={(e) => setTax(Number(e.target.value))}
            className="flex-1 accent-[var(--accent)]" aria-label="Base tax rate, percent"
          />
          <button className={apply} disabled={busy} onClick={() => send({ tax_rate: tax / 100 })}>Apply</button>
        </div>
        {hikeActive && <p className="text-[10px] text-amber-700 dark:text-amber-300">A Tax Hike shock is active and overrides the base until it expires.</p>}
      </section>

      <section>
        <div className="flex items-baseline justify-between">
          <span className={label}>Base bread price</span>
          <span className="font-display text-[15px] text-ink tabular-nums">{bread.toFixed(2)}c</span>
        </div>
        <div className="flex items-center gap-2">
          <input
            type="range" min={1} max={12} step={0.25} value={bread}
            onChange={(e) => setBread(Number(e.target.value))}
            className="flex-1 accent-[var(--accent)]" aria-label="Base bread price, coins"
          />
          <button className={apply} disabled={busy} onClick={() => send({ bread_base_price: bread })}>Apply</button>
        </div>
        <p className="text-[10px] text-ink-3">The pricing law re-anchors and the market eases toward it. Farm wages are indexed to it.</p>
      </section>

      <section>
        <span className={label}>Instant stimulus / fine</span>
        {selected ? (
          <div className="mt-1 flex items-center gap-1.5">
            <span className="min-w-0 flex-1 truncate text-[12px] font-semibold text-ink">
              {selected.name.split(" ")[0]} <span className="font-normal text-ink-3">· {selected.wallet.toFixed(0)}c</span>
            </span>
            <input
              type="number" min={1} max={500} value={amount}
              onChange={(e) => setAmount(Math.max(1, Math.min(500, Number(e.target.value) || 1)))}
              className="w-16 rounded-lg bg-surface-2 px-2 py-1 text-right text-[12px] text-ink ring-1 ring-line tabular-nums"
              aria-label="Amount in coins"
            />
            <button
              disabled={busy}
              onClick={() => send({ grant: { agent_id: selected.id, amount } })}
              className="rounded-lg bg-good px-2 py-1 text-[11px] font-bold text-[#070709] transition hover:-translate-y-0.5 disabled:opacity-40"
            >
              + Stimulus
            </button>
            <button
              disabled={busy}
              onClick={() => send({ grant: { agent_id: selected.id, amount: -amount } })}
              className="rounded-lg bg-bad px-2 py-1 text-[11px] font-bold text-white dark:text-[#070709] transition hover:-translate-y-0.5 disabled:opacity-40"
            >
              − Fine
            </button>
          </div>
        ) : (
          <p className="mt-1 text-[11px] text-ink-3">Select a resident on the map to grant or fine them.</p>
        )}
      </section>
    </>
  );

  // Mobile: rendered in place (no trigger, no popover) inside the Sandbox tab.
  if (inline) {
    return (
      <div role="group" aria-label="Sandbox tuning" className="w-full space-y-3 rounded-2xl border border-line bg-surface-solid p-3">
        {body}
      </div>
    );
  }

  return (
    <div ref={ref} className="relative">
      <button
        onClick={() => setOpen((o) => !o)}
        aria-expanded={open}
        aria-haspopup="dialog"
        className={`flex items-center gap-1.5 rounded-xl px-3 py-1.5 text-sm font-semibold ring-1 transition hover:-translate-y-0.5 ${open ? "bg-cobalt text-white ring-transparent dark:text-[#070709]" : "bg-surface-2 text-ink ring-line"}`}
      >
        <span aria-hidden>⚙</span> Sandbox Tuning
      </button>
      {open && (
        <div
          role="dialog"
          aria-label="Sandbox tuning"
          className="popover-in absolute bottom-full left-0 z-50 mb-2 w-[320px] space-y-3 rounded-2xl border border-line bg-surface-solid p-3 shadow-[var(--shadow)]"
          style={{ transformOrigin: "bottom left" }}
        >
          {body}
        </div>
      )}
    </div>
  );
}
