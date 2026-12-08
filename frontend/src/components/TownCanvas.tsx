"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import type { Theme } from "@/hooks/useTheme";
import type { MotionFrames } from "@/hooks/useWorldStream";
import { ROLE_COLOR, ROLE_GLYPH } from "@/lib/theme";
import type { AgentState, Effect, SpeechBubble, TownMap, ZoneName } from "@/lib/types";

// ── Palettes ─────────────────────────────────────────────────────────────────
interface Palette {
  terrain: Record<string, string>;
  checker: string;
  roadMark: string;
  water: string;
  waterShine: string;
  soil: string;
  wheat: string;
  wheatHead: string;
  crystal: [string, string];
  sparkle: string;
  stall: [string, string];
  counter: string;
  fountain: string;
  fountainWater: string;
  ripple: string;
  tree: [string, string];
  rock: string;
  wall: string;
  roofs: string[];
  windowDay: string;
  door: string;
  zoneLine: string;
  labelBg: string;
  labelInk: string;
  agentRing: string;
  shadow: string;
  night: [number, number, number];
  nightMax: number;
  bubble: string;
  bubbleInk: string;
}

const PALETTES: Record<Theme, Palette> = {
  // Midnight Neon Studio
  dark: {
    terrain: {
      g: "#10231e", r: "#1e2138", w: "#0c2f55", t: "#10231e", k: "#10231e",
      F: "#1d3a1c", M: "#221a3d", K: "#35192d", S: "#16294a", R: "#151831", h: "#151831",
    },
    checker: "rgba(255,255,255,0.022)",
    roadMark: "rgba(34,211,238,0.22)",
    water: "#0c2f55",
    waterShine: "rgba(125,211,252,0.45)",
    soil: "rgba(0,0,0,0.25)",
    wheat: "#a3c33a",
    wheatHead: "#facc15",
    crystal: ["#a78bfa", "#22d3ee"],
    sparkle: "#e0f2fe",
    stall: ["#fb7185", "#2dd4bf"],
    counter: "#4c2a3f",
    fountain: "#3b4a72",
    fountainWater: "#38bdf8",
    ripple: "rgba(125,211,252,0.55)",
    tree: ["#14532d", "#22c55e"],
    rock: "#4b4f6b",
    wall: "#2b2f52",
    roofs: ["#f472b6", "#a78bfa", "#38bdf8", "#fb923c"],
    windowDay: "#64748b",
    door: "#1e1b4b",
    zoneLine: "rgba(167,139,250,0.22)",
    labelBg: "rgba(9,10,20,0.72)",
    labelInk: "#e0e7ff",
    agentRing: "#090a14",
    shadow: "rgba(0,0,0,0.45)",
    night: [5, 6, 30],
    nightMax: 0.5,
    bubble: "#fffdf7",
    bubbleInk: "#111827",
  },
  // Sunlit Isometric Paper
  light: {
    terrain: {
      g: "#d4ecc4", r: "#ebe5d6", w: "#a5d8f3", t: "#d4ecc4", k: "#d4ecc4",
      F: "#bfe6a5", M: "#dccdf5", K: "#ffd8c9", S: "#d3e8fc", R: "#f3eee4", h: "#f3eee4",
    },
    checker: "rgba(255,255,255,0.28)",
    roadMark: "rgba(120,100,70,0.22)",
    water: "#a5d8f3",
    waterShine: "rgba(255,255,255,0.75)",
    soil: "rgba(120,90,40,0.16)",
    wheat: "#65a30d",
    wheatHead: "#eab308",
    crystal: ["#8b5cf6", "#06b6d4"],
    sparkle: "#ffffff",
    stall: ["#fb7185", "#ffffff"],
    counter: "#c2836b",
    fountain: "#cbd5e1",
    fountainWater: "#60a5fa",
    ripple: "rgba(255,255,255,0.85)",
    tree: ["#4ade80", "#86efac"],
    rock: "#a8a29e",
    wall: "#fff7ea",
    roofs: ["#f97362", "#f59e0b", "#a78bfa", "#38bdf8"],
    windowDay: "#bae6fd",
    door: "#a16207",
    zoneLine: "rgba(28,27,41,0.10)",
    labelBg: "rgba(255,255,255,0.88)",
    labelInk: "#1c1b29",
    agentRing: "#ffffff",
    shadow: "rgba(60,40,90,0.22)",
    night: [40, 30, 90],
    nightMax: 0.32,
    bubble: "#ffffff",
    bubbleInk: "#1c1b29",
  },
};

