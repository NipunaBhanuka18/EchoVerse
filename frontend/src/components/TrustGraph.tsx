"use client";

import { useMemo, useState, type CSSProperties } from "react";
import { HeaderToggle, Kpi, Panel } from "./ui/Card";
import { useTheme } from "@/hooks/useTheme";
import { ROLE_COLOR, TRUST_COLOR, fmtSigned } from "@/lib/theme";
import type { AgentRole, NetworkEdge, NetworkNode, TrustNetwork } from "@/lib/types";

const S = 400;
const C = S / 2;
const RING = 150;
const ROLE_ORDER: AgentRole[] = ["farmer", "miner", "merchant", "guard", "journalist"];
const MAX_PULSES = 14;
// The viewBox is padded beyond the S×S layout square so ring labels never clip.
const VX = -44;
const VY = -8;
const VW = S + 88;
const VH = S + 16;

type Layer = "trust" | "distrust" | "rumors";

function layout(nodes: NetworkNode[]) {
  const sorted = [...nodes].sort((a, b) => ROLE_ORDER.indexOf(a.role) - ROLE_ORDER.indexOf(b.role) || a.id.localeCompare(b.id));
  const pos = new Map<string, { x: number; y: number; a: number }>();
  sorted.forEach((n, i) => {
    const a = (i / sorted.length) * Math.PI * 2 - Math.PI / 2;
    pos.set(n.id, { x: C + Math.cos(a) * RING, y: C + Math.sin(a) * RING, a });
  });
  return pos;
}

/** Curved edge bowing toward the centre; offset so a→b and b→a don't overlap. */
function edgePath(p: { x: number; y: number }, q: { x: number; y: number }) {
  const mx = (p.x + q.x) / 2;
  const my = (p.y + q.y) / 2;
  const cx = mx + (C - mx) * 0.45 + (q.y - p.y) * 0.06;
  const cy = my + (C - my) * 0.45 - (q.x - p.x) * 0.06;
  return `M${p.x.toFixed(1)},${p.y.toFixed(1)} Q${cx.toFixed(1)},${cy.toFixed(1)} ${q.x.toFixed(1)},${q.y.toFixed(1)}`;
}

