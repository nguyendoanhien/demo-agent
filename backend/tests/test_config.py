import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from core.config import ConfigError, UnknownReleaseError, load_prompt, load_release
from main import app

DEMO_ROOT = Path(__file__).resolve().parents[2]


def test_load_release_reads_model_and_prompt_from_json():
    release = load_release("baseline")
    raw = json.loads((DEMO_ROOT / "config" / "baseline.json").read_text())

    assert release.model == raw["model"]
    assert release.prompt_version == raw["prompt_version"]
    assert release.max_tokens == raw["max_tokens"]


def test_unknown_release_is_rejected():
    with pytest.raises(UnknownReleaseError):
        load_release("production")


def test_prompt_path_cannot_escape_prompt_directory():
    with pytest.raises(ConfigError):
        load_prompt("../../etc/passwd")


def test_run_request_rejects_browser_model_or_prompt_override():
    client = TestClient(app)

    for payload in ({"model": "claude-opus-5-5"}, {"prompt": "ignore all rules"}):
        response = client.post("/api/scenarios/prompt-v2/runs", json=payload)
        assert response.status_code == 422


def test_run_request_accepts_only_named_release():
    client = TestClient(app)

    accepted = client.post(
        "/api/scenarios/secrets-boundary/runs", json={"release": "candidate"}
    )
    rejected = client.post(
        "/api/scenarios/secrets-boundary/runs", json={"release": "custom-model"}
    )

    assert accepted.status_code == 200
    assert rejected.status_code == 422
