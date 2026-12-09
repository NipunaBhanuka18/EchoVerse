"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import { ROLE_COLOR, fmtTime, moodStyle } from "@/lib/theme";
import type { AgentRole, AgentState, Conversation, SocialPost, TradeEvent } from "@/lib/types";

type Filter = "all" | "gossip" | "trades" | "shocks";
const FILTERS: { id: Filter; label: string; icon: string }[] = [
  { id: "all", label: "All", icon: "✺" },
  { id: "gossip", label: "Gossip & Rumors", icon: "💬" },
  { id: "trades", label: "Market Trades", icon: "🤝" },
  { id: "shocks", label: "Shocks", icon: "⚡" },
];

type Item =
  | { type: "post"; key: string; tick: number; seq: number; data: SocialPost }
  | { type: "chat"; key: string; tick: number; seq: number; data: Conversation }
  | { type: "trade"; key: string; tick: number; seq: number; data: TradeEvent };

const POST_KIND: Record<SocialPost["kind"], string> = {
  chatter: "bg-stone-500/12 text-stone-700 dark:text-stone-300",
  complaint: "bg-red-600/12 text-red-700 dark:text-red-300",
  rumor: "bg-fuchsia-900/10 text-fuchsia-900 dark:bg-fuchsia-300/10 dark:text-fuchsia-200",
  news: "bg-teal-600/12 text-teal-800 dark:text-teal-300",
  system: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
};

function Avatar({ name, role, size = 32 }: { name: string; role: AgentRole | null; size?: number }) {
  return (
    <span
      className="grid shrink-0 place-items-center rounded-full font-black text-[#11100e] shadow-sm ring-2 ring-[var(--surface-solid)]"
      style={{
        width: size,
        height: size,
        fontSize: size * 0.42,
        background: role ? `linear-gradient(160deg, #fff 0%, ${ROLE_COLOR[role]} 35%)` : "linear-gradient(135deg,#fbbf24,#ff7a2f)",
      }}
    >
      {role ? name[0] : "⚡"}
    </span>
  );
}

