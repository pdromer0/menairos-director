"""What the rules need to know about the session: folders, variables and git."""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

PRINCIPAL_NAMES = {"main", "master"}
_TIMEOUT = 3


class GitProbe:
    """Read-only questions to git. Any failure gives the cautious answer."""

    def _run(self, cwd: Path | None, *args: str) -> str | None:
        try:
            done = subprocess.run(
                ["git", *args],
                cwd=cwd,
                capture_output=True,
                text=True,
                timeout=_TIMEOUT,
                check=False,
            )
        except OSError, subprocess.SubprocessError:
            return None
        if done.returncode != 0:
            return None
        return done.stdout.strip()

    def current_branch(self, cwd: Path | None) -> str | None:
        if cwd is None:
            return None
        return self._run(cwd, "symbolic-ref", "--quiet", "--short", "HEAD") or None

    def principal(self, cwd: Path | None, remote: str) -> set[str]:
        names = set(PRINCIPAL_NAMES)
        if cwd is not None:
            head = self._run(
                cwd, "symbolic-ref", "--quiet", "--short", f"refs/remotes/{remote}/HEAD"
            )
            if head and "/" in head:
                names.add(head.split("/", 1)[1])
        return names

    def is_tag(self, cwd: Path | None, name: str) -> bool:
        if cwd is None:
            return False
        return self._run(cwd, "show-ref", "--verify", "--quiet", f"refs/tags/{name}") is not None

    def is_branch(self, cwd: Path | None, name: str) -> bool:
        if cwd is None:
            return False
        return self._run(cwd, "show-ref", "--verify", "--quiet", f"refs/heads/{name}") is not None

    def alias(self, cwd: Path | None, name: str) -> bool:
        return bool(self._run(cwd, "config", "--get", f"alias.{name}"))

    def push_is_ambiguous(self, cwd: Path | None, remote: str) -> bool:
        """True when a push without refspec could go somewhere else than the same branch."""
        if cwd is None:
            return True
        mode = (self._run(cwd, "config", "--get", "push.default") or "simple").lower()
        if mode in ("matching", "upstream", "tracking"):
            return True
        return bool(self._run(cwd, "config", "--get-all", f"remote.{remote}.push"))


@dataclass
class Context:
    cwd: Path | None
    plugin_root: Path
    env: dict[str, str] = field(default_factory=dict)
    permission_mode: str = "default"
    git: GitProbe = field(default_factory=GitProbe)
    agent_type: str = ""

    def with_cwd(self, cwd: Path | None) -> Context:
        return Context(
            cwd, self.plugin_root, self.env, self.permission_mode, self.git, self.agent_type
        )

    @property
    def is_tester(self) -> bool:
        """True for a call made by the plugin's tester subagent (`menairos-director:probador`)."""
        return self.agent_type == "probador" or self.agent_type.endswith(":probador")
