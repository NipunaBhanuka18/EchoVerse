"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import type { MotionFrames } from "@/hooks/useWorldStream";
import { ROLE_COLOR, ROLE_GLYPH } from "@/lib/theme";
import type { AgentState, SpeechBubble, TownMap, ZoneName } from "@/lib/types";

const TERRAIN_FILL: Record<string, string> = {
  g: "#1b3326",
  r: "#363b47",
  w: "#16456b",
  t: "#1b3326",
  k: "#2b2f36",
  F: "#4a3d1e",
  M: "#33292c",
  K: "#352845",
  S: "#3d3a30",
  R: "#252c38",
  h: "#252c38",
};

const ZONE_LABEL: Record<ZoneName, string> = {
  Farm: "🌾 Farm",
  Mine: "⛏ Mine",
  Market: "⚖ Market",
  TownSquare: "⛲ Town Square",
  Residential: "🏠 Homes",
};

interface Props {
  map: TownMap | null;
  agents: AgentState[];
  bubbles: SpeechBubble[];
  motion: RefObject<MotionFrames>;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  paused: boolean;
  hour: number;
}

/** Bake the static town (terrain, zones, homes, labels) once per size. */
function renderStatic(map: TownMap, ts: number, dpr: number): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = map.width * ts * dpr;
  c.height = map.height * ts * dpr;
  const g = c.getContext("2d")!;
  g.scale(dpr, dpr);

  for (let y = 0; y < map.height; y++) {
    for (let x = 0; x < map.width; x++) {
      const code = map.tiles[y][x];
      const px = x * ts;
      const py = y * ts;
      g.fillStyle = TERRAIN_FILL[code] ?? "#222";
      g.fillRect(px, py, ts, ts);
      // Subtle checker texture so the grid reads without drawing grid lines.
      if ((x + y) % 2 === 0) {
        g.fillStyle = "rgba(255,255,255,0.025)";
        g.fillRect(px, py, ts, ts);
      }
      switch (code) {
        case "F": // crop rows
          g.strokeStyle = "rgba(190,160,70,0.35)";
          g.lineWidth = 1;
          for (let i = 1; i < 4; i++) {
            g.beginPath();
            g.moveTo(px + 2, py + (ts * i) / 4);
            g.lineTo(px + ts - 2, py + (ts * i) / 4);
            g.stroke();
          }
          break;
        case "M": // ore specks
          g.fillStyle = "rgba(240,190,90,0.35)";
          g.fillRect(px + ts * 0.25, py + ts * 0.3, 2, 2);
          g.fillRect(px + ts * 0.65, py + ts * 0.6, 2, 2);
          break;
        case "K": // stall awnings
          if (y % 2 === 1) {
            g.fillStyle = x % 2 ? "rgba(167,139,250,0.4)" : "rgba(244,114,182,0.35)";
            g.fillRect(px + 2, py + 2, ts - 4, ts * 0.25);
          }
          break;
        case "r":
          g.fillStyle = "rgba(255,255,255,0.05)";
          g.fillRect(px + ts / 2 - 1, py + ts / 2 - 1, 2, 2);
          break;
        case "w":
          g.strokeStyle = "rgba(140,200,255,0.25)";
          g.beginPath();
          g.moveTo(px + ts * 0.2, py + ts * 0.5);
          g.quadraticCurveTo(px + ts * 0.5, py + ts * 0.3, px + ts * 0.8, py + ts * 0.5);
          g.stroke();
          break;
        case "t":
          g.fillStyle = "#2f6b3a";
          g.beginPath();
          g.arc(px + ts / 2, py + ts / 2, ts * 0.38, 0, Math.PI * 2);
          g.fill();
          g.fillStyle = "#3f8a4b";
          g.beginPath();
          g.arc(px + ts * 0.42, py + ts * 0.42, ts * 0.2, 0, Math.PI * 2);
          g.fill();
          break;
        case "k":
          g.fillStyle = "#4b505a";
          g.beginPath();
          g.moveTo(px + ts * 0.15, py + ts * 0.85);
          g.lineTo(px + ts * 0.45, py + ts * 0.2);
          g.lineTo(px + ts * 0.85, py + ts * 0.85);
          g.closePath();
          g.fill();
          break;
      }
    }
  }

  // Homes
  for (const [hx, hy] of map.homes) {
    const px = hx * ts;
    const py = hy * ts;
    g.fillStyle = "#6b4f3a";
    g.fillRect(px + ts * 0.18, py + ts * 0.45, ts * 0.64, ts * 0.45);
    g.fillStyle = "#b45f3c";
    g.beginPath();
    g.moveTo(px + ts * 0.08, py + ts * 0.5);
    g.lineTo(px + ts * 0.5, py + ts * 0.12);
    g.lineTo(px + ts * 0.92, py + ts * 0.5);
    g.closePath();
    g.fill();
    g.fillStyle = "#f6d68a";
    g.fillRect(px + ts * 0.44, py + ts * 0.62, ts * 0.14, ts * 0.28);
  }

  // Zone outlines + labels (one label per zone name)
  const labelled = new Set<string>();
  g.font = `600 ${Math.max(10, ts * 0.38)}px ui-sans-serif, system-ui`;
  g.textBaseline = "top";
  for (const z of map.zones) {
    g.strokeStyle = "rgba(255,255,255,0.10)";
    g.lineWidth = 1;
    g.strokeRect(z.x * ts + 0.5, z.y * ts + 0.5, z.w * ts - 1, z.h * ts - 1);
    if (labelled.has(z.name)) continue;
    labelled.add(z.name);
    const label = ZONE_LABEL[z.name];
    const tw = g.measureText(label).width;
    g.fillStyle = "rgba(10,12,16,0.65)";
    g.fillRect(z.x * ts + 4, z.y * ts + 4, tw + 10, ts * 0.38 + 8);
    g.fillStyle = "rgba(255,255,255,0.85)";
    g.fillText(label, z.x * ts + 9, z.y * ts + 8);
  }
  return c;
}

