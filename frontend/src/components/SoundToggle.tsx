"use client";

import { useSyncExternalStore } from "react";
import { isMuted, subscribe, toggleMuted } from "@/lib/soundEngine";

/** One-tap mute / unmute (Volume2 ⇄ VolumeX glyphs, inline so there is no icon dependency). */
export default function SoundToggle({ className = "h-9 w-9" }: { className?: string }) {
  const muted = useSyncExternalStore(subscribe, isMuted, () => false);
  return (
    <button
      onClick={toggleMuted}
      aria-label={muted ? "Turn sound on" : "Mute sound"}
      aria-pressed={!muted}
      title={muted ? "Sound off" : "Sound on"}
      className={`grid shrink-0 place-items-center rounded-full bg-surface-2 text-ink-2 ring-1 ring-line transition hover:scale-105 hover:text-ink active:scale-95 ${className}`}
    >
      <svg viewBox="0 0 24 24" className="h-[18px] w-[18px]" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d="M11 4.7a.7.7 0 0 0-1.2-.5L6.4 7.6A1.4 1.4 0 0 1 5.4 8H3a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1h2.4a1.4 1.4 0 0 1 1 .4l3.4 3.4a.7.7 0 0 0 1.2-.5z" />
        {muted ? (
          <>
            <line x1="22" x2="16" y1="9" y2="15" />
            <line x1="16" x2="22" y1="9" y2="15" />
          </>
        ) : (
          <>
            <path d="M16 9a5 5 0 0 1 0 6" />
            <path d="M19.4 18.4a9 9 0 0 0 0-12.8" />
          </>
        )}
      </svg>
    </button>
  );
}
