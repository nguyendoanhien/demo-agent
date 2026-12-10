import json
import re
import shutil
import subprocess

from core.config import PROJECT_ROOT, load_cli_settings
from core.redaction import redact
from core.tracing import utc_now_iso

CLI_NAME = "claude"
CLI_TIMEOUT_SECONDS = 600
READ_ONLY_TOOLS = "Read,Grep,Glob,Skill"
SESSION_ID_PATTERN = re.compile(r"^[A-Za-z0-9-]{8,128}$")
SKILL_FILE = PROJECT_ROOT / ".claude" / "skills" / "inspect-production-run" / "SKILL.md"
SETTINGS_FILE = PROJECT_ROOT / ".claude" / "settings.json"

PROMPTS = {
    "inspect-run": (
        "Use the inspect-production-run skill to inspect the latest recorded run "
        "evidence. Report request ids, stop reasons, token usage and cost. Do not "
        "edit any file."
    )
}


def build_command(
    prompt_id: str, resume_session_id: str | None = None
) -> list[str]:
    prompt = PROMPTS.get(prompt_id)
    if prompt is None:
        raise ValueError(f"Unknown prompt id: {prompt_id!r}")

    settings = load_cli_settings()
    command = [
        CLI_NAME,
        "-p",
        prompt,
        "--output-format",
        "json",
        "--permission-mode",
        "dontAsk",
        "--allowedTools",
        READ_ONLY_TOOLS,
        "--model",
        settings.get("cli_model", "opus"),
    ]
    if resume_session_id is not None:
        if not SESSION_ID_PATTERN.fullmatch(resume_session_id):
            raise ValueError(f"Invalid session id: {resume_session_id!r}")
        command.extend(["--resume", resume_session_id])
    return command


def discovery_report() -> dict:
    return {
        "skill_file": str(SKILL_FILE),
        "skill_discovered": SKILL_FILE.is_file(),
        "settings_file": str(SETTINGS_FILE),
        "settings_present": SETTINGS_FILE.is_file(),
        "permission_mode": "dontAsk",
        "allowed_tools": READ_ONLY_TOOLS.split(","),
        "bare_used": False,
    }


def run_claude_code_inspection(
    prompt_id: str,
    resume_session_id: str | None = None,
    runner=None,
) -> dict:
    command = build_command(prompt_id, resume_session_id)
    settings = load_cli_settings()

    if shutil.which(CLI_NAME) is None:
        return {
            "available": False,
            "ok": False,
            "detail": "claude CLI not found on PATH; no output is fabricated.",
            "events": [{"kind": "cli_unavailable", "detail": "claude not on PATH"}],
        }

    runner = runner or subprocess.run
    try:
        completed = runner(
            command,
            cwd=str(PROJECT_ROOT),
            capture_output=True,
            text=True,
            stdin=subprocess.DEVNULL,
            timeout=CLI_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return {
            "available": True,
            "ok": False,
            "detail": f"claude CLI timed out after {CLI_TIMEOUT_SECONDS}s",
            "events": [
                {"kind": "cli_timeout", "seconds": CLI_TIMEOUT_SECONDS}
            ],
        }

    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {
            "available": True,
            "ok": False,
            "exit_code": completed.returncode,
            "detail": "claude CLI did not return JSON",
            "stderr_tail": redact(completed.stderr[-2000:]),
            "events": [
                {"kind": "cli_error", "exit_code": completed.returncode}
            ],
        }

    return {
        "available": True,
        "ok": completed.returncode == 0 and not payload.get("is_error", False),
        "prompt_id": prompt_id,
        "model": settings.get("cli_model", "opus"),
        "session_id": payload.get("session_id"),
        "result": payload.get("result"),
        "usage": payload.get("usage"),
        "total_cost_usd": payload.get("total_cost_usd"),
        "duration_ms": payload.get("duration_ms"),
        "num_turns": payload.get("num_turns"),
        "subtype": payload.get("subtype"),
        "exit_code": completed.returncode,
        "measured_at": utc_now_iso(),
        "discovery": discovery_report(),
        "events": [
            {
                "kind": "cli_run",
                "session_id": payload.get("session_id"),
                "subtype": payload.get("subtype"),
                "num_turns": payload.get("num_turns"),
                "usage": payload.get("usage"),
                "total_cost_usd": payload.get("total_cost_usd"),
                "duration_ms": payload.get("duration_ms"),
            }
        ],
    }
