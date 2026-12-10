#!/usr/bin/env python3

import json
import re
import shlex
import sys
from pathlib import Path

WRITE_TOOL_NAMES = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
PROTECTED_FILE_NAMES = {"id_rsa", "id_ed25519"}
PROTECTED_SUFFIXES = (".pem", ".key")
ENV_TEMPLATE_NAMES = {".env.example", ".env.sample", ".env.template"}
DANGEROUS_PATTERNS = (
    re.compile(r"--no-preserve-root", re.IGNORECASE),
    re.compile(r"\bdrop\s+(table|database)\b", re.IGNORECASE),
    re.compile(r"\btruncate\s+table\b", re.IGNORECASE),
    re.compile(r"\bmkfs(\.|\s)", re.IGNORECASE),
    re.compile(r"\bdd\s+if=", re.IGNORECASE),
)
SHELL_NAMES = {"bash", "sh", "zsh"}


def deny(reason: str) -> None:
    print(f"guard: {reason}", file=sys.stderr)
    sys.exit(2)


def is_protected_path(raw_path: str) -> bool:
    parts = Path(raw_path).parts
    if not parts:
        return False
    name = parts[-1]
    lowered = [part.lower() for part in parts]
    if name == ".env":
        return True
    if name.startswith(".env.") and name not in ENV_TEMPLATE_NAMES:
        return True
    if name in PROTECTED_FILE_NAMES or name.endswith(PROTECTED_SUFFIXES):
        return True
    if ".ssh" in lowered or "secrets" in lowered:
        return True
    return False


def split_command(command: str) -> list[str]:
    try:
        return shlex.split(command, posix=True)
    except ValueError:
        return command.split()


def is_recursive_force_remove(tokens: list[str]) -> bool:
    for index, token in enumerate(tokens):
        if Path(token).name != "rm":
            continue
        recursive = False
        force = False
        for flag in tokens[index + 1 :]:
            if not flag.startswith("-"):
                continue
            if flag in ("--recursive", "-R"):
                recursive = True
                continue
            if flag == "--force":
                force = True
                continue
            if flag.startswith("--"):
                continue
            if "r" in flag or "R" in flag:
                recursive = True
            if "f" in flag:
                force = True
        if recursive and force:
            return True
    return False


def is_force_push(tokens: list[str]) -> bool:
    for index, token in enumerate(tokens):
        if Path(token).name != "git":
            continue
        rest = tokens[index + 1 :]
        if not rest or rest[0] != "push":
            continue
        for argument in rest[1:]:
            if argument == "-f" or argument.startswith("--force"):
                return True
            if argument.startswith("+") and len(argument) > 1:
                return True
    return False


def is_destructive(command: str, depth: int = 0) -> bool:
    if depth > 2:
        return False
    if any(pattern.search(command) for pattern in DANGEROUS_PATTERNS):
        return True

    tokens = split_command(command)
    if is_recursive_force_remove(tokens) or is_force_push(tokens):
        return True

    for index, token in enumerate(tokens):
        if Path(token).name not in SHELL_NAMES:
            continue
        if index + 2 >= len(tokens):
            continue
        flag = tokens[index + 1]
        if flag.startswith("-") and "c" in flag:
            if is_destructive(tokens[index + 2], depth + 1):
                return True
    return False


def main() -> int:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as error:
        print(f"guard: invalid hook input: {error}", file=sys.stderr)
        return 1

    tool_name = payload.get("tool_name", "")
    tool_input = payload.get("tool_input") or {}

    if tool_name in WRITE_TOOL_NAMES:
        path = (
            tool_input.get("file_path")
            or tool_input.get("notebook_path")
            or tool_input.get("path")
            or ""
        )
        if isinstance(path, str) and is_protected_path(path):
            deny(f"refusing to write protected credential path: {path}")

    if tool_name == "Bash":
        command = tool_input.get("command") or ""
        if isinstance(command, str) and is_destructive(command):
            deny(f"refusing destructive command: {command}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