function wrap(g: CanvasRenderingContext2D, text: string, maxW: number): string[] {
  const words = text.split(/\s+/);
  const lines: string[] = [];
  let line = "";
  for (const w of words) {
    const test = line ? `${line} ${w}` : w;
    if (g.measureText(test).width > maxW && line) {
      lines.push(line);
      line = w;
    } else line = test;
  }
  if (line) lines.push(line);
  if (lines.length > 3) return [...lines.slice(0, 2), `${lines[2]}…`];
  return lines;
}

function roundRect(g: CanvasRenderingContext2D, x: number, y: number, w: number, h: number, r: number) {
  g.beginPath();
  g.moveTo(x + r, y);
  g.arcTo(x + w, y, x + w, y + h, r);
  g.arcTo(x + w, y + h, x, y + h, r);
  g.arcTo(x, y + h, x, y, r);
  g.arcTo(x, y, x + w, y, r);
  g.closePath();
}

/** Night-sky tint: 0 at midday, ~0.45 at midnight, smooth through dusk and dawn. */
function nightAlpha(hour: number): number {
  const d = Math.cos(((hour - 13) / 24) * Math.PI * 2); // 1 at 13:00, -1 at 01:00
  return Math.max(0, Math.min(0.45, (0.25 - d) * 0.45));
}