interface Props {
  network: TrustNetwork | null;
  error: string | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export default function TrustGraph({ network, error, selectedId, onSelect }: Props) {
  const { theme } = useTheme();
  const tc = TRUST_COLOR[theme];
  const [hover, setHover] = useState<string | null>(null);
  const [layers, setLayers] = useState<Record<Layer, boolean>>({ trust: true, distrust: true, rumors: true });
  const [table, setTable] = useState(false);

  const pos = useMemo(() => layout(network?.nodes ?? []), [network?.nodes]);
  const byId = useMemo(() => new Map((network?.nodes ?? []).map((n) => [n.id, n])), [network?.nodes]);

  if (!network) {
    return <div className="p-6 text-center text-sm text-ink-3">{error ? `Network unavailable: ${error}` : "Mapping the social graph…"}</div>;
  }

  const focus = hover ?? selectedId;
  const visible = (e: NetworkEdge) =>
    Math.abs(e.trust) >= 0.02 && (e.trust > 0 ? layers.trust : layers.distrust);
  const edges = network.edges.filter(visible).sort((a, b) => Math.abs(a.trust) - Math.abs(b.trust));
  const hops = network.rumor_paths.flatMap((r) => r.hops.map((h) => ({ ...h, rumor: r.rumor_id }))).slice(-MAX_PULSES);
  const hn = hover ? byId.get(hover) : null;
  const hp = hover ? pos.get(hover) : null;

  return (
    <div className="space-y-3 p-3">
      <Panel title="Community metrics" accent="bg-cobalt">
        <div className="grid grid-cols-2 gap-2">
          <Kpi
            icon="◐"
            label="Polarization"
            tone={network.polarization >= 0.5 ? "bad" : network.polarization >= 0.25 ? "gold" : "good"}
            value={network.polarization.toFixed(2)}
            sub="0 consensus · 1 split"
          />
          <Kpi icon="♥" label="Mean trust" tone={network.mean_trust >= 0 ? "good" : "bad"} value={fmtSigned(network.mean_trust)} sub="all opinions" />
          <Kpi icon="⋰" label="Density" tone="cobalt" value={`${Math.round(network.density * 100)}%`} sub={`${network.edges.length} opinions`} />
          <Kpi icon="±" label="Warm / cold" tone="accent" value={`${network.positive_edges}/${network.negative_edges}`} sub="trusting vs. wary ties" />
        </div>
      </Panel>

      <Panel
        title="Trust network"
        accent="bg-accent"
        right={<HeaderToggle on={table} onClick={() => setTable(!table)} labels={["Show as table", "Show graph"]} />}
      >
        <div className="mb-2 flex flex-wrap items-center gap-1.5">
          {(
            [
              ["trust", "Trust", <span key="t" className="inline-block h-0.5 w-4 rounded" style={{ background: tc.trust }} />],
              ["distrust", "Distrust · betrayal", <span key="d" className="inline-block w-4 border-t-2 border-dashed" style={{ borderColor: tc.betrayal }} />],
              ["rumors", "Rumor spread", <span key="r" className="inline-block h-2 w-2 rounded-full bg-accent-3" />],
            ] as [Layer, string, React.ReactNode][]
          ).map(([k, label, swatch]) => (
            <button
              key={k}
              onClick={() => setLayers((l) => ({ ...l, [k]: !l[k] }))}
              aria-pressed={layers[k]}
              className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-semibold ring-1 transition ${layers[k] ? "bg-surface-solid text-ink ring-line" : "text-ink-3 ring-transparent line-through"}`}
            >
              {swatch}
              {label}
            </button>
          ))}
        </div>

        {table ? (
          <div className="max-h-[440px] overflow-y-auto rounded-xl bg-surface-solid ring-1 ring-line">
            <table className="w-full text-xs tabular-nums">
              <thead className="sticky top-0 bg-surface-solid text-ink-2">
                <tr>
                  {["Resident", "Reputation", "Trusted by", "Distrusted by", "Rumors known", "Relayed"].map((h) => (
                    <th key={h} className="px-2 py-1.5 text-right first:text-left">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="text-ink">
                {[...network.nodes]
                  .sort((a, b) => b.reputation - a.reputation)
                  .map((n) => (
                    <tr key={n.id} className="cursor-pointer border-t border-line hover:bg-surface-2" onClick={() => onSelect(n.id)}>
                      <td className="px-2 py-1">
                        <span className="mr-1.5 inline-block h-2 w-2 rounded-full" style={{ background: ROLE_COLOR[n.role] }} />
                        {n.name}
                        {n.boycotted && <span className="ml-1 text-accent-ink">⛔</span>}
                      </td>
                      <td className="px-2 py-1 text-right">{fmtSigned(n.reputation)}</td>
                      <td className="px-2 py-1 text-right">{n.trusted_by}</td>
                      <td className="px-2 py-1 text-right">{n.distrusted_by}</td>
                      <td className="px-2 py-1 text-right">{n.rumors_known}</td>
                      <td className="px-2 py-1 text-right">{n.rumors_relayed}</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="relative rounded-xl bg-[radial-gradient(circle_at_50%_48%,color-mix(in_srgb,var(--accent)_7%,var(--surface-solid)),var(--surface-solid)_70%)] shadow-sm ring-1 ring-line">
            <svg viewBox={`${VX} ${VY} ${VW} ${VH}`} className="block w-full" role="img" aria-label="Trust network of the 16 residents">
              <circle cx={C} cy={C} r={RING} fill="none" stroke="var(--chart-grid)" strokeDasharray="2 5" />
              {edges.map((e) => {
                const p = pos.get(e.source);
                const q = pos.get(e.target);
                if (!p || !q) return null;
                const on = !focus || e.source === focus || e.target === focus;
                const neg = e.trust < 0;
                return (
                  <path
                    key={`${e.source}-${e.target}`}
                    d={edgePath(p, q)}
                    fill="none"
                    stroke={neg ? tc.betrayal : tc.trust}
                    strokeWidth={0.6 + Math.abs(e.trust) * (e.betrayal ? 3 : 2.4)}
                    strokeDasharray={neg ? (e.betrayal ? "5 3" : "2 3") : undefined}
                    strokeLinecap="round"
                    opacity={on ? 0.25 + Math.abs(e.trust) * 0.7 : 0.05}
                    style={{ transition: "opacity .25s" }}
                  >
                    <title>
                      {byId.get(e.source)?.name} → {byId.get(e.target)?.name}: {fmtSigned(e.trust)}
                      {e.betrayal ? " (remembers a betrayal)" : ""}
                    </title>
                  </path>
                );
              })}

              {layers.rumors &&
                hops.map((h, i) => {
                  const p = pos.get(h.source);
                  const q = pos.get(h.target);
                  if (!p || !q) return null;
                  const style = {
                    "--x0": `${p.x}px`,
                    "--y0": `${p.y}px`,
                    "--x1": `${q.x}px`,
                    "--y1": `${q.y}px`,
                    animationDelay: `${(i * 0.37) % 2.4}s`,
                  } as CSSProperties;
                  return (
                    <g key={`${h.rumor}-${h.source}-${h.target}`}>
                      <line x1={p.x} y1={p.y} x2={q.x} y2={q.y} stroke="var(--accent-3)" strokeOpacity={0.35} strokeWidth={1} strokeDasharray="1 4" />
                      <circle r={3.5} cx={0} cy={0} fill="var(--accent-3)" className="rumor-travel" style={style} />
                    </g>
                  );
                })}

              {network.nodes.map((n) => {
                const p = pos.get(n.id)!;
                const r = 9 + Math.min(6, n.trusted_by * 0.6);
                const dim = focus && focus !== n.id && !network.edges.some((e) => (e.source === focus && e.target === n.id) || (e.target === focus && e.source === n.id));
                const lx = C + Math.cos(p.a) * (RING + r + 14);
                const ly = C + Math.sin(p.a) * (RING + r + 14);
                return (
                  <g
                    key={n.id}
                    className="cursor-pointer"
                    opacity={dim ? 0.35 : 1}
                    style={{ transition: "opacity .25s" }}
                    onMouseEnter={() => setHover(n.id)}
                    onMouseLeave={() => setHover(null)}
                    onClick={() => onSelect(n.id)}
                    role="button"
                    tabIndex={0}
                    aria-label={`${n.name}, reputation ${n.reputation.toFixed(2)}`}
                    onKeyDown={(e) => e.key === "Enter" && onSelect(n.id)}
                    onFocus={() => setHover(n.id)}
                    onBlur={() => setHover(null)}
                  >
                    <circle cx={p.x} cy={p.y} r={r + 8} fill="transparent" />
                    {n.boycotted && <circle cx={p.x} cy={p.y} r={r + 5} fill="none" stroke="var(--accent)" strokeWidth={2} strokeDasharray="3 2" />}
                    {n.id === selectedId && <circle cx={p.x} cy={p.y} r={r + 3.5} fill="none" stroke="var(--ink)" strokeWidth={1.5} />}
                    <circle cx={p.x} cy={p.y} r={r} fill={ROLE_COLOR[n.role]} stroke="var(--surface-solid)" strokeWidth={2} />
                    <text x={p.x} y={p.y + 0.5} textAnchor="middle" dominantBaseline="middle" fontSize={r * 0.95} fontWeight={800} fill="#11100e">
                      {n.name[0]}
                    </text>
                    <text
                      x={lx}
                      y={ly}
                      textAnchor={Math.abs(Math.cos(p.a)) < 0.2 ? "middle" : Math.cos(p.a) > 0 ? "start" : "end"}
                      dominantBaseline="middle"
                      fontSize={9.5}
                      fill="var(--ink-2)"
                    >
                      {n.name.split(" ")[0]}
                    </text>
                  </g>
                );
              })}
            </svg>

            {hn && hp && (
              <div
                className="pointer-events-none absolute z-10 w-[220px] rounded-xl bg-surface-solid p-2.5 text-[11px] text-ink shadow-lg ring-1 ring-line"
                style={{
                  left: `${((hp.x - VX) / VW) * 100}%`,
                  top: `${((hp.y - VY) / VH) * 100}%`,
                  transform: `translate(${hp.x > C ? "-108%" : "8%"}, ${hp.y > C ? "-108%" : "8%"})`,
                }}
              >
                <div className="flex items-center gap-1.5 font-semibold">
                  <span className="h-2 w-2 rounded-full" style={{ background: ROLE_COLOR[hn.role] }} />
                  {hn.name}
                </div>
                <div className="mt-1 grid grid-cols-2 gap-x-2 gap-y-0.5 tabular-nums text-ink-2">
                  <span>Reputation</span>
                  <span className="text-right text-ink">{fmtSigned(hn.reputation)}</span>
                  <span>Trusted by</span>
                  <span className="text-right text-ink">{hn.trusted_by}</span>
                  <span>Distrusted by</span>
                  <span className="text-right text-ink">{hn.distrusted_by}</span>
                  <span>Rumors known / relayed</span>
                  <span className="text-right text-ink">
                    {hn.rumors_known} / {hn.rumors_relayed}
                  </span>
                </div>
                {hn.boycotted && <div className="mt-1 font-semibold text-accent-ink">⛔ Under trade boycott</div>}
              </div>
            )}
          </div>
        )}

      </Panel>

      {network.rumor_paths.length > 0 && (
        <Panel title="Gossip cascades" accent="bg-accent-3">
          <ul className="space-y-1.5">
            {network.rumor_paths.map((r) => (
              <li key={r.rumor_id} className="text-[12px] text-ink-2">
                <span className="font-display text-ink">“{r.text}”</span>
                <span className="ml-1 text-ink-3">
                  · from {byId.get(r.origin_id)?.name.split(" ")[0]} · {r.holders.length} know · {r.hops.length} hop{r.hops.length === 1 ? "" : "s"}
                </span>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}
