"""What the director spends, read from Claude Code's local transcripts, and list prices.

The transcripts (`~/.claude/projects/<folder>/*.jsonl`) are an internal format of Claude Code that
changes between versions: everything here is an approximation, and says so. A session counts as
the director's when its transcript mentions the plugin (`menairos-director`).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

PRICES_DATE = "2026-12-30"
PRICES_URL = "https://platform.claude.com/docs/en/about-claude/pricing"
# USD per million tokens: input, output, cache read, cache write 5 min, cache write 1 h.
PRICES: dict[tuple[str, str], tuple[float, float, float, float, float]] = {
    ("fable", "5.2"): (8, 40, 0.20, 10, 16),
    ("fable", "5.1"): (10, 50, 0.25, 12.5, 20),
    ("fable", "5"): (10, 50, 1, 12.5, 20),
    ("opus", "5.6"): (4, 20, 0.20, 5, 8),
    ("opus", "5.5"): (4, 20, 0.20, 5, 8),
    ("opus", "5"): (5, 25, 0.50, 6.25, 10),
    ("opus", "4"): (5, 25, 0.50, 6.25, 10),
    ("sonnet", "5.6"): (2, 10, 0.10, 2.5, 4),
    ("sonnet", "5.5"): (2, 10, 0.10, 2.5, 4),
    ("sonnet", "5"): (2, 10, 0.20, 2.5, 4),
    ("sonnet", "4"): (3, 15, 0.30, 3.75, 6),
    ("haiku", "5.5"): (0.10, 0.50, 0.01, 0.125, 0.20),
    ("haiku", "4"): (1, 5, 0.10, 1.25, 2),
}
FAMILY_DEFAULT = {
    "fable": ("fable", "5.2"),
    "mythos": ("fable", "5.2"),
    "opus": ("opus", "5.5"),
    "sonnet": ("sonnet", "5.5"),
    "haiku": ("haiku", "5.5"),
}
_MODEL = re.compile(r"(fable|mythos|opus|sonnet|haiku)[-_ ]?([0-9]+)(?:[-.]([0-9]+))?", re.I)
PLUGIN_NAME = "menairos-director"


def price(model: str) -> tuple[float, float, float, float, float] | None:
    """The list prices of a model id (`claude-opus-5-5`), by family and version."""
    found = _MODEL.search(model or "")
    if found is None:
        return None
    family = "fable" if found[1].lower() == "mythos" else found[1].lower()
    major, minor = found[2], found[3]
    if minor is not None and (family, f"{major}.{minor}") in PRICES:
        return PRICES[(family, f"{major}.{minor}")]
    if (family, major) in PRICES:
        return PRICES[(family, major)]
    if int(major) < 5 and (family, "4") in PRICES:
        return PRICES[(family, "4")]
    return PRICES[FAMILY_DEFAULT[family]]


def cost(model: str, tokens: list[int] | tuple[int, ...]) -> float | None:
    """USD at list price of (input, output, cache read, cache write 5 min[, cache write 1 h])."""
    rates = price(model)
    if rates is None:
        return None
    padded = list(tokens) + [0] * (5 - len(tokens))
    return sum(count * rate for count, rate in zip(padded, rates, strict=True)) / 1_000_000


def project_folder(home: Path, project: Path) -> Path:
    return home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project))


@dataclass
class Usage:
    sessions: int = 0
    tokens: dict[str, list[int]] = field(default_factory=dict)
    readable: bool = True

    def usd(self) -> float | None:
        total = 0.0
        for model, counts in self.tokens.items():
            value = cost(model, counts)
            if value is None:
                return None
            total += value
        return total


def _moment(text: Any) -> datetime | None:
    if not isinstance(text, str):
        return None
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _counts(raw: dict[str, Any]) -> list[int] | None:
    keys = ("input_tokens", "output_tokens", "cache_read_input_tokens")
    if not all(isinstance(raw.get(key), int) for key in keys):
        return None
    creation = raw.get("cache_creation_input_tokens") or 0
    split = raw.get("cache_creation") or {}
    five = split.get("ephemeral_5m_input_tokens")
    hour = split.get("ephemeral_1h_input_tokens")
    if isinstance(five, int) and isinstance(hour, int):
        writes = [five, hour]
    else:
        writes = [creation if isinstance(creation, int) else 0, 0]
    return [raw["input_tokens"], raw["output_tokens"], raw["cache_read_input_tokens"], *writes]


def director_usage(home: Path, project: Path, since: date) -> Usage:
    """The director's sessions in the project folder since `since`, and their tokens.

    A session counts if its transcript loaded the plugin. Its subagents and forks
    (`<session>/subagents/agent-*.jsonl`) add their tokens to it, not sessions of their own.
    """
    folder = project_folder(home, project)
    usage = Usage()
    start = datetime(since.year, since.month, since.day, tzinfo=UTC)
    try:
        files = sorted(folder.glob("*.jsonl"))
    except OSError:
        return Usage(readable=False)
    seen_messages: set[str] = set()
    unreadable = 0
    for path in files:
        try:
            if datetime.fromtimestamp(path.stat().st_mtime, UTC) < start:
                continue
            text = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            unreadable += 1
            continue
        if PLUGIN_NAME not in text:
            continue
        counted = _add(usage, text, start, seen_messages)
        for child in _subagents(folder / path.stem):
            try:
                counted = (
                    _add(usage, child.read_text("utf-8", "replace"), start, seen_messages)
                    or counted
                )
            except OSError:
                unreadable += 1
        if counted:
            usage.sessions += 1
    if unreadable and not usage.sessions:
        usage.readable = False
    return usage


def _subagents(session: Path) -> list[Path]:
    try:
        return sorted((session / "subagents").glob("agent-*.jsonl"))
    except OSError:
        return []


def _add(usage: Usage, text: str, start: datetime, seen_messages: set[str]) -> bool:
    """Adds the tokens of one transcript; True if it had any."""
    counted = False
    for line in text.splitlines():
        if '"usage"' not in line:
            continue
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        message = entry.get("message") if isinstance(entry, dict) else None
        if not isinstance(message, dict) or not isinstance(message.get("usage"), dict):
            continue
        when = _moment(entry.get("timestamp"))
        if when is None or when < start:
            continue
        ident = message.get("id")
        if isinstance(ident, str):
            if ident in seen_messages:
                continue
            seen_messages.add(ident)
        counts = _counts(message["usage"])
        if counts is None:
            continue
        model = str(message.get("model") or "desconocido")
        total = usage.tokens.setdefault(model, [0, 0, 0, 0, 0])
        for index, value in enumerate(counts):
            total[index] += value
        counted = True
    return counted