const ZONE_LABEL: Record<ZoneName, string> = {
  Farm: "🌾 Farm",
  Mine: "💎 Mine",
  Market: "🛍 Market",
  TownSquare: "⛲ Town Square",
  Residential: "🏡 Homes",
};

const EFFECT_COLOR: Record<Effect["kind"], [string, string]> = {
  // [dark, light]
  coins: ["#fbbf24", "#b45309"],
  spend: ["#fb7185", "#be123c"],
  hunger: ["#34d399", "#047857"],
  trade_fair: ["#4ade80", "#15803d"],
  betrayal: ["#f43f5e", "#dc2626"],
  deadlock: ["#94a3b8", "#475569"],
  rumor: ["#c084fc", "#7c3aed"],
};

// ── Helpers ──────────────────────────────────────────────────────────────────
const hash = (x: number, y: number) => ((x * 73856093) ^ (y * 19349663)) >>> 0;
const easeOutBack = (t: number) => {
  const c1 = 1.70158;
  const c3 = c1 + 1;
  return 1 + c3 * Math.pow(t - 1, 3) + c1 * Math.pow(t - 1, 2);
};

/** Night-sky tint: 0 around midday, max around 01:00, smooth through dusk and dawn. */
function nightLevel(hour: number): number {
  const d = Math.cos(((hour - 13) / 24) * Math.PI * 2); // 1 at 13:00, -1 at 01:00
  return Math.max(0, Math.min(1, (0.25 - d) * 1.0));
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
  return lines.length > 3 ? [...lines.slice(0, 2), `${lines[2]}…`] : lines;
}

interface Scene {
  farm: [number, number][];
  crystals: [number, number][];
  water: [number, number][];
  fountain: { x: number; y: number } | null;
}

function analyse(map: TownMap): Scene {
  const farm: [number, number][] = [];
  const crystals: [number, number][] = [];
  const water: [number, number][] = [];
  for (let y = 0; y < map.height; y++)
    for (let x = 0; x < map.width; x++) {
      const c = map.tiles[y][x];
      if (c === "F") farm.push([x, y]);
      else if (c === "M" && hash(x, y) % 3 === 0) crystals.push([x, y]);
      else if (c === "w") water.push([x, y]);
    }
  const sq = map.zones.find((z) => z.name === "TownSquare");
  return { farm, crystals, water, fountain: sq ? { x: sq.x + sq.w / 2, y: sq.y + sq.h / 2 } : null };
}

