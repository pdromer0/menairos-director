"""What the watcher reads in Menairos's comments (v3.2.1): only the App's, only fixed lines.

The mark is copied from ``menairos.app_comments`` (it cannot be imported: the watcher uses only
the standard library). Every other line is read outside code blocks, where the texts of the
model go, so a model cannot write one.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass
from typing import Any

APP_LOGIN = "menairos-agente[bot]"
KINDS = (
    "sesion",
    "escalado",
    "metricas",
    "fallo",
    "revision",
    "reserva",
    "fusion",
    "seguimiento",
    "aviso",
    "lanzamiento",
    "recordatorio",
)
ROLES = (
    "implementar",
    "corregir",
    "revisar",
    "cerrar",
    "fusion",
    "seguimiento",
    "orquestador",
    "repaso",
)
_TASK = r"T-(?:[0-9]{2}|[1-9][0-9]{2})|cierre"
_PREFIX = "<!-- menairos:comentario "
MARK = re.compile(
    re.escape(_PREFIX) + rf"tipo=({'|'.join(KINDS)}) hito=(0|[1-9][0-9]*) tarea=({_TASK}) "
    rf"papel=({'|'.join(ROLES)}) intento=([1-9][0-9]*) ejecucion=([1-9][0-9]*) "
    r"huella=([0-9a-f]{16}) -->"
)

QUOTA = "cuota-agotada"
NEVER_STARTED = "sin-arrancar"
URGENT_FAILURES = (QUOTA, NEVER_STARTED)

# The notices of the orchestrator (menairos.notices): code by the fixed bold title.
NOTICE_TITLES = {
    "**Presupuesto del día agotado**": "presupuesto",
    "**Presupuesto del día cerca del tope**": "presupuesto-aviso",
    "**Una sesión murió al arrancar sin coste**": "credencial",
    "**Tarea local pendiente:**": "local",
    "**Hito parado:**": "parado",
}
CLOSED_NOTICES = ("pausa-ilegible", "sesiones-ilegibles", "plazas-ilegibles", "sin-decidir")
_UNDECIDED_TITLE = "**El orquestador no lanzó nada**"


@dataclass(frozen=True)
class Mark:
    kind: str
    milestone: int
    task: str
    role: str
    attempt: int
    run: int
    digest: str


def read_mark(body: str | None) -> Mark | None:
    """The mark of a comment: its first line, whole, or None."""
    if not body:
        return None
    first = body.split("\n", 1)[0].removesuffix("\r")
    found = MARK.fullmatch(first)
    if found is None:
        return None
    kind, milestone, task, role, attempt, run, digest = found.groups()
    return Mark(kind, int(milestone), task, role, int(attempt), int(run), digest)


def is_app(item: dict[str, Any]) -> bool:
    """Written by the App: its login and a bot account (no person can take that login)."""
    user = item.get("user") or {}
    return user.get("login") == APP_LOGIN and user.get("type") == "Bot"


def app_mark(item: dict[str, Any]) -> Mark | None:
    return read_mark(item.get("body")) if is_app(item) else None


_FENCE = re.compile(r" {0,3}(`{3,}|~{3,})")


def outside_code(body: str) -> list[str]:
    """The lines of a Markdown body that are not inside a fenced code block."""
    lines: list[str] = []
    fence: str | None = None
    for raw in body.replace("\r\n", "\n").split("\n"):
        line = raw.rstrip()
        opening = _FENCE.match(line)
        if fence is None:
            if opening:
                fence = opening[1]
                continue
            lines.append(line)
        elif opening and opening[1][0] == fence[0] and len(opening[1]) >= len(fence):
            if line.strip() == opening[1]:
                fence = None
    return lines


_REASON = re.compile(r"- Motivo: `([a-z-]+)`.*")


def failure_reason(body: str) -> str | None:
    """The code of a `tipo=fallo` comment (``- Motivo: `code` (...)``)."""
    for line in outside_code(body):
        found = _REASON.fullmatch(line)
        if found:
            return found[1]
    return None


def output_digest(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def notice_code(mark: Mark, body: str, day: str) -> str:
    """The code of an `aviso` of the orchestrator, from its fixed title (and its digest)."""
    lines = outside_code(body)
    second = lines[1] if len(lines) > 1 else ""
    for title, code in NOTICE_TITLES.items():
        if second.startswith(title):
            return code
    if second.startswith(_UNDECIDED_TITLE):
        for code in CLOSED_NOTICES:
            if output_digest(f"aviso {code} hito={mark.milestone} dia={day}") == mark.digest:
                return code
        return "sin-decidir"
    return "desconocido"


_MODEL_ROW = re.compile(r"\| (`+) (.*?) \1 \| ([0-9]+) \| ([0-9]+) \| ([0-9]+) \| ([0-9]+) \|")


def metrics_models(body: str) -> list[tuple[str, int, int, int, int]]:
    """The rows of the model table of a `tipo=metricas` comment:
    (model, input, output, cache read, cache creation)."""
    rows = []
    for line in outside_code(body):
        found = _MODEL_ROW.fullmatch(line)
        if found:
            rows.append(
                (
                    found[2].replace("\\|", "|"),
                    int(found[3]),
                    int(found[4]),
                    int(found[5]),
                    int(found[6]),
                )
            )
    return rows


_CLOSES = re.compile(r"## Closes #([0-9]+)")


def closes(body: str | None) -> int | None:
    """The issue of a pull request of the App: its ``## Closes #N`` line."""
    for line in outside_code(body or ""):
        found = _CLOSES.fullmatch(line)
        if found:
            return int(found[1])
    return None


_ROW = re.compile(r"\| (T-[0-9]+)(?: · #([0-9]+))? \| ([^|]+?) \| ([^|]*?) \|.*")


@dataclass(frozen=True)
class Row:
    task: str
    issue: int | None
    state: str
    step: str


def tracking_rows(body: str) -> list[Row]:
    """The rows of the table of the tracking issue (``menairos.milestone_status``)."""
    rows = []
    for line in outside_code(body):
        found = _ROW.fullmatch(line)
        if found:
            issue = int(found[2]) if found[2] else None
            rows.append(Row(found[1], issue, found[3].strip(), found[4].strip()))
    return rows


def issue_number(item: dict[str, Any]) -> int | None:
    """The issue (or pull request) a comment belongs to, from its `issue_url`."""
    url = item.get("issue_url") or ""
    tail = url.rsplit("/", 1)[-1]
    return int(tail) if tail.isdigit() else None
