import type { AgentRole, IntentionGoal } from "./types";

/** Punchy role hues; light enough that ink-black initials stay legible, ringed in white on the map. */
export const ROLE_COLOR: Record<AgentRole, string> = {
  farmer: "#34d399", // emerald
  miner: "#fbbf24", // gold
  merchant: "#ff7a59", // coral
  guard: "#60a5fa", // sapphire
  journalist: "#c084fc", // amethyst
};

export const ROLE_GLYPH: Record<AgentRole, string> = {
  farmer: "🌾",
  miner: "⛏",
  merchant: "⚖",
  guard: "🛡",
  journalist: "✎",
};

export const GOAL_META: Record<IntentionGoal, { label: string; icon: string; tone: string }> = {
  eat: { label: "Get food", icon: "🍞", tone: "from-amber-500 to-orange-700" },
  work: { label: "Earn wages", icon: "⚒", tone: "from-teal-600 to-emerald-800" },
  rest: { label: "Recover", icon: "🛌", tone: "from-stone-400 to-stone-600" },
  sleep: { label: "Sleep", icon: "🌙", tone: "from-stone-600 to-neutral-800" },
  socialize: { label: "Socialize", icon: "💬", tone: "from-orange-400 to-rose-700" },
  go_home: { label: "Head home", icon: "🏠", tone: "from-lime-600 to-emerald-800" },
};

export const STEP_LABEL: Record<string, string> = {
  walk_market: "Walk to market",
  trade: "Bargain",
  eat: "Eat",
  walk_work: "Walk to work",
  work: "Work shift",
  walk_home: "Walk home",
  rest: "Rest",
  sleep: "Sleep",
  walk_square: "Walk to square",
  mingle: "Mingle",
  idle: "Unwind",
};

/** Mood pills — text classes work in both themes (bg is a translucent tint). */
export const MOOD_STYLE: Record<string, { label: string; cls: string; emoji: string }> = {
  panicked: { label: "Panicked", emoji: "😱", cls: "bg-rose-500/15 text-rose-600 dark:text-rose-300 ring-rose-500/30" },
  suspicious: { label: "Suspicious", emoji: "🤨", cls: "bg-amber-500/15 text-amber-700 dark:text-amber-300 ring-amber-500/30" },
  happy: { label: "Happy", emoji: "😊", cls: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 ring-emerald-500/30" },
  greedy: { label: "Greedy", emoji: "🤑", cls: "bg-yellow-400/20 text-yellow-700 dark:text-yellow-200 ring-yellow-500/30" },
  content: { label: "Content", emoji: "🙂", cls: "bg-stone-500/15 text-stone-700 dark:text-stone-300 ring-stone-500/30" },
  starving: { label: "Starving", emoji: "🥴", cls: "bg-red-500/15 text-red-700 dark:text-red-300 ring-red-500/30" },
  exhausted: { label: "Exhausted", emoji: "😴", cls: "bg-slate-500/15 text-slate-600 dark:text-slate-300 ring-slate-500/30" },
  broke: { label: "Broke", emoji: "🪙", cls: "bg-zinc-500/15 text-zinc-600 dark:text-zinc-300 ring-zinc-500/30" },
  hungry: { label: "Hungry", emoji: "😋", cls: "bg-orange-500/15 text-orange-700 dark:text-orange-300 ring-orange-500/30" },
};
export const moodStyle = (m: string) => MOOD_STYLE[m] ?? MOOD_STYLE.content;

export const fmtClock = (day: number, hour: number, minute: number) =>
  `Day ${day} · ${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;

/** Signed fixed-point without "-0.00". */
export const fmtSigned = (v: number, digits = 2) => {
  const s = v.toFixed(digits);
  return Number(s) === 0 ? (0).toFixed(digits) : v > 0 ? `+${s}` : s;
};

export const fmtTime = (hour: number, minute: number) =>
  `${String(hour).padStart(2, "0")}:${String(minute).padStart(2, "0")}`;

/**
 * Diverging trust palette (dataviz validator, all checks PASS: dark on #14110f
 * ΔE 10.5, light on #ffffff ΔE 10.2). The literal emerald #059669 / rose pairs
 * fail deutan separation (ΔE < 6), hence #e11d48 in dark and #0d9488 in light.
 * Betrayal edges are also dashed, so polarity never relies on color alone.
 */
export const TRUST_COLOR = {
  dark: { trust: "#10b981", betrayal: "#e11d48", neutral: "#8a8076" },
  light: { trust: "#0d9488", betrayal: "#e11d48", neutral: "#a39a90" },
} as const;
