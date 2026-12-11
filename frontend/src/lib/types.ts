// Mirrors backend/app/schemas/world.py. Keep in sync with the Pydantic models.

export type AgentRole = "farmer" | "miner" | "merchant" | "guard" | "journalist";
export type ResourceType = "bread" | "ore";
export type Activity = "idle" | "walking" | "working" | "eating" | "shopping" | "sleeping" | "talking";
export type ShockType = "DROUGHT" | "GOLD_RUSH" | "TAX_HIKE" | "STIMULUS" | "CUSTOM_RUMOR";
export type ZoneName = "Farm" | "Mine" | "Market" | "TownSquare" | "Residential";
export type IntentionGoal = "eat" | "work" | "rest" | "sleep" | "socialize" | "go_home";
export type Move = "COOPERATE" | "DEFECT";
export type TradeOutcome = "fair" | "seller_defected" | "buyer_defected" | "deadlock" | "stall";
export type DecisionAction = "work" | "buy_food" | "rest" | "socialize" | "spread_rumor" | "complain" | "idle";

export interface Personality {
  temperament: string;
  traits: string[];
  bio: string;
  greed: number;
}

export interface Beliefs {
  perceived_bread_price: number;
  known_hoarders: string[];
  trust_scores: Record<string, number>;
  active_rumors: string[];
}

export interface Desires {
  survival: number;
  wealth: number;
  reputation: number;
}

export interface Intention {
  goal: IntentionGoal;
  plan: string[];
  step: number;
  status: "active" | "done" | "failed";
  since_tick: number;
  utility: number;
  reason: string;
  source: "deliberation" | "cognition";
}

export interface BDIState {
  beliefs: Beliefs;
  desires: Desires;
  intention: Intention | null;
}

export interface AgentState {
  id: string;
  name: string;
  role: AgentRole;
  personality: Personality;
  x: number;
  y: number;
  home: [number, number];
  work: [number, number];
  hunger: number;
  energy: number;
  wallet: number;
  inventory: Record<ResourceType, number>;
  activity: Activity;
  mood: string;
  memories: string[];
  bdi: BDIState;
}

export interface AgentFrame {
  id: string;
  x: number;
  y: number;
  activity: Activity;
  hunger: number;
  energy: number;
  wallet: number;
  mood: string;
  intention: IntentionGoal | null;
}

export interface MarketPoint {
  tick: number;
  day: number;
  hour: number;
  bread_price: number;
  ore_price: number;
  gdp: number;
  money_supply: number;
  gini: number;
}

export interface MarketState {
  base_prices: Record<ResourceType, number>;
  prices: Record<ResourceType, number>;
  supply: Record<ResourceType, number>;
  demand: Record<ResourceType, number>;
  tax_rate: number;
  treasury: number;
  gdp_24h: number;
  unmet_demand: Record<ResourceType, number>;
}

export interface SocialPost {
  id: number;
  tick: number;
  day: number;
  hour: number;
  minute: number;
  author_id: string;
  author_name: string;
  author_role: AgentRole | null;
  content: string;
  kind: "chatter" | "complaint" | "rumor" | "news" | "system";
  source: "mock" | "gemini" | "engine";
}

export interface Conversation {
  id: number;
  tick: number;
  day: number;
  hour: number;
  minute: number;
  kind: "encounter" | "shock" | "betrayal" | "boycott";
  speaker_id: string;
  speaker_name: string;
  speaker_role: AgentRole;
  speaker_mood: string;
  listener_id: string | null;
  listener_name: string | null;
  listener_role: AgentRole | null;
  dialogue: string;
  reply: string | null;
  trust_delta: number;
  action: DecisionAction;
  source: "mock" | "gemini";
}

export interface TradeEvent {
  id: number;
  tick: number;
  day: number;
  hour: number;
  minute: number;
  buyer_id: string;
  buyer_name: string;
  seller_id: string | null;
  seller_name: string | null;
  buyer_move: Move | null;
  seller_move: Move | null;
  outcome: TradeOutcome;
  qty: number;
  unit_price: number;
  paid: number;
  surplus: number;
  buyer_trust_delta: number;
  seller_trust_delta: number;
}

export type EffectKind = "coins" | "spend" | "hunger" | "trade_fair" | "betrayal" | "deadlock" | "rumor" | "boycott";

export interface Effect {
  kind: EffectKind;
  agent_id: string;
  label: string;
}

export interface SpeechBubble {
  agent_id: string;
  text: string;
  expires_tick: number;
}