export default function TownCanvas({ map, agents, bubbles, motion, selectedId, onSelect, paused, hour }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [tile, setTile] = useState(32);
  const [hoverId, setHoverId] = useState<string | null>(null);

  // Latest props for the rAF loop without restarting it.
  const live = useRef({ agents, bubbles, selectedId, hoverId, paused, hour });
  live.current = { agents, bubbles, selectedId, hoverId, paused, hour };
  const drawn = useRef(new Map<string, { x: number; y: number }>());

  // Fit tile size to container width.
  useEffect(() => {
    if (!map || !wrapRef.current) return;
    const el = wrapRef.current;
    const ro = new ResizeObserver(() => {
      const byW = el.clientWidth / map.width;
      const byH = el.clientHeight / map.height;
      setTile(Math.max(12, Math.floor(Math.min(byW, byH))));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [map]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!map || !canvas) return;
    const dpr = window.devicePixelRatio || 1;
    const W = map.width * tile;
    const H = map.height * tile;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    canvas.style.width = `${W}px`;
    canvas.style.height = `${H}px`;
    const g = canvas.getContext("2d")!;
    const base = renderStatic(map, tile, dpr);
    let raf = 0;

    const frame = (now: number) => {
      const { agents, bubbles, selectedId, hoverId, paused, hour } = live.current;
      const m = motion.current;
      const alpha = paused ? 1 : Math.min(1, (now - m.at) / Math.max(16, m.interval));

      g.setTransform(1, 0, 0, 1, 0, 0);
      g.drawImage(base, 0, 0);
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      const night = nightAlpha(hour);
      if (night > 0) {
        g.fillStyle = `rgba(8,12,40,${night})`;
        g.fillRect(0, 0, W, H);
        // Lit windows at night
        g.fillStyle = `rgba(255,214,120,${night * 1.6})`;
        for (const [hx, hy] of map.homes) g.fillRect(hx * tile + tile * 0.42, hy * tile + tile * 0.6, tile * 0.18, tile * 0.3);
      }

      const pos = drawn.current;
      for (const a of agents) {
        const c = m.curr.get(a.id) ?? { x: a.x, y: a.y };
        const p = m.prev.get(a.id) ?? c;
        pos.set(a.id, { x: p.x + (c.x - p.x) * alpha, y: p.y + (c.y - p.y) * alpha });
      }

      // Agents (sleeping ones drawn first, dimmed)
      const order = [...agents].sort((a, b) => Number(b.activity === "sleeping") - Number(a.activity === "sleeping"));
      for (const a of order) {
        const pt = pos.get(a.id)!;
        const cx = (pt.x + 0.5) * tile;
        const bob = a.activity === "walking" ? Math.sin(now / 90 + a.id.charCodeAt(2)) * tile * 0.04 : 0;
        const cy = (pt.y + 0.5) * tile + bob;
        const r = tile * 0.34;
        const asleep = a.activity === "sleeping";
        const hl = a.id === selectedId || a.id === hoverId;

        g.globalAlpha = asleep ? 0.45 : 1;
        g.fillStyle = "rgba(0,0,0,0.35)";
        g.beginPath();
        g.ellipse(cx, (pt.y + 0.5) * tile + r * 0.85, r * 0.8, r * 0.3, 0, 0, Math.PI * 2);
        g.fill();

        if (a.id === selectedId) {
          g.strokeStyle = "rgba(255,255,255,0.9)";
          g.lineWidth = 2;
          g.beginPath();
          g.arc(cx, cy, r + 4 + Math.sin(now / 200) * 1.5, 0, Math.PI * 2);
          g.stroke();
        }
        g.fillStyle = ROLE_COLOR[a.role];
        g.beginPath();
        g.arc(cx, cy, r, 0, Math.PI * 2);
        g.fill();
        g.strokeStyle = "#0c0f14";
        g.lineWidth = 2;
        g.stroke();

        g.fillStyle = "#0c0f14";
        g.font = `700 ${r * 0.95}px ui-sans-serif, system-ui`;
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.fillText(a.name[0], cx, cy + 1);

        // Role badge
        g.font = `${r * 0.8}px ui-sans-serif, system-ui, "Segoe UI Emoji"`;
        g.fillText(ROLE_GLYPH[a.role], cx + r * 0.85, cy - r * 0.8);

        if (asleep) {
          g.fillStyle = "rgba(200,210,255,0.9)";
          g.font = `600 ${r * 0.8}px ui-sans-serif`;
          g.fillText("z", cx + r * 0.9, cy - r * 1.4 - Math.sin(now / 400) * 3);
        }
        g.globalAlpha = 1;

        if (hl) {
          g.font = `600 11px ui-sans-serif, system-ui`;
          const label = a.name;
          const tw = g.measureText(label).width + 10;
          g.fillStyle = "rgba(10,12,16,0.85)";
          roundRect(g, cx - tw / 2, cy + r + 4, tw, 16, 4);
          g.fill();
          g.fillStyle = "#e5e7eb";
          g.fillText(label, cx, cy + r + 12.5);
        }
      }

      // Speech bubbles on top
      g.font = `500 11.5px ui-sans-serif, system-ui`;
      g.textAlign = "left";
      g.textBaseline = "top";
      const placed: { x: number; y: number; w: number; h: number }[] = [];
      const layouts: { bx: number; by: number; w: number; h: number; cx: number; top: number; lines: string[] }[] = [];
      for (const b of bubbles) {
        const pt = pos.get(b.agent_id);
        if (!pt) continue;
        const cx = (pt.x + 0.5) * tile;
        const top = (pt.y + 0.5) * tile - tile * 0.45;
        const lines = wrap(g, b.text, 150);
        const w = Math.max(...lines.map((l) => g.measureText(l).width)) + 14;
        const h = lines.length * 14 + 10;
        let bx = cx - w / 2;
        bx = Math.max(2, Math.min(W - w - 2, bx));
        let by = Math.max(2, top - h - 8);
        // Nudge upward (then downward if at the top edge) until clear of earlier bubbles.
        for (let tries = 0; tries < 6; tries++) {
          const hitBox = placed.find((p) => bx < p.x + p.w + 4 && bx + w + 4 > p.x && by < p.y + p.h + 4 && by + h + 4 > p.y);
          if (!hitBox) break;
          by = hitBox.y - h - 6 >= 2 ? hitBox.y - h - 6 : hitBox.y + hitBox.h + 6;
        }
        placed.push({ x: bx, y: by, w, h });
        layouts.push({ bx, by, w, h, cx, top, lines });
      }
      // Three passes so a long tail never cuts through another bubble's text:
      // tails underneath, then bubble bodies, then text.
      g.fillStyle = "rgba(250,250,245,0.96)";
      for (const { bx, by, w, h, cx, top } of layouts) {
        const above = by + h <= top;
        const baseY = above ? by + h - 1 : by + 1;
        const tipX = Math.max(bx + 8, Math.min(bx + w - 8, cx));
        g.beginPath();
        g.moveTo(tipX - 5, baseY);
        g.lineTo(tipX + 5, baseY);
        g.lineTo(cx, above ? Math.max(baseY + 7, top - 2) : top);
        g.closePath();
        g.fill();
      }
      for (const { bx, by, w, h } of layouts) {
        roundRect(g, bx, by, w, h, 8);
        g.fill();
      }
      g.fillStyle = "#111827";
      for (const { bx, by, lines } of layouts) lines.forEach((l, i) => g.fillText(l, bx + 7, by + 5 + i * 14));

      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [map, tile, motion]);

  const hit = (e: React.MouseEvent<HTMLCanvasElement>): string | null => {
    const rect = e.currentTarget.getBoundingClientRect();
    const mx = (e.clientX - rect.left) / tile - 0.5;
    const my = (e.clientY - rect.top) / tile - 0.5;
    let best: string | null = null;
    let bestD = 0.6;
    for (const [id, p] of drawn.current) {
      const d = Math.hypot(p.x - mx, p.y - my);
      if (d < bestD) {
        bestD = d;
        best = id;
      }
    }
    return best;
  };

  return (
    <div ref={wrapRef} className="relative flex h-full w-full items-center justify-center overflow-hidden">
      {!map && <div className="text-sm text-zinc-500">Loading town map…</div>}
      <canvas
        ref={canvasRef}
        className={`rounded-xl shadow-2xl shadow-black/50 ${hoverId ? "cursor-pointer" : "cursor-default"}`}
        onClick={(e) => onSelect(hit(e))}
        onMouseMove={(e) => setHoverId(hit(e))}
        onMouseLeave={() => setHoverId(null)}
        aria-label="EchoVerse town map. Click a resident to inspect them."
        role="img"
      />
    </div>
  );
}
