import pytest
from fastapi.testclient import TestClient

from core.config import load_release
from demos import releases
from main import app


def isolate_paths(monkeypatch, tmp_path):
    monkeypatch.setattr(releases, "POINTER_FILE", tmp_path / "pointer.json")
    monkeypatch.setattr(releases, "GATE_FILE", tmp_path / "gate.json")


def test_promote_then_rollback_restores_the_previous_pin(monkeypatch, tmp_path):
    isolate_paths(monkeypatch, tmp_path)
    baseline_before = load_release("baseline")

    promoted = releases.promote_release("candidate")
    assert promoted["active"] == "candidate"
    assert releases.get_release_comparison()["active_release"] == "candidate"

    rolled_back = releases.rollback_release()
    assert rolled_back["active"] == "baseline"
    assert load_release("baseline") == baseline_before


def test_unknown_release_name_is_rejected(monkeypatch, tmp_path):
    isolate_paths(monkeypatch, tmp_path)

    with pytest.raises(ValueError):
        releases.promote_release("../../etc/passwd")


def test_comparison_exposes_pins_and_an_unrun_gate(monkeypatch, tmp_path):
    isolate_paths(monkeypatch, tmp_path)

    comparison = releases.get_release_comparison()

    assert comparison["baseline"]["model"] == "claude-opus-5-5"
    assert comparison["candidate"]["prompt_version"] == "support_v2"
    assert comparison["gate_status"]["status"] == "not_run"
    assert comparison["active_release"] == "baseline"


def test_rollback_on_a_fresh_pointer_keeps_the_baseline(monkeypatch, tmp_path):
    isolate_paths(monkeypatch, tmp_path)

    result = releases.rollback_release()

    assert result["active"] == "baseline"
    assert result["audit_event"] == "release_unchanged"


def test_promote_endpoint_refuses_without_a_passing_gate(monkeypatch, tmp_path):
    isolate_paths(monkeypatch, tmp_path)
    client = TestClient(app)

    blocked = client.post("/api/releases/promote", json={"release": "candidate"})
    assert blocked.status_code == 409

    releases.write_gate_status(
        {"decision": "promote", "candidate_release": "candidate"}
    )
    allowed = client.post("/api/releases/promote", json={"release": "candidate"})

    assert allowed.status_code == 200
    assert releases.get_active_release() == "candidate"


def test_default_pricing_is_not_loaded_from_the_example(monkeypatch, tmp_path):
    from core.config import load_pricing

    assert load_pricing("file-that-does-not-exist.json") is None
