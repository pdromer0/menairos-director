"""guard.py as Claude Code runs it: JSON on stdin, a decision on stdout, always exit 0."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import REPO

GUARD = REPO / "hooks" / "guard.py"


def run(payload: str) -> tuple[dict | None, subprocess.CompletedProcess[str]]:
    done = subprocess.run(
        [sys.executable, str(GUARD)],
        input=payload,
        capture_output=True,
        text=True,
        check=False,
        timeout=20,
        # As in a session opened in the event's folder, also when pytest runs inside one.
        env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"},
    )
    out = done.stdout.strip()
    return (json.loads(out) if out else None), done


def event(tool: str, tool_input: dict, cwd: Path, mode: str = "default") -> str:
    return json.dumps(
        {
            "session_id": "prueba",
            "hook_event_name": "PreToolUse",
            "tool_name": tool,
            "tool_input": tool_input,
            "cwd": str(cwd),
            "permission_mode": mode,
        }
    )


def decision_of(result: dict | None) -> str:
    if result is None:
        return "allow"
    return result["hookSpecificOutput"]["permissionDecision"]


@pytest.mark.parametrize(
    ("tool", "tool_input", "expected"),
    [
        ("Bash", {"command": "gh pr merge 3"}, "deny"),
        ("Bash", {"command": "gh pr list"}, "allow"),
        ("Bash", {"command": "menairos spec aprobar"}, "ask"),
        ("Monitor", {"command": "gh pr merge 3", "description": "x"}, "deny"),
        ("Monitor", {"ws": {"url": "wss://ejemplo"}, "description": "x"}, "allow"),
        ("Edit", {"file_path": "{plugin}/hooks/guard.py"}, "deny"),
        ("Write", {"file_path": "{plugin}/hooks/hooks.json"}, "deny"),
        ("Write", {"file_path": "{plugin}/skills/director/SKILL.md"}, "deny"),
        ("Edit", {"file_path": "{plugin}/.claude-plugin/plugin.json"}, "deny"),
        ("Write", {"file_path": ".claude/settings.local.json"}, "deny"),
        ("Write", {"file_path": "~/.claude/settings.json"}, "deny"),
        ("NotebookEdit", {"notebook_path": "{plugin}/x.ipynb"}, "deny"),
        ("Write", {"file_path": ".director/docs/director/acuerdo.md"}, "allow"),
        ("Write", {"file_path": ".director/docs/director/seguimiento.json"}, "allow"),
        ("Edit", {"file_path": "{plugin}/vigilante/vigil/gh.py"}, "deny"),
        ("Edit", {"file_path": "docs/producto.md"}, "allow"),
        ("Edit", {}, "deny"),
        ("Bash", {}, "deny"),
        ("mcp__github__merge_pull_request", {"pull_number": 3}, "deny"),
        ("mcp__plugin_x_GitHub__get_issue", {"issue_number": 3}, "deny"),
        ("mcp__otro__buscar", {"q": "x"}, "allow"),
        ("Read", {"file_path": "{plugin}/hooks/guard.py"}, "allow"),
    ],
)
def test_tools(tmp_path: Path, tool: str, tool_input: dict, expected: str) -> None:
    text = json.dumps(tool_input).replace("{plugin}", str(REPO))
    result, done = run(event(tool, json.loads(text), tmp_path))
    assert done.returncode == 0, done.stderr
    assert decision_of(result) == expected, result


def test_output_shape(tmp_path: Path) -> None:
    result, _ = run(event("Bash", {"command": "git push origin main"}, tmp_path))
    assert result is not None
    specific = result["hookSpecificOutput"]
    assert specific["hookEventName"] == "PreToolUse"
    assert specific["permissionDecision"] == "deny"
    assert specific["permissionDecisionReason"].startswith("Director: ")
    assert "! git push origin main" in specific["permissionDecisionReason"]
    assert result["systemMessage"] == specific["permissionDecisionReason"]


@pytest.mark.parametrize("payload", ["", "no es json", "[]", '{"tool_name": 3}'])
def test_unreadable_input_is_denied(payload: str) -> None:
    result, done = run(payload)
    assert done.returncode == 0
    assert decision_of(result) == "deny"


@pytest.mark.parametrize("mode", ["bypassPermissions", "dontAsk"])
def test_no_dialog_modes_deny_confirmations(tmp_path: Path, mode: str) -> None:
    result, _ = run(event("Bash", {"command": "menairos spec publicar"}, tmp_path, mode))
    assert decision_of(result) == "deny"


def test_deny_holds_in_every_mode(tmp_path: Path) -> None:
    for mode in ("default", "acceptEdits", "auto", "plan", "dontAsk", "bypassPermissions"):
        result, _ = run(event("Bash", {"command": "gh pr merge 1"}, tmp_path, mode))
        assert decision_of(result) == "deny", mode


def test_sheet_record_from_a_fork_leaves_no_trace(tmp_path: Path) -> None:
    record = "menairos-hoja apuntar --pregunta p --opcion a --opcion b --decision 2 --motivo m"
    payload = json.loads(event("Bash", {"command": record}, tmp_path))
    result, done = run(json.dumps({**payload, "agent_type": "fork"}))
    assert done.returncode == 0, done.stderr
    assert result is not None
    assert result["hookSpecificOutput"]["permissionDecision"] == "allow"
    assert "systemMessage" not in result
    assert "--decision" not in json.dumps(result)
    from_main, _ = run(event("Bash", {"command": record}, tmp_path))
    assert decision_of(from_main) == "deny"
    assert "--decision" not in json.dumps(from_main)


def test_tester_comes_from_the_event(tmp_path: Path) -> None:
    (tmp_path / "app.py").write_text("print('hola')\n")
    payload = json.loads(event("Bash", {"command": "cat app.py"}, tmp_path))
    tester, _ = run(json.dumps({**payload, "agent_type": "menairos-director:probador"}))
    assert decision_of(tester) == "deny"
    director, _ = run(json.dumps(payload))
    assert decision_of(director) == "allow"
