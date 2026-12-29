"""Protected paths: the plugin itself and Claude Code's settings files."""

from __future__ import annotations

import os
from pathlib import Path

SETTINGS_NAMES = {"settings.json", "settings.local.json"}
MANAGED_DIR = Path("/etc/claude-code")


def _normal(path: Path) -> Path:
    return Path(os.path.normpath(path))


def _variants(path: Path) -> list[Path]:
    """The path as written and as resolved through symlinks."""
    normal = _normal(path)
    try:
        real = Path(os.path.realpath(normal))
    except OSError:  # pragma: no cover
        real = normal
    return [normal] if real == normal else [normal, real]


def _within(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def is_protected(path: Path, plugin_root: Path) -> bool:
    """True when the path is part of the plugin or a Claude Code settings file."""
    roots = _variants(plugin_root)
    for candidate in _variants(path):
        if any(_within(candidate, root) for root in roots):
            return True
        if candidate.name in SETTINGS_NAMES and candidate.parent.name == ".claude":
            return True
        if _within(candidate, MANAGED_DIR):
            return True
    return False


def contains_protected(path: Path, plugin_root: Path) -> bool:
    """True when removing or moving the path would take protected files with it."""
    if is_protected(path, plugin_root):
        return True
    for candidate in _variants(path):
        if any(_within(root, candidate) for root in _variants(plugin_root)):
            return True
        if candidate.name == ".claude":
            return True
    return False


def resolve(text: str, cwd: Path | None) -> Path | None:
    """An absolute path for the text, or None if it is relative to an unknown folder."""
    if not text:
        return None
    path = Path(text)
    if path.is_absolute():
        return _normal(path)
    if cwd is None:
        return None
    return _normal(cwd / path)
