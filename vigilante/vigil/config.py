"""`seguimiento.json`: what the director writes and the watcher reads (milestone, limit, waits)."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

WAIT_STATES = ("activa", "cumplida", "avisada", "cancelada")
_TIME = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
_ID = re.compile(r"[A-Za-z0-9._-]{1,60}")


class ConfigError(Exception):
    """The file is missing or does not follow the format: the text says what."""


@dataclass(frozen=True)
class Wait:
    id: str
    what: str
    due: datetime
    otherwise: str
    state: str
    task: str | None = None


@dataclass(frozen=True)
class Config:
    milestone: int
    since: date
    limit: int | None
    summary_at: time
    waits: tuple[Wait, ...] = field(default=())


def parse_moment(text: Any) -> datetime:
    if not isinstance(text, str):
        raise ValueError(text)
    moment = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if moment.tzinfo is None:
        raise ValueError(text)
    return moment.astimezone(UTC)


def _wait(raw: Any, index: int) -> Wait:
    where = f"esperas[{index}]"
    if not isinstance(raw, dict):
        raise ConfigError(f"{where} no es un objeto")
    ident = raw.get("id")
    if not isinstance(ident, str) or not _ID.fullmatch(ident):
        raise ConfigError(f"{where}.id falta o no vale")
    for key in ("que", "si_no"):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise ConfigError(f"{where}.{key} falta")
    try:
        due = parse_moment(raw.get("para"))
    except ValueError as error:
        raise ConfigError(f"{where}.para no es una fecha con zona (…Z)") from error
    state = raw.get("estado", "activa")
    if state not in WAIT_STATES:
        raise ConfigError(f"{where}.estado no es {', '.join(WAIT_STATES)}")
    task = raw.get("tarea")
    if task is not None and not isinstance(task, (str, int)):
        raise ConfigError(f"{where}.tarea no vale")
    return Wait(ident, raw["que"], due, raw["si_no"], state, None if task is None else str(task))


def parse(data: Any) -> Config:
    if not isinstance(data, dict):
        raise ConfigError("no es un objeto JSON")
    if data.get("version") != 1:
        raise ConfigError("version tiene que ser 1")
    milestone = data.get("hito")
    if not isinstance(milestone, int) or isinstance(milestone, bool) or milestone < 0:
        raise ConfigError("hito falta o no es un entero")
    try:
        since = date.fromisoformat(data.get("desde", ""))
    except (TypeError, ValueError) as error:
        raise ConfigError("desde no es una fecha AAAA-MM-DD") from error
    limit = data.get("limite_sesiones")
    if limit is not None and (not isinstance(limit, int) or isinstance(limit, bool) or limit < 1):
        raise ConfigError("limite_sesiones no es un entero positivo")
    at = data.get("resumen_diario", "21:00")
    found = _TIME.fullmatch(at) if isinstance(at, str) else None
    if found is None:
        raise ConfigError("resumen_diario no es HH:MM")
    raw_waits = data.get("esperas", [])
    if not isinstance(raw_waits, list):
        raise ConfigError("esperas no es una lista")
    waits = tuple(_wait(raw, i) for i, raw in enumerate(raw_waits))
    ids = [w.id for w in waits]
    if len(ids) != len(set(ids)):
        raise ConfigError("hay dos esperas con el mismo id")
    return Config(milestone, since, limit, time(int(found[1]), int(found[2])), waits)


def load(path: Path) -> Config:
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as error:
        raise ConfigError(f"no existe {path.name}") from error
    except OSError as error:
        raise ConfigError(f"no se puede leer {path.name}") from error
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise ConfigError(f"{path.name} no es JSON válido (línea {error.lineno})") from error
    return parse(data)
