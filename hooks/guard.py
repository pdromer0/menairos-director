"""PreToolUse hook of the Menairos director: reads the event on stdin, prints a decision.

Only the standard library. Any failure denies the call (fail closed).
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from guardlib import messages as m  # noqa: E402
from guardlib.analyze import analyze_script  # noqa: E402
from guardlib.context import Context  # noqa: E402
from guardlib.messages import ALLOW, Decision, deny  # noqa: E402
from guardlib.rules import edit_rule  # noqa: E402
from guardlib.sheet import sheet_rule  # noqa: E402

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
SHELL_TOOLS = {"Bash", "Monitor"}
EDIT_TOOLS = {"Edit": "file_path", "Write": "file_path", "NotebookEdit": "notebook_path"}


def build_context(event: dict, plugin_root: Path = PLUGIN_ROOT) -> Context:
    cwd_text = event.get("cwd") or os.getcwd()
    env = {"HOME": os.path.expanduser("~"), "CLAUDE_PLUGIN_ROOT": str(plugin_root)}
    project = os.environ.get("CLAUDE_PROJECT_DIR") or cwd_text
    env["CLAUDE_PROJECT_DIR"] = project
    return Context(
        cwd=Path(cwd_text),
        plugin_root=plugin_root,
        env=env,
        permission_mode=str(event.get("permission_mode") or "default"),
        agent_type=str(event.get("agent_type") or ""),
    )


def decide(event: dict, ctx: Context | None = None) -> Decision | None:
    if not isinstance(event, dict):
        return deny(m.INTERNAL_ERROR)
    ctx = ctx or build_context(event)
    tool = event.get("tool_name")
    tool_input = event.get("tool_input")
    if not isinstance(tool, str):
        return deny(m.INTERNAL_ERROR)
    if not isinstance(tool_input, dict):
        tool_input = {}
    if tool in SHELL_TOOLS:
        command = tool_input.get("command")
        if command is None and tool == "Monitor":
            return None
        if not isinstance(command, str):
            return deny(m.INTERNAL_ERROR)
        return sheet_rule(command, ctx) or analyze_script(command, ctx)
    if tool in EDIT_TOOLS:
        path = tool_input.get(EDIT_TOOLS[tool])
        if not isinstance(path, str) or not path:
            return deny(m.INTERNAL_ERROR)
        return edit_rule(path, ctx)
    if tool.startswith("mcp__") and "github" in tool.lower():
        return deny(m.MCP_GITHUB)
    return None


def render(decision: Decision | None) -> str:
    if decision is None:
        return ""
    text = decision.text()
    output: dict = {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision.kind,
            "permissionDecisionReason": text,
        }
    }
    if decision.kind != ALLOW:  # an allowed record of the sheet must leave no trace
        output["systemMessage"] = text
    return json.dumps(output, ensure_ascii=False)


def main() -> int:
    try:
        event = json.loads(sys.stdin.read())
        decision = decide(event)
    except Exception as error:  # noqa: BLE001 - any failure must deny
        decision = deny(f"{m.INTERNAL_ERROR} ({type(error).__name__})")
    output = render(decision)
    if output:
        print(output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
