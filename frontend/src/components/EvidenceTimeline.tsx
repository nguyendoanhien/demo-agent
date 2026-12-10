"use client";

import { Empty, Tag, Timeline, Typography } from "antd";
import type { EvidenceOrigin, TraceEvent } from "@/lib/api";

const { Text } = Typography;

const ORIGIN_LABEL: Record<EvidenceOrigin, string> = {
  claude_api: "Claude API response",
  claude_code: "Claude Code CLI",
  code_check: "Code-computed check",
};

type Props = {
  trace: TraceEvent[];
  origin: EvidenceOrigin | null;
  measuredAt: string | null;
  requestIds: string[];
};

export function EvidenceTimeline({
  trace,
  origin,
  measuredAt,
  requestIds,
}: Props) {
  if (!trace.length) {
    return <Empty description="No live evidence yet" />;
  }

  return (
    <>
      <div style={{ marginBottom: 12 }}>
        {origin && <Tag color="blue">{ORIGIN_LABEL[origin]}</Tag>}
        {measuredAt && <Text type="secondary">measured at {measuredAt}</Text>}
        {requestIds.length > 0 && (
          <Text type="secondary" style={{ display: "block" }}>
            request ids: {requestIds.join(", ")}
          </Text>
        )}
      </div>
      <Timeline
        items={trace.map((event, index) => ({
          color: event.kind === "error" ? "red" : "blue",
          children: (
            <>
              <Text strong>{event.kind ?? `event ${index + 1}`}</Text>
              <pre
                style={{
                  margin: "4px 0 0",
                  whiteSpace: "pre-wrap",
                  wordBreak: "break-word",
                  fontSize: 12,
                }}
              >
                {JSON.stringify(event, null, 2)}
              </pre>
            </>
          ),
        }))}
      />
    </>
  );
}
