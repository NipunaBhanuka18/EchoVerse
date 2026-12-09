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
  ScientificMetrics,
  TelemetryReport,
  TownMap,
  TrustNetwork,
  WorldSnapshot,
  XRayView,
} from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000").replace(/\/$/, "");

async function json<T>(res: Response): Promise<T> {
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`${res.status}: ${body.slice(0, 200)}`);
  }
  return res.json() as Promise<T>;
}

export const api = {
  map: () => fetch(`${API_URL}/api/v1/map`).then((r) => json<TownMap>(r)),
  agent: (id: string) => fetch(`${API_URL}/api/v1/agents/${id}`).then((r) => json<AgentState>(r)),
  godMode: (ev: GodModeEvent) =>
    fetch(`${API_URL}/api/v1/god-mode`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(ev),
    }).then((r) => json<{ accepted: boolean; shock: { label: string } }>(r)),
  control: (action: "pause" | "resume" | "reset" | "speed", speed?: number) =>
    fetch(`${API_URL}/api/v1/control`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(speed === undefined ? { action } : { action, speed }),
    }).then((r) => json<{ paused: boolean; speed: number; tick: number }>(r)),

  history: () => fetch(`${API_URL}/api/v1/history`).then((r) => json<HistoryTimeline>(r)),
  historyAt: (tick: number) => fetch(`${API_URL}/api/v1/history/${tick}`).then((r) => json<WorldSnapshot>(r)),
  replay: (tick: number) => fetch(`${API_URL}/api/v1/replay/${tick}`, { method: "POST" }).then((r) => json<ReplayAck>(r)),
  network: (tick?: number | null) =>
    fetch(`${API_URL}/api/v1/network${tick == null ? "" : `?tick=${tick}`}`).then((r) => json<TrustNetwork>(r)),
  telemetry: () => fetch(`${API_URL}/api/v1/telemetry`).then((r) => json<TelemetryReport>(r)),
  sandbox: (cmd: SandboxCommand) =>
    fetch(`${API_URL}/api/v1/sandbox`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(cmd),
    }).then((r) => json<SandboxAck>(r)),
  trace: (id: string) => fetch(`${API_URL}/api/v1/agents/${id}/trace`).then((r) => json<BDITrace>(r)),
  metrics: () => fetch(`${API_URL}/api/v1/metrics`).then((r) => json<ScientificMetrics>(r)),
  xray: (id: string) => fetch(`${API_URL}/api/v1/agents/${id}/xray`).then((r) => json<XRayView>(r)),
  scenario: (name: ScenarioName) =>
    fetch(`${API_URL}/api/v1/scenarios/${name}`, { method: "POST" }).then((r) => json<ScenarioAck>(r)),
};