export interface RumorHop {
  source: string;
  target: string;
  tick: number;
}

export interface Rumor {
  id: string;
  text: string;
  origin_id: string;
  created_tick: number;
  reach: number;
  hops: RumorHop[];
  subject_id: string | null;
  negative: boolean;
}

export interface Headline {
  id: number;
  tick: number;
  day: number;
  hour: number;
  minute: number;
  kind: "boycott" | "inflation" | "rumor";
  headline: string;
  dek: string;
  subject_id: string | null;
}

export interface Boycott {
  merchant_id: string;
  merchant_name: string;
  started_tick: number;
  expires_tick: number;
  avg_trust: number;
  supporters: number;
}

export interface ActiveShock {
  type: ShockType;
  label: string;
  started_tick: number;
  expires_tick: number | null;
}

export interface CognitionMeter {
  brain_mode: "mock" | "gemini";
  effective_mode: "mock" | "gemini";
  fallback_reason: string | null;
  model_fast: string;
  model_smart: string;
  llm_calls_count: number;
  llm_errors: number;
  mock_decisions_count: number;
  prompt_tokens: number;
  output_tokens: number;
  estimated_cost_usd: number;
  call_budget: number;
  calls_remaining: number;
  inflight: number;
  gated_by_cooldown: number;
  gated_by_budget: number;
  gated_by_inflight: number;
  thinking: string[];
  last_error: string | null;
}

export interface Clock {
  tick: number;
  day: number;
  hour: number;
  minute: number;
}

export interface WorldSnapshot {
  clock: Clock;
  paused: boolean;
  speed: number;
  agents: AgentState[];
  market: MarketState;
  history: MarketPoint[];
  posts: SocialPost[];
  conversations: Conversation[];
  trades: TradeEvent[];
  bubbles: SpeechBubble[];
  rumors: Rumor[];
  active_shocks: ActiveShock[];
  boycotts: Boycott[];
  headlines: Headline[];
  cognition: CognitionMeter;
}

export interface WorldDelta {
  clock: Clock;
  paused: boolean;
  speed: number;
  agents: AgentFrame[];
  market: MarketState;
  new_points: MarketPoint[];
  new_posts: SocialPost[];
  new_conversations: Conversation[];
  new_trades: TradeEvent[];
  new_headlines: Headline[];
  effects: Effect[];
  bubbles: SpeechBubble[];
  rumors: Rumor[];
  active_shocks: ActiveShock[];
  boycotts: Boycott[];
  cognition: CognitionMeter;
}

