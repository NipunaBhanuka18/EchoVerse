"use client";

import { useEffect, useRef, useState, type RefObject } from "react";
import type { Theme } from "@/hooks/useTheme";
import type { MotionFrames } from "@/hooks/useWorldStream";
import { ROLE_COLOR, ROLE_GLYPH } from "@/lib/theme";
import type { AgentState, Effect, SpeechBubble, TownMap, XRayView, ZoneName } from "@/lib/types";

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
  xrayExplored: [number, number, number];
  xrayFrontier: string;
  xrayPath: string;
}

const PALETTES: Record<Theme, Palette> = {
  // Deep Obsidian & Vivid Amber/Gold
  dark: {
    terrain: {
      g: "#111511", r: "#201b17", w: "#0b3b44", t: "#111511", k: "#111511",
      F: "#2b2210", M: "#17142c", K: "#2b1517", S: "#0e2628", R: "#17141a", h: "#17141a",
    },
    checker: "rgba(250,248,245,0.025)",
    roadMark: "rgba(255,122,47,0.45)",
    water: "#0b3b44",
    waterShine: "rgba(94,234,212,0.7)",
    soil: "rgba(0,0,0,0.35)",
    wheat: "#e3b23c",
    wheatHead: "#ffd166",
    crystal: ["#60a5fa", "#c084fc"],
    sparkle: "#ffffff",
    stall: ["#ff5a5f", "#fff4e6"],
    counter: "#5a2a22",
    fountain: "#24383b",
    fountainWater: "#14b8a6",
    ripple: "rgba(153,246,228,0.7)",
    tree: ["#14532d", "#22c55e"],
    rock: "#4b4452",
    wall: "#2e2622",
    roofs: ["#ff7a2f", "#f43f5e", "#fbbf24", "#3b82f6"],
    windowDay: "#4a4038",
    door: "#0c0a09",
    zoneLine: "rgba(255,122,47,0.3)",
    labelBg: "rgba(7,7,9,0.85)",
    labelInk: "#faf8f5",
    agentRing: "#ffffff",
    shadow: "rgba(0,0,0,0.6)",
    night: [5, 5, 10],
    nightMax: 0.5,
    bubble: "#faf8f5",
    bubbleInk: "#11100e",
    xrayExplored: [251, 191, 36],
    xrayFrontier: "#fbbf24",
    xrayPath: "#ff7a2f",
  },
  // Crisp Porcelain & Bold Editorial Pop
  light: {
    terrain: {
      g: "#e3edd2", r: "#efe8dc", w: "#99f6e4", t: "#e3edd2", k: "#e3edd2",
      F: "#fde7a8", M: "#e0e7ff", K: "#ffe1da", S: "#ccfbf1", R: "#fbf8f2", h: "#fbf8f2",
    },
    checker: "rgba(255,255,255,0.32)",
    roadMark: "rgba(234,88,12,0.4)",
    water: "#99f6e4",
    waterShine: "rgba(255,255,255,0.95)",
    soil: "rgba(146,64,14,0.18)",
    wheat: "#b7791f",
    wheatHead: "#f59e0b",
    crystal: ["#2563eb", "#9333ea"],
    sparkle: "#ffffff",
    stall: ["#f43f5e", "#ffffff"],
    counter: "#9f4a3a",
    fountain: "#cbd5e1",
    fountainWater: "#14b8a6",
    ripple: "rgba(255,255,255,0.95)",
    tree: ["#16a34a", "#4ade80"],
    rock: "#a8a29e",
    wall: "#ffffff",
    roofs: ["#ea580c", "#e11d48", "#d97706", "#2563eb"],
    windowDay: "#bae6fd",
    door: "#7c2d12",
    zoneLine: "rgba(17,16,14,0.16)",
    labelBg: "rgba(255,255,255,0.94)",
    labelInk: "#11100e",
    agentRing: "#ffffff",
    shadow: "rgba(17,16,14,0.25)",
    night: [20, 18, 40],
    nightMax: 0.3,
    bubble: "#ffffff",
    bubbleInk: "#11100e",
    xrayExplored: [37, 99, 235],
    xrayFrontier: "#2563eb",
    xrayPath: "#ea580c",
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
  spend: ["#ff7a59", "#c2410c"],
  hunger: ["#34d399", "#047857"],
  trade_fair: ["#10b981", "#047857"],
  betrayal: ["#f43f5e", "#be123c"],
  deadlock: ["#a0958b", "#57534e"],
  rumor: ["#c084fc", "#7e22ce"],
  boycott: ["#ff7a2f", "#c2410c"],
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
  const w = map.width * ts;
  const h = map.height * ts;
  c.width = Math.max(1, Math.round(w * dpr));
  c.height = Math.max(1, Math.round(h * dpr));
  const g = c.getContext("2d")!;
  g.scale(c.width / w, c.height / h);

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
      g.shadowColor = p.crystal[(k + i) % 2];
      g.shadowBlur = ts * 0.35;
      g.beginPath();
      g.moveTo(cx, py + ts * 0.85 - h);
      g.lineTo(cx + ts * 0.1, py + ts * 0.85 - h * 0.35);
      g.lineTo(cx, py + ts * 0.85);
      g.lineTo(cx - ts * 0.1, py + ts * 0.85 - h * 0.35);
      g.closePath();
      g.fill();
      g.shadowBlur = 0;
      g.shadowColor = "transparent";
      g.fillStyle = "rgba(255,255,255,0.45)";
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
  if (fx.kind === "trade_fair" || fx.kind === "boycott") {
    list.push({ x, y, vx: 0, vy: 0, born: now, life: 900, color, kind: "ring", size: 26 });
  }
  if (fx.kind === "betrayal") {
    for (let i = 0; i < 10; i++) {
      const a = (i / 10) * Math.PI * 2 + Math.random() * 0.3;
      const sp = 0.06 + Math.random() * 0.05;
      list.push({
        x, y, vx: Math.cos(a) * sp, vy: Math.sin(a) * sp, born: now, life: 650 + Math.random() * 250,
        color: i % 2 ? color : "#fbbf24", kind: "spark", size: 7,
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
  /** Merchants under an active trade boycott (badge + warning ring). */
  boycotted: string[];
  /** Historical view: draw agents at their snapshot positions, no particles. */
  frozen?: boolean;
  /** X-Ray: the selected agent's live A* route, explored and frontier tiles. */
  xray?: XRayView | null;
  /** Spectator mode: camera zooms and tracks this resident under a spotlight. */
  followId?: string | null;
  /** A new line appeared on screen (drives voice blips); not called for the frozen past. */
  onBubble?: (agentId: string, text: string) => void;
}

const FOLLOW_ZOOM = 1.75;

// Speech bubbles linger client-side so visitors can read them (the server's own
// expiry only decides when a line is *gone*, never cuts it short on screen).
/** Minimum time a line stays up, from when it first appears. */
const BUBBLE_TTL_MS = 5000;
/** The selected / followed resident's line stays readable longer. */
const BUBBLE_FOCUS_TTL_MS = 8500;
/** Fade-out over the final stretch. */
const BUBBLE_FADE_MS = 800;
/** A newer line waits until the current one has been up this long (no mid-sentence swaps). */
const BUBBLE_MIN_READ_MS = 2200;

interface ShownBubble {
  text: string;
  born: number;
  /** When the server stopped listing `text` (Infinity while it still does). */
  goneAt: number;
  /** A newer line queued behind the current one. */
  pending: string | null;
}

export default function TownCanvas({
  map, agents, bubbles, motion, effects, selectedId, onSelect, paused, hour, theme, boycotted, frozen = false, xray = null, followId = null, onBubble,
}: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [tile, setTile] = useState(0);
  // Re-read on every resize so zooming / moving between screens re-renders crisply (capped for phones).
  const [dpr, setDpr] = useState(() => (typeof window === "undefined" ? 1 : Math.min(3, window.devicePixelRatio || 1)));
  // Fingers are blunter than cursors: touch taps get a ~22px hit radius (mouse keeps 0.65 tiles).
  const pointerKind = useRef("mouse");
  const [hoverId, setHoverId] = useState<string | null>(null);

  // Latest props for the rAF loop without restarting it.
  const live = useRef({ agents, bubbles, selectedId, hoverId, paused, hour, boycotted, frozen, xray, followId, onBubble });
  live.current = { agents, bubbles, selectedId, hoverId, paused, hour, boycotted, frozen, xray, followId, onBubble };
  // Survives resizes / theme swaps, so a redraw never re-pops (or re-voices) a line.
  const shownRef = useRef(new Map<string, ShownBubble>());
  const particlesRef = useRef<Particle[]>([]);
  const lastBufferRef = useRef({ tile: 0, pxW: 0, pxH: 0 });
  const camDimsRef = useRef({ w: 0, h: 0 });
  // Camera (world px centre + zoom); shared with hit-testing.
  const cam = useRef({ x: 0, y: 0, z: 1 });
  const drawn = useRef(new Map<string, { x: number; y: number }>());

  useEffect(() => {
    if (!map || !wrapRef.current) return;
    const el = wrapRef.current;
    const measure = () => {
      if (el.clientWidth <= 0 || el.clientHeight <= 0) return;
      const byW = el.clientWidth / map.width;
      const byH = el.clientHeight / map.height;
      const nextTile = Math.max(12, Math.floor(Math.min(byW, byH)));
      const nextDpr = Math.min(3, window.devicePixelRatio || 1);
      const nextPxW = Math.round(map.width * nextTile * nextDpr);
      const nextPxH = Math.round(map.height * nextTile * nextDpr);
      const prev = lastBufferRef.current;
      if (
        nextTile !== prev.tile ||
        Math.abs(nextPxW - prev.pxW) >= 1 ||
        Math.abs(nextPxH - prev.pxH) >= 1
      ) {
        lastBufferRef.current = { tile: nextTile, pxW: nextPxW, pxH: nextPxH };
        setTile(nextTile);
        setDpr(nextDpr);
      }
    };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, [map]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!map || !canvas || tile <= 0) return;
    const pal = PALETTES[theme];
    const W = map.width * tile;
    const H = map.height * tile;
    const pixelW = Math.max(1, Math.round(W * dpr));
    const pixelH = Math.max(1, Math.round(H * dpr));
    const effDpr = pixelW / W;
    if (Math.abs(canvas.width - pixelW) >= 1 || Math.abs(canvas.height - pixelH) >= 1) {
      canvas.width = pixelW;
      canvas.height = pixelH;
    }
    canvas.style.width = `${W}px`;
    canvas.style.height = `${H}px`;
    const g = canvas.getContext("2d")!;
    const scene = analyse(map);
    const base = renderStatic(map, scene, tile, effDpr, pal);
    const particles = particlesRef.current;
    const shown = shownRef.current;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let xrayKey = "";
    let xrayBorn = 0;
    let raf = 0;
    const ts = tile;
    if (camDimsRef.current.w === 0 || cam.current.x === 0) {
      cam.current = { x: W / 2, y: H / 2, z: 1 };
    } else if (camDimsRef.current.w !== W || camDimsRef.current.h !== H) {
      cam.current.x = (cam.current.x / camDimsRef.current.w) * W;
      cam.current.y = (cam.current.y / camDimsRef.current.h) * H;
    }
    camDimsRef.current = { w: W, h: H };

    const frame = (now: number) => {
      const { agents, bubbles, selectedId, hoverId, paused, hour, boycotted, frozen, xray, followId, onBubble } = live.current;
      const m = motion.current;
      const alpha = paused ? 1 : Math.min(1, (now - m.at) / Math.max(16, m.interval));

      // ── Camera: ease toward the followed resident (or back to the whole town) ──
      const followed = followId ? agents.find((a) => a.id === followId) : undefined;
      let target = { x: W / 2, y: H / 2, z: 1 };
      if (followed) {
        const c = frozen ? { x: followed.x, y: followed.y } : (m.curr.get(followed.id) ?? followed);
        const p0 = frozen ? c : (m.prev.get(followed.id) ?? c);
        const fx = (p0.x + (c.x - p0.x) * alpha + 0.5) * ts;
        const fy = (p0.y + (c.y - p0.y) * alpha + 0.5) * ts;
        const hw = W / (2 * FOLLOW_ZOOM);
        const hh = H / (2 * FOLLOW_ZOOM);
        target = { x: Math.min(W - hw, Math.max(hw, fx)), y: Math.min(H - hh, Math.max(hh, fy)), z: FOLLOW_ZOOM };
      }
      const k = reduced ? 1 : 0.09;
      const cv = cam.current;
      cv.x += (target.x - cv.x) * k;
      cv.y += (target.y - cv.y) * k;
      cv.z += (target.z - cv.z) * k;
      const sc = effDpr * cv.z;
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.clearRect(0, 0, canvas.width, canvas.height);
      g.setTransform(sc, 0, 0, sc, effDpr * (W / 2 - cv.x * cv.z), effDpr * (H / 2 - cv.y * cv.z));
      g.drawImage(base, 0, 0, W, H);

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
        g.shadowColor = pal.crystal[(hash(x, y) >> 2) % 2];
        g.shadowBlur = ts * 0.5;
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
        g.shadowBlur = 0;
        g.shadowColor = "transparent";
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
        if (frozen) {
          pos.set(a.id, { x: a.x, y: a.y });
          continue;
        }
        const c = m.curr.get(a.id) ?? { x: a.x, y: a.y };
        const p = m.prev.get(a.id) ?? c;
        pos.set(a.id, { x: p.x + (c.x - p.x) * alpha, y: p.y + (c.y - p.y) * alpha });
      }
      // ── X-Ray: A* search internals for the selected agent ──
      if (xray && xray.agent_id === selectedId && xray.path.length > 1) {
        const key = `${xray.agent_id}:${xray.goal?.join(",")}:${xray.explored.length}`;
        if (key !== xrayKey) {
          // A new plan: replay the search wave, unless it's the same plan re-polled.
          if (!xrayKey.startsWith(`${xray.agent_id}:${xray.goal?.join(",")}:`)) xrayBorn = now;
          xrayKey = key;
        }
        const reveal = reduced ? 1 : Math.min(1, (now - xrayBorn) / 700);
        const shown = Math.ceil(xray.explored.length * reveal);
        const [er, eg, eb] = pal.xrayExplored;
        xray.explored.slice(0, shown).forEach(([x, y], i) => {
          const span = theme === "dark" ? [0.16, 0.24] : [0.1, 0.16];
          const a = span[0] + span[1] * (i / Math.max(1, xray.explored.length - 1));
          g.fillStyle = `rgba(${er},${eg},${eb},${a})`;
          g.fillRect(x * ts + 1, y * ts + 1, ts - 2, ts - 2);
        });
        if (reveal >= 1) {
          g.strokeStyle = pal.xrayFrontier;
          g.lineWidth = 1.2;
          g.setLineDash([3, 3]);
          for (const [x, y] of xray.frontier) g.strokeRect(x * ts + 3, y * ts + 3, ts - 6, ts - 6);
          g.setLineDash([]);
        }
        // Route: from where the agent is drawn now, through the remaining tiles.
        const me = pos.get(xray.agent_id);
        let startIdx = 0;
        if (me) {
          let best = Infinity;
          xray.path.slice(0, 6).forEach(([x, y], i) => {
            const d = Math.hypot(x - me.x, y - me.y);
            if (d < best) {
              best = d;
              startIdx = i;
            }
          });
        }
        const route = xray.path.slice(startIdx + 1);
        if (route.length) {
          g.save();
          g.strokeStyle = pal.xrayPath;
          g.lineWidth = Math.max(2, ts * 0.09);
          g.lineCap = "round";
          g.lineJoin = "round";
          g.setLineDash([ts * 0.22, ts * 0.16]);
          g.lineDashOffset = reduced ? 0 : -now / 40;
          g.shadowColor = pal.xrayPath;
          g.shadowBlur = theme === "dark" ? 8 : 0;
          g.beginPath();
          g.moveTo(((me?.x ?? xray.path[0][0]) + 0.5) * ts, ((me?.y ?? xray.path[0][1]) + 0.5) * ts);
          for (const [x, y] of route) g.lineTo((x + 0.5) * ts, (y + 0.5) * ts);
          g.stroke();
          g.restore();
          const [gx, gy] = xray.goal ?? route[route.length - 1];
          const cxg = (gx + 0.5) * ts;
          const cyg = (gy + 0.5) * ts;
          g.strokeStyle = pal.xrayPath;
          g.lineWidth = 2;
          g.beginPath();
          g.arc(cxg, cyg, ts * 0.3, 0, Math.PI * 2);
          g.moveTo(cxg - ts * 0.45, cyg);
          g.lineTo(cxg + ts * 0.45, cyg);
          g.moveTo(cxg, cyg - ts * 0.45);
          g.lineTo(cxg, cyg + ts * 0.45);
          g.stroke();
        }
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
        g.shadowColor = theme === "dark" ? "rgba(0,0,0,0.75)" : "rgba(17,16,14,0.35)";
        g.shadowBlur = r * 0.9;
        g.shadowOffsetY = r * 0.18;
        g.beginPath();
        g.arc(cx, cy, r, 0, Math.PI * 2);
        g.fill();
        g.shadowColor = "transparent";
        g.shadowBlur = 0;
        g.shadowOffsetY = 0;
        g.strokeStyle = pal.agentRing;
        g.lineWidth = Math.max(2.5, r * 0.2);
        g.stroke();
        g.restore();

        g.fillStyle = "#11100e";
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
        g.strokeStyle = theme === "dark" ? "#070709" : "rgba(17,16,14,0.15)";
        g.lineWidth = 1;
        g.stroke();
        g.font = `${r * 0.62}px ui-sans-serif, "Segoe UI Emoji", "Apple Color Emoji"`;
        g.fillText(ROLE_GLYPH[a.role], bx, by + 1);

        // Boycott: dashed warning ring + pulsing badge above the shunned merchant.
        if (boycotted.includes(a.id)) {
          const accent = theme === "dark" ? "#f43f5e" : "#e11d48";
          const pulse = 0.75 + 0.25 * Math.sin(now / 320);
          g.save();
          g.globalAlpha = 1;
          g.strokeStyle = accent;
          g.lineWidth = 2;
          g.setLineDash([4, 3]);
          g.beginPath();
          g.arc(cx, cy, r * 1.45, 0, Math.PI * 2);
          g.stroke();
          g.setLineDash([]);
          g.font = `800 ${Math.max(9, r * 0.55)}px ui-sans-serif, system-ui`;
          const label = "⛔ BOYCOTT";
          const bw = g.measureText(label).width + 12;
          const bh = Math.max(14, r * 0.85);
          const byTop = cy - r * 2.35 - bh;
          g.globalAlpha = pulse;
          g.fillStyle = accent;
          roundRect(g, cx - bw / 2, byTop, bw, bh, bh / 2);
          g.fill();
          g.globalAlpha = 1;
          g.fillStyle = "#ffffff";
          g.textAlign = "center";
          g.textBaseline = "middle";
          g.fillText(label, cx, byTop + bh / 2 + 0.5);
          g.restore();
        }

        if (asleep) {
          g.fillStyle = theme === "dark" ? "rgba(147,197,253,0.95)" : "rgba(37,99,235,0.9)";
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

      // ── Spectator spotlight: dim the town around the followed resident ──
      const fp = followed ? pos.get(followed.id) : undefined;
      if (fp) {
        const sx = (fp.x + 0.5) * ts;
        const sy = (fp.y + 0.5) * ts - ts * 0.2;
        const spot = g.createRadialGradient(sx, sy, ts * 1.1, sx, sy, ts * 4.5);
        spot.addColorStop(0, "rgba(0,0,0,0)");
        spot.addColorStop(1, theme === "dark" ? "rgba(0,0,0,0.55)" : "rgba(17,16,14,0.28)");
        g.fillStyle = spot;
        g.fillRect(0, 0, W, H);
        g.strokeStyle = theme === "dark" ? "#ff7a2f" : "#ea580c";
        for (let i = 0; i < 2; i++) {
          const t = reduced ? 0.4 : ((now / 1600 + i / 2) % 1);
          g.globalAlpha = 1 - t;
          g.lineWidth = 2.5;
          g.beginPath();
          g.arc(sx, sy, ts * (0.6 + 0.9 * t), 0, Math.PI * 2);
          g.stroke();
        }
        g.globalAlpha = 1;
      }

      // ── Particles (drain new effects, then animate) ──
      const queue = effects.current;
      if (frozen && queue.length) queue.length = 0; // live cues don't belong on a historical frame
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
          g.strokeStyle = theme === "dark" ? "rgba(7,7,9,0.9)" : "rgba(255,255,255,0.95)";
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

      // ── Speech bubbles (spring-in, gentle float, linger + fade, no overlaps) ──
      const listed = new Map(bubbles.map((b) => [b.agent_id, b.text]));
      const announce = (id: string, text: string) => {
        if (!frozen) onBubble?.(id, text);
      };
      for (const [id, text] of listed) {
        const sb = shown.get(id);
        if (!sb) {
          shown.set(id, { text, born: now, goneAt: Infinity, pending: null });
          announce(id, text);
        } else if (sb.text === text) {
          sb.goneAt = Infinity;
        } else if (sb.pending !== text) {
          sb.pending = text;
        }
      }
      const visible: { agent_id: string; text: string; born: number; alpha: number }[] = [];
      for (const [id, sb] of shown) {
        const stillListed = listed.get(id) === sb.text;
        if (!stillListed && sb.goneAt === Infinity) sb.goneAt = now;
        if (sb.pending && now - sb.born >= BUBBLE_MIN_READ_MS) {
          sb.text = sb.pending;
          sb.pending = null;
          sb.born = now;
          sb.goneAt = listed.get(id) === sb.text ? Infinity : now;
          announce(id, sb.text);
        }
        const ttl = id === selectedId || id === followId ? BUBBLE_FOCUS_TTL_MS : BUBBLE_TTL_MS;
        const end = Math.max(sb.born + ttl, sb.goneAt + BUBBLE_FADE_MS);
        if (now >= end) {
          // Expired: forget it once the server drops it too (kept hidden until then, so it can't re-pop).
          if (!sb.pending && listed.get(id) !== sb.text) shown.delete(id);
          continue;
        }
        visible.push({ agent_id: id, text: sb.text, born: sb.born, alpha: Math.min(1, (end - now) / BUBBLE_FADE_MS) });
      }
      g.font = `600 11.5px ui-sans-serif, system-ui`;
      g.textAlign = "left";
      g.textBaseline = "top";
      const placed: { x: number; y: number; w: number; h: number }[] = [];
      const layouts: { bx: number; by: number; w: number; h: number; cx: number; top: number; lines: string[]; s: number; color: string; alpha: number }[] = [];
      for (const b of visible) {
        const pt = pos.get(b.agent_id);
        const who = agents.find((x) => x.id === b.agent_id);
        if (!pt || !who) continue;
        const born = b.born;
        // Small (phone) maps shrink bubbles with the tiles, so chatter doesn't bury the town (desktop: k = 1).
        const s = easeOutBack(Math.min(1, (now - born) / 380)) * Math.min(1, Math.max(0.7, ts / 26));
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
        layouts.push({ bx, by, w, h, cx, top, lines, s, color: ROLE_COLOR[who.role], alpha: b.alpha });
      }
      // Draw: tails under bodies under text, so a long tail never crosses words.
      for (const pass of [0, 1, 2]) {
        for (const L of layouts) {
          g.save();
          g.translate(L.cx, L.top);
          g.scale(L.s, L.s);
          g.translate(-L.cx, -L.top);
          g.globalAlpha = L.alpha;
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
            g.shadowColor = theme === "dark" ? `${L.color}55` : "rgba(90,60,30,0.18)";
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
    // Paint immediately after resizing/re-baking so the buffer is never blank for a frame.
    frame(performance.now());
    return () => cancelAnimationFrame(raf);
  }, [map, tile, dpr, motion, effects, theme]);

  const hit = (e: React.MouseEvent<HTMLCanvasElement>): string | null => {
    if (tile <= 0) return null;
    const rect = e.currentTarget.getBoundingClientRect();
    const cv = cam.current;
    // Screen → world through the camera (identity when not following).
    const wx = (e.clientX - rect.left - rect.width / 2) / cv.z + (cv.x || rect.width / 2);
    const wy = (e.clientY - rect.top - rect.height / 2) / cv.z + (cv.y || rect.height / 2);
    const mx = wx / tile - 0.5;
    const my = wy / tile - 0.5 + 0.2; // avatars stand slightly above their tile centre
    let best: string | null = null;
    let bestD = pointerKind.current === "mouse" ? 0.65 : Math.max(0.65, 22 / (tile * cv.z));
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
        data-town-canvas
        style={tile > 0 ? undefined : { display: "none" }}
        className={`touch-manipulation rounded-2xl ring-1 ring-line shadow-[var(--shadow)] ${hoverId ? "cursor-pointer" : "cursor-default"}`}
        onPointerDown={(e) => {
          pointerKind.current = e.pointerType || "mouse";
        }}
        onClick={(e) => onSelect(hit(e))}
        onMouseMove={(e) => setHoverId(hit(e))}
        onMouseLeave={() => setHoverId(null)}
        aria-label="EchoVerse town map. Click a resident to inspect them."
        role="img"
      />
    </div>
  );
}
