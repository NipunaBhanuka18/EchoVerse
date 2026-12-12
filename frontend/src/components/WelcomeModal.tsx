"use client";

import { useEffect, useId, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api } from "@/lib/api";
import { unlock as unlockAudio, uiClick } from "@/lib/soundEngine";
import { ROLE_COLOR, ROLE_GLYPH } from "@/lib/theme";
import type { AgentRole } from "@/lib/types";

/** sessionStorage flag: set once the visitor enters or skips, so a refresh doesn't re-prompt. */
export const WELCOME_KEY = "echoverse:welcomed";
/** sessionStorage: the id of the resident this visitor created (drives "Your Resident's Story"). */
export const RESIDENT_KEY = "echoverse:resident";
const REVEAL_MS = 1200;
const WAKE_RETRY_MS = 4000;

const ROLES: { id: AgentRole; label: string; blurb: string }[] = [
  { id: "farmer", label: "Farmer", blurb: "Grow the wheat that feeds the whole town." },
  { id: "miner", label: "Miner", blurb: "Dig ore for export; the treasury lives on it." },
  { id: "merchant", label: "Merchant", blurb: "Run a bread stall. Haggle fairly, or don't." },
  { id: "guard", label: "Guard", blurb: "Keep the peace in the square and hear every rumor." },
  { id: "journalist", label: "Journalist", blurb: "Chase the scoop for the EchoVerse Herald." },
];

type Phase = "form" | "spawning" | "reveal";

/** The brand mark: the HUD logo, scaled up. */
const EMBLEM = {
  md: { box: "h-16 w-16 rounded-2xl", sun: "-bottom-5 -right-5 h-12 w-12", e: "text-4xl" },
  lg: { box: "h-24 w-24 rounded-3xl", sun: "-bottom-7 -right-7 h-[4.5rem] w-[4.5rem]", e: "text-6xl" },
};

function Emblem({ size = "md", className = "" }: { size?: keyof typeof EMBLEM; className?: string }) {
  const s = EMBLEM[size];
  return (
    <div aria-hidden className={`relative grid place-items-center overflow-hidden bg-ink text-bg shadow-lg ${s.box} ${className}`}>
      <span className={`absolute rounded-full bg-accent ${s.sun}`} />
      <span className={`font-display relative italic ${s.e}`}>E</span>
    </div>
  );
}

/**
 * First-visit onboarding: name + trade → a new resident moves in, the emblem
 * rushes out over the town (~1.2 s), and the camera is already following them.
 * Pings /health from the moment it opens so a sleeping backend wakes early.
 */
