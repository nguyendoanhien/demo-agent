import json
import os
import subprocess
import sys
from pathlib import Path

DEMO_ROOT = Path(__file__).resolve().parents[2]
GUARD = DEMO_ROOT / "hooks" / "guard.py"
SETTINGS = DEMO_ROOT / ".claude" / "settings.json"


def run_guard(payload: dict | str, project_root: Path) -> subprocess.CompletedProcess:
    stdin = payload if isinstance(payload, str) else json.dumps(payload)
    environment = {**os.environ, "CLAUDE_PROJECT_DIR": str(project_root)}
    return subprocess.run(
        [sys.executable, str(GUARD)],
        input=stdin,
        text=True,
        capture_output=True,
        env=environment,
        timeout=30,
    )


def test_protected_env_write_is_blocked_with_exit_2(tmp_path):
    result = run_guard(
        {"tool_name": "Write", "tool_input": {"file_path": ".env", "content": "x"}},
        tmp_path,
    )

    assert result.returncode == 2
    assert ".env" in result.stderr


def test_normal_write_is_allowed_with_exit_0(tmp_path):
    result = run_guard(
        {
            "tool_name": "Write",
            "tool_input": {"file_path": "notes.txt", "content": "hello"},
        },
        tmp_path,
    )

    assert result.returncode == 0


def test_destructive_bash_command_is_blocked_with_exit_2(tmp_path):
    result = run_guard(
        {"tool_name": "Bash", "tool_input": {"command": "rm -rf build/"}},
        tmp_path,
    )

    assert result.returncode == 2
    assert "rm" in result.stderr.lower() or "destructive" in result.stderr.lower()


def test_read_only_bash_command_is_allowed(tmp_path):
    result = run_guard(
        {"tool_name": "Bash", "tool_input": {"command": "git status"}},
        tmp_path,
    )

    assert result.returncode == 0


def test_malformed_hook_input_exits_1_and_does_not_block(tmp_path):
    result = run_guard("not valid json", tmp_path)

    assert result.returncode == 1
    assert result.stderr


def test_settings_register_the_guard_with_project_dir():
    settings = json.loads(SETTINGS.read_text())

    entries = settings["hooks"]["PreToolUse"]
    matchers = {entry["matcher"] for entry in entries}
    assert {"Edit|Write|MultiEdit|NotebookEdit", "Bash"} <= matchers
    command = entries[0]["hooks"][0]["command"]
    assert "${CLAUDE_PROJECT_DIR}" in command

    resolved = command.replace("${CLAUDE_PROJECT_DIR}", str(DEMO_ROOT))
    script = resolved.split(" ", 1)[1].strip('"')
    assert Path(script).is_file()


def test_env_example_is_editable_and_env_variants_are_blocked(tmp_path):
    example = run_guard(
        {"tool_name": "Write", "tool_input": {"file_path": ".env.example"}},
        tmp_path,
    )
    local = run_guard(
        {"tool_name": "Write", "tool_input": {"file_path": ".env.local"}},
        tmp_path,
    )

    assert example.returncode == 0
    assert local.returncode == 2


def test_separate_recursive_and_force_flags_are_blocked(tmp_path):
    separate = run_guard(
        {"tool_name": "Bash", "tool_input": {"command": "rm -r -f build/"}},
        tmp_path,
    )
    long_options = run_guard(
        {
            "tool_name": "Bash",
            "tool_input": {"command": "rm --recursive --force build/"},
        },
        tmp_path,
    )

    assert separate.returncode == 2
    assert long_options.returncode == 2


def test_force_push_refspec_and_nested_shell_are_blocked(tmp_path):
    refspec = run_guard(
        {"tool_name": "Bash", "tool_input": {"command": "git push origin +main"}},
        tmp_path,
    )
    nested = run_guard(
        {
            "tool_name": "Bash",
            "tool_input": {"command": 'bash -c "rm -rf build/"'},
        },
        tmp_path,
    )

    assert refspec.returncode == 2
    assert nested.returncode == 2
