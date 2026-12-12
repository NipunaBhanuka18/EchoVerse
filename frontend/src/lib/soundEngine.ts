/**
 * Cozy, dependency-free Web Audio synth: voice blips, coin chimes, whooshes,
 * UI clicks and a news chime. No audio files: every sound is a few
 * oscillators through a warm low-pass and a soft compressor.
 *
 * Browsers only let an AudioContext start inside a user gesture, so `unlock()`
 * is called from the "Enter EchoVerse" click and from the first pointer/key
 * press anywhere (see `installAutoUnlock`). Until then every cue is a no-op.
 */
import type { AgentRole } from "./types";

const MUTE_KEY = "echoverse:muted";
const MASTER_GAIN = 0.55;

type Listener = () => void;

let ctx: AudioContext | null = null;
let master: GainNode | null = null;
let muted = readMuted();
const listeners = new Set<Listener>();

function readMuted(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return localStorage.getItem(MUTE_KEY) === "1";
  } catch {
    return false;
  }
}

function emit() {
  for (const l of listeners) l();
}

/** Create / resume the AudioContext. Must run inside a user gesture the first time. */
export function unlock(): void {
  if (typeof window === "undefined") return;
  if (!ctx) {
    const AC = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AC) return;
    try {
      ctx = new AC();
    } catch {
      return;
    }
    const comp = ctx.createDynamicsCompressor();
    comp.threshold.value = -18;
    comp.knee.value = 12;
    comp.ratio.value = 4;
    comp.attack.value = 0.004;
    comp.release.value = 0.2;
    const warm = ctx.createBiquadFilter();
    warm.type = "lowpass";
    warm.frequency.value = 5200;
    warm.Q.value = 0.4;
    master = ctx.createGain();
    master.gain.value = muted ? 0 : MASTER_GAIN;
    master.connect(warm).connect(comp).connect(ctx.destination);
  }
  if (ctx.state === "suspended") void ctx.resume().catch(() => {});
  emit();
}

let autoUnlockInstalled = false;
/** Unlock on the visitor's first tap / key press (covers "Skip & spectate" and returning visitors). */
export function installAutoUnlock(): void {
  if (autoUnlockInstalled || typeof window === "undefined") return;
  autoUnlockInstalled = true;
  const once = () => {
    unlock();
    if (ctx && ctx.state !== "suspended") {
      window.removeEventListener("pointerdown", once, true);
      window.removeEventListener("keydown", once, true);
    }
  };
  window.addEventListener("pointerdown", once, true);
  window.addEventListener("keydown", once, true);
}

export function isMuted(): boolean {
  return muted;
}

export function setMuted(next: boolean): void {
  muted = next;
  try {
    localStorage.setItem(MUTE_KEY, next ? "1" : "0");
  } catch {
    /* storage blocked: the choice lasts this page load */
  }
  if (ctx && master) master.gain.setTargetAtTime(next ? 0 : MASTER_GAIN, ctx.currentTime, 0.03);
  emit();
}

export function toggleMuted(): void {
  unlock();
  setMuted(!muted);
  if (!muted) uiClick();
}

export function subscribe(l: Listener): () => void {
  listeners.add(l);
  return () => listeners.delete(l);
}

/** Ready to make a sound right now. */
function live(): AudioContext | null {
  if (!ctx || !master || muted || ctx.state !== "running") return null;
  if (typeof document !== "undefined" && document.hidden) return null;
  return ctx;
}

// ── Building blocks ─────────────────────────────────────────────────────────

interface ToneOpts {
  freq: number;
  /** Seconds from now. */
  at?: number;
  dur: number;
  gain: number;
  type?: OscillatorType;
  /** Glide to this frequency over the note. */
  glideTo?: number;
  attack?: number;
  /** Low-pass cutoff for this note (warmth). */
  cutoff?: number;
}

function tone(c: AudioContext, o: ToneOpts) {
  const t0 = c.currentTime + (o.at ?? 0);
  const osc = c.createOscillator();
  osc.type = o.type ?? "sine";
  osc.frequency.setValueAtTime(o.freq, t0);
  if (o.glideTo) osc.frequency.exponentialRampToValueAtTime(o.glideTo, t0 + o.dur);
  const env = c.createGain();
  const a = o.attack ?? 0.008;
  env.gain.setValueAtTime(0.0001, t0);
  env.gain.exponentialRampToValueAtTime(o.gain, t0 + a);
  env.gain.exponentialRampToValueAtTime(0.0001, t0 + o.dur);
  let node: AudioNode = osc;
  if (o.cutoff) {
    const f = c.createBiquadFilter();
    f.type = "lowpass";
    f.frequency.value = o.cutoff;
    node = osc.connect(f);
  }
  node.connect(env).connect(master!);
  osc.start(t0);
  osc.stop(t0 + o.dur + 0.05);
}

function noiseBurst(c: AudioContext, o: { at?: number; dur: number; gain: number; from: number; to: number }) {
  const t0 = c.currentTime + (o.at ?? 0);
  const len = Math.ceil(c.sampleRate * o.dur);
  const buf = c.createBuffer(1, len, c.sampleRate);
  const data = buf.getChannelData(0);
  for (let i = 0; i < len; i++) data[i] = Math.random() * 2 - 1;
  const src = c.createBufferSource();
  src.buffer = buf;
  const bp = c.createBiquadFilter();
  bp.type = "bandpass";
  bp.Q.value = 1.2;
  bp.frequency.setValueAtTime(o.from, t0);
  bp.frequency.exponentialRampToValueAtTime(o.to, t0 + o.dur);
  const env = c.createGain();
  env.gain.setValueAtTime(0.0001, t0);
  env.gain.exponentialRampToValueAtTime(o.gain, t0 + o.dur * 0.35);
  env.gain.exponentialRampToValueAtTime(0.0001, t0 + o.dur);
  src.connect(bp).connect(env).connect(master!);
  src.start(t0);
  src.stop(t0 + o.dur + 0.02);
}