export interface ZoneRect {
  name: ZoneName;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface TownMap {
  width: number;
  height: number;
  tiles: string[];
  legend: Record<string, string>;
  zones: ZoneRect[];
  homes: [number, number][];
}

export interface GodModeEvent {
  type: ShockType;
  magnitude?: number;
  message?: string;
  target_agent_id?: string;
}

// ── Phase 3: neural telemetry ────────────────────────────────────────────────
export type CognitionTrigger = "encounter" | "shock" | "betrayal" | "boycott";

export interface LLMCallRecord {
  id: number;
  tick: number;
  day: number;
  hour: number;
  trigger: CognitionTrigger;
  speaker_id: string;
  speaker_name: string;
  partner_name: string | null;
  model: string;
  tier: "fast" | "smart";
  status: "ok" | "error";
  latency_ms: number;
  prompt_tokens: number;
  output_tokens: number;
  cost_usd: number;
  action: DecisionAction | null;
  trust_delta: number | null;
  nudged_goal: IntentionGoal | null;
  error: string | null;
}

export interface CostComparison {
  engine_ticks: number;
  agents: number;
  naive_calls: number;
  naive_cost_usd: number;
  per_call_usd: number;
  per_call_basis: "measured" | "reference";
  cognition_requests: number;
  live_calls: number;
  actual_cost_usd: number;
  calls_avoided_pct: number;
  cost_saved_pct: number;
}

export interface TelemetryReport {
  meter: CognitionMeter;
  calls: LLMCallRecord[];
  savings: CostComparison;
}

// ── X-Ray & scenarios ────────────────────────────────────────────────────────
export interface XRayView {
  agent_id: string;
  tick: number;
  position: [number, number];
  goal: [number, number] | null;
  path: [number, number][];
  explored: [number, number][];
  frontier: [number, number][];
  path_cost: number;
  intention: Intention | null;
  utilities: Partial<Record<IntentionGoal, number>>;
}

export interface SandboxCommand {
  tax_rate?: number;
  bread_base_price?: number;
  grant?: { agent_id: string; amount: number };
}

export interface SandboxAck {
  applied: string[];
  tax_rate: number;
  base_tax_rate: number;
  bread_base_price: number;
  treasury: number;
  wallet: number | null;
}

// ── Visitor onboarding ("Enter EchoVerse") ────────────────────────────────────
export interface SpawnRequest {
  name: string;
  role: AgentRole;
}

export interface SpawnAck {
  accepted: boolean;
  agent: AgentState;
  recycled_id: string | null;
  visitors: number;
  max_visitors: number;
}

export type NudgeAction = "market" | "rumor" | "stimulus";

export interface NudgeRequest {
  action: NudgeAction;
}

export interface NudgeAck {
  agent_id: string;
  action: NudgeAction;
  applied: boolean;
  message: string;
  target_id: string | null;
  amount: number;
  wallet: number;
  treasury: number;
  /** The resident right after the nudge (intention already re-decided). */
  agent: AgentState;
}

// ── Explainability & scientific metrics (no UI; for API consumers) ─────────────
export interface DecisionRecord {
  tick: number;
  reason: string;
  goal: IntentionGoal;
  utility: number;
  source: "deliberation" | "cognition";
}

export interface PlanCandidate {
  goal: IntentionGoal;
  utility: number;
  nudged: boolean;
  plan: string[];
  selected: boolean;
}

export interface TraceContext {
  sleep_window: boolean;
  on_shift: boolean;
  leisure: boolean;
  has_bread: boolean;
  can_shop: boolean;
  override: DecisionAction | null;
}

export interface BDITrace {
  agent_id: string;
  name: string;
  tick: number;
  beliefs: Beliefs;
  actual_bread_price: number;
  belief_error: number;
  belief_error_pct: number;
  desires: Desires;
  context: TraceContext;
  candidates: PlanCandidate[];
  intention: Intention | null;
  reconsider_now: string | null;
  last_reconsideration: string | null;
  last_reconsideration_tick: number | null;
  recent_decisions: DecisionRecord[];
}

export interface ScientificMetrics {
  tick: number;
  agent_ticks: number;
  cognition_requests: number;
  r_avoid: number | null;
  live_calls: number;
  fallback_rate: number | null;
  intention_nudge_rate: number | null;
  intention_completion_rate: number | null;
  mean_belief_error: number | null;
  food_deprivation_rate: number | null;
  trade_success_rate: number | null;
  deliberations: number;
  reconsider_reasons: Record<string, number>;
}

export type ScenarioName = "bread_cartel" | "drought_fork";

export interface ScenarioAck {
  name: ScenarioName;
  title: string;
  focus_agent_id: string | null;
  started_tick: number;
  fork_tick: number | null;
  steps: string[];
}

// ── Phase 3: time travel ─────────────────────────────────────────────────────
export interface HistoryFrame {
  tick: number;
  day: number;
  hour: number;
  bread_price: number;
  gdp: number;
  gini: number;
  mean_trust: number;
  boycotts: number;
}

export type MarkerKind = "shock" | "betrayal" | "boycott" | "fork" | "sandbox";

export interface TimelineMarker {
  tick: number;
  day: number;
  hour: number;
  kind: MarkerKind;
  label: string;
}

export interface HistoryTimeline {
  live_tick: number;
  capacity: number;
  frames: HistoryFrame[];
  markers: TimelineMarker[];
}

export interface ReplayAck {
  accepted: boolean;
  clock: Clock;
  discarded_frames: number;
}

// ── Phase 3: social network ──────────────────────────────────────────────────
export interface NetworkNode {
  id: string;
  name: string;
  role: AgentRole;
  reputation: number;
  trusted_by: number;
  distrusted_by: number;
  rumors_known: number;
  rumors_relayed: number;
  boycotted: boolean;
}

export interface NetworkEdge {
  source: string;
  target: string;
  trust: number;
  betrayal: boolean;
}

export interface RumorPath {
  rumor_id: string;
  text: string;
  origin_id: string;
  holders: string[];
  hops: RumorHop[];
}

export interface TrustNetwork {
  tick: number;
  nodes: NetworkNode[];
  edges: NetworkEdge[];
  rumor_paths: RumorPath[];
  mean_trust: number;
  polarization: number;
  density: number;
  positive_edges: number;
  negative_edges: number;
}
