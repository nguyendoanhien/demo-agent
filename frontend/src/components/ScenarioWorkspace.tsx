"use client";

import { useEffect, useMemo, useState } from "react";
import {
  Alert,
  Button,
  Card,
  Col,
  Descriptions,
  Row,
  Select,
  Space,
  Tag,
  Typography,
} from "antd";
import { EvidenceSummary } from "@/components/EvidenceSummary";
import { EvidenceTimeline } from "@/components/EvidenceTimeline";
import {
  createRun,
  fetchRun,
  fetchRuns,
  promoteRelease,
  rollbackRelease,
  type ArchivedRun,
  type Health,
  type RunState,
  type RunView,
  type Scenario,
} from "@/lib/api";

const { Title, Paragraph, Text } = Typography;

const STATE_COLORS: Record<RunState, string> = {
  idle: "default",
  running: "processing",
  awaiting_approval: "gold",
  succeeded: "green",
  incomplete: "orange",
  blocked: "red",
  failed: "red",
};

const SOURCE_FILES: Record<string, string> = {
  "prompt-v2": "backend/demos/prompting.py",
  fundamentals: "backend/demos/fundamentals.py",
  "context-compaction": "backend/demos/context.py",
  streaming: "backend/demos/streaming.py",
  "cost-caching": "backend/demos/cost.py",
  "model-routing": "backend/demos/routing.py",
  "prompt-injection": "backend/demos/security.py",
  guardrails: "backend/demos/guardrails.py",
  "claude-code-hooks": "hooks/guard.py",
  "secrets-boundary": "backend/demos/secrets.py",
  "claude-code-headless": "backend/demos/claude_code.py",
  "release-config": "backend/demos/releases.py",
  "trace-debugging": "backend/demos/debugging.py",
  "release-gate": "backend/demos/releases.py",
};

type Props = {
  scenarios: Scenario[];
  health: Health | null;
};