function hash(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
}

// ── Voice blips ─────────────────────────────────────────────────────────────

/** Base pitch (Hz) and timbre per trade: miners rumble, journalists chirp. */
const VOICE: Record<AgentRole, { base: number; type: OscillatorType }> = {
  farmer: { base: 330, type: "triangle" },
  miner: { base: 220, type: "triangle" },
  merchant: { base: 392, type: "triangle" },
  guard: { base: 262, type: "sine" },
  journalist: { base: 466, type: "sine" },
};

/** Pentatonic steps so any run of syllables sounds tuneful, never sour. */
const STEPS = [0, 2, 4, 7, 9, 12];

export type VoicePriority = "mine" | "focus" | "chatter";

const GAP_MS: Record<VoicePriority, number> = { mine: 350, focus: 450, chatter: 2600 };
const VOLUME: Record<VoicePriority, number> = { mine: 0.16, focus: 0.13, chatter: 0.06 };
let lastVoiceAt = -Infinity;
let lastVoiceEnd = -Infinity;

/**
 * 3–5 soft, pitch-varied syllables for a line of dialogue. Throttled globally:
 * town chatter waits its turn and never talks over another voice; the visitor's
 * own or the selected resident gets through quickly.
 */
export function voiceBlips(agentId: string, role: AgentRole, text: string, priority: VoicePriority): void {
  const c = live();
  if (!c) return;
  const now = performance.now();
  if (now - lastVoiceAt < GAP_MS[priority]) return;
  if (priority === "chatter" && now < lastVoiceEnd + 250) return;
  lastVoiceAt = now;

  const v = VOICE[role] ?? VOICE.farmer;
  const h = hash(agentId);
  const base = v.base * Math.pow(2, ((h % 7) - 3) / 24); // ±1.5 semitones per resident
  const words = text.trim().split(/\s+/).length;
  const n = Math.max(3, Math.min(5, Math.round(words / 3) + 2));
  const question = text.trim().endsWith("?");
  const vol = VOLUME[priority];
  let t = 0;
  for (let i = 0; i < n; i++) {
    const step = STEPS[(hash(text + i) + h) % STEPS.length];
    let f = base * Math.pow(2, step / 12);
    if (question && i === n - 1) f *= 1.26; // a lilt up at the end of a question
    const dur = 0.07 + ((hash(text) >> (i * 3)) % 4) * 0.012;
    tone(c, { freq: f, glideTo: f * (i % 2 ? 0.94 : 1.04), at: t, dur, gain: vol, type: v.type, attack: 0.012, cutoff: 2400 });
    // A quiet octave-down body makes the blip feel round instead of beepy.
    tone(c, { freq: f / 2, at: t, dur: dur * 0.9, gain: vol * 0.35, type: "sine", attack: 0.012 });
    t += dur + 0.025;
  }
  lastVoiceEnd = now + t * 1000;
}

// ── Micro-SFX ───────────────────────────────────────────────────────────────

const lastAt: Record<string, number> = {};
function throttled(key: string, ms: number): boolean {
  const now = performance.now();
  if (now - (lastAt[key] ?? -Infinity) < ms) return true;
  lastAt[key] = now;
  return false;
}

/** Two bright bell partials: a trade or a purse. `soft` for background trades. */
export function coinChime(soft = false): void {
  const c = live();
  if (!c || throttled(soft ? "coin-soft" : "coin", soft ? 1800 : 250)) return;
  const g = soft ? 0.045 : 0.11;
  tone(c, { freq: 1318.5, dur: 0.18, gain: g, type: "sine", attack: 0.003 });
  tone(c, { freq: 1975.5, at: 0.075, dur: 0.38, gain: g * 0.9, type: "sine", attack: 0.003 });
  tone(c, { freq: 3951, at: 0.075, dur: 0.16, gain: g * 0.18, type: "sine", attack: 0.002 });
}

/** A little cascade for a stimulus purse landing. */
export function coinShower(): void {
  const c = live();
  if (!c || throttled("shower", 400)) return;
  [1568, 1760, 2093, 2637].forEach((f, i) => tone(c, { freq: f, at: i * 0.06, dur: 0.3, gain: 0.08, attack: 0.003 }));
}

/** Airy whoosh with a soft pop: a whispered rumor. */
export function whisperWhoosh(): void {
  const c = live();
  if (!c || throttled("whoosh", 500)) return;
  noiseBurst(c, { dur: 0.42, gain: 0.09, from: 600, to: 2600 });
  tone(c, { freq: 520, glideTo: 880, at: 0.3, dur: 0.09, gain: 0.08, attack: 0.004 });
}

/** Gentle wooden tick for selections and buttons. */
export function uiClick(): void {
  const c = live();
  if (!c || throttled("click", 60)) return;
  tone(c, { freq: 1100, glideTo: 700, dur: 0.05, gain: 0.07, type: "triangle", attack: 0.002 });
}

/** Rising three-note bell: a new Gazette headline. */
export function newsChime(): void {
  const c = live();
  if (!c || throttled("news", 1500)) return;
  [784, 988, 1175].forEach((f, i) => {
    tone(c, { freq: f, at: i * 0.11, dur: 0.55, gain: 0.08, type: "sine", attack: 0.004 });
    tone(c, { freq: f * 2, at: i * 0.11, dur: 0.25, gain: 0.02, type: "sine", attack: 0.003 });
  });
}
