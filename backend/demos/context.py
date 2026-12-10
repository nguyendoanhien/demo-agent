import time

from core.claude import new_client, request_id_of
from core.config import load_release
from core.context import (
    COMPACTION_HISTORY_REPEAT,
    COMPACTION_TRIGGER_TOKENS,
    STRATEGY_COMPACTED,
    build_investigation_context,
    load_investigation_history,
)
from core.usage import UsageRecord

COMPACTION_BETA = "compact-2026-01-12"
COMPACTION_EDIT = {
    "type": "compact_20260112",
    "trigger": {"type": "input_tokens", "value": COMPACTION_TRIGGER_TOKENS},
}


def _block_payload(block: object) -> dict:
    if hasattr(block, "to_dict"):
        return block.to_dict()
    payload = {"type": getattr(block, "type", "unknown")}
    text = getattr(block, "text", None)
    if text is not None:
        payload["text"] = text
    return payload


async def run_context_scenario(
    strategy: str, client=None, ticket_id: str = "T-2048"
) -> dict:
    release = load_release("baseline")
    repeat = (
        COMPACTION_HISTORY_REPEAT
        if strategy == STRATEGY_COMPACTED
        else None
    )
    history = (
        load_investigation_history(repeat)
        if repeat is not None
        else load_investigation_history()
    )
    prepared = build_investigation_context(ticket_id, history, strategy)
    client = client or new_client()

    count = await client.messages.count_tokens(
        model=release.model,
        system=prepared["system"],
        messages=prepared["messages"],
    )

    request = {
        "model": release.model,
        "max_tokens": release.max_tokens,
        "system": prepared["system"],
        "messages": prepared["messages"],
        "output_config": {"effort": release.effort},
    }
    started = time.perf_counter()
    if strategy == STRATEGY_COMPACTED:
        response = await client.beta.messages.create(
            betas=[COMPACTION_BETA],
            context_management={"edits": [COMPACTION_EDIT]},
            **request,
        )
    else:
        response = await client.messages.create(**request)
    elapsed_ms = (time.perf_counter() - started) * 1000

    text = "".join(
        block.text for block in response.content if getattr(block, "type", "") == "text"
    )
    usage = UsageRecord.from_response(response, release.model, elapsed_ms)
    tokens_after = usage.total_input_tokens
    events = [
        {
            "kind": "count_tokens",
            "strategy": strategy,
            "tokens_before": count.input_tokens,
            "input_fixture": prepared["input_fixture"],
        },
        {
            "kind": "request_started",
            "model": release.model,
            "prompt_version": release.prompt_version,
            "strategy": strategy,
        },
        {
            "kind": "response_completed",
            "request_id": request_id_of(response),
            "stop_reason": response.stop_reason,
            "content_block_types": [
                getattr(block, "type", "unknown") for block in response.content
            ],
            "usage": usage.__dict__,
        },
        {
            "kind": "task_state",
            "ticket_id": ticket_id,
            "protected": prepared["task_state"]["protected"],
        },
    ]

    return {
        "strategy": strategy,
        "input_fixture": prepared["input_fixture"],
        "input_fixture_note": prepared["input_fixture_note"],
        "tokens_before": count.input_tokens,
        "tokens_after": tokens_after,
        "tokens_saved": max(0, count.input_tokens - tokens_after),
        "ticket_id": ticket_id,
        "task_state": prepared["task_state"],
        "full_history_retained": len(prepared["full_history"]),
        "follow_up_text": text,
        "retains_ticket_id": ticket_id in text,
        "request_id": request_id_of(response),
        "stop_reason": response.stop_reason,
        "content_block_types": [
            getattr(block, "type", "unknown") for block in response.content
        ],
        "response_blocks": [_block_payload(block) for block in response.content],
        "usage": usage.__dict__,
        "events": events,
    }
