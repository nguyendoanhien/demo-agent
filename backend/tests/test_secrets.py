from demos import secrets


def test_repository_scan_finds_a_committed_key(tmp_path):
    (tmp_path / "leaked.py").write_text('KEY = "sk-ant-api03-abcdefghijklmnop"\n')

    findings = secrets.scan_for_secret_patterns(tmp_path)

    assert findings == ["leaked.py"]


def test_clean_directory_has_no_findings(tmp_path):
    (tmp_path / "clean.py").write_text("print('no secrets here')\n")

    assert secrets.scan_for_secret_patterns(tmp_path) == []


def test_credential_report_lists_sources_not_values(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-api03-abcdefghijkl")

    report = secrets.credential_report()

    assert report["claude_configured"] is True
    assert "ANTHROPIC_API_KEY" in report["credential_sources"]
    assert report["secret_value_in_report"] is False
    assert report["credential_user"] == "backend client construction"
    serialized = str(report)
    assert "abcdefghijkl" not in serialized


def test_scenario_reports_scan_and_boundary_without_calling_claude(tmp_path):
    result = secrets.run_secrets_scenario(root=tmp_path)

    assert result["scan_findings"] == []
    assert result["credential_report"]["secret_value_in_report"] is False
