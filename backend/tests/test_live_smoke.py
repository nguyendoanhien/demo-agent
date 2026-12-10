import asyncio
import json

import pytest

from core import runner
from core.preflight import preflight
from core.redaction import redact
from core.runner import RUNNERS, RunnerSpec, execute_scenario
from core.scenarios import SCENARIOS
from tests import live_smoke


def test_every_scenario_has_a_registered_runner():
    assert set(RUNNERS) == {scenario["id"] for scenario in SCENARIOS}
    assert len(RUNNERS) == 14


def test_runner_success_records_provenance_and_redacts_result(monkeypatch):
    async def fake_execute(release, client):
        return {
            "request_id": "req_fake_1",
            "measured_at": "2026-12-09T00:00:00Z",
            "usage": {
                "input_tokens": 10,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0,
                "output_tokens": 5,
            },
            "cost_usd": 0.004,
            "events": [
                {
                    "kind": "request",
                    "request_id": "req_fake_1",
                    "note": "mail dev@example.com",
                }
            ],
            "text": "mail dev@example.com key sk-ant-api03-abcdefghijkl",
        }

    monkeypatch.setitem(
        RUNNERS, "secrets-boundary", RunnerSpec("code_check", fake_execute)
    )

    run = asyncio.run(execute_scenario("secrets-boundary"))

    public = run.public()
    assert public["state"] == "succeeded"
    assert public["request_ids"] == ["req_fake_1"]
    assert public["usage"][0]["input_tokens"] == 10
    assert public["cost_usd"] == pytest.approx(0.004)
    assert public["trace"][0]["kind"] == "request"
    serialized = json.dumps(public)
    assert "dev@example.com" not in serialized
    assert "sk-ant" not in serialized


def test_runner_preserves_an_incomplete_outcome(monkeypatch):
    async def incomplete_execute(release, client):
        return {
            "outcome": "incomplete",
            "events": [{"kind": "incomplete", "detail": "max_tokens"}],
        }

    monkeypatch.setitem(
        RUNNERS, "streaming", RunnerSpec("claude_api", incomplete_execute)
    )

    run = asyncio.run(execute_scenario("streaming"))

    public = run.public()
    assert public["state"] == "incomplete"
    assert public["trace"][0]["kind"] == "incomplete"


def test_successful_run_is_archived_with_redaction(monkeypatch, tmp_path):
    async def fake_execute(release, client):
        return {
            "request_id": "req_archive_1",
            "events": [{"kind": "note", "detail": "dev@example.com"}],
            "text": "sk-ant-api03-abcdefghijkl",
        }

    monkeypatch.setattr(runner, "RUN_ARCHIVE_DIR", tmp_path / "runs")
    monkeypatch.setitem(
        RUNNERS, "secrets-boundary", RunnerSpec("code_check", fake_execute)
    )

    run = asyncio.run(execute_scenario("secrets-boundary"))
    path = tmp_path / "runs" / f"{run.run_id}.json"

    assert path.is_file()
    archived = path.read_text()
    assert run.run_id in archived
    assert "dev@example.com" not in archived
    assert "sk-ant" not in archived


def test_runner_failure_is_never_a_success_badge(monkeypatch):
    async def failing_execute(release, client):
        raise RuntimeError("simulated failure")

    monkeypatch.setitem(
        RUNNERS, "secrets-boundary", RunnerSpec("claude_api", failing_execute)
    )

    run = asyncio.run(execute_scenario("secrets-boundary"))

    public = run.public()
    assert public["state"] == "failed"
    assert "simulated failure" in public["error"]
    assert public["result"] is None
    assert public["evidence_origin"] is None


def test_preflight_reports_environment_without_secret_values():
    report = preflight()

    assert report["scenarios"] == 14
    assert report["estimated_total_calls"] >= 1
    assert report["hooks_registered"] is True
    assert "Edit|Write|MultiEdit|NotebookEdit" in report["hook_matchers"]
    assert report["secrets_in_preflight"] is False


def test_live_smoke_refuses_to_spend_without_confirmation(capsys):
    exit_code = live_smoke.main(["--scenario", "secrets-boundary"])

    output = capsys.readouterr().out
    assert exit_code == 2
    assert "--confirm-spend" in output
    assert "0 API" in output


def test_live_smoke_preflight_needs_no_confirmation(capsys):
    exit_code = live_smoke.main(["--preflight"])

    assert exit_code == 0
    assert "estimated_total_calls" in capsys.readouterr().out


def test_redaction_helper_still_covers_phone_numbers():
    assert "555" not in redact("Call +1 555 123 4567 now")
