from core.tracing import RunEvidence


def test_run_evidence_redacts_secrets_before_serialization():
    evidence = RunEvidence(
        run_id="run-1",
        scenario_id="prompt-v2",
        started_at="2026-12-09T00:00:00Z",
        prompt_version="support_v1",
        model="claude-opus-5-5",
    )
    evidence.events.append({"note": "sk-ant-api03-abcdefghijklmnop"})
    evidence.responses.append({"text": "email dev@example.com"})

    serialized = str(evidence.to_dict())

    assert "sk-ant" not in serialized
    assert "dev@example.com" not in serialized


def test_run_evidence_exposes_the_contract_fields():
    evidence = RunEvidence(
        run_id="run-1",
        scenario_id="prompt-v2",
        started_at="2026-12-09T00:00:00Z",
        prompt_version="support_v1",
        model="claude-opus-5-5",
    )

    assert set(evidence.to_dict()) == {
        "run_id",
        "scenario_id",
        "started_at",
        "prompt_version",
        "model",
        "events",
        "responses",
        "usage",
        "outcome",
    }
    assert "result" not in evidence.to_dict()