/** Bake everything that doesn't move once per (size, theme). */
function renderStatic(map: TownMap, scene: Scene, ts: number, dpr: number, p: Palette): HTMLCanvasElement {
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
      g.fillStyle = p.terrain[code] ?? p.terrain.g;
      g.fillRect(px, py, ts, ts);
      if ((x + y) % 2 === 0) {
        g.fillStyle = p.checker;
        g.fillRect(px, py, ts, ts);
      }
      if (code === "F") {
        g.fillStyle = p.soil;
        g.fillRect(px + 1, py + ts * 0.78, ts - 2, ts * 0.12);
      } else if (code === "r") {
        g.fillStyle = p.roadMark;
        if (y === 5 || y === 11) g.fillRect(px + ts * 0.3, py + ts / 2 - 1, ts * 0.4, 2);
        else g.fillRect(px + ts / 2 - 1, py + ts * 0.3, 2, ts * 0.4);
      } else if (code === "t") {
        g.fillStyle = p.shadow;
        g.beginPath();
        g.ellipse(px + ts * 0.5, py + ts * 0.82, ts * 0.32, ts * 0.1, 0, 0, Math.PI * 2);
        g.fill();
        g.fillStyle = p.tree[0];
        g.beginPath();
        g.arc(px + ts * 0.5, py + ts * 0.48, ts * 0.36, 0, Math.PI * 2);
        g.fill();
        g.fillStyle = p.tree[1];
        g.beginPath();
        g.arc(px + ts * 0.4, py + ts * 0.38, ts * 0.17, 0, Math.PI * 2);
        g.fill();
      } else if (code === "k") {
        g.fillStyle = p.rock;
        g.beginPath();
        g.moveTo(px + ts * 0.12, py + ts * 0.86);
        g.lineTo(px + ts * 0.38, py + ts * 0.3);
        g.lineTo(px + ts * 0.58, py + ts * 0.5);
        g.lineTo(px + ts * 0.72, py + ts * 0.22);
        g.lineTo(px + ts * 0.9, py + ts * 0.86);
        g.closePath();
        g.fill();
      }
    }
  }

  // Mine crystals (sparkles are animated per-frame)
  for (const [x, y] of scene.crystals) {
    const px = x * ts;
    const py = y * ts;
    const k = hash(x, y);
    for (let i = 0; i < 2; i++) {
      const cx = px + ts * (0.3 + 0.38 * i);
      const h = ts * (0.32 + ((k >> (i * 3)) % 4) * 0.06);
      g.fillStyle = p.crystal[(k + i) % 2];
      g.beginPath();
      g.moveTo(cx, py + ts * 0.85 - h);
      g.lineTo(cx + ts * 0.1, py + ts * 0.85 - h * 0.35);
      g.lineTo(cx, py + ts * 0.85);
      g.lineTo(cx - ts * 0.1, py + ts * 0.85 - h * 0.35);
      g.closePath();
      g.fill();
      g.fillStyle = "rgba(255,255,255,0.35)";
      g.beginPath();
      g.moveTo(cx, py + ts * 0.85 - h);
      g.lineTo(cx + ts * 0.04, py + ts * 0.85 - h * 0.4);
      g.lineTo(cx, py + ts * 0.8);
      g.closePath();
      g.fill();
    }
  }

  // Market stalls: striped awnings along the top row of each market rect
  for (const z of map.zones.filter((zz) => zz.name === "Market")) {
    for (let x = z.x; x < z.x + z.w; x += 2) {
      const px = x * ts;
      const py = z.y * ts;
      g.fillStyle = p.counter;
      roundRect(g, px + ts * 0.12, py + ts * 0.55, ts * 1.76, ts * 0.35, 3);
      g.fill();
      const stripes = 6;
      const sw = (ts * 1.76) / stripes;
      for (let i = 0; i < stripes; i++) {
        g.fillStyle = p.stall[i % 2];
        g.beginPath();
        g.moveTo(px + ts * 0.12 + i * sw, py + ts * 0.12);
        g.lineTo(px + ts * 0.12 + (i + 1) * sw, py + ts * 0.12);
        g.lineTo(px + ts * 0.12 + (i + 1) * sw, py + ts * 0.42);
        g.arc(px + ts * 0.12 + (i + 0.5) * sw, py + ts * 0.42, sw / 2, 0, Math.PI);
        g.closePath();
        g.fill();
      }
    }
  }

  // Fountain basin
  if (scene.fountain) {
    const fx = scene.fountain.x * ts;
    const fy = scene.fountain.y * ts;
    g.fillStyle = p.fountain;
    g.beginPath();
    g.arc(fx, fy, ts * 0.95, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = p.fountainWater;
    g.beginPath();
    g.arc(fx, fy, ts * 0.78, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = p.fountain;
    g.beginPath();
    g.arc(fx, fy, ts * 0.16, 0, Math.PI * 2);
    g.fill();
  }

  // Cozy pitched-roof houses (windows are drawn per-frame so they can glow)
  map.homes.forEach(([hx, hy], i) => {
    const px = hx * ts;
    const py = hy * ts;
    g.fillStyle = p.shadow;
    g.beginPath();
    g.ellipse(px + ts * 0.5, py + ts * 0.93, ts * 0.42, ts * 0.08, 0, 0, Math.PI * 2);
    g.fill();
    g.fillStyle = p.wall;
    roundRect(g, px + ts * 0.15, py + ts * 0.42, ts * 0.7, ts * 0.5, 3);
    g.fill();
    g.fillStyle = p.roofs[i % p.roofs.length];
    g.beginPath();
    g.moveTo(px + ts * 0.02, py + ts * 0.48);
    g.lineTo(px + ts * 0.5, py + ts * 0.04);
    g.lineTo(px + ts * 0.98, py + ts * 0.48);
    g.closePath();
    g.fill();
    g.fillStyle = "rgba(255,255,255,0.18)";
    g.beginPath();
    g.moveTo(px + ts * 0.5, py + ts * 0.04);
    g.lineTo(px + ts * 0.98, py + ts * 0.48);
    g.lineTo(px + ts * 0.8, py + ts * 0.48);
    g.closePath();
    g.fill();
    g.fillStyle = p.door;
    roundRect(g, px + ts * 0.58, py + ts * 0.62, ts * 0.16, ts * 0.3, 2);
    g.fill();
  });

  // Zone outlines + labels
  const labelled = new Set<string>();
  g.font = `700 ${Math.max(10, ts * 0.36)}px ui-sans-serif, system-ui`;
  g.textBaseline = "middle";
  for (const z of map.zones) {
    g.strokeStyle = p.zoneLine;
    g.lineWidth = 1.5;
    g.setLineDash([4, 4]);
    roundRect(g, z.x * ts + 1, z.y * ts + 1, z.w * ts - 2, z.h * ts - 2, 6);
    g.stroke();
    g.setLineDash([]);
    if (labelled.has(z.name)) continue;
    labelled.add(z.name);
    const label = ZONE_LABEL[z.name];
    const tw = g.measureText(label).width;
    const lh = ts * 0.36 + 10;
    g.fillStyle = p.labelBg;
    roundRect(g, z.x * ts + 5, z.y * ts + 5, tw + 14, lh, lh / 2);
    g.fill();
    g.fillStyle = p.labelInk;
    g.fillText(label, z.x * ts + 12, z.y * ts + 5 + lh / 2 + 1);
  }
  return c;
}

// ── Particles ────────────────────────────────────────────────────────────────
interface Particle {
  x: number; // px
  y: number;
  vx: number; // px per ms
  vy: number;
  born: number;
  life: number;
  color: string;
  kind: "text" | "spark" | "ring";
  text?: string;
  size: number;
}

function spawn(list: Particle[], fx: Effect, x: number, y: number, now: number, stack: number, theme: Theme) {
  const color = EFFECT_COLOR[fx.kind][theme === "dark" ? 0 : 1];
  const big = fx.kind === "trade_fair" || fx.kind === "betrayal";
  list.push({
    x, y: y - stack * 15, vx: 0, vy: -0.028, born: now, life: big ? 1800 : 1500, color,
    kind: "text", text: fx.label, size: big ? 15 : 12,
  });
  if (fx.kind === "trade_fair") {
    list.push({ x, y, vx: 0, vy: 0, born: now, life: 900, color, kind: "ring", size: 26 });
  }
  if (fx.kind === "betrayal") {
    for (let i = 0; i < 10; i++) {
      const a = (i / 10) * Math.PI * 2 + Math.random() * 0.3;
      const sp = 0.06 + Math.random() * 0.05;
      list.push({
        x, y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp, born: now, life: 650 + Math.random() * 250,
        color: i % 2 ? color : "#facc15", kind: "spark", size: 7,
      });
    }
  }
  if (list.length > 200) list.splice(0, list.length - 200);
}

// ── Component ────────────────────────────────────────────────────────────────
interface Props {
  map: TownMap | null;
  agents: AgentState[];
  bubbles: SpeechBubble[];
  motion: RefObject<MotionFrames>;
  effects: RefObject<Effect[]>;
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  paused: boolean;
  hour: number;
  theme: Theme;
}

export default function TownCanvas({ map, agents, bubbles, motion, effects, selectedId, onSelect, paused, hour, theme }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [tile, setTile] = useState(32);
  const [hoverId, setHoverId] = useState<string | null>(null);

  // Latest props for the rAF loop without restarting it.
  const live = useRef({ agents, bubbles, selectedId, hoverId, paused, hour });
  live.current = { agents, bubbles, selectedId, hoverId, paused, hour };
  const drawn = useRef(new Map<string, { x: number; y: number }>());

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
    const pal = PALETTES[theme];
    const dpr = window.devicePixelRatio || 1;
    const W = map.width * tile;
    const H = map.height * tile;
    canvas.width = W * dpr;
    canvas.height = H * dpr;
    canvas.style.width = `${W}px`;
    canvas.style.height = `${H}px`;
    const g = canvas.getContext("2d")!;
    const scene = analyse(map);
    const base = renderStatic(map, scene, tile, dpr, pal);
    const particles: Particle[] = [];
    const bubbleBorn = new Map<string, { text: string; born: number }>();
    let raf = 0;
    const ts = tile;

    const frame = (now: number) => {
      const { agents, bubbles, selectedId, hoverId, paused, hour } = live.current;
      const m = motion.current;
      const alpha = paused ? 1 : Math.min(1, (now - m.at) / Math.max(16, m.interval));

      g.setTransform(1, 0, 0, 1, 0, 0);
      g.drawImage(base, 0, 0);
      g.setTransform(dpr, 0, 0, dpr, 0, 0);

      // ── Animated scenery ──
      g.strokeStyle = pal.waterShine;
      g.lineWidth = 1.5;
      for (const [x, y] of scene.water) {
        const off = ((now * 0.012 + hash(x, y) % 97) % (ts * 1.6)) - ts * 0.3;
        if (off < 0 || off > ts * 0.9) continue;
        g.beginPath();
        g.moveTo(x * ts + off, y * ts + ts * 0.45);
        g.quadraticCurveTo(x * ts + off + ts * 0.12, y * ts + ts * 0.36, x * ts + off + ts * 0.24, y * ts + ts * 0.45);
        g.stroke();
      }

      g.lineWidth = Math.max(1, ts * 0.045);
      g.lineCap = "round";
      for (const [x, y] of scene.farm) {
        for (let i = 0; i < 3; i++) {
          const bx = x * ts + ts * (0.22 + 0.28 * i);
          const by = y * ts + ts * 0.82;
          const sway = Math.sin(now * 0.0021 + x * 0.6 + y * 0.9 + i * 1.3) * ts * 0.09;
          const tx = bx + sway;
          const ty = by - ts * 0.55;
          g.strokeStyle = pal.wheat;
          g.beginPath();
          g.moveTo(bx, by);
          g.quadraticCurveTo(bx, by - ts * 0.3, tx, ty);
          g.stroke();
          g.fillStyle = pal.wheatHead;
          g.beginPath();
          g.ellipse(tx, ty, ts * 0.05, ts * 0.11, sway / ts, 0, Math.PI * 2);
          g.fill();
        }
      }
      g.lineCap = "butt";

      for (const [x, y] of scene.crystals) {
        const phase = (hash(x, y) % 1000) / 160;
        const s = Math.pow(Math.max(0, Math.sin(now * 0.0025 + phase)), 10);
        if (s < 0.05) continue;
        const cx = x * ts + ts * (0.3 + ((hash(x, y) >> 4) % 2) * 0.38);
        const cy = y * ts + ts * 0.42;
        const r = ts * 0.16 * s;
        g.fillStyle = pal.sparkle;
        g.globalAlpha = s;
        g.beginPath();
        g.moveTo(cx, cy - r);
        g.lineTo(cx + r * 0.25, cy - r * 0.25);
        g.lineTo(cx + r, cy);
        g.lineTo(cx + r * 0.25, cy + r * 0.25);
        g.lineTo(cx, cy + r);
        g.lineTo(cx - r * 0.25, cy + r * 0.25);
        g.lineTo(cx - r, cy);
        g.lineTo(cx - r * 0.25, cy - r * 0.25);
        g.closePath();
        g.fill();
        g.globalAlpha = 1;
      }

      if (scene.fountain) {
        const fx = scene.fountain.x * ts;
        const fy = scene.fountain.y * ts;
        g.strokeStyle = pal.ripple;
        g.lineWidth = 1.5;
        for (let k = 0; k < 3; k++) {
          const t = ((now / 1800 + k / 3) % 1);
          g.globalAlpha = 1 - t;
          g.beginPath();
          g.arc(fx, fy, ts * (0.2 + 0.55 * t), 0, Math.PI * 2);
          g.stroke();
        }
        g.globalAlpha = 1;
        // Spout
        g.fillStyle = pal.ripple;
        for (let k = 0; k < 5; k++) {
          const t = ((now / 700 + k / 5) % 1);
          const a = (k / 5) * Math.PI * 2;
          g.globalAlpha = 1 - t;
          g.beginPath();
          g.arc(fx + Math.cos(a) * ts * 0.3 * t, fy - ts * 0.35 * Math.sin(Math.PI * t) + Math.sin(a) * ts * 0.12 * t, 1.6, 0, Math.PI * 2);
          g.fill();
        }
        g.globalAlpha = 1;
      }

      // ── Night tint + glowing windows ──
      const night = nightLevel(hour) * pal.nightMax;
      if (night > 0.01) {
        const [r, gg, b] = pal.night;
        g.fillStyle = `rgba(${r},${gg},${b},${night})`;
        g.fillRect(0, 0, W, H);
      }
      const glow = Math.min(1, night / pal.nightMax);
      for (const [hx, hy] of map.homes) {
        const wx = hx * ts + ts * 0.25;
        const wy = hy * ts + ts * 0.56;
        if (glow > 0.15) {
          const grd = g.createRadialGradient(wx + ts * 0.08, wy + ts * 0.08, 0, wx + ts * 0.08, wy + ts * 0.08, ts * 0.55);
          grd.addColorStop(0, `rgba(255,200,90,${0.45 * glow})`);
          grd.addColorStop(1, "rgba(255,200,90,0)");
          g.fillStyle = grd;
          g.fillRect(wx - ts * 0.5, wy - ts * 0.5, ts * 1.2, ts * 1.2);
        }
        g.fillStyle = glow > 0.15 ? `rgba(255,214,120,${0.5 + 0.5 * glow})` : pal.windowDay;
        roundRect(g, wx, wy, ts * 0.17, ts * 0.17, 2);
        g.fill();
      }

      // ── Agents ──
      const pos = drawn.current;
      for (const a of agents) {
        const c = m.curr.get(a.id) ?? { x: a.x, y: a.y };
        const p = m.prev.get(a.id) ?? c;
        pos.set(a.id, { x: p.x + (c.x - p.x) * alpha, y: p.y + (c.y - p.y) * alpha });
      }
      const order = [...agents].sort((a, b) => (pos.get(a.id)!.y - pos.get(b.id)!.y) || (Number(b.activity === "sleeping") - Number(a.activity === "sleeping")));
      for (const a of order) {
        const pt = pos.get(a.id)!;
        const walking = a.activity === "walking";
        const phase = now / 110 + a.id.charCodeAt(2);
        const bob = walking ? Math.abs(Math.sin(phase)) * ts * 0.09 : 0;
        const squash = walking ? 1 - Math.abs(Math.cos(phase)) * 0.06 : 1;
        const cx = (pt.x + 0.5) * ts;
        const footY = (pt.y + 0.5) * ts + ts * 0.3;
        const r = ts * 0.33;
        const cy = footY - r - bob;
        const asleep = a.activity === "sleeping";
        const color = ROLE_COLOR[a.role];

        g.globalAlpha = asleep ? 0.45 : 1;
        g.fillStyle = pal.shadow;
        g.beginPath();
        g.ellipse(cx, footY, r * (0.85 - bob / ts), r * 0.28, 0, 0, Math.PI * 2);
        g.fill();

        if (a.id === selectedId) {
          const aura = g.createRadialGradient(cx, cy, r * 0.5, cx, cy, r * 2.4);
          aura.addColorStop(0, `${color}88`);
          aura.addColorStop(1, `${color}00`);
          g.fillStyle = aura;
          g.beginPath();
          g.arc(cx, cy, r * 2.4, 0, Math.PI * 2);
          g.fill();
          g.lineWidth = 2;
          for (let k = 0; k < 2; k++) {
            const t = ((now / 1400 + k / 2) % 1);
            g.strokeStyle = color;
            g.globalAlpha = 1 - t;
            g.beginPath();
            g.arc(cx, cy, r * (1.1 + 1.3 * t), 0, Math.PI * 2);
            g.stroke();
          }
          g.globalAlpha = asleep ? 0.45 : 1;
        }

        g.save();
        g.translate(cx, footY);
        g.scale(1 / squash, squash);
        g.translate(-cx, -footY);
        const body = g.createLinearGradient(cx, cy - r, cx, cy + r);
        body.addColorStop(0, "#ffffff");
        body.addColorStop(0.18, color);
        body.addColorStop(1, color);
        g.fillStyle = body;
        g.beginPath();
        g.arc(cx, cy, r, 0, Math.PI * 2);
        g.fill();
        g.strokeStyle = pal.agentRing;
        g.lineWidth = 2.5;
        g.stroke();
        g.restore();

        g.fillStyle = "#0b0c18";
        g.font = `800 ${r * 0.95}px ui-sans-serif, system-ui`;
        g.textAlign = "center";
        g.textBaseline = "middle";
        g.fillText(a.name[0], cx, cy + 1);

        // Role badge
        const bx = cx + r * 0.82;
        const by = cy - r * 0.82;
        g.fillStyle = pal.agentRing;
        g.beginPath();
        g.arc(bx, by, r * 0.48, 0, Math.PI * 2);
        g.fill();
        g.font = `${r * 0.62}px ui-sans-serif, "Segoe UI Emoji", "Apple Color Emoji"`;
        g.fillText(ROLE_GLYPH[a.role], bx, by + 1);

        if (asleep) {
          g.fillStyle = theme === "dark" ? "rgba(199,210,254,0.95)" : "rgba(79,70,229,0.9)";
          g.font = `700 ${r * 0.7}px ui-sans-serif`;
          const z = (now / 900) % 1;
          g.globalAlpha = 1 - z;
          g.fillText("z", cx + r * 1.1 + z * 6, cy - r * 1.3 - z * 12);
        }
        g.globalAlpha = 1;

        if (a.id === hoverId || a.id === selectedId) {
          g.font = `700 11px ui-sans-serif, system-ui`;
          const tw = g.measureText(a.name).width + 14;
          g.fillStyle = pal.labelBg;
          roundRect(g, cx - tw / 2, footY + 4, tw, 18, 9);
          g.fill();
          g.fillStyle = pal.labelInk;
          g.fillText(a.name, cx, footY + 13.5);
        }
      }

      // ── Particles (drain new effects, then animate) ──
      const queue = effects.current;
      if (queue.length) {
        const perAgent = new Map<string, number>();
        for (const fx of queue.splice(0, queue.length)) {
          const p = pos.get(fx.agent_id);
          if (!p) continue;
          const n = perAgent.get(fx.agent_id) ?? 0;
          perAgent.set(fx.agent_id, n + 1);
          spawn(particles, fx, (p.x + 0.5) * ts, (p.y + 0.5) * ts - ts * 0.55, now, n, theme);
        }
      }
      g.textAlign = "center";
      g.textBaseline = "middle";
      for (let i = particles.length - 1; i >= 0; i--) {
        const p = particles[i];
        const age = now - p.born;
        if (age > p.life) {
          particles.splice(i, 1);
          continue;
        }
        const t = age / p.life;
        g.globalAlpha = t < 0.15 ? t / 0.15 : 1 - Math.pow((t - 0.15) / 0.85, 2);
        if (p.kind === "text") {
          const rise = (1 - Math.pow(1 - t, 3)) * 34;
          const s = easeOutBack(Math.min(1, age / 260));
          g.font = `800 ${p.size * s}px ui-sans-serif, system-ui, "Segoe UI Emoji"`;
          g.lineWidth = 3.5;
          g.strokeStyle = theme === "dark" ? "rgba(9,10,20,0.85)" : "rgba(255,255,255,0.95)";
          g.strokeText(p.text ?? "", p.x, p.y - rise);
          g.fillStyle = p.color;
          g.fillText(p.text ?? "", p.x, p.y - rise);
        } else if (p.kind === "spark") {
          const x = p.x + p.vx * age;
          const y = p.y + p.vy * age;
          g.strokeStyle = p.color;
          g.lineWidth = 2.2;
          g.beginPath();
          g.moveTo(x, y);
          g.lineTo(x - p.vx * p.size * 10 * (1 - t), y - p.vy * p.size * 10 * (1 - t));
          g.stroke();
        } else {
          g.strokeStyle = p.color;
          g.lineWidth = 3 * (1 - t);
          g.beginPath();
          g.arc(p.x, p.y + 18, p.size * (0.3 + t), 0, Math.PI * 2);
          g.stroke();
        }
      }
      g.globalAlpha = 1;

      // ── Speech bubbles (spring-in, gentle float, no overlaps) ──
      const live_ids = new Set(bubbles.map((b) => b.agent_id));
      for (const id of bubbleBorn.keys()) if (!live_ids.has(id)) bubbleBorn.delete(id);
      g.font = `600 11.5px ui-sans-serif, system-ui`;
      g.textAlign = "left";
      g.textBaseline = "top";
      const placed: { x: number; y: number; w: number; h: number }[] = [];
      const layouts: { bx: number; by: number; w: number; h: number; cx: number; top: number; lines: string[]; s: number; color: string }[] = [];
      for (const b of bubbles) {
        const pt = pos.get(b.agent_id);
        const who = agents.find((x) => x.id === b.agent_id);
        if (!pt || !who) continue;
        const seen = bubbleBorn.get(b.agent_id);
        if (!seen || seen.text !== b.text) bubbleBorn.set(b.agent_id, { text: b.text, born: now });
        const born = bubbleBorn.get(b.agent_id)!.born;
        const s = easeOutBack(Math.min(1, (now - born) / 380));
        const float = Math.sin((now + b.agent_id.charCodeAt(2) * 300) / 650) * 2;
        const cx = (pt.x + 0.5) * ts;
        const top = (pt.y + 0.5) * ts - ts * 0.75 + float;
        const lines = wrap(g, b.text, 150);
        const w = Math.max(...lines.map((l) => g.measureText(l).width)) + 18;
        const h = lines.length * 14 + 12;
        const bx = Math.max(2, Math.min(W - w - 2, cx - w / 2));
        let by = Math.max(2, top - h - 9);
        for (let tries = 0; tries < 6; tries++) {
          const hit = placed.find((q) => bx < q.x + q.w + 4 && bx + w + 4 > q.x && by < q.y + q.h + 4 && by + h + 4 > q.y);
          if (!hit) break;
          by = hit.y - h - 6 >= 2 ? hit.y - h - 6 : hit.y + hit.h + 6;
        }
        placed.push({ x: bx, y: by, w, h });
        layouts.push({ bx, by, w, h, cx, top, lines, s, color: ROLE_COLOR[who.role] });
      }
      // Draw: tails under bodies under text, so a long tail never crosses words.
      for (const pass of [0, 1, 2]) {
        for (const L of layouts) {
          g.save();
          g.translate(L.cx, L.top);
          g.scale(L.s, L.s);
          g.translate(-L.cx, -L.top);
          if (pass === 0) {
            const above = L.by + L.h <= L.top;
            const baseY = above ? L.by + L.h - 1 : L.by + 1;
            const tipX = Math.max(L.bx + 10, Math.min(L.bx + L.w - 10, L.cx));
            g.fillStyle = pal.bubble;
            g.strokeStyle = L.color;
            g.lineWidth = 2;
            g.beginPath();
            g.moveTo(tipX - 6, baseY);
            g.lineTo(L.cx, above ? Math.max(baseY + 8, L.top - 2) : L.top);
            g.lineTo(tipX + 6, baseY);
            g.fill();
            g.stroke();
          } else if (pass === 1) {
            g.shadowColor = theme === "dark" ? `${L.color}66` : "rgba(60,40,90,0.18)";
            g.shadowBlur = 12;
            g.shadowOffsetY = 3;
            g.fillStyle = pal.bubble;
            roundRect(g, L.bx, L.by, L.w, L.h, 10);
            g.fill();
            g.shadowColor = "transparent";
            g.strokeStyle = L.color;
            g.lineWidth = 2;
            g.stroke();
          } else {
            g.fillStyle = pal.bubbleInk;
            L.lines.forEach((l, i) => g.fillText(l, L.bx + 9, L.by + 6 + i * 14));
          }
          g.restore();
        }
      }

      raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);
    return () => cancelAnimationFrame(raf);
  }, [map, tile, motion, effects, theme]);

  const hit = (e: React.MouseEvent<HTMLCanvasElement>): string | null => {
    const rect = e.currentTarget.getBoundingClientRect();
    const mx = (e.clientX - rect.left) / tile - 0.5;
    const my = (e.clientY - rect.top) / tile - 0.5 + 0.2; // avatars stand slightly above their tile centre
    let best: string | null = null;
    let bestD = 0.65;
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
      {!map && <div className="text-sm text-ink-3">Loading town map…</div>}
      <canvas
        ref={canvasRef}
        className={`rounded-2xl ring-1 ring-line shadow-[var(--shadow)] ${hoverId ? "cursor-pointer" : "cursor-default"}`}
        onClick={(e) => onSelect(hit(e))}
        onMouseMove={(e) => setHoverId(hit(e))}
        onMouseLeave={() => setHoverId(null)}
        aria-label="EchoVerse town map. Click a resident to inspect them."
        role="img"
      />
    </div>
  );
}
