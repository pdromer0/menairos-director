"""The plugin as Claude Code loads it: manifest, hook config, skill and CI."""

from __future__ import annotations

import ast
import json
import re
import sys

from conftest import REPO, make_context
from guardlib.analyze import analyze_script

SKILL = REPO / "skills" / "director"
REFERENCES = SKILL / "referencias"


def test_manifest() -> None:
    manifest = json.loads((REPO / ".claude-plugin" / "plugin.json").read_text())
    assert manifest["name"] == "menairos-director"
    assert re.fullmatch(r"\d+\.\d+\.\d+", manifest["version"])
    assert manifest["description"]


def test_hook_config() -> None:
    config = json.loads((REPO / "hooks" / "hooks.json").read_text())
    entries = config["hooks"]["PreToolUse"]
    assert len(entries) == 1
    matcher = re.compile(entries[0]["matcher"])
    for tool in ("Bash", "Monitor", "Edit", "Write", "NotebookEdit", "mcp__github__merge"):
        assert matcher.search(tool), tool
    for tool in ("Read", "Grep", "Glob", "WebFetch", "Task"):
        assert not matcher.search(tool), tool
    (hook,) = entries[0]["hooks"]
    assert hook["onFailure"] == "block"
    assert hook["timeout"] <= 10
    assert hook["command"] == "uv"
    assert "${CLAUDE_PLUGIN_ROOT}/hooks/guard.py" in hook["args"]
    assert (REPO / "hooks" / "guard.py").is_file()


def test_hook_uses_only_the_standard_library() -> None:
    for path in (REPO / "hooks").rglob("*.py"):
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                assert top in sys.stdlib_module_names or top == "guardlib", (path, name)


def test_the_watcher_uses_only_the_standard_library() -> None:
    files = list((REPO / "vigilante").rglob("*.py"))
    assert len(files) > 5
    for path in files:
        tree = ast.parse(path.read_text())
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.level == 0:
                names = [node.module or ""]
            else:
                continue
            for name in names:
                top = name.split(".")[0]
                assert top in sys.stdlib_module_names or top == "vigil", (path, name)


def test_the_watcher_only_calls_gh_api_from_one_place() -> None:
    for path in (REPO / "vigilante").rglob("*.py"):
        text = path.read_text()
        if path.name == "gh.py":
            continue
        assert '"gh"' not in text, path
        assert "subprocess" not in text or path.name in ("cli.py", "state.py"), path


def _frontmatter(text: str) -> dict[str, str]:
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert match, "SKILL.md sin frontmatter"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def test_skill_is_short_and_indexes_its_references() -> None:
    text = (SKILL / "SKILL.md").read_text()
    fields = _frontmatter(text)
    assert fields["name"] == "director"
    assert 50 < len(fields["description"]) <= 1024
    assert len(text.splitlines()) < 100
    cited = set(re.findall(r"^\| `([a-z-]+\.md)` \|", text, re.M))
    present = {path.name for path in REFERENCES.glob("*.md")}
    assert present, "sin referencias"
    assert cited == present, (cited, present)


def test_references_cite_only_existing_references() -> None:
    present = {path.name for path in REFERENCES.glob("*.md")}
    own = {
        "acuerdo.md",
        "niveles.md",
        "decisiones.md",
        "siguiente.md",
        "hallazgos.md",
        "hito-N.md",
    }
    for path in REFERENCES.glob("*.md"):
        for name in re.findall(r"`([a-z-]+\.md)`", path.read_text()):
            assert name in present | own, (path.name, name)


def _bash_lines(text: str) -> list[str]:
    lines = []
    for block in re.findall(r"```bash\n(.*?)```", text, re.S):
        for line in block.splitlines():
            line = re.sub(r"\s+#.*$", "", line).strip()
            if line and not line.startswith("#"):
                lines.append(line)
    return lines


def test_the_orders_of_the_skill_pass_the_hook_once_substituted() -> None:
    text = (SKILL / "SKILL.md").read_text().replace("${CLAUDE_PLUGIN_ROOT}", str(REPO))
    lines = _bash_lines(text)
    assert any("vigilante.py" in line for line in lines)
    for line in lines:
        assert analyze_script(line, make_context()) is None, line


def test_every_order_in_the_references_passes_the_hook() -> None:
    lines = [
        line for path in sorted(REFERENCES.glob("*.md")) for line in _bash_lines(path.read_text())
    ]
    assert len(lines) >= 10
    for line in lines:
        assert analyze_script(line, make_context()) is None, line


def test_ci_actions_are_pinned_by_sha() -> None:
    workflows = list((REPO / ".github" / "workflows").glob("*.yml"))
    assert workflows
    for path in workflows:
        for ref in re.findall(r"uses:\s*(\S+)", path.read_text()):
            assert re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", ref), (path.name, ref)


def test_tester_agent_cannot_read_files() -> None:
    text = (REPO / "agents" / "probador.md").read_text()
    fields = _frontmatter(text)
    assert fields["name"] == "probador"
    assert 50 < len(fields["description"]) <= 1024
    tools = {tool.strip() for tool in fields["tools"].split(",")}
    assert "Bash" in tools
    assert not tools & {"Read", "Grep", "Glob", "Edit", "Write", "NotebookEdit", "Agent"}
    for server in json.loads((REPO / ".mcp.json").read_text())["mcpServers"]:
        assert f"mcp__plugin_menairos-director_{server}__*" in tools, server


def test_browsers_are_pinned_and_local() -> None:
    servers = json.loads((REPO / ".mcp.json").read_text())["mcpServers"]
    assert set(servers) == {"ordenador", "movil"}
    for name, server in servers.items():
        args = server["args"]
        assert server["command"] == "npx"
        assert re.fullmatch(r"@playwright/mcp@\d+\.\d+\.\d+", args[1]), name
        option = dict(zip(args, args[1:], strict=False))
        assert option["--browser"] == "chromium"
        assert option["--allowed-origins"] == "http://localhost:*;http://127.0.0.1:*"
        assert option["--output-dir"].startswith("${HOME}/.local/share/menairos-director/")
        assert "--headless" in args and "--isolated" in args
    assert "--device" in servers["movil"]["args"]
    assert "--viewport-size" in servers["ordenador"]["args"]


def test_each_test_gets_a_new_screenshots_folder() -> None:
    template = (REFERENCES / "probador.md").read_text()
    demo = (REPO / "tests" / "fixtures" / "demo" / "encargo.md").read_text()
    for text in (template, demo):
        line = re.search(r"Capturas:\*{0,2} (\S+)", text)
        assert line, "sin carpeta de capturas"
        assert "AAAA-MM-DD-HHMM" in line[1], line[1]