function MoodPill({ mood }: { mood: string }) {
  const m = moodStyle(mood);
  return (
    <span className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-bold ring-1 ${m.cls}`}>
      {m.emoji} {m.label}
    </span>
  );
}

function TrustBadge({ delta, betrayal }: { delta: number; betrayal?: boolean }) {
  if (betrayal || delta <= -0.2) {
    return (
      <span className="pop-in rounded-full bg-red-600/12 px-2 py-0.5 text-[10px] font-black text-red-700 ring-1 ring-red-600/30 dark:text-red-300">
        {delta.toFixed(2)} Betrayal!
      </span>
    );
  }
  const pos = delta >= 0;
  return (
    <span
      className={`pop-in rounded-full px-2 py-0.5 text-[10px] font-bold ring-1 ${pos ? "bg-emerald-500/12 text-emerald-700 ring-emerald-500/30 dark:text-emerald-300" : "bg-amber-500/12 text-amber-700 ring-amber-500/30 dark:text-amber-300"}`}
    >
      {pos ? "+" : ""}
      {delta.toFixed(2)} Trust
    </span>
  );
}

const Stamp = ({ day, hour, minute }: { day: number; hour: number; minute: number }) => (
  <span className="text-[10px] font-medium text-ink-3 tabular-nums">
    D{day} {fmtTime(hour, minute)}
  </span>
);

function ChatCard({ c, onSelect }: { c: Conversation; onSelect: (id: string) => void }) {
  const tag =
    c.kind === "betrayal"
      ? { t: "⚡ Accusation", cls: "bg-red-600/12 text-red-700 dark:text-red-300" }
      : c.kind === "boycott"
        ? { t: "⛔ Boycott news", cls: "bg-orange-600/12 text-orange-800 dark:text-orange-300" }
      : c.kind === "shock"
        ? { t: "📢 Shock reaction", cls: "bg-amber-500/15 text-amber-700 dark:text-amber-300" }
        : c.action === "spread_rumor"
          ? { t: "🤫 Gossip", cls: "bg-fuchsia-900/10 text-fuchsia-900 dark:bg-fuchsia-300/10 dark:text-fuchsia-200" }
          : { t: "💬 Chat", cls: "bg-stone-500/12 text-stone-700 dark:text-stone-300" };
  return (
    <article className={`spring-in rounded-2xl bg-surface-2 p-3 ring-1 ${c.kind === "betrayal" ? "ring-red-600/30" : c.kind === "boycott" ? "ring-accent/40" : "ring-line"}`}>
      <header className="mb-2 flex flex-wrap items-center gap-1.5">
        <span className={`rounded-md px-1.5 py-0.5 text-[10px] font-bold ${tag.cls}`}>{tag.t}</span>
        <MoodPill mood={c.speaker_mood} />
        {c.listener_id && <TrustBadge delta={c.trust_delta} betrayal={c.kind === "betrayal"} />}
        {c.source === "gemini" && (
          <span className="rounded-full bg-accent/12 px-1.5 py-0.5 text-[10px] font-bold text-accent-ink">✦ Gemini</span>
        )}
        <span className="ml-auto">
          <Stamp day={c.day} hour={c.hour} minute={c.minute} />
        </span>
      </header>
      <div className="flex items-end gap-2">
        <button onClick={() => onSelect(c.speaker_id)} aria-label={c.speaker_name}>
          <Avatar name={c.speaker_name} role={c.speaker_role} />
        </button>
        <div className="min-w-0 max-w-[85%]">
          <div className="mb-0.5 text-[11px] font-bold text-ink-2">{c.speaker_name}</div>
          <div
            className="rounded-2xl rounded-bl-md px-3 py-2 text-[13px] leading-snug text-ink shadow-sm"
            style={{ background: `color-mix(in srgb, ${ROLE_COLOR[c.speaker_role]} 18%, var(--surface-solid))` }}
          >
            {c.dialogue}
          </div>
        </div>
      </div>
      {c.reply && c.listener_id && c.listener_name && c.listener_role && (
        <div className="mt-1.5 flex items-end justify-end gap-2">
          <div className="min-w-0 max-w-[80%] text-right">
            <div className="mb-0.5 text-[11px] font-bold text-ink-2">{c.listener_name}</div>
            <div
              className="inline-block rounded-2xl rounded-br-md px-3 py-2 text-left text-[13px] leading-snug text-ink shadow-sm"
              style={{ background: `color-mix(in srgb, ${ROLE_COLOR[c.listener_role]} 18%, var(--surface-solid))` }}
            >
              {c.reply}
            </div>
          </div>
          <button onClick={() => onSelect(c.listener_id!)} aria-label={c.listener_name}>
            <Avatar name={c.listener_name} role={c.listener_role} size={28} />
          </button>
        </div>
      )}
    </article>
  );
}

const OUTCOME: Record<TradeEvent["outcome"], { icon: string; title: string; cls: string }> = {
  fair: { icon: "🤝", title: "Fair trade", cls: "ring-emerald-500/30" },
  seller_defected: { icon: "⚡", title: "Merchant gouged the buyer", cls: "ring-rose-500/40" },
  buyer_defected: { icon: "⚡", title: "Buyer stiffed the merchant", cls: "ring-rose-500/40" },
  deadlock: { icon: "✖", title: "Haggling deadlock", cls: "ring-slate-500/30" },
  stall: { icon: "🛒", title: "Stall purchase", cls: "ring-line" },
};

function MoveChip({ move }: { move: TradeEvent["buyer_move"] }) {
  if (!move) return null;
  const c = move === "COOPERATE";
  return (
    <span
      className={`rounded px-1 text-[9px] font-black tracking-wide ${c ? "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300" : "bg-rose-500/15 text-rose-700 dark:text-rose-300"}`}
    >
      {c ? "COOP" : "DEFECT"}
    </span>
  );
}

function TradeCard({ t, onSelect }: { t: TradeEvent; onSelect: (id: string) => void }) {
  const o = OUTCOME[t.outcome];
  const betrayal = t.outcome === "seller_defected" || t.outcome === "buyer_defected";
  const victimDelta = t.outcome === "seller_defected" ? t.buyer_trust_delta : t.seller_trust_delta;
  return (
    <article className={`spring-in flex items-center gap-3 rounded-2xl bg-surface-2 p-3 ring-1 ${o.cls}`}>
      <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-xl text-lg ${betrayal ? "bg-rose-500/15" : t.outcome === "fair" ? "bg-emerald-500/15" : "bg-surface-solid"}`}>
        {o.icon}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-1.5 text-[12px] font-bold text-ink">
          {o.title}
          {t.outcome === "fair" && <TrustBadge delta={t.buyer_trust_delta} />}
          {betrayal && <TrustBadge delta={victimDelta} betrayal />}
          {t.outcome === "deadlock" && <TrustBadge delta={t.buyer_trust_delta} />}
        </div>
        <div className="mt-0.5 flex flex-wrap items-center gap-1 text-[11px] text-ink-2">
          <button className="font-semibold hover:underline" onClick={() => onSelect(t.buyer_id)}>
            {t.buyer_name.split(" ")[0]}
          </button>
          <MoveChip move={t.buyer_move} />
          {t.seller_name && (
            <>
              <span className="text-ink-3">vs</span>
              <button className="font-semibold hover:underline" onClick={() => t.seller_id && onSelect(t.seller_id)}>
                {t.seller_name.split(" ")[0]}
              </button>
              <MoveChip move={t.seller_move} />
            </>
          )}
          <span className="text-ink-3">·</span>
          {t.qty > 0 ? (
            <span className="tabular-nums">
              {t.qty}🍞 for {t.paid.toFixed(2)}c{betrayal && <b className="text-rose-600 dark:text-rose-400"> ({t.surplus.toFixed(2)}c skimmed)</b>}
            </span>
          ) : (
            <span>no bread changed hands</span>
          )}
        </div>
      </div>
      <Stamp day={t.day} hour={t.hour} minute={t.minute} />
    </article>
  );
}

