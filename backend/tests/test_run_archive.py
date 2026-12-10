import json

import pytest
from fastapi import HTTPException

import main
from core import runner


def write_run(directory, run_id: str, measured_at: str, started_at: str) -> None:
    payload = {
        "run_id": run_id,
        "scenario_id": "cost-caching",
        "state": "succeeded",
        "evidence_origin": "claude_api",
        "started_at": started_at,
        "measured_at": measured_at,
    }
    (directory / f"{run_id}.json").write_text(json.dumps(payload))


def test_archived_runs_put_verified_first_then_measured_time(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "RUN_ARCHIVE_DIR", tmp_path)
    verified = tmp_path / "verified.json"
    verified.write_text(json.dumps(["run-000000000001"]))
    monkeypatch.setattr(runner, "VERIFIED_RUNS_FILE", verified)

    write_run(tmp_path, "run-000000000001", "2026-12-09T00:00:00Z", "2026-12-09T00:00:00Z")
    write_run(tmp_path, "run-000000000002", "2026-12-10T00:00:00Z", "2026-12-10T00:00:00Z")
    write_run(tmp_path, "run-000000000003", "2026-12-08T00:00:00Z", "2026-12-08T00:00:00Z")

    runs = runner.list_archived_runs(limit=3)

    assert [run["run_id"] for run in runs] == [
        "run-000000000001",
        "run-000000000002",
        "run-000000000003",
    ]
    assert runs[0]["verified"] is True
    assert runs[1]["verified"] is False
    assert runs[0]["started_at"] == "2026-12-09T00:00:00Z"


def test_archived_run_can_be_loaded_after_a_restart(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "RUN_ARCHIVE_DIR", tmp_path)
    write_run(tmp_path, "run-000000000001", "2026-12-09T00:00:00Z", "2026-12-09T00:00:00Z")

    payload = runner.load_archived_run("run-000000000001")

    assert payload["scenario_id"] == "cost-caching"


def test_invalid_or_missing_run_id_is_rejected(monkeypatch, tmp_path):
    monkeypatch.setattr(runner, "RUN_ARCHIVE_DIR", tmp_path)

    with pytest.raises(KeyError):
        runner.load_archived_run("../secret")
    with pytest.raises(KeyError):
        runner.load_archived_run("run-000000000002")


def test_get_run_falls_back_to_the_archive(monkeypatch):
    monkeypatch.setattr(main, "RUN_STORE", {})
    monkeypatch.setattr(
        main,
        "load_archived_run",
        lambda run_id: {"run_id": run_id, "scenario_id": "secrets-boundary"},
    )

    result = main.get_run("run-000000000001")

    assert result["scenario_id"] == "secrets-boundary"


def test_get_run_returns_404_for_unknown_archive(monkeypatch):
    monkeypatch.setattr(main, "RUN_STORE", {})

    def missing(run_id: str) -> dict:
        raise KeyError(run_id)

    monkeypatch.setattr(main, "load_archived_run", missing)

    with pytest.raises(HTTPException) as error:
        main.get_run("run-000000000002")

    assert error.value.status_code == 404
