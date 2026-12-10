import re

from fastapi.testclient import TestClient

from main import app

KEBAB_CASE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")

EXPECTED_TOPIC_CODES = {
    "2.2",
    "2.6",
    "3.1",
    "4.1",
    "5.1",
    "5.2",
    "5.3",
    "5.4",
    "6.1",
    "6.2",
    "7.1",
    "7.2",
    "7.3",
    "7.4",
}

EXPECTED_CHAPTERS = {
    "Prompt and Context Engineering",
    "Model Selection and Optimization",
    "Security and Safety",
    "Claude Code",
    "Applications and Systems",
    "Eval and Debugging",
}

EXPECTED_CAPABILITIES = {
    "context_compaction",
    "prompt_caching",
    "security_hooks",
    "model_routing",
    "token_cost_monitoring",
    "trace_analysis",
    "regression_evals",
}


def test_catalog_has_fourteen_unique_kebab_ids():
    from core.scenarios import SCENARIOS

    ids = [scenario["id"] for scenario in SCENARIOS]

    assert len(SCENARIOS) == 14
    assert len(set(ids)) == 14
    assert all(KEBAB_CASE.match(identifier) for identifier in ids)


def test_catalog_covers_every_topic_code_once():
    from core.scenarios import SCENARIOS

    topics = [scenario["topic"] for scenario in SCENARIOS]

    assert sorted(topics) == sorted(EXPECTED_TOPIC_CODES)


def test_catalog_uses_the_six_domain_chapters():
    from core.scenarios import SCENARIOS

    assert {scenario["chapter"] for scenario in SCENARIOS} == EXPECTED_CHAPTERS


def test_catalog_covers_all_seven_capabilities():
    from core.scenarios import SCENARIOS

    assert {scenario["capability"] for scenario in SCENARIOS} == EXPECTED_CAPABILITIES


def test_catalog_entries_have_the_contract_fields():
    from core.scenarios import SCENARIOS

    for scenario in SCENARIOS:
        assert set(scenario) == {
            "id",
            "topic",
            "title",
            "chapter",
            "capability",
            "estimated_live_seconds",
            "estimated_api_calls",
        }
        assert isinstance(scenario["title"], str) and scenario["title"]
        assert isinstance(scenario["estimated_live_seconds"], int)
        assert scenario["estimated_live_seconds"] > 0
        assert isinstance(scenario["estimated_api_calls"], int)
        assert scenario["estimated_api_calls"] >= 0


def test_health_reports_configuration_without_credentials():
    client = TestClient(app)

    response = client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert isinstance(payload["claude_configured"], bool)
    assert isinstance(payload["claude_code_available"], bool)
    assert isinstance(payload["default_model"], str) and payload["default_model"]
    serialized = response.text.lower()
    assert "sk-ant" not in serialized
    assert "api_key" not in serialized


def test_scenarios_endpoint_matches_catalog():
    from core.scenarios import SCENARIOS

    client = TestClient(app)

    response = client.get("/api/scenarios")

    assert response.status_code == 200
    assert response.json() == SCENARIOS


def test_run_endpoint_executes_a_code_check_scenario():
    client = TestClient(app)

    response = client.post("/api/scenarios/secrets-boundary/runs", json={})

    assert response.status_code == 200
    payload = response.json()
    assert payload["state"] == "succeeded"
    assert payload["evidence_origin"] == "code_check"
    assert payload["result"] is not None

    stored = client.get(f"/api/runs/{payload['run_id']}")
    assert stored.status_code == 200
    assert stored.json()["run_id"] == payload["run_id"]


def test_run_endpoint_rejects_unknown_scenario():
    client = TestClient(app)

    response = client.post("/api/scenarios/does-not-exist/runs", json={})

    assert response.status_code == 404
