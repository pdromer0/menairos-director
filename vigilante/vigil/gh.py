"""The only way out to the network: `gh api <path>`, read only.

The command line is always ``gh api -H <accept> <path>``: no method, no fields, no input file.
The path is checked against a closed pattern before anything runs.
"""

from __future__ import annotations

import json
import re
import subprocess
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

ACCEPT = "Accept: application/vnd.github+json"
TIMEOUT = 60
PAGE_LIMIT = 10

NETWORK = "red"
AUTH = "sesion"
RATE = "limite"
NOT_FOUND = "no-encontrado"
OTHER = "otro"

_PATH = re.compile(
    r"repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*"
    r"(?:\?[A-Za-z0-9_.,:=&%+-]*)?"
)
_STATUS = re.compile(r"\(HTTP ([0-9]{3})\)")

Runner = Callable[[Sequence[str]], tuple[int, str, str]]


class GhError(Exception):
    """A call that did not give an answer: `kind` says why."""

    def __init__(self, kind: str, status: int | None = None, detail: str = "") -> None:
        super().__init__(f"{kind} ({status})" if status else kind)
        self.kind = kind
        self.status = status
        self.detail = detail


def run_gh(args: Sequence[str]) -> tuple[int, str, str]:
    try:
        done = subprocess.run(
            list(args), capture_output=True, text=True, timeout=TIMEOUT, check=False
        )
    except subprocess.TimeoutExpired:
        return 1, "", "timeout"
    except OSError as error:
        return 127, "", str(error)
    return done.returncode, done.stdout, done.stderr


def command(path: str) -> list[str]:
    """The whole command line for `path`; refuses anything that is not a repo path."""
    if not _PATH.fullmatch(path) or ".." in path:
        raise ValueError(f"ruta no permitida: {path!r}")
    return ["gh", "api", "-H", ACCEPT, path]


def classify(stderr: str) -> GhError:
    found = _STATUS.search(stderr)
    status = int(found[1]) if found else None
    lowered = stderr.lower()
    if status is None:
        if "auth login" in lowered or "not logged" in lowered:
            return GhError(AUTH, None, stderr[-200:])
        return GhError(NETWORK, None, stderr[-200:])
    if status == 401:
        return GhError(AUTH, status, stderr[-200:])
    if status == 429 or (status == 403 and "rate limit" in lowered):
        return GhError(RATE, status, stderr[-200:])
    if status == 404:
        return GhError(NOT_FOUND, status, stderr[-200:])
    if status >= 500:
        return GhError(NETWORK, status, stderr[-200:])
    return GhError(OTHER, status, stderr[-200:])


@dataclass
class Gh:
    """Counts the calls; `runner` is replaced in the tests."""

    runner: Runner = run_gh
    calls: int = 0

    def get(self, path: str) -> Any:
        args = command(path)
        self.calls += 1
        code, out, err = self.runner(args)
        if code != 0:
            raise classify(err)
        try:
            return json.loads(out) if out.strip() else None
        except json.JSONDecodeError as error:
            raise GhError(OTHER, None, "respuesta que no es JSON") from error

    def optional(self, path: str) -> Any:
        """Like `get`, but a 404 is `None`."""
        try:
            return self.get(path)
        except GhError as error:
            if error.kind == NOT_FOUND:
                return None
            raise

    def pages(
        self,
        path: str,
        key: str | None = None,
        stop: Callable[[list[Any]], bool] | None = None,
        limit: int = PAGE_LIMIT,
    ) -> list[Any]:
        """All the items of a paged list, 100 a page, until a short page, `stop` or `limit`."""
        joiner = "&" if "?" in path else "?"
        items: list[Any] = []
        for page in range(1, limit + 1):
            data = self.get(f"{path}{joiner}per_page=100&page={page}")
            chunk = (data or {}).get(key, []) if key else (data or [])
            if not isinstance(chunk, list):
                raise GhError(OTHER, None, "lista inesperada")
            items.extend(chunk)
            if len(chunk) < 100 or (stop is not None and stop(chunk)):
                break
        return items
