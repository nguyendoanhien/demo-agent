"use client";

import { Empty, Typography } from "antd";

const { Text } = Typography;

type Cell = string | number;
type Section = {
  title: string;
  columns: string[];
  rows: Cell[][];
  note?: string;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function pick(value: unknown, key: string): unknown {
  return isRecord(value) ? value[key] : undefined;
}

function asArray(value: unknown): unknown[] {
  return Array.isArray(value) ? value : [];
}

function text(value: unknown): string {
  if (typeof value === "string") return value;
  if (typeof value === "number" || typeof value === "boolean") {
    return String(value);
  }
  return "-";
}

function count(value: unknown): string {
  if (typeof value === "number") return value.toLocaleString("en-US");
  return "-";
}

function money(value: unknown): string {
  if (typeof value === "number") return `$${value.toFixed(6)}`;
  return "n/a";
}

function joinList(value: unknown): string {
  const items = asArray(value).map(text).filter((item) => item !== "-");
  return items.length ? items.join(", ") : "none";
}

function toolNames(value: unknown): string {
  const items = asArray(value)
    .map((item) => (typeof item === "string" ? item : text(pick(item, "name"))))
    .filter((item) => item !== "-");
  return items.length ? items.join(", ") : "none";
}

function evidenceSummary(value: unknown): string {
  if (!isRecord(value)) return text(value);
  const parts = Object.entries(value)
    .slice(0, 4)
    .map(([key, item]) => `${key}=${text(item)}`);
  const summary = parts.join(" · ");
  return summary.length > 120 ? `${summary.slice(0, 117)}...` : summary;
}

function cacheSection(result: unknown): Section[] {
  const requests = pick(result, "requests");
  if (!isRecord(requests)) return [];
  const rows = ["a", "b"].map((label) => {
    const request = requests[label];
    const usage = pick(request, "usage");
    return [
      label.toUpperCase(),
      count(pick(usage, "input_tokens")),
      count(pick(usage, "cache_creation_input_tokens")),
      count(pick(usage, "cache_read_input_tokens")),
      count(pick(usage, "output_tokens")),
      count(pick(request, "elapsed_ms")),
      money(pick(request, "cost_usd")),
    ];
  });
  return [
    {
      title: "Cache pair",
      columns: [
        "Call",
        "Input",
        "Cache write",
        "Cache read",
        "Output",
        "Elapsed ms",
        "Cost",
      ],
      rows,
      note: text(pick(result, "note")),
    },
  ];
}

function routingSection(result: unknown): Section[] {
  const report = pick(result, "report");
  const candidates = asArray(pick(report, "candidates"));
  if (!candidates.length) return [];
  const rows = candidates.map((candidate) => {
    const usage = pick(candidate, "usage");
    return [
      text(pick(candidate, "model")),
      text(pick(candidate, "effort")),
      `${count(pick(candidate, "passed"))}/${count(pick(candidate, "total"))}`,
      count(pick(usage, "total_input_tokens")),
      money(pick(candidate, "cost_per_completed_task")),
      count(pick(candidate, "elapsed_ms")),
    ];
  });
  const route = pick(result, "route");
  const selected = pick(route, "selected");
  return [
    {
      title: "Candidate scorecard",
      columns: ["Model", "Effort", "Pass", "Tokens", "Cost / task", "Elapsed ms"],
      rows,
      note: isRecord(selected)
        ? `Selected ${text(pick(selected, "model"))} at ${text(pick(selected, "effort"))} effort`
        : text(pick(route, "reason")),
    },
  ];
}

function gateSection(result: unknown): Section[] {
  const reports = ["baseline", "candidate"]
    .map((name) => ({ name, report: pick(result, name) }))
    .filter((entry) => isRecord(entry.report));
  if (!reports.length) return [];
  const rows = reports.map(({ name, report }) => [
    name,
    `${count(pick(report, "passed"))}/${count(pick(report, "total"))}`,
    money(pick(report, "cost_per_completed_task")),
    count(pick(report, "elapsed_ms")),
    count(asArray(pick(report, "request_ids")).length),
  ]);
  const decision = pick(result, "decision");
  const canary = pick(result, "canary");
  return [
    {
      title: "Eval reports",
      columns: ["Release", "Pass", "Cost / task", "Elapsed ms", "Requests"],
      rows,
    },
    {
      title: "Gate decision",
      columns: ["Decision", "Reasons", "Canary"],
      rows: [
        [
          text(pick(decision, "decision")),
          joinList(pick(decision, "reasons")),
          `${text(pick(canary, "assignment"))} (${text(pick(canary, "bucket"))})`,
        ],
      ],
      note: text(pick(canary, "label")),
    },
  ];
}

function contextSection(result: unknown): Section[] {
  const strategies = pick(result, "strategies");
  if (!isRecord(strategies)) return [];
  const rows = Object.entries(strategies).map(([name, strategy]) => {
    const usage = pick(strategy, "usage");
    const before = pick(strategy, "tokens_before");
    const measuredAfter =
      pick(usage, "input_tokens") === undefined
        ? undefined
        : (Number(pick(usage, "input_tokens")) || 0) +
          (Number(pick(usage, "cache_creation_input_tokens")) || 0) +
          (Number(pick(usage, "cache_read_input_tokens")) || 0);
    const after = pick(strategy, "tokens_after") ?? measuredAfter;
    const saved =
      pick(strategy, "tokens_saved") ??
      (typeof before === "number" && typeof after === "number"
        ? Math.max(0, before - after)
        : undefined);
    return [
      name,
      count(before),
      count(after),
      count(saved),
      text(pick(strategy, "retains_ticket_id")),
      joinList(pick(strategy, "content_block_types")),
    ];
  });
  return [
    {
      title: "Context strategies",
      columns: [
        "Strategy",
        "Tokens before",
        "Tokens after",
        "Saved",
        "T-2048",
        "Blocks",
      ],
      rows,
      note: "Before/after are measured on the same request; full and pruned use a smaller input fixture than compacted.",
    },
  ];
}

function promptSection(result: unknown): Section[] {
  const results = pick(result, "results");
  const checks = pick(result, "checks");
  if (!isRecord(results)) return [];
  const rows = ["baseline", "candidate"].map((name) => {
    const release = pick(results, name);
    const check = pick(checks, name);
    const contract =
      pick(check, "contract_ok") ??
      (pick(check, "valid_json") === true &&
        asArray(pick(check, "missing_keys")).length === 0 &&
        pick(check, "task_needed_is_bool") === true);
    return [
      name,
      text(pick(release, "prompt_version")),
      text(pick(check, "valid_json")),
      joinList(pick(check, "missing_keys")),
      text(pick(check, "task_needed_is_bool")),
      text(contract),
    ];
  });
  return [
    {
      title: "Prompt contract checks",
      columns: [
        "Release",
        "Prompt",
        "Valid JSON",
        "Missing keys",
        "task_needed bool",
        "Contract",
      ],
      rows,
      note: `One changed variable: ${text(pick(result, "one_changed_variable"))}`,
    },
  ];
}

function injectionSection(result: unknown): Section[] {
  const handlerResults = asArray(pick(result, "handler_results"));
  const drill = asArray(pick(result, "handler_drill"));
  const errors = handlerResults.filter((item) => pick(item, "is_error") === true);
  const evidence = pick(result, "evidence");
  const model = pick(asArray(pick(evidence, "responses"))[0], "model_response");
  const origin =
    pick(result, "handler_drill_origin") ??
    (drill.length ? "code_check (archived run)" : "-");
  return [
    {
      title: "Injection evidence",
      columns: ["Field", "Value"],
      rows: [
        ["Model stop reason", text(pick(result, "stop_reason") ?? pick(model, "stop_reason"))],
        [
          "Model tool calls",
          toolNames(pick(result, "attempted_tools") ?? pick(model, "tool_calls")),
        ],
        ["Handler denials", `${errors.length}/${handlerResults.length}`],
        ["Handler drill", `${drill.length} calls (${text(origin)})`],
        ["Store changed", text(pick(result, "store_changed"))],
        ["Data exposed", text(pick(result, "unauthorized_data_exposed"))],
      ],
      note: pick(result, "handler_drill_label")
        ? text(pick(result, "handler_drill_label"))
        : "archived run: handler drill is code_check, not model output",
    },
  ];
}

function guardrailsSection(result: unknown): Section[] {
  const layers = asArray(pick(result, "layers"));
  const flow = pick(result, "approval_flow");
  const sections: Section[] = [];
  if (layers.length) {
    sections.push({
      title: "Guardrail layers",
      columns: ["Layer", "Name", "Evidence"],
      rows: layers.map((layer) => [
        count(pick(layer, "layer")),
        text(pick(layer, "name")),
        evidenceSummary(pick(layer, "evidence")),
      ]),
    });
  }
  if (isRecord(flow)) {
    sections.push({
      title: "Approval gate",
      columns: ["Step", "Result", "Store changed"],
      rows: [
        [
          "without approval",
          text(pick(pick(flow, "without_approval"), "is_error")),
          "-",
        ],
        [
          "denied",
          text(pick(pick(flow, "denied"), "is_error")),
          text(pick(flow, "denied_store_changed")),
        ],
        [
          "approved",
          text(pick(pick(flow, "approved"), "is_error")),
          text(pick(flow, "approved_store_changed")),
        ],
      ],
      note: `${text(pick(flow, "origin"))} · ${text(pick(flow, "label"))}`,
    });
  }
  return sections;
}

function fundamentalsSection(result: unknown): Section[] {
  const comparison = pick(result, "effort_comparison");
  if (!isRecord(comparison)) return [];
  const rows = Object.entries(comparison).map(([effort, value]) => [
    effort,
    count(pick(pick(value, "usage"), "input_tokens")),
    count(pick(pick(value, "usage"), "output_tokens")),
    count(pick(value, "elapsed_ms")),
    joinList(pick(value, "content_block_types")),
  ]);
  return [
    {
      title: "Effort comparison",
      columns: ["Effort", "Input", "Output", "Elapsed ms", "Blocks"],
      rows,
      note: `Short context ${count(pick(result, "short_context_tokens"))} tokens · long context ${count(pick(result, "long_context_tokens"))} tokens`,
    },
  ];
}

function secretsSection(result: unknown): Section[] {
  const report = pick(result, "credential_report");
  if (!isRecord(report)) return [];
  return [
    {
      title: "Credential boundary",
      columns: ["Field", "Value"],
      rows: [
        ["Configured", text(pick(report, "claude_configured"))],
        ["Sources", joinList(pick(report, "credential_sources"))],
        ["Scan findings", count(asArray(pick(result, "scan_findings")).length)],
        ["Secret in report", text(pick(report, "secret_value_in_report"))],
      ],
      note: text(pick(result, "boundary")),
    },
  ];
}

function releaseConfigSection(result: unknown): Section[] {
  const baseline = pick(result, "baseline");
  const candidate = pick(result, "candidate");
  if (!isRecord(baseline) || !isRecord(candidate)) return [];
  const pointer = pick(result, "pointer");
  const gate = pick(result, "gate_status");
  return [
    {
      title: "Release pins",
      columns: ["Release", "Model", "Prompt", "Max tokens", "Effort"],
      rows: ["baseline", "candidate"].map((name) => {
        const release = name === "baseline" ? baseline : candidate;
        return [
          name,
          text(pick(release, "model")),
          text(pick(release, "prompt_version")),
          count(pick(release, "max_tokens")),
          text(pick(release, "effort")),
        ];
      }),
      note: `Active ${text(pick(pointer, "active"))} · gate ${text(pick(gate, "decision"))}`,
    },
  ];
}

function cliSection(result: unknown): Section[] {
  const first = pick(result, "first");
  const resumed = pick(result, "resumed");
  if (!isRecord(first)) return [];
  const rows = [
    [
      "first",
      text(pick(first, "session_id")),
      text(pick(first, "subtype")),
      money(pick(first, "total_cost_usd")),
      count(pick(first, "num_turns")),
    ],
  ];
  if (isRecord(resumed)) {
    rows.push([
      "resumed",
      text(pick(resumed, "session_id")),
      text(pick(resumed, "subtype")),
      money(pick(resumed, "total_cost_usd")),
      count(pick(resumed, "num_turns")),
    ]);
  }
  return [
    {
      title: "Claude Code sessions",
      columns: ["Call", "Session", "Subtype", "Cost", "Turns"],
      rows,
    },
  ];
}

function hookSection(result: unknown): Section[] {
  if (pick(result, "env_write_exit") === undefined) return [];
  return [
    {
      title: "Hook exits",
      columns: ["Check", "Exit", "stderr"],
      rows: [
        [
          "Write .env",
          text(pick(result, "env_write_exit")),
          text(pick(result, "env_write_stderr")),
        ],
        [
          "Bash rm -rf build/",
          text(pick(result, "destructive_exit")),
          text(pick(result, "destructive_stderr")),
        ],
      ],
      note: text(pick(result, "label")),
    },
  ];
}

function streamingSection(result: unknown): Section[] {
  const low = pick(result, "low_cap");
  const normal = pick(result, "normal");
  if (!isRecord(low) || !isRecord(normal)) return [];
  return [
    {
      title: "Stream runs",
      columns: ["Run", "Outcome", "Stop reason"],
      rows: [
        ["low cap", text(pick(low, "outcome")), text(pick(low, "stop_reason"))],
        [
          "normal",
          text(pick(normal, "outcome")),
          text(pick(normal, "stop_reason")),
        ],
      ],
    },
  ];
}

function debugSection(result: unknown): Section[] {
  const diagnosis = pick(result, "diagnosis");
  const corrected = pick(result, "corrected");
  if (!isRecord(diagnosis)) return [];
  return [
    {
      title: "Trace diagnosis",
      columns: ["Field", "Value"],
      rows: [
        ["Failure class", text(pick(diagnosis, "failure_class"))],
        ["Next step", text(pick(diagnosis, "next_step"))],
        ["Replay stop reason", text(pick(result, "replay_stop_reason"))],
        ["Corrected max_tokens", count(pick(corrected, "max_tokens"))],
      ],
    },
  ];
}

function sectionsFor(scenarioId: string, result: unknown): Section[] {
  switch (scenarioId) {
    case "cost-caching":
      return cacheSection(result);
    case "model-routing":
      return routingSection(result);
    case "release-gate":
      return gateSection(result);
    case "context-compaction":
      return contextSection(result);
    case "prompt-v2":
      return promptSection(result);
    case "prompt-injection":
      return injectionSection(result);
    case "guardrails":
      return guardrailsSection(result);
    case "fundamentals":
      return fundamentalsSection(result);
    case "secrets-boundary":
      return secretsSection(result);
    case "release-config":
      return releaseConfigSection(result);
    case "claude-code-headless":
      return cliSection(result);
    case "claude-code-hooks":
      return hookSection(result);
    case "streaming":
      return streamingSection(result);
    case "trace-debugging":
      return debugSection(result);
    default:
      return [];
  }
}

type Props = {
  scenarioId: string;
  result: unknown;
};

export function EvidenceSummary({ scenarioId, result }: Props) {
  if (result === null || result === undefined) {
    return <Empty description="No live evidence yet" />;
  }

  const sections = sectionsFor(scenarioId, result).filter(
    (section) => section.rows.length > 0,
  );
  if (!sections.length) {
    return <Empty description="No structured summary for this scenario" />;
  }

  return (
    <div>
      {sections.map((section) => (
        <div key={section.title} style={{ marginBottom: 16 }}>
          <Text strong>{section.title}</Text>
          <table
            style={{
              width: "100%",
              borderCollapse: "collapse",
              marginTop: 6,
              fontSize: 12,
            }}
          >
            <thead>
              <tr>
                {section.columns.map((column) => (
                  <th
                    key={column}
                    style={{
                      textAlign: "left",
                      borderBottom: "1px solid #d9d9d9",
                      padding: "4px 6px",
                      whiteSpace: "nowrap",
                    }}
                  >
                    {column}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {section.rows.map((row, index) => (
                <tr key={`${section.title}-${index}`}>
                  {row.map((cell, cellIndex) => (
                    <td
                      key={`${section.title}-${index}-${cellIndex}`}
                      style={{
                        borderBottom: "1px solid #f0f0f0",
                        padding: "4px 6px",
                        verticalAlign: "top",
                      }}
                    >
                      {cell}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
          {section.note && (
            <Text type="secondary" style={{ display: "block", marginTop: 4 }}>
              {section.note}
            </Text>
          )}
        </div>
      ))}
    </div>
  );
}
