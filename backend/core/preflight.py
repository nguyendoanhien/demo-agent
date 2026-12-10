import json
import platform
import shutil

from core.claude import credentials_configured
from core.config import PROJECT_ROOT, load_release
from core.scenarios import SCENARIOS

SETTINGS_FILE = PROJECT_ROOT / ".claude" / "settings.json"
FRONTEND_BUILD = PROJECT_ROOT / "frontend" / ".next"


def preflight() -> dict:
    settings = {}
    if SETTINGS_FILE.is_file():
        settings = json.loads(SETTINGS_FILE.read_text())
    pre_tool_use = settings.get("hooks", {}).get("PreToolUse", [])

    return {
        "python": platform.python_version(),
        "claude_configured": credentials_configured(),
        "claude_cli": shutil.which("claude"),
        "default_model": load_release("baseline").model,
        "model_availability": "checked only by a live run",
        "frontend_build": FRONTEND_BUILD.is_dir(),
        "hooks_registered": bool(pre_tool_use),
        "hook_matchers": [
            entry.get("matcher") for entry in pre_tool_use
        ],
        "scenarios": len(SCENARIOS),
        "estimated_total_calls": sum(
            scenario["estimated_api_calls"] for scenario in SCENARIOS
        ),
        "secrets_in_preflight": False,
    }