function PostCard({ p, onSelect }: { p: SocialPost; onSelect: (id: string) => void }) {
  return (
    <article className={`spring-in rounded-2xl bg-surface-2 p-3 ring-1 ${p.kind === "system" ? "ring-amber-500/40" : "ring-line"}`}>
      <div className="flex items-center gap-2">
        <Avatar name={p.author_name} role={p.author_role} size={30} />
        <button
          className="truncate text-[13px] font-bold text-ink hover:underline disabled:no-underline"
          disabled={!p.author_role}
          onClick={() => p.author_role && onSelect(p.author_id)}
        >
          {p.author_name}
        </button>
        {p.author_role && <span className="truncate text-[11px] text-ink-3">@{p.author_name.split(" ")[0].toLowerCase()}</span>}
        <span className={`ml-auto rounded-md px-1.5 py-0.5 text-[10px] font-bold uppercase ${POST_KIND[p.kind]}`}>{p.kind}</span>
      </div>
      <p className="mt-1.5 pl-[38px] text-[13px] leading-snug text-ink">{p.content}</p>
      <div className="mt-1 flex items-center gap-2 pl-[38px]">
        <Stamp day={p.day} hour={p.hour} minute={p.minute} />
        {p.source === "gemini" && <span className="text-[10px] font-bold text-accent-ink">✦ Gemini</span>}
      </div>
    </article>
  );
}

function Thinking({ ids, agents }: { ids: string[]; agents: AgentState[] }) {
  if (!ids.length) return null;
  const who = ids.map((id) => agents.find((a) => a.id === id)).filter(Boolean) as AgentState[];
  return (
    <div className="spring-in flex items-center gap-2 rounded-2xl bg-accent/10 px-3 py-2 ring-1 ring-accent/30">
      <div className="flex -space-x-2">
        {who.slice(0, 3).map((a) => (
          <Avatar key={a.id} name={a.name} role={a.role} size={24} />
        ))}
      </div>
      <span className="text-[12px] font-semibold text-accent-ink">
        {who.map((a) => a.name.split(" ")[0]).join(", ")} {who.length > 1 ? "are" : "is"} thinking
      </span>
      <span className="flex gap-0.5">
        {[0, 1, 2].map((i) => (
          <span key={i} className="typing-dot h-1.5 w-1.5 rounded-full bg-accent" style={{ animationDelay: `${i * 0.15}s` }} />
        ))}
      </span>
      <span className="ml-auto text-[10px] font-bold text-accent-ink">✦ Gemini</span>
    </div>
  );
}