export function ScenarioWorkspace({ scenarios, health }: Props) {
  const [selectedId, setSelectedId] = useState(scenarios[0]?.id ?? "");
  const [release, setRelease] = useState("baseline");
  const [run, setRun] = useState<RunView | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [archived, setArchived] = useState<ArchivedRun[]>([]);
  const [releaseMessage, setReleaseMessage] = useState<string | null>(null);

  useEffect(() => {
    fetchRuns()
      .then(setArchived)
      .catch(() => setArchived([]));
  }, []);

  const selected = useMemo(
    () => scenarios.find((scenario) => scenario.id === selectedId) ?? null,
    [scenarios, selectedId],
  );

  const groups = useMemo(() => {
    const byChapter = new Map<string, Scenario[]>();
    for (const scenario of scenarios) {
      const bucket = byChapter.get(scenario.chapter) ?? [];
      bucket.push(scenario);
      byChapter.set(scenario.chapter, bucket);
    }
    return [...byChapter.entries()].map(([chapter, items]) => ({
      label: chapter,
      options: items.map((item) => ({
        value: item.id,
        label: `${item.topic} - ${item.title}`,
      })),
    }));
  }, [scenarios]);

  function exportRun(current: RunView) {
    const blob = new Blob([JSON.stringify(current, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `${current.run_id}.json`;
    anchor.click();
    URL.revokeObjectURL(url);
  }

  function handleScenarioChange(nextId: string) {
    setSelectedId(nextId);
    setRun(null);
    setError(null);
    setReleaseMessage(null);
  }

  async function handleRun() {
    if (!selected) return;
    setBusy(true);
    setError(null);
    try {
      setRun(await createRun(selected.id, release));
      setArchived(await fetchRuns().catch(() => archived));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    } finally {
      setBusy(false);
    }
  }

  async function handlePromote() {
    try {
      const result = await promoteRelease(release);
      setReleaseMessage(`active release: ${result.active}`);
    } catch (reason) {
      setReleaseMessage(
        reason instanceof Error ? reason.message : String(reason),
      );
    }
  }

  async function handleRollback() {
    try {
      const result = await rollbackRelease();
      setReleaseMessage(`active release: ${result.active}`);
    } catch (reason) {
      setReleaseMessage(
        reason instanceof Error ? reason.message : String(reason),
      );
    }
  }

  async function handlePreviousRun(runId: string) {
    try {
      const next = await fetchRun(runId);
      setRun(next);
      setSelectedId(next.scenario_id);
      setRelease(next.release);
      setError(null);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  }

  return (
    <Space orientation="vertical" size="large" style={{ width: "100%" }}>
      <div>
        <Title level={2} style={{ marginBottom: 4 }}>
          Production AI Agent Workspace
        </Title>
        <Paragraph type="secondary" style={{ marginBottom: 0 }}>
          One support agent, fourteen selectable scenarios, one evidence trail.
          Model-derived values appear only after a real Claude response is
          recorded.
        </Paragraph>
      </div>

      {health && (
        <Space size="middle" wrap>
          <Tag color={health.claude_configured ? "green" : "red"}>
            Claude API{" "}
            {health.claude_configured ? "configured" : "not configured"}
          </Tag>
          <Tag color={health.claude_code_available ? "green" : "orange"}>
            Claude Code{" "}
            {health.claude_code_available ? "available" : "not found"}
          </Tag>
          <Tag>{health.default_model}</Tag>
        </Space>
      )}

      <Row gutter={[16, 16]}>
        <Col xs={24} lg={9}>
          <Card title="Scenario" size="small">
            <Select
              style={{ width: "100%" }}
              value={selectedId}
              onChange={handleScenarioChange}
              options={groups}
              virtual={false}
            />
          </Card>
          {selected && (
            <Card title="Goal and input" size="small" style={{ marginTop: 16 }}>
              <Descriptions column={1} size="small">
                <Descriptions.Item label="Title">
                  {selected.title}
                </Descriptions.Item>
                <Descriptions.Item label="Topic">
                  {selected.topic}
                </Descriptions.Item>
                <Descriptions.Item label="Capability">
                  <Tag color="blue">{selected.capability}</Tag>
                </Descriptions.Item>
                <Descriptions.Item label="Estimated live time">
                  about {selected.estimated_live_seconds}s
                </Descriptions.Item>
                <Descriptions.Item label="Estimated API calls">
                  about {selected.estimated_api_calls}
                </Descriptions.Item>
                <Descriptions.Item label="Source">
                  <Text code>{SOURCE_FILES[selected.id] ?? "src"}</Text>
                </Descriptions.Item>
              </Descriptions>
              <Paragraph type="secondary" style={{ marginBottom: 0 }}>
                Static input fixture prepares this scenario. It never appears as
                model output, token usage, cost or an eval score.
              </Paragraph>
            </Card>
          )}
          <Card title="Run controls" size="small" style={{ marginTop: 16 }}>
            <Space orientation="vertical" style={{ width: "100%" }}>
              <Select
                style={{ width: "100%" }}
                value={release}
                onChange={setRelease}
                options={[
                  { value: "baseline", label: "baseline release" },
                  { value: "candidate", label: "candidate release" },
                ]}
              />
              <Button
                type="primary"
                loading={busy}
                onClick={handleRun}
                disabled={!selected || busy}
              >
                Run live
              </Button>
              <Text type="secondary">
                The release pin changes the release-gate and release-config
                runs; other scenarios run their fixed comparison.
              </Text>
              <Text type="secondary">
                About {selected?.estimated_api_calls ?? 0} API/CLI call(s); live
                runs spend real tokens. A previous verified run is always
                labelled as such.
              </Text>
              {archived.length > 0 && (
                <Select
                  style={{ width: "100%" }}
                  placeholder="Open previous verified run"
                  onChange={handlePreviousRun}
                  options={archived.map((item) => ({
                    value: item.run_id,
                    label: `${item.verified ? "verified" : "run"} · ${item.scenario_id} · ${item.state} · ${item.run_id}`,
                  }))}
                />
              )}
              <Space>
                <Button onClick={handlePromote}>Promote candidate</Button>
                <Button onClick={handleRollback}>Roll back</Button>
              </Space>
              {releaseMessage && (
                <Text type="secondary">{releaseMessage}</Text>
              )}
            </Space>
          </Card>
        </Col>

        <Col xs={24} lg={15}>
          {error && (
            <Alert
              type="error"
              showIcon
              title="Run unavailable"
              description={error}
              style={{ marginBottom: 16 }}
            />
          )}

          <Card
            title="Live result"
            size="small"
            extra={
              run && (
                <Tag color={STATE_COLORS[run.state]}>
                  {run.state.replace("_", " ")}
                </Tag>
              )
            }
          >
            {!run ? (
              <Text type="secondary">
                No run yet. `Run live` creates a new run; nothing is fabricated
                before a real response is recorded.
              </Text>
            ) : (
              <Space orientation="vertical" style={{ width: "100%" }}>
                <Descriptions column={2} size="small">
                  <Descriptions.Item label="Run">
                    <Text code>{run.run_id}</Text>
                  </Descriptions.Item>
                  <Descriptions.Item label="Evidence">
                    {run.evidence_origin ?? "no live evidence yet"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Elapsed">
                    {run.usage.map((entry) => entry.elapsed_ms).join(", ") ||
                      "-"}
                  </Descriptions.Item>
                  <Descriptions.Item label="Cost">
                    {run.cost_usd === null
                      ? "unavailable"
                      : `$${run.cost_usd.toFixed(6)}`}
                  </Descriptions.Item>
                </Descriptions>
                {run.error && (
                  <Alert type="warning" showIcon title={run.error} />
                )}
                <Button onClick={() => exportRun(run)} disabled={!run.result}>
                  Export evidence JSON
                </Button>
                <EvidenceSummary scenarioId={selectedId} result={run.result} />
                <details>
                  <summary style={{ cursor: "pointer", fontSize: 12 }}>
                    Raw evidence JSON
                  </summary>
                  <pre
                    style={{
                      margin: "8px 0 0",
                      whiteSpace: "pre-wrap",
                      wordBreak: "break-word",
                      fontSize: 12,
                    }}
                  >
                    {run.result !== null
                      ? JSON.stringify(run.result, null, 2)
                      : run.model_response === null
                        ? "model response: -"
                        : JSON.stringify(run.model_response, null, 2)}
                  </pre>
                </details>
              </Space>
            )}
          </Card>

          <Card title="Evidence timeline" size="small" style={{ marginTop: 16 }}>
            <EvidenceTimeline
              trace={run?.trace ?? []}
              origin={run?.evidence_origin ?? null}
              measuredAt={run?.measured_at ?? null}
              requestIds={run?.request_ids ?? []}
            />
          </Card>

          <Card title="Source and configuration" size="small" style={{ marginTop: 16 }}>
            <Descriptions column={1} size="small">
              <Descriptions.Item label="Scenario id">
                <Text code>{selectedId}</Text>
              </Descriptions.Item>
              <Descriptions.Item label="Release pin">
                <Text code>{release}</Text>
              </Descriptions.Item>
              <Descriptions.Item label="Primary source">
                <Text code>
                  {SOURCE_FILES[selectedId] ?? "backend"}
                </Text>
              </Descriptions.Item>
              <Descriptions.Item label="Evidence labels">
                live observation / code-computed measurement / input fixture
              </Descriptions.Item>
            </Descriptions>
          </Card>
        </Col>
      </Row>
    </Space>
  );
}
