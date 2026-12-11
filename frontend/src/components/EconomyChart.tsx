"use client";

import { useState } from "react";
import { HeaderToggle, Kpi, Panel, type Tone } from "./ui/Card";
import { useTheme } from "@/hooks/useTheme";
import type { MarketPoint, MarketState, TradeEvent } from "@/lib/types";

/** Validated per theme (dataviz validator, all checks PASS, CVD ΔE ≈ 30: dark on #14110f, light on #ffffff). */
export const SERIES = {
  dark: { bread: "#d97f0a", gdp: "#3b82f6" },
  light: { bread: "#d97706", gdp: "#2563eb" },
} as const;
const AXIS = { fill: "var(--chart-axis)" } as const;

const W = 360;
const H = 120;
const PAD = { l: 34, r: 10, t: 10, b: 18 };

interface LineProps {
  title: string;
  points: MarketPoint[];
  value: (p: MarketPoint) => number;
  format: (v: number) => string;
  color: string;
  reference?: { value: number; label: string };
}

/** One series per chart (no dual axes); crosshair + tooltip on hover. */
function LineChart({ title, points, value, format, color, reference }: LineProps) {
  const [hover, setHover] = useState<number | null>(null);
  const vals = points.map(value);
  const latest = vals.at(-1);

  const { path, x, y, ticks } = (() => {
    const lo0 = Math.min(...vals, reference?.value ?? Infinity);
    const hi0 = Math.max(...vals, reference?.value ?? -Infinity);
    const span = hi0 - lo0 || Math.abs(hi0) || 1;
    const lo = Math.max(0, lo0 - span * 0.1);
    const hi = hi0 + span * 0.1;
    const n = Math.max(1, vals.length - 1);
    const x = (i: number) => PAD.l + (i / n) * (W - PAD.l - PAD.r);
    const y = (v: number) => PAD.t + (1 - (v - lo) / (hi - lo)) * (H - PAD.t - PAD.b);
    const path = vals.map((v, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join("");
    return { path, x, y, ticks: [lo, (lo + hi) / 2, hi] };
  })();

  if (points.length < 2) {
    return (
      <div className="rounded-xl bg-surface-solid p-3 shadow-sm ring-1 ring-line">
        <h4 className="text-xs font-semibold text-ink-2">{title}</h4>
        <p className="py-8 text-center text-xs text-ink-3">Collecting data… (one point per game hour)</p>
      </div>
    );
  }

  const hp = hover !== null ? points[hover] : null;

  return (
    <div className="rounded-xl bg-surface-solid p-3 shadow-sm ring-1 ring-line">
      <div className="mb-1 flex items-baseline justify-between gap-2">
        <h4 className="flex items-center gap-1.5 text-xs font-semibold text-ink-2">
          <span aria-hidden className="h-2 w-2 rounded-full" style={{ background: color }} />
          {title}
        </h4>
        <span className="font-display text-[15px] tabular-nums text-ink">{latest !== undefined && format(latest)}</span>
      </div>
      <div className="relative">
        <svg
          viewBox={`0 0 ${W} ${H}`}
          className="w-full overflow-visible"
          onMouseMove={(e) => {
            const r = e.currentTarget.getBoundingClientRect();
            const px = ((e.clientX - r.left) / r.width) * W;
            const i = Math.round(((px - PAD.l) / (W - PAD.l - PAD.r)) * (points.length - 1));
            setHover(Math.max(0, Math.min(points.length - 1, i)));
          }}
          onMouseLeave={() => setHover(null)}
          role="img"
          aria-label={`${title} over time`}
        >
          {ticks.map((t, i) => (
            <g key={i}>
              <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} style={{ stroke: "var(--chart-grid)" }} />
              <text x={PAD.l - 6} y={y(t)} style={AXIS} fontSize="9" textAnchor="end" dominantBaseline="middle">
                {format(t)}
              </text>
            </g>
          ))}
          {reference && (
            <g>
              <line
                x1={PAD.l}
                x2={W - PAD.r}
                y1={y(reference.value)}
                y2={y(reference.value)}
                style={{ stroke: "var(--chart-axis)" }}
                strokeDasharray="3 3"
              />
              <text x={PAD.l + 4} y={y(reference.value) - 4} style={AXIS} fontSize="9">
                {reference.label}
              </text>
            </g>
          )}
          <path d={path} fill="none" stroke={color} strokeWidth={2} strokeLinejoin="round" strokeLinecap="round" />
          {hp && hover !== null ? (
            <g>
              <line x1={x(hover)} x2={x(hover)} y1={PAD.t} y2={H - PAD.b} style={{ stroke: "var(--chart-axis)" }} />
              <circle cx={x(hover)} cy={y(vals[hover])} r={4} fill={color} style={{ stroke: "var(--surface-solid)" }} strokeWidth={2} />
            </g>
          ) : (
            <circle cx={x(vals.length - 1)} cy={y(vals.at(-1)!)} r={4} fill={color} style={{ stroke: "var(--surface-solid)" }} strokeWidth={2} />
          )}
          <text x={PAD.l} y={H - 4} style={AXIS} fontSize="9">
            D{points[0].day} {String(points[0].hour).padStart(2, "0")}:00
          </text>
          <text x={W - PAD.r} y={H - 4} style={AXIS} fontSize="9" textAnchor="end">
            D{points.at(-1)!.day} {String(points.at(-1)!.hour).padStart(2, "0")}:00
          </text>
          {/* Hit area larger than the line */}
          <rect x={PAD.l} y={0} width={W - PAD.l - PAD.r} height={H} fill="transparent" />
        </svg>
        {hp && hover !== null && (
          <div
            className="pointer-events-none absolute top-0 rounded-md bg-surface-solid px-2 py-1 text-[11px] text-ink shadow-lg ring-1 ring-line"
            style={{
              left: `${(x(hover) / W) * 100}%`,
              transform: `translateX(${hover > points.length / 2 ? "-105%" : "5%"})`,
            }}
          >
            <div className="text-ink-2">
              Day {hp.day} · {String(hp.hour).padStart(2, "0")}:00
            </div>
            <div className="flex items-center gap-1.5 font-semibold tabular-nums">
              <span className="h-2 w-2 rounded-full" style={{ background: color }} />
              {format(vals[hover])}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export default function EconomyChart({ history, market, trades }: { history: MarketPoint[]; market: MarketState; trades: TradeEvent[] }) {
  const [table, setTable] = useState(false);
  const { theme } = useTheme();
  const series = SERIES[theme];
  const games = trades.filter((t) => t.outcome !== "stall");
  const fair = games.filter((t) => t.outcome === "fair").length;
  const betrayals = games.filter((t) => t.outcome === "seller_defected" || t.outcome === "buyer_defected").length;
  const last = history.at(-1);
  const recent = history.slice(-72); // last 3 game days
  const first = recent[0];
  const inflation = first ? market.prices.bread / first.bread_price - 1 : 0;

  const fairPct = games.length ? (100 * fair) / games.length : null;
  const gini = last?.gini ?? 0;
  const inflationTone: Tone = inflation > 0.15 ? "bad" : inflation < -0.15 ? "cobalt" : "good";

  return (
    <div className="space-y-3 p-3">
      <Panel title="Macro indicators" accent="bg-gold">
        <div className="grid grid-cols-2 gap-2">
          <Kpi
            icon="🍞"
            label="Bread inflation (3d)"
            tone={inflationTone}
            value={`${inflation >= 0 ? "+" : ""}${(inflation * 100).toFixed(1)}%`}
            sub={`supply ${market.supply.bread.toFixed(0)} · demand ${market.demand.bread.toFixed(0)}`}
          />
          <Kpi icon="💰" label="Money supply" tone="cobalt" value={`${(last?.money_supply ?? 0).toFixed(0)}c`} sub="sum of wallets" />
          <Kpi icon="⚖" label="Wealth Gini" tone={gini > 0.4 ? "bad" : "gold"} value={gini.toFixed(3)} sub="0 equal · 1 one holds all" />
          <Kpi
            icon="🏛"
            label="Treasury"
            tone={market.treasury < 0 ? "bad" : "good"}
            value={`${market.treasury.toFixed(0)}c`}
            sub={`tax rate ${(market.tax_rate * 100).toFixed(0)}%`}
          />
          <Kpi
            icon="🤝"
            label="Fair trades"
            tone={fairPct === null ? "neutral" : fairPct >= 60 ? "good" : "gold"}
            value={fairPct === null ? "–" : `${Math.round(fairPct)}%`}
            sub={`${games.length} bargaining rounds`}
          />
          <Kpi icon="⚡" label="Betrayals" tone={betrayals > 0 ? "bad" : "good"} value={`${betrayals}`} sub="gouged or stiffed (recent)" />
        </div>
      </Panel>

      <Panel
        title="Market · last 3 days"
        accent="bg-cobalt"
        right={<HeaderToggle on={table} onClick={() => setTable(!table)} labels={["Show as table", "Show charts"]} />}
      >
        {table ? (
          <div className="max-h-[420px] overflow-y-auto rounded-xl bg-surface-solid ring-1 ring-line">
            <table className="w-full text-xs tabular-nums">
              <thead className="sticky top-0 bg-surface-solid text-ink-2">
                <tr>
                  {["Time", "Bread", "Ore", "GDP 24h", "Gini"].map((h) => (
                    <th key={h} className="px-2 py-1.5 text-right first:text-left">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="text-ink">
                {[...recent].reverse().map((p) => (
                  <tr key={p.tick} className="border-t border-line">
                    <td className="px-2 py-1">
                      D{p.day} {String(p.hour).padStart(2, "0")}:00
                    </td>
                    <td className="px-2 py-1 text-right">{p.bread_price.toFixed(2)}</td>
                    <td className="px-2 py-1 text-right">{p.ore_price.toFixed(2)}</td>
                    <td className="px-2 py-1 text-right">{p.gdp.toFixed(0)}</td>
                    <td className="px-2 py-1 text-right">{p.gini.toFixed(3)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="space-y-2">
            <LineChart
              title="Bread price (coins)"
              points={recent}
              value={(p) => p.bread_price}
              format={(v) => v.toFixed(2)}
              color={series.bread}
              reference={{ value: market.base_prices.bread, label: "base" }}
            />
            <LineChart
              title="Town GDP, trailing 24h (coins)"
              points={recent}
              value={(p) => p.gdp}
              format={(v) => (v >= 1000 ? `${(v / 1000).toFixed(1)}k` : v.toFixed(0))}
              color={series.gdp}
            />
          </div>
        )}
      </Panel>
    </div>
  );
}
