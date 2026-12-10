import asyncio
import inspect
import time
from dataclasses import asdict

from core.claude import new_client, request_id_of
from core.config import load_release
from core.tracing import RunEvidence, new_run_evidence, utc_now_iso
from core.usage import UsageRecord
from demos.prompting import build_prompt, load_input


async def _emit(callback, payload: dict) -> None:
    if callback is None:
        return
    result = callback(payload)
    if inspect.isawaitable(result):
        await result


async def stream_support_run(
    request_config: dict, on_event=None, client=None
) -> RunEvidence:
    release = load_release(request_config.get("release", "baseline"))
    ticket = load_input(request_config.get("input_id", "t-2048"))
    max_tokens = request_config.get("max_tokens", release.max_tokens)
    prompt = build_prompt(release.prompt_version, ticket, ticket["user_id"])
    client = client or new_client()

    evidence = new_run_evidence("streaming", release.prompt_version, release.model)
    evidence.add_event(
        "request_started",
        model=release.model,
        prompt_version=release.prompt_version,
        max_tokens=max_tokens,
    )

    started = time.perf_counter()
    try:
        async with client.messages.stream(
            model=release.model,
            max_tokens=max_tokens,
            system=prompt["system"],
            messages=[{"role": "user", "content": prompt["user"]}],
            output_config={"effort": release.effort},
        ) as stream:
            async for event in stream:
                if event.type != "content_block_delta":
                    continue
                if event.delta.type != "text_delta":
                    continue
                payload = {"kind": "text_delta", "text": event.delta.text}
                evidence.add_event("text_delta", text=event.delta.text)
                await _emit(on_event, payload)
            final = await stream.get_final_message()
            request_id = getattr(stream, "request_id", None) or request_id_of(final)
    except Exception as error:
        evidence.outcome = "failed"
        evidence.add_event(
            "stream_error", detail=f"{type(error).__name__}: {error}"
        )
        return evidence

    elapsed_ms = (time.perf_counter() - started) * 1000
    usage = UsageRecord.from_response(final, release.model, elapsed_ms)
    text = next(
        (block.text for block in final.content if block.type == "text"), ""
    )
    evidence.add_event(
        "response_completed",
        request_id=request_id,
        stop_reason=final.stop_reason,
        content_block_types=[block.type for block in final.content],
    )

    if final.stop_reason != "end_turn" or not request_id:
        evidence.outcome = "incomplete"
        evidence.add_event(
            "incomplete",
            detail=(
                f"stop_reason={final.stop_reason}; request_id={request_id}; "
                "history not committed"
            ),
        )
        return evidence

    evidence.record_response(
        origin="claude_api",
        request_id=request_id,
        measured_at=utc_now_iso(),
        model_response={
            "text": text,
            "content_block_types": [block.type for block in final.content],
            "stop_reason": final.stop_reason,
        },
        usage=asdict(usage),
    )
    evidence.outcome = "succeeded"
    return evidence


async def stream_events(request_config: dict):
    queue: asyncio.Queue = asyncio.Queue()

    async def emit(payload: dict) -> None:
        await queue.put(payload)

    async def runner() -> None:
        try:
            evidence = await stream_support_run(request_config, on_event=emit)
            await queue.put(
                {
                    "kind": "run_complete",
                    "outcome": evidence.outcome,
                    "run": evidence.to_dict(),
                }
            )
        except Exception as error:
            await queue.put(
                {"kind": "error", "detail": f"{type(error).__name__}: {error}"}
            )
        finally:
            await queue.put(None)

    task = asyncio.create_task(runner())
    while True:
        item = await queue.get()
        if item is None:
            break
        yield item
    await task