export default function WelcomeModal({
  onSpawned,
  onClose,
}: {
  /** The new resident exists: select + follow them (runs as the reveal starts). */
  onSpawned: (agentId: string) => void;
  /** Overlay finished (entered or skipped). */
  onClose: () => void;
}) {
  const [name, setName] = useState("");
  const [role, setRole] = useState<AgentRole>("farmer");
  const [phase, setPhase] = useState<Phase>("form");
  const [awake, setAwake] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const closeTimer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const titleId = useId();
  const nameId = useId();
  const roleLabelId = useId();

  // Wake the backend while the visitor is still typing (free-tier hosts sleep when idle).
  useEffect(() => {
    const ctl = new AbortController();
    let retry: ReturnType<typeof setTimeout> | undefined;
    const ping = () =>
      api
        .health(ctl.signal)
        .then(() => setAwake(true))
        .catch(() => {
          if (!ctl.signal.aborted) retry = setTimeout(ping, WAKE_RETRY_MS);
        });
    ping();
    return () => {
      ctl.abort();
      clearTimeout(retry);
    };
  }, []);

  useEffect(() => () => clearTimeout(closeTimer.current), []);

  // Focus the name field on desktop; on touch screens wait for a tap (the keyboard would cover the form).
  const nameRef = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!window.matchMedia("(pointer: coarse)").matches) nameRef.current?.focus();
  }, []);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (phase !== "form") return;
    // The click is the user gesture browsers need before any sound can play.
    unlockAudio();
    uiClick();
    setPhase("spawning");
    setError(null);
    try {
      const ack = await api.spawn({ name: name.trim(), role });
      onSpawned(ack.agent.id);
      setPhase("reveal");
      const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
      closeTimer.current = setTimeout(onClose, reduced ? 150 : REVEAL_MS);
    } catch {
      setError("The town didn't answer. Try again in a moment, or spectate for now.");
      setPhase("form");
    }
  };

  const onKeyDown = (e: KeyboardEvent) => {
    if (e.key === "Escape" && phase === "form") onClose();
  };

  // Arrow keys move through the role radio group (roving selection).
  const onRoleKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const dir = e.key === "ArrowRight" || e.key === "ArrowDown" ? 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? -1 : 0;
    if (!dir) return;
    e.preventDefault();
    const i = ROLES.findIndex((r) => r.id === role);
    const next = ROLES[(i + dir + ROLES.length) % ROLES.length].id;
    setRole(next);
    e.currentTarget.querySelector<HTMLButtonElement>(`[data-role="${next}"]`)?.focus();
  };

  const revealing = phase === "reveal";
  const blurb = ROLES.find((r) => r.id === role)?.blurb;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby={titleId}
      onKeyDown={onKeyDown}
      className={`fixed inset-0 z-50 grid place-items-center p-3 md:p-4 ${revealing ? "pointer-events-none" : ""}`}
    >
      <div className={`absolute inset-0 bg-bg/85 backdrop-blur-md ${revealing ? "veil-out" : ""}`} />

      <form
        onSubmit={submit}
        className={`glass relative w-[92vw] max-w-md rounded-3xl max-md:overflow-y-auto px-5 py-5 text-center max-md:max-h-[calc(100dvh-1.5rem)] sm:px-8 md:py-7 ${revealing ? "welcome-out" : "welcome-in"}`}
      >
        <Emblem className="mx-auto" />
        <h1 id={titleId} className="font-display mt-3 text-[1.7rem] tracking-tight text-ink md:mt-4 md:text-3xl">
          Echo<span className="italic text-accent-ink">Verse</span>
        </h1>
        <p className="mx-auto mt-2 max-w-xs text-sm leading-relaxed text-ink-2">
          Sixteen AI residents trade, gossip and hold grudges. Move in and see how they treat you.
        </p>

        <label htmlFor={nameId} className="eyebrow mt-4 block text-left md:mt-6">
          Your name
        </label>
        <input
          id={nameId}
          ref={nameRef}
          value={name}
          onChange={(e) => setName(e.target.value)}
          maxLength={20}
          autoComplete="off"
          spellCheck={false}
          placeholder="Leave blank for a town name"
          disabled={phase !== "form"}
          className="mt-1.5 w-full rounded-xl bg-surface-2 px-4 py-3 text-[15px] text-ink ring-1 ring-line transition placeholder:text-ink-3 focus:outline-none focus:ring-2 focus:ring-accent"
        />

        <div id={roleLabelId} className="eyebrow mt-4 text-left md:mt-5">
          Your trade
        </div>
        <div role="radiogroup" aria-labelledby={roleLabelId} onKeyDown={onRoleKey} className="mt-1.5 flex flex-wrap gap-1.5">
          {ROLES.map((r) => {
            const on = r.id === role;
            return (
              <button
                key={r.id}
                type="button"
                role="radio"
                aria-checked={on}
                tabIndex={on ? 0 : -1}
                data-role={r.id}
                disabled={phase !== "form"}
                onClick={() => setRole(r.id)}
                className={`inline-flex min-h-10 items-center gap-1.5 rounded-full px-3.5 py-2 text-[13px] font-semibold ring-1 transition active:scale-95 md:min-h-0 md:px-3 md:py-1.5 ${
                  on ? "bg-ink text-bg ring-ink" : "bg-surface-2 text-ink-2 ring-line hover:text-ink"
                }`}
              >
                <span aria-hidden className="h-2 w-2 rounded-full ring-1 ring-line" style={{ background: ROLE_COLOR[r.id] }} />
                <span aria-hidden>{ROLE_GLYPH[r.id]}</span>
                {r.label}
              </button>
            );
          })}
        </div>
        <p className="mt-2 min-h-[1.25rem] text-left text-xs text-ink-3">{blurb}</p>

        <button
          type="submit"
          disabled={phase !== "form"}
          className="mt-4 w-full rounded-xl bg-accent px-5 py-3.5 md:mt-5 md:py-3 text-[15px] font-bold text-on-accent shadow-lg transition hover:brightness-105 active:scale-[0.98] disabled:cursor-wait disabled:opacity-80"
        >
          {phase === "form" ? "Enter EchoVerse" : awake ? "Moving in…" : "Waking the town…"}
        </button>

        {error && (
          <p role="alert" className="mt-3 flex items-start gap-2 text-left text-sm text-ink-2">
            <span aria-hidden className="text-bad">⚠</span>
            {error}
          </p>
        )}

        <div className="mt-4 flex items-center justify-between gap-3 text-xs">
          <span className="flex items-center gap-1.5 text-ink-3" aria-live="polite">
            <span className={`h-1.5 w-1.5 rounded-full ${awake ? "bg-good" : "pulse-soft bg-gold"}`} />
            {awake ? "Town is awake" : "Waking the town…"}
          </span>
          <button
            type="button"
            onClick={onClose}
            disabled={phase !== "form"}
            className="font-medium text-ink-3 underline-offset-4 transition hover:text-ink hover:underline"
          >
            Skip &amp; spectate →
          </button>
        </div>
      </form>

      {revealing && (
        <div className="pointer-events-none absolute inset-0 grid place-items-center">
          <span aria-hidden className="reveal-ring absolute h-40 w-40 rounded-full ring-2 ring-accent" />
          <Emblem size="lg" className="logo-reveal" />
        </div>
      )}
    </div>
  );
}