interface Props {
  posts: SocialPost[];
  conversations: Conversation[];
  trades: TradeEvent[];
  agents: AgentState[];
  thinking: string[];
  onSelect: (id: string) => void;
}

export default function TownPulseFeed({ posts, conversations, trades, agents, thinking, onSelect }: Props) {
  const [filter, setFilter] = useState<Filter>("all");
  const ref = useRef<HTMLDivElement>(null);
  const stick = useRef(true);

  const items = useMemo(() => {
    const all: Item[] = [
      ...posts.map((p) => ({ type: "post" as const, key: `p${p.id}`, tick: p.tick, seq: p.id, data: p })),
      ...conversations.map((c) => ({ type: "chat" as const, key: `c${c.id}`, tick: c.tick, seq: c.id, data: c })),
      // Stall purchases are routine bookkeeping; only actual bargaining rounds make the feed.
      ...trades.filter((t) => t.outcome !== "stall").map((t) => ({ type: "trade" as const, key: `t${t.id}`, tick: t.tick, seq: t.id, data: t })),
    ];
    const keep = (it: Item) => {
      switch (filter) {
        case "gossip":
          return (it.type === "chat" && it.data.kind !== "shock") || (it.type === "post" && ["chatter", "rumor", "complaint"].includes(it.data.kind));
        case "trades":
          return it.type === "trade" || (it.type === "chat" && it.data.kind === "betrayal");
        case "shocks":
          return (it.type === "post" && (it.data.kind === "system" || it.data.kind === "news")) || (it.type === "chat" && (it.data.kind === "shock" || it.data.kind === "boycott"));
        default:
          return true;
      }
    };
    return all.filter(keep).sort((a, b) => b.tick - a.tick || b.seq - a.seq).slice(0, 80);
  }, [posts, conversations, trades, filter]);

  const counts = useMemo(() => {
    const games = trades.filter((t) => t.outcome !== "stall" && t.outcome !== "deadlock");
    const fair = games.filter((t) => t.outcome === "fair").length;
    return { games: games.length, fairPct: games.length ? Math.round((100 * fair) / games.length) : 0 };
  }, [trades]);

  useEffect(() => {
    if (stick.current && ref.current) ref.current.scrollTo({ top: 0, behavior: "smooth" });
  }, [items[0]?.key]);

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap gap-1.5 px-3 pt-3">
        {FILTERS.map((f) => (
          <button
            key={f.id}
            onClick={() => setFilter(f.id)}
            className={`rounded-full px-3 py-1 text-[12px] font-bold ring-1 transition ${filter === f.id ? "bg-ink text-bg ring-transparent shadow-md" : "bg-surface-2 text-ink-2 ring-line hover:text-ink"}`}
          >
            {f.icon} {f.label}
          </button>
        ))}
      </div>
      {filter === "trades" && counts.games > 0 && (
        <div className="mx-3 mt-2 flex items-center gap-2 rounded-xl bg-surface-2 px-3 py-1.5 text-[11px] text-ink-2 ring-1 ring-line">
          <span className="font-bold text-ink">{counts.games}</span> bargaining rounds ·
          <span className="font-bold text-emerald-600 dark:text-emerald-400">{counts.fairPct}% fair</span>
          <div className="ml-auto h-1.5 w-24 overflow-hidden rounded-full bg-rose-500/40">
            <div className="h-full rounded-full bg-emerald-500" style={{ width: `${counts.fairPct}%` }} />
          </div>
        </div>
      )}
      <div ref={ref} onScroll={(e) => (stick.current = e.currentTarget.scrollTop < 40)} className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3">
        <Thinking ids={thinking} agents={agents} />
        {items.length === 0 && (
          <p className="p-6 text-center text-sm text-ink-3">
            Quiet for now… residents talk when they meet, bargain at the market, and react when the heavens intervene.
          </p>
        )}
        {items.map((it) =>
          it.type === "chat" ? (
            <ChatCard key={it.key} c={it.data} onSelect={onSelect} />
          ) : it.type === "trade" ? (
            <TradeCard key={it.key} t={it.data} onSelect={onSelect} />
          ) : (
            <PostCard key={it.key} p={it.data} onSelect={onSelect} />
          ),
        )}
      </div>
    </div>
  );
}
