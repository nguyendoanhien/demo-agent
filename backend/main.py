import json
import shutil
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict

from core.claude import credentials_configured
from core.config import load_release
from core.runner import RUN_STORE, RUNNERS, execute_scenario, load_archived_run
from core.scenarios import SCENARIO_IDS, SCENARIOS
from core.runner import list_archived_runs
from demos.releases import (
    gate_allows_promotion,
    get_release_comparison,
    promote_release,
    rollback_release,
)
from demos.streaming import stream_events

DEMO_INPUT_ID = "t-2048"

app = FastAPI(title="Production AI Agent Workspace")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3002",
        "http://127.0.0.1:3002",
    ],
    allow_origin_regex=r"http://192\.168\.\d{1,3}\.\d{1,3}:3002",
    allow_methods=["*"],
    allow_headers=["*"],
)


class RunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    release: Literal["baseline", "candidate"] = "baseline"


class PromoteRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    release: Literal["baseline", "candidate"]


@app.get("/api/releases")
def releases() -> dict:
    return get_release_comparison()


@app.post("/api/releases/promote")
def promote(request: PromoteRequest) -> dict:
    if not gate_allows_promotion():
        raise HTTPException(
            status_code=409, detail="Promotion blocked: no passing gate on record"
        )
    return promote_release(request.release)


@app.post("/api/releases/rollback")
def rollback() -> dict:
    return rollback_release()


@app.get("/api/health")
def health() -> dict[str, object]:
    return {
        "claude_configured": credentials_configured(),
        "claude_code_available": shutil.which("claude") is not None,
        "default_model": load_release("baseline").model,
    }


@app.get("/api/scenarios")
def scenarios() -> list[dict[str, object]]:
    return SCENARIOS


@app.post("/api/scenarios/streaming/stream")
async def streaming_scenario(request: RunRequest) -> StreamingResponse:
    async def event_source():
        async for item in stream_events(
            {"release": request.release, "input_id": DEMO_INPUT_ID}
        ):
            yield f"data: {json.dumps(item)}\n\n"

    return StreamingResponse(event_source(), media_type="text/event-stream")


@app.post("/api/scenarios/{scenario_id}/runs")
async def run_scenario(scenario_id: str, request: RunRequest) -> dict[str, object]:
    if scenario_id not in SCENARIO_IDS:
        raise HTTPException(status_code=404, detail="Unknown scenario")
    if scenario_id not in RUNNERS:
        raise HTTPException(
            status_code=501, detail="No runner registered for this scenario"
        )
    load_release(request.release)
    run = await execute_scenario(scenario_id, request.release)
    return run.public()


@app.get("/api/runs")
def archived_runs() -> list[dict]:
    return list_archived_runs()


@app.get("/api/runs/{run_id}")
def get_run(run_id: str) -> dict[str, object]:
    run = RUN_STORE.get(run_id)
    if run is not None:
        return run.public()
    try:
        return load_archived_run(run_id)
    except (KeyError, OSError, json.JSONDecodeError) as error:
        raise HTTPException(status_code=404, detail="Unknown run") from error
