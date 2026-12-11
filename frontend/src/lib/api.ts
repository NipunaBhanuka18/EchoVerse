import type {
  AgentState,
  BDITrace,
  GodModeEvent,
  HistoryTimeline,
  ReplayAck,
  SandboxAck,
  SandboxCommand,
  ScenarioAck,
  ScenarioName,
  NudgeAck,
  NudgeAction,
  ScientificMetrics,
  SpawnAck,
  SpawnRequest,
  TelemetryReport,
  TownMap,
  TrustNetwork,
  WorldSnapshot,
  XRayView,
} from "./types";
import { sessionId } from "./session";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** Every REST call carries this tab's session id: each visitor gets an isolated world. */
function call(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  headers.set("X-Session-Id", sessionId());
  return fetch(`${API_URL}${path}`, { ...init, headers });
}

/** The world stream URL for this session (EventSource can't send headers). */
export const streamUrl = () => `${API_URL}/api/v1/stream?session_id=${encodeURIComponent(sessionId())}`;

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status}: ${body.slice(0, 200)}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  /** Cheap liveness ping; also wakes a sleeping (free-tier) backend early. */
  health: (signal?: AbortSignal) => call(`/health`, { signal, cache: "no-store" }).then((r) => json<{ status: string }>(r)),
  map: () => call(`/api/v1/map`).then((r) => json<TownMap>(r)),
  agent: (id: string) => call(`/api/v1/agents/${id}`).then((r) => json<AgentState>(r)),
  godMode: (ev: GodModeEvent) =>
    call(`/api/v1/god-mode`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(ev),
    }).then((r) => json<{ accepted: boolean; shock: { label: string } }>(r)),
  control: (action: "pause" | "resume" | "reset" | "speed", speed?: number) =>
    call(`/api/v1/control`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(speed === undefined ? { action } : { action, speed }),
    }).then((r) => json<{ paused: boolean; speed: number; tick: number }>(r)),

  history: () => call(`/api/v1/history`).then((r) => json<HistoryTimeline>(r)),
  historyAt: (tick: number) => call(`/api/v1/history/${tick}`).then((r) => json<WorldSnapshot>(r)),
  replay: (tick: number) => call(`/api/v1/replay/${tick}`, { method: "POST" }).then((r) => json<ReplayAck>(r)),
  network: (tick?: number | null) =>
    call(`/api/v1/network${tick == null ? "" : `?tick=${tick}`}`).then((r) => json<TrustNetwork>(r)),
  telemetry: () => call(`/api/v1/telemetry`).then((r) => json<TelemetryReport>(r)),
  sandbox: (cmd: SandboxCommand) =>
    call(`/api/v1/sandbox`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(cmd),
    }).then((r) => json<SandboxAck>(r)),
  trace: (id: string) => call(`/api/v1/agents/${id}/trace`).then((r) => json<BDITrace>(r)),
  metrics: () => call(`/api/v1/metrics`).then((r) => json<ScientificMetrics>(r)),
  xray: (id: string) => call(`/api/v1/agents/${id}/xray`).then((r) => json<XRayView>(r)),
  scenario: (name: ScenarioName) =>
    call(`/api/v1/scenarios/${name}`, { method: "POST" }).then((r) => json<ScenarioAck>(r)),
  spawn: (req: SpawnRequest) =>
    call(`/api/v1/residents/spawn`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(req),
    }).then((r) => json<SpawnAck>(r)),
  nudge: (id: string, action: NudgeAction) =>
    call(`/api/v1/residents/${id}/nudge`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ action }),
    }).then((r) => json<NudgeAck>(r)),
};

/** The human-readable part of an API error (FastAPI's `detail`), for toasts. */
export function errorDetail(e: unknown): string {
  const msg = e instanceof Error ? e.message : String(e);
  const body = msg.replace(/^\d{3}: /, "");
  try {
    const detail = (JSON.parse(body) as { detail?: unknown }).detail;
    if (typeof detail === "string") return detail;
  } catch {
    /* not JSON */
  }
  return msg.startsWith("Failed to fetch") || msg.includes("NetworkError") ? "The town didn't answer." : body.slice(0, 120);
}
