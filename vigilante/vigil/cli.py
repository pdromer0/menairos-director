"""The command line: the loop that exits on news, `--una-vez`, `--resumen` and `--ping-ya`.

Exit codes: 0 news printed (or nothing to say in `--una-vez`), 2 bad configuration, 3 another
watcher is already running for this project, 4 GitHub did not answer (`--una-vez`).
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TextIO

from . import config as config_module
from . import state as store
from .gh import AUTH, Gh, GhError
from .news import News
from .watcher import Clock, Settings, Watcher, iso, moment

EXIT_NEWS, EXIT_CONFIG, EXIT_BUSY, EXIT_OFFLINE = 0, 2, 3, 4
INTERVAL = 300
BACKOFF_MAX = 900
OFFLINE_NOTICE = timedelta(minutes=30)
_REMOTE = re.compile(r"github\.com[:/]([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


def detect_repo(project: Path) -> str | None:
    try:
        done = subprocess.run(
            ["git", "-C", str(project), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
            timeout=10,
            check=False,
        )
    except OSError, subprocess.SubprocessError:
        return None
    found = _REMOTE.search(done.stdout.strip()) if done.returncode == 0 else None
    return f"{found[1]}/{found[2]}" if found else None


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="vigilante",
        description="Vigila GitHub para el director y escribe una línea por novedad.",
    )
    p.add_argument("--proyecto", type=Path, default=Path.cwd(), help="raíz del proyecto")
    p.add_argument("--seguimiento", type=Path, help="seguimiento.json (por defecto, en .director)")
    p.add_argument("--estado", type=Path, help="carpeta del estado (por defecto, en .git)")
    p.add_argument("--intervalo", type=int, default=INTERVAL, help="segundos entre ciclos")
    p.add_argument("--desde", help="sin estado: repasa desde esta fecha (AAAA-MM-DD)")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--una-vez", action="store_true", help="un ciclo y sale")
    mode.add_argument("--resumen", action="store_true", help="presupuesto y gasto, sin red")
    mode.add_argument("--ping-ya", action="store_true", help="un ciclo con el ping, sin esperar")
    return p


class Runner:
    """Glue between the watcher, the saved state and the output."""

    def __init__(
        self,
        watcher: Watcher,
        folder: Path,
        out: TextIO | None = None,
        err: TextIO | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.watcher = watcher
        self.folder = folder
        self.out = out or sys.stdout
        self.err = err or sys.stderr
        self.sleep = sleep

    def _print(self, items: list[dict[str, Any]]) -> None:
        lines = [json.dumps(item, ensure_ascii=False) for item in items]
        for line in lines:
            self.out.write(line + "\n")
        self.out.flush()
        store.log(self.folder, lines)

    def _start(self, since: datetime | None) -> tuple[dict[str, Any], list[News], bool]:
        """The saved state; with none (or a broken one), a baseline. The flag: whether that
        baseline already looked at what is waiting now (then no cycle is needed yet)."""
        broken = None
        try:
            saved = store.load(self.folder)
        except store.StateError as error:
            saved, broken = None, str(error)
        if saved is not None:
            return saved, [], False
        since = None if broken else since
        s, found = self.watcher.baseline(since)
        if broken:
            for item in found:
                if item.public == "linea-base":
                    item.text = f"Estado roto ({broken}): vuelvo a empezar. " + item.text
        return s, found, since is None

    def once(self, force_ping: bool = False, since: datetime | None = None) -> int:
        try:
            s, found, done = self._start(since)
            if not done or force_ping:
                s, more = self.watcher.cycle(s, force_ping=force_ping)
                found += more
        except GhError as error:
            self.err.write(f"vigilante: GitHub no responde ({error}); no cambio nada\n")
            return EXIT_OFFLINE
        out = Watcher.split(s, found, flush=True)
        self._print(out)
        s["sin_red"] = {"desde": None, "avisado": False, "tipo": None}
        store.save(self.folder, s)
        store.clear_outage(self.folder)
        store.beat(self.folder, iso(self.watcher.clock.now()))
        return EXIT_NEWS

    def loop(self, interval: int, since: datetime | None = None) -> int:
        s: dict[str, Any] | None = None
        # Before the first baseline there is no state to keep an outage in.
        early = store.load_outage(self.folder)
        failures = 0
        while True:
            now = self.watcher.clock.now()
            store.beat(self.folder, iso(now))
            try:
                if s is None:
                    s, found, done = self._start(since)
                    if not done:
                        s, more = self.watcher.cycle(s)
                        found += more
                else:
                    s, found = self.watcher.cycle(s)
            except GhError as error:
                failures += 1
                if self._offline(s, early, error, now):
                    return EXIT_NEWS
                self.sleep(min(interval * 2**failures, BACKOFF_MAX))
                continue
            failures = 0
            if early.get("desde") is not None:
                s["sin_red"] = early
                early = {"desde": None, "avisado": False, "tipo": None}
                store.clear_outage(self.folder)
            offline = s["sin_red"]
            if offline.get("avisado"):
                found.append(
                    News("conexion-recuperada", "GitHub vuelve a responder", {}),
                )
            s["sin_red"] = {"desde": None, "avisado": False, "tipo": None}
            out = Watcher.split(s, found, flush=False)
            if out:
                self._print(out)
            store.save(self.folder, s)
            if out:
                return EXIT_NEWS
            self.sleep(interval)

    def _offline(
        self, s: dict[str, Any] | None, early: dict[str, Any], error: GhError, now: datetime
    ) -> bool:
        """Notes the outage; after 30 min, one line (only once). True if it printed it.

        With no state yet (GitHub never answered), the outage goes to its own file."""
        offline = s["sin_red"] if s is not None else early

        def keep() -> None:
            if s is not None:
                store.save(self.folder, s)
            else:
                store.save_outage(self.folder, early)

        if offline.get("desde") is None:
            offline["desde"] = iso(now)
        offline["tipo"] = error.kind
        started = moment(offline["desde"]) or now
        if offline.get("avisado") or now - started < OFFLINE_NOTICE:
            keep()
            return False
        offline["avisado"] = True
        if error.kind == AUTH:
            item = News("gh-sin-sesion", "gh no tiene sesión: ejecuta gh auth login", {})
        else:
            item = News(
                "sin-conexion",
                f"Sin respuesta de GitHub desde {offline['desde']} ({error.kind}); sigo probando",
                {"desde": offline["desde"], "tipo": error.kind},
            )
        self._print(Watcher.split(s, [item], flush=False) if s else [item.as_dict()])
        keep()
        return True


def summary(watcher: Watcher, folder: Path, out: TextIO) -> int:
    try:
        saved = store.load(folder)
    except store.StateError:
        saved = None
    try:
        config = config_module.load(watcher.settings.tracking)
    except config_module.ConfigError as error:
        out.write(json.dumps({"error": str(error)}, ensure_ascii=False) + "\n")
        return EXIT_CONFIG
    s = saved or {"sesiones": [], "tokens": {}, "sin_metricas": 0, "director": None}
    figures = watcher.spend(config, s, watcher.clock.now())
    figures["pausa"] = (saved or {}).get("pausa")
    figures["latido"] = _read_beat(folder)
    out.write(json.dumps(figures, ensure_ascii=False) + "\n")
    return EXIT_NEWS


def _read_beat(folder: Path) -> str | None:
    try:
        return (folder / store.BEAT_FILE).read_text().strip() or None
    except OSError:
        return None


def main(argv: list[str] | None = None, gh: Gh | None = None, clock: Clock | None = None) -> int:
    args = parser().parse_args(argv)
    project = args.proyecto.expanduser().resolve()

    def fail(text: str) -> int:
        item = News("seguimiento-ilegible", text, {})
        sys.stdout.write(item.line() + "\n")
        sys.stdout.flush()
        return EXIT_CONFIG

    repo = detect_repo(project)
    if repo is None:
        return fail(f"{project.name}: sin remoto origin de GitHub")
    folder = args.estado.expanduser() if args.estado else store.default_dir(project)
    if folder is None:
        return fail(f"{project.name}: no es un repo de git")
    tracking = args.seguimiento or project / ".director" / "docs" / "director" / "seguimiento.json"
    settings = Settings(repo, project, tracking.expanduser(), Path.home())
    watcher = Watcher(gh or Gh(), settings, clock)
    if args.resumen:
        return summary(watcher, folder, sys.stdout)
    try:
        config_module.load(settings.tracking)
    except config_module.ConfigError as error:
        return fail(f"seguimiento.json no vale: {error}")
    since = None
    if args.desde:
        try:
            since = datetime.fromisoformat(args.desde).replace(tzinfo=UTC)
        except ValueError:
            return fail("--desde no es una fecha AAAA-MM-DD")
    handle = store.lock(folder)
    if handle is None:
        item = {"novedad": "ya-vigila", "despierta": False, "aviso": "resumen"}
        item["texto"] = "Ya hay un vigilante para este proyecto"
        sys.stdout.write(json.dumps(item, ensure_ascii=False) + "\n")
        return EXIT_BUSY
    runner = Runner(watcher, folder)
    try:
        if args.una_vez or args.ping_ya:
            return runner.once(force_ping=args.ping_ya, since=since)
        return runner.loop(max(args.intervalo, 10), since=since)
    except KeyboardInterrupt:
        return 130
    finally:
        handle.close()
