export const API_URL =
  process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8002";

export type Scenario = {
  id: string;
  topic: string;
  title: string;
  chapter: string;
  capability: string;
  estimated_live_seconds: number;
  estimated_api_calls: number;
};

export type Health = {
  claude_configured: boolean;
  claude_code_available: boolean;
  default_model: string;
};

export type RunState =
  | "idle"
  | "running"
  | "awaiting_approval"
  | "succeeded"
  | "incomplete"
  | "blocked"
  | "failed";

export type EvidenceOrigin = "claude_api" | "claude_code" | "code_check";

export type ArchivedRun = {
  run_id: string;
  scenario_id: string;
  state: RunState;
  evidence_origin: EvidenceOrigin | null;
  started_at: string | null;
  measured_at: string | null;
  verified: boolean;
};

export type TraceEvent = {
  kind?: string;
  [key: string]: unknown;
};

export type RunView = {
  run_id: string;
  scenario_id: string;
  release: string;
  state: RunState;
  evidence_origin: EvidenceOrigin | null;
  measured_at: string | null;
  request_ids: string[];
  model_response: unknown;
  usage: Array<Record<string, unknown>>;
  cost_usd: number | null;
  eval_score: number | null;
  trace: TraceEvent[];
  error: string | null;
  result: unknown;
};

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { cache: "no-store" });
  if (!response.ok) {
    throw new Error(`${path} responded ${response.status}`);
  }
  return (await response.json()) as T;
}

export function fetchScenarios(): Promise<Scenario[]> {
  return getJson<Scenario[]>("/api/scenarios");
}

export function fetchHealth(): Promise<Health> {
  return getJson<Health>("/api/health");
}

export async function createRun(
  scenarioId: string,
  release: string,
): Promise<RunView> {
  const response = await fetch(`${API_URL}/api/scenarios/${scenarioId}/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ release }),
  });
  const payload = (await response.json()) as RunView | { detail?: string };
  if (!response.ok) {
    const detail =
      "detail" in payload && typeof payload.detail === "string"
        ? payload.detail
        : `run request failed with ${response.status}`;
    throw new Error(detail);
  }
  return payload as RunView;
}

export function fetchRun(runId: string): Promise<RunView> {
  return getJson<RunView>(`/api/runs/${runId}`);
}

export function fetchRuns(): Promise<ArchivedRun[]> {
  return getJson<ArchivedRun[]>("/api/runs");
}

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const payload: unknown = await response.json();
  if (!response.ok) {
    const detail =
      typeof payload === "object" && payload !== null && "detail" in payload
        ? String((payload as { detail: unknown }).detail)
        : `${path} responded ${response.status}`;
    throw new Error(detail);
  }
  return payload as T;
}

export function promoteRelease(release: string): Promise<{ active: string }> {
  return postJson<{ active: string }>("/api/releases/promote", { release });
}

export function rollbackRelease(): Promise<{ active: string }> {
  return postJson<{ active: string }>("/api/releases/rollback", {});
}
