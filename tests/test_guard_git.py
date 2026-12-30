"""git with real repositories: the push rules and the director's state worktree.

Every command goes first through the hook (it must allow it) and then runs in bash, so the
orders that estado.md gives are checked end to end.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from conftest import REPO
from guardlib.analyze import analyze_script
from guardlib.context import Context, GitProbe


@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    home = tmp_path / "home"
    home.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    for kind in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{kind}_NAME", "Prueba")
        monkeypatch.setenv(f"GIT_{kind}_EMAIL", "prueba@example.com")


def context(cwd: Path) -> Context:
    env = {"HOME": str(cwd.parent / "home"), "CLAUDE_PLUGIN_ROOT": str(REPO)}
    return Context(cwd=cwd, plugin_root=REPO, env=env, git=GitProbe())


def sh(command: str, cwd: Path) -> str:
    done = subprocess.run(
        ["bash", "-c", command], cwd=cwd, capture_output=True, text=True, check=False
    )
    assert done.returncode == 0, f"{command}\n{done.stdout}\n{done.stderr}"
    return done.stdout


def allowed_run(command: str, cwd: Path) -> str:
    decision = analyze_script(command, context(cwd))
    assert decision is None, f"{command!r}: {decision}"
    return sh(command, cwd)


def denied(command: str, cwd: Path) -> str:
    decision = analyze_script(command, context(cwd))
    assert decision is not None and decision.kind == "deny", command
    return decision.reason


def new_repo(root: Path, branch: str = "main") -> tuple[Path, Path]:
    """A project with one commit, pushed to a bare remote with its HEAD known."""
    remote = root / "remoto.git"
    project = root / "proyecto"
    sh(f"git init -q --bare -b {branch} {remote}", root)
    sh(f"git init -q -b {branch} {project}", root)
    sh("echo hola > README.md && git add README.md && git commit -qm inicio", project)
    sh(f"git remote add origin {remote.as_uri()}", project)
    sh(f"git push -q origin {branch} && git remote set-head origin -a >/dev/null", project)
    return project, remote


def test_push_rules_with_a_real_repo(tmp_path: Path) -> None:
    project, _ = new_repo(tmp_path, branch="trunk")
    assert "principal" in denied("git push origin trunk", project)
    assert "principal" in denied("git push", project)
    assert "principal" in denied("git push origin HEAD", project)
    sh("git switch -qc feat/uno && echo x > x.txt && git add x.txt && git commit -qm x", project)
    allowed_run("git push -q -u origin feat/uno", project)
    allowed_run("git push -q", project)
    allowed_run("git push -q origin HEAD", project)
    assert "principal" in denied("git push origin feat/uno:trunk", project)
    sh("git tag v0.1.0", project)
    assert "etiquetas" in denied("git push origin v0.1.0", project)
    sh("git config push.default upstream", project)
    assert "a qué rama" in denied("git push", project)


def test_git_alias_is_denied(tmp_path: Path) -> None:
    project, _ = new_repo(tmp_path)
    sh("git config alias.sube push", project)
    assert "alias" in denied("git sube origin main", project)


EXCLUDE = (
    "mkdir -p .git/info && { grep -qxF '/.director/' .git/info/exclude"
    " || echo '/.director/' >> .git/info/exclude; }"
)


def test_state_worktree_end_to_end(tmp_path: Path) -> None:
    project, remote = new_repo(tmp_path)

    # A new project: no .director/, no local branch, no remote branch.
    assert not (project / ".director").exists()
    assert sh("git branch --list director", project) == ""
    assert sh("git ls-remote --heads origin director", project) == ""

    # Create it.
    allowed_run(EXCLUDE, project)
    allowed_run(EXCLUDE, project)  # idempotent
    assert sh("cat .git/info/exclude", project).count("/.director/") == 1
    allowed_run("git worktree add -q --orphan -b director .director", project)
    allowed_run("mkdir -p .director/docs/director", project)
    sh(
        "for f in acuerdo niveles decisiones siguiente; do "
        'echo "# $f" > .director/docs/director/$f.md; done',
        project,
    )
    allowed_run("git -C .director add docs/director", project)
    allowed_run('git -C .director commit -qm "director: acuerdo del hito 1"', project)

    # The branch holds only docs/director/, and the project does not see it.
    files = sh("git ls-tree -r --name-only director", project).split()
    assert files == [
        f"docs/director/{f}.md" for f in sorted(["acuerdo", "niveles", "decisiones", "siguiente"])
    ]
    assert sh("git status --porcelain", project) == ""
    allowed_run("git add -A", project)
    assert sh("git diff --cached --name-only", project) == ""
    assert "docs/director" not in sh("git ls-tree -r --name-only main", project)

    # Backup push, from the worktree.
    allowed_run("git -C .director push -q -u origin director", project)
    assert "refs/heads/director" in sh("git ls-remote --heads origin director", project)

    # Lost worktree: recover from the local branch.
    sh("rm -rf .director", project)
    allowed_run("git worktree prune", project)
    allowed_run("git worktree add -q .director director", project)
    assert (project / ".director/docs/director/acuerdo.md").read_text() == "# acuerdo\n"

    # A fresh clone: recover from origin/director.
    clone = tmp_path / "clon"
    sh(f"git clone -q {remote.as_uri()} {clone}", tmp_path)
    allowed_run(EXCLUDE, clone)
    allowed_run("git fetch -q origin director", clone)
    allowed_run("git worktree add -q --track -b director .director origin/director", clone)
    assert (clone / ".director/docs/director/siguiente.md").exists()
    assert sh("git status --porcelain", clone) == ""

    # The main branch stays out of reach from the worktree too.
    assert "principal" in denied("git -C .director push origin director:main", project)
