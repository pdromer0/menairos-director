"""The watcher's own state, outside the repo: `<git common dir>/director-vigilante/`.

Written atomically (a temporary file and `rename`). A `flock` keeps one watcher per project.
"""

from __future__ import annotations

import contextlib
import fcntl
import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any, BinaryIO

VERSION = 1
STATE_FILE = "estado.json"
LOG_FILE = "novedades.jsonl"
LOCK_FILE = "vigilante.lock"
BEAT_FILE = "latido"
OUTAGE_FILE = "sin-red.json"
LOG_MAX = 2_000_000


class StateError(Exception):
    """The state file exists but cannot be used."""


def default_dir(project: Path) -> Path | None:
    try:
        done = subprocess.run(
            ["git", "-C", str(project), "rev-parse", "--git-common-dir"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except OSError, subprocess.SubprocessError:
        return None
    if done.returncode != 0 or not done.stdout.strip():
        return None
    common = Path(done.stdout.strip())
    if not common.is_absolute():
        common = project / common
    return common.resolve() / "director-vigilante"


def load(folder: Path) -> dict[str, Any] | None:
    """The saved state, None if there is none; StateError if it is broken."""
    path = folder / STATE_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except OSError as error:
        raise StateError(str(error)) from error
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise StateError("no es JSON") from error
    if not isinstance(data, dict) or data.get("version") != VERSION:
        raise StateError("versión desconocida")
    return data


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def save(folder: Path, data: dict[str, Any]) -> None:
    _atomic_write(folder / STATE_FILE, json.dumps(data, ensure_ascii=False, indent=1))


def load_outage(folder: Path) -> dict[str, Any]:
    """An outage noted before there was any state (no baseline yet); empty if none."""
    try:
        data = json.loads((folder / OUTAGE_FILE).read_text(encoding="utf-8"))
    except OSError, json.JSONDecodeError:
        return {"desde": None, "avisado": False, "tipo": None}
    if not isinstance(data, dict):
        return {"desde": None, "avisado": False, "tipo": None}
    return data


def save_outage(folder: Path, data: dict[str, Any]) -> None:
    _atomic_write(folder / OUTAGE_FILE, json.dumps(data, ensure_ascii=False))


def clear_outage(folder: Path) -> None:
    with contextlib.suppress(OSError):
        (folder / OUTAGE_FILE).unlink()


def log(folder: Path, lines: list[str]) -> None:
    """Keeps the printed lines, for the record; it is cut when it grows too much."""
    if not lines:
        return
    path = folder / LOG_FILE
    folder.mkdir(parents=True, exist_ok=True)
    with contextlib.suppress(OSError):
        if path.exists() and path.stat().st_size > LOG_MAX:
            os.replace(path, path.with_suffix(".jsonl.1"))
    with path.open("a", encoding="utf-8") as out:
        out.write("".join(line + "\n" for line in lines))


def beat(folder: Path, moment: str) -> None:
    with contextlib.suppress(OSError):
        _atomic_write(folder / BEAT_FILE, moment + "\n")


def lock(folder: Path) -> BinaryIO | None:
    """Takes the watcher's lock for the life of the process; None if another one has it."""
    folder.mkdir(parents=True, exist_ok=True)
    handle = (folder / LOCK_FILE).open("ab")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        return None
    return handle
