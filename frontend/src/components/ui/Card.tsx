import type { CSSProperties, ReactNode } from "react";

/** Semantic accents (theme tokens only): a side rule plus a whisper of tint behind the card. */
export type Tone = "good" | "bad" | "gold" | "cobalt" | "accent" | "neutral";

const RULE: Record<Tone, string> = {
  good: "bg-good",
  bad: "bg-bad",
  gold: "bg-gold",
  cobalt: "bg-cobalt",
  accent: "bg-accent",
  neutral: "bg-ink-3",
};
const TINT: Record<Tone, string> = {
  good: "var(--good)",
  bad: "var(--bad)",
  gold: "var(--gold)",
  cobalt: "var(--cobalt)",
  accent: "var(--accent)",
  neutral: "var(--ink-3)",
};

/** A framed panel matching the Inspector's sections: tinted surface, accent dot, small-caps title. */
export function Panel({
  title,
  accent = "bg-accent",
  right,
  children,
  className = "",
}: {
  title: string;
  accent?: string;
  right?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={`rounded-2xl bg-surface-2 p-3 shadow-[var(--highlight)] ring-1 ring-line ${className}`}>
      <header className="mb-2.5 flex min-h-5 items-center gap-2">
        <span aria-hidden className={`h-2 w-2 shrink-0 rounded-full ${accent}`} />
        <h3 className="text-[11px] font-black uppercase tracking-[0.16em] text-ink-2">{title}</h3>
        {right && <div className="ml-auto flex items-center gap-1.5">{right}</div>}
      </header>
      {children}
    </section>
  );
}

/** One macro number: elevated card, semantic side rule, display-face tabular value. */
export function Kpi({
  label,
  value,
  sub,
  tone = "neutral",
  icon,
}: {
  label: string;
  value: string;
  sub?: string;
  tone?: Tone;
  icon?: string;
}) {
  const style = { "--kpi-tint": TINT[tone] } as CSSProperties;
  return (
    <div
      style={style}
      className="relative overflow-hidden rounded-xl bg-[color-mix(in_srgb,var(--kpi-tint)_6%,var(--surface-solid))] py-2.5 pl-3.5 pr-2.5 shadow-sm ring-1 ring-line"
    >
      <span aria-hidden className={`absolute inset-y-2 left-0 w-1 rounded-r-full ${RULE[tone]}`} />
      <div className="flex items-center gap-1.5 text-[9.5px] font-bold uppercase tracking-[0.14em] text-ink-3">
        {icon && <span aria-hidden className="text-[11px] tracking-normal">{icon}</span>}
        <span className="truncate">{label}</span>
      </div>
      <div className="font-display mt-0.5 text-[1.3rem] leading-tight text-ink tabular-nums">{value}</div>
      {sub && <div className="mt-0.5 truncate text-[10.5px] text-ink-3">{sub}</div>}
    </div>
  );
}

/** Small text toggle used in panel headers ("Show as table"). */
export function HeaderToggle({ on, onClick, labels }: { on: boolean; onClick: () => void; labels: [string, string] }) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={on}
      className="rounded-full bg-surface-solid px-2.5 py-0.5 text-[11px] font-semibold text-ink-2 ring-1 ring-line transition hover:text-ink"
    >
      {on ? labels[1] : labels[0]}
    </button>
  );
}
