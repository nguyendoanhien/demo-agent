import time
from pathlib import Path

from core.claude import new_client, request_id_of
from core.config import load_pricing, load_release
from core.usage import UsageRecord

PREFIX_FILE = Path(__file__).resolve().parents[1] / "scenarios" / "cache_prefix.md"
PREFIX_REPEAT = 12
STABLE_PREFIXES = {"support-policy": PREFIX_FILE}


def load_stable_prefix(stable_prefix_id: str) -> str:
    path = STABLE_PREFIXES.get(stable_prefix_id)
    if path is None or not path.is_file():
        raise ValueError(f"Unknown stable prefix: {stable_prefix_id!r}")
    return path.read_text() * PREFIX_REPEAT


async def run_cache_pair(
    stable_prefix_id: str, question_a: str, question_b: str, client=None
) -> dict:
    release = load_release("baseline")
    prefix = load_stable_prefix(stable_prefix_id)
    pricing = load_pricing()
    client = client or new_client()
    system = [
        {"type": "text", "text": prefix, "cache_control": {"type": "ephemeral"}}
    ]

    requests = {}
    events = []
    for label, question in (("a", question_a), ("b", question_b)):
        started = time.perf_counter()
        response = await client.messages.create(
            model=release.model,
            max_tokens=release.max_tokens,
            system=system,
            messages=[{"role": "user", "content": question}],
            output_config={"effort": release.effort},
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        usage = UsageRecord.from_response(response, release.model, elapsed_ms)
        cost, cost_reason = usage.cost_usd(pricing)
        request_id = request_id_of(response)
        requests[label] = {
            "question": question,
            "request_id": request_id,
            "elapsed_ms": round(elapsed_ms, 1),
            "usage": usage.__dict__,
            "total_input_tokens": usage.total_input_tokens,
            "cost_usd": cost,
            "cost_reason": cost_reason,
        }
        events.append(
            {
                "kind": "request_started",
                "call": label,
                "question": question,
                "model": release.model,
            }
        )
        events.append(
            {
                "kind": "response_completed",
                "call": label,
                "request_id": request_id,
                "usage": usage.__dict__,
                "cost_usd": cost,
            }
        )

    cache_observed = any(
        record["usage"]["cache_read_input_tokens"] > 0
        for record in requests.values()
    )
    note = (
        "cache read observed on at least one call"
        if cache_observed
        else "cache hit not observed: prefix below the model minimum, outside the "
        "TTL, or invalidated before the second call"
    )
    return {
        "stable_prefix_id": stable_prefix_id,
        "prefix_chars": len(prefix),
        "requests": requests,
        "cache_observed": cache_observed,
        "note": note,
        "events": events,
    }
