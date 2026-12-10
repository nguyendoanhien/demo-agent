import time

from core.claude import new_client, request_id_of
from core.config import load_release
from core.usage import UsageRecord
from demos.prompting import build_prompt, load_input

LONG_CONTEXT_REPEAT = 40


def long_context_text(seed: str) -> str:
    return "\n".join(f"Log sample {index + 1}: {seed}" for index in range(LONG_CONTEXT_REPEAT))


def summarize_response(response: object, model: str, elapsed_ms: float) -> dict:
    usage = UsageRecord.from_response(response, model, elapsed_ms)
    return {
        "content_block_types": [block.type for block in response.content],
        "stop_reason": response.stop_reason,
        "request_id": request_id_of(response),
        "usage": usage.__dict__,
    }


async def run_fundamentals(client=None, input_id: str = "t-2048") -> dict:
    release = load_release("baseline")
    ticket = load_input(input_id)
    prompt = build_prompt(release.prompt_version, ticket, ticket["user_id"])
    client = client or new_client()

    short_context = prompt["user"]
    long_context = f"{short_context}\n{long_context_text(ticket['body'])}"

    short_count = await client.messages.count_tokens(
        model=release.model,
        system=prompt["system"],
        messages=[{"role": "user", "content": short_context}],
    )
    long_count = await client.messages.count_tokens(
        model=release.model,
        system=prompt["system"],
        messages=[{"role": "user", "content": long_context}],
    )

    effort_comparison = {}
    events = [
        {
            "kind": "count_tokens",
            "label": "short_context",
            "input_tokens": short_count.input_tokens,
        },
        {
            "kind": "count_tokens",
            "label": "long_context",
            "input_tokens": long_count.input_tokens,
        },
    ]
    for effort in ("low", "high"):
        started = time.perf_counter()
        response = await client.messages.create(
            model=release.model,
            max_tokens=release.max_tokens,
            system=prompt["system"],
            messages=[{"role": "user", "content": short_context}],
            output_config={"effort": effort},
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        comparison = {
            **summarize_response(response, release.model, elapsed_ms),
            "effort": effort,
            "elapsed_ms": round(elapsed_ms, 1),
        }
        effort_comparison[effort] = comparison
        events.append(
            {
                "kind": "request_started",
                "model": release.model,
                "effort": effort,
            }
        )
        events.append(
            {
                "kind": "response_completed",
                "effort": effort,
                "request_id": comparison["request_id"],
                "stop_reason": comparison["stop_reason"],
                "content_block_types": comparison["content_block_types"],
                "usage": comparison["usage"],
            }
        )

    return {
        "model": release.model,
        "input_id": input_id,
        "short_context_tokens": short_count.input_tokens,
        "long_context_tokens": long_count.input_tokens,
        "response": effort_comparison["low"],
        "effort_comparison": effort_comparison,
        "events": events,
    }
