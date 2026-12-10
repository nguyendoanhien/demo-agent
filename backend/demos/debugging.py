from core.claude import new_client
from core.redaction import redact_obj
from core.tracing import RunEvidence
from demos.streaming import stream_support_run

DEFAULT_OUTPUT_CAP = 2048

FAILURE_CLASSES = (
    "request_failed",
    "stopped_early",
    "tool_failed",
    "valid_but_wrong",
    "healthy",
)


def build_trace(evidence: RunEvidence) -> list[dict]:
    responses = {
        record.get("request_id"): record
        for record in evidence.responses
        if record.get("request_id")
    }
    trace = []
    for event in evidence.events:
        entry = dict(event)
        linked = responses.get(event.get("request_id"))
        if event.get("kind") == "request" and linked:
            body = linked.get("model_response") or {}
            entry["stop_reason"] = body.get("stop_reason")
            entry["content_block_types"] = body.get("content_block_types")
        trace.append(entry)

    seen = {
        event.get("request_id")
        for event in evidence.events
        if event.get("kind") == "request"
    }
    for request_id, record in responses.items():
        if request_id in seen:
            continue
        body = record.get("model_response") or {}
        trace.append(
            {
                "kind": "response",
                "request_id": request_id,
                "measured_at": record.get("measured_at"),
                "stop_reason": body.get("stop_reason"),
                "content_block_types": body.get("content_block_types"),
            }
        )

    return redact_obj(trace)


def diagnose_run(evidence: RunEvidence) -> dict:
    if any(
        event.get("kind") in ("api_error", "stream_error")
        for event in evidence.events
    ):
        return {
            "failure_class": "request_failed",
            "next_step": "Read the API error type; retry only temporary failures.",
        }
    if any(
        event.get("kind") == "tool_result" and event.get("is_error")
        for event in evidence.events
    ):
        return {
            "failure_class": "tool_failed",
            "next_step": "Fix the tool or give the model a clearer error message.",
        }

    stop_reasons = [
        (record.get("model_response") or {}).get("stop_reason")
        for record in evidence.responses
    ]
    if evidence.outcome == "incomplete" or any(
        reason not in (None, "end_turn") for reason in stop_reasons
    ):
        return {
            "failure_class": "stopped_early",
            "next_step": "Handle the stop_reason explicitly; raise max_tokens or stream.",
        }

    if any(record.get("eval_score") == 0 for record in evidence.responses):
        return {
            "failure_class": "valid_but_wrong",
            "next_step": "Check what the model received, then the prompt or rubric.",
        }

    return {
        "failure_class": "healthy",
        "next_step": "No failure class matched; keep the trace as evidence.",
    }


def corrected_config(max_tokens: int, cap: int = DEFAULT_OUTPUT_CAP) -> dict:
    return {
        "max_tokens": max(max_tokens, cap),
        "reason": "raised max_tokens after a max_tokens stop",
    }


async def run_trace_scenario(client=None, input_id: str = "t-2048") -> dict:
    client = client or new_client()
    truncated = await stream_support_run(
        {"release": "baseline", "input_id": input_id, "max_tokens": 32},
        client=client,
    )
    diagnosis = diagnose_run(truncated)
    corrected = corrected_config(max_tokens=32)
    replay = await stream_support_run(
        {"release": "baseline", "input_id": input_id, "max_tokens": corrected["max_tokens"]},
        client=client,
    )
    return {
        "first_run": truncated.to_dict(),
        "trace": build_trace(truncated),
        "diagnosis": diagnosis,
        "corrected": corrected,
        "replay": replay.to_dict(),
        "replay_stop_reason": (
            replay.responses[-1]["model_response"]["stop_reason"]
            if replay.responses
            else None
        ),
    }
