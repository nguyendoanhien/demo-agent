import json
from pathlib import Path

STRATEGY_FULL = "full"
STRATEGY_PRUNED = "pruned"
STRATEGY_COMPACTED = "compacted"
STRATEGIES = (STRATEGY_FULL, STRATEGY_PRUNED, STRATEGY_COMPACTED)

HISTORY_FILE = (
    Path(__file__).resolve().parents[1] / "scenarios" / "investigation_history.json"
)
TOOL_OUTPUT_PREFIX = "TOOL_OUTPUT: "
PRUNE_KEEP_FIELDS = ("ticket_id", "task_id", "component", "status", "summary")
HISTORY_REPEAT = 8
COMPACTION_HISTORY_REPEAT = 300
COMPACTION_TRIGGER_TOKENS = 50_000
TASK_STATE_TAG = "task_state"
SYSTEM_PROMPT = (
    "You investigate one support ticket. The ticket facts live in the latest "
    "user message inside the task_state block; never drop or rewrite that block."
)


def load_investigation_history(repeat: int = HISTORY_REPEAT) -> list[dict]:
    base = json.loads(HISTORY_FILE.read_text())
    return base * repeat


def prune_content(content: str) -> str:
    if not content.startswith(TOOL_OUTPUT_PREFIX):
        return content
    payload = json.loads(content[len(TOOL_OUTPUT_PREFIX) :])
    kept = {key: payload[key] for key in PRUNE_KEEP_FIELDS if key in payload}
    return TOOL_OUTPUT_PREFIX + json.dumps(kept)


def build_investigation_context(
    ticket_id: str, history: list[dict], strategy: str
) -> dict:
    if strategy not in STRATEGIES:
        raise ValueError(f"Unknown context strategy: {strategy!r}")

    if strategy == STRATEGY_PRUNED:
        api_history = [
            {**message, "content": prune_content(message["content"])}
            for message in history
        ]
    else:
        api_history = [dict(message) for message in history]

    task_state = {
        "ticket_id": ticket_id,
        "phase": "investigation",
        "protected": True,
    }
    follow_up = {
        "role": "user",
        "content": (
            f"<{TASK_STATE_TAG}>{json.dumps(task_state)}</{TASK_STATE_TAG}>\n\n"
            "Which ticket are we investigating, and which component does it "
            "affect? Answer in one sentence."
        ),
    }

    return {
        "strategy": strategy,
        "system": SYSTEM_PROMPT,
        "messages": api_history + [follow_up],
        "history_messages": api_history,
        "full_history": history,
        "task_state": task_state,
        "input_fixture": True,
        "input_fixture_note": (
            "The investigation history is a static oversized input fixture, "
            "not model output."
        ),
    }


def compaction_candidates(prepared: dict) -> list[dict]:
    return prepared["history_messages"]
