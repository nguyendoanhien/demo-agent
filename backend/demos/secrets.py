import json
import os
import re
from pathlib import Path

from core.claude import credentials_configured
from core.config import PROJECT_ROOT

SECRET_PATTERN = re.compile(r"sk-ant-[A-Za-z0-9_\-]{8,}")
SKIP_DIRECTORIES = {
    ".git",
    ".next",
    ".playwright-mcp",
    ".superpowers",
    ".venv",
    "__pycache__",
    "data",
    "node_modules",
    "tests",
}
CREDENTIAL_ENV_NAMES = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE")


def scan_for_secret_patterns(root: Path) -> list[str]:
    findings = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if SKIP_DIRECTORIES.intersection(path.parts):
            continue
        try:
            text = path.read_text()
        except (UnicodeDecodeError, OSError):
            continue
        if SECRET_PATTERN.search(text):
            findings.append(str(path.relative_to(root)))
    return findings


def credential_report() -> dict:
    report = {
        "claude_configured": credentials_configured(),
        "credential_sources": [
            name for name in CREDENTIAL_ENV_NAMES if os.environ.get(name)
        ],
    }
    serialized = json.dumps(report)
    report["secret_value_in_report"] = any(
        os.environ.get(name) and os.environ[name] in serialized
        for name in CREDENTIAL_ENV_NAMES
    )
    report["credential_user"] = "backend client construction"
    return report


def run_secrets_scenario(root: Path | None = None) -> dict:
    report = credential_report()
    findings = scan_for_secret_patterns(root or PROJECT_ROOT)
    return {
        "credential_report": report,
        "scan_findings": findings,
        "boundary": (
            "The backend client reads the credential from the environment; the "
            "value never enters a prompt, health response or tool result."
        ),
        "events": [
            {
                "kind": "credential_report",
                "configured": report["claude_configured"],
                "sources": report["credential_sources"],
                "secret_value_in_report": report["secret_value_in_report"],
            },
            {
                "kind": "secret_scan",
                "findings": findings,
                "files_scanned": "project files excluding tests/data/venv",
            },
        ],
    }
