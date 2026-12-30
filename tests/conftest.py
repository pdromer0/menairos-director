"""Shared helpers: a fake git probe and a context outside the plugin."""

from __future__ import annotations

from pathlib import Path

import pytest
from guardlib.context import Context, GitProbe

REPO = Path(__file__).resolve().parent.parent
PROJECT = Path("/tmp/proyecto-ficticio")
HOME = Path("/home/persona")


class FakeGit(GitProbe):
    """Answers as a repo on branch `feat/x`, with tag `v1.0` and git alias `p`."""

    def __init__(self, branch: str | None = "feat/x", ambiguous: bool = False) -> None:
        self.branch = branch
        self.ambiguous = ambiguous

    def current_branch(self, cwd):
        if cwd is not None and cwd.name == ".director":
            return "director"
        return self.branch

    def principal(self, cwd, remote):
        return {"main", "master", "trunk"}

    def is_tag(self, cwd, name):
        return name == "v1.0"

    def is_branch(self, cwd, name):
        return name in ("feat/x", "director", "main")

    def alias(self, cwd, name):
        return name == "p"

    def push_is_ambiguous(self, cwd, remote):
        return self.ambiguous


def make_context(
    cwd: Path | None = PROJECT,
    mode: str = "default",
    git: GitProbe | None = None,
) -> Context:
    env = {"HOME": str(HOME), "CLAUDE_PLUGIN_ROOT": str(REPO), "CLAUDE_PROJECT_DIR": str(PROJECT)}
    return Context(cwd=cwd, plugin_root=REPO, env=env, permission_mode=mode, git=git or FakeGit())


@pytest.fixture
def ctx() -> Context:
    return make_context()
