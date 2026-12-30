"""The watcher as the director runs it: the loop that exits on news, outages and restarts."""

from __future__ import annotations

import io
import json
import subprocess
import sys
from datetime import UTC, timedelta
from pathlib import Path

import pytest
from conftest import REPO as PLUGIN
from fake_github import T0, World, mark
from test_vigilante_watcher import HITO, Rig, config, escalation
from vigil import cli
from vigil import state as store
from vigil.gh import Gh
from vigil.watcher import Clock, Settings, Watcher

WATCHER = PLUGIN / "vigilante" / "vigilante.py"


class Loop:
    """A Runner whose sleep moves the fake clock, so a loop can run hours in a test."""

    def __init__(self, rig: Rig, folder: Path) -> None:
        self.rig = rig
        self.out = io.StringIO()
        self.err = io.StringIO()
        self.slept: list[float] = []
        self.hooks: list = []
        self.runner = cli.Runner(rig.watcher, folder, self.out, self.err, self.sleep)

    def sleep(self, seconds: float) -> None:
        self.slept.append(seconds)
        self.rig.time.value += timedelta(seconds=seconds)
        for hook in self.hooks:
            hook(self.rig.time.value)
        if len(self.slept) > 500:
            raise RuntimeError("el bucle no termina")

    def lines(self) -> list[dict]:
        return [json.loads(line) for line in self.out.getvalue().splitlines()]


def test_the_loop_sleeps_while_nothing_happens_and_exits_on_news(tmp_path: Path) -> None:
    rig = Rig()
    loop = Loop(rig, tmp_path)
    store.save(tmp_path, rig.watcher.baseline()[0])
    rig.world.pause = "1"  # waits, does not wake

    loop.hooks.append(lambda now: escalation(rig.world, 20, 31) if len(loop.slept) == 6 else None)
    assert loop.runner.loop(300) == cli.EXIT_NEWS
    assert [line["novedad"] for line in loop.lines()] == ["pausa-puesta", "escalado"]
    assert loop.slept[:6] == [300] * 6
    saved = store.load(tmp_path)
    assert saved["pendientes"] == []
    assert (tmp_path / store.BEAT_FILE).read_text().strip()
    assert (tmp_path / store.LOG_FILE).read_text().count("\n") == 2


def test_a_restart_after_news_repeats_nothing(tmp_path: Path) -> None:
    rig = Rig()
    escalation(rig.world, 20, -10)
    store.save(tmp_path, rig.watcher.baseline(since=rig.time() - timedelta(hours=1))[0])
    first = Loop(rig, tmp_path)
    assert first.runner.loop(300) == cli.EXIT_NEWS
    assert [line["novedad"] for line in first.lines()] == ["escalado"]
    rig.watcher = rig.make()
    second = Loop(rig, tmp_path)

    def minutes(now) -> float:
        return (now - T0).total_seconds() / 60

    def later(now) -> None:
        if len(second.slept) == 3:
            rig.world.issue(99, minutes(now))  # not a task: no news
        if len(second.slept) == 20:
            escalation(rig.world, 21, minutes(now))

    second.hooks.append(later)
    assert second.runner.loop(300) == cli.EXIT_NEWS
    assert [line.get("issue") for line in second.lines()] == [21]
    assert len(second.slept) == 20


def test_an_outage_gives_one_line_after_30_minutes_and_does_not_invent_news(
    tmp_path: Path,
) -> None:
    rig = Rig()
    store.save(tmp_path, rig.watcher.baseline()[0])
    rig.world.fail_from = 1
    rig.world.calls.clear()
    loop = Loop(rig, tmp_path)
    assert loop.runner.loop(300) == cli.EXIT_NEWS
    lines = loop.lines()
    assert [line["novedad"] for line in lines] == ["sin-conexion"]
    assert lines[0]["despierta"] is True
    assert sum(loop.slept) >= 30 * 60
    assert max(loop.slept) <= cli.BACKOFF_MAX
    # relaunched while still down: silent
    again = Loop(rig, tmp_path)
    again.hooks.append(
        lambda now: setattr(rig.world, "fail_from", None) if len(again.slept) == 8 else None
    )
    assert again.runner.loop(300) == cli.EXIT_NEWS
    assert [line["novedad"] for line in again.lines()] == ["conexion-recuperada"]


def test_an_outage_before_the_first_baseline_is_told_too(tmp_path: Path) -> None:
    rig = Rig()
    escalation(rig.world, 20, -60)  # waiting already, for the baseline
    rig.world.fail_from = 0  # GitHub never answered: there is no state at all
    loop = Loop(rig, tmp_path)
    assert loop.runner.loop(300) == cli.EXIT_NEWS
    assert [line["novedad"] for line in loop.lines()] == ["sin-conexion"]
    assert 30 * 60 <= sum(loop.slept) < 60 * 60
    assert store.load(tmp_path) is None  # still no baseline
    # relaunched while still down: silent; then GitHub answers and the baseline comes
    again = Loop(rig, tmp_path)
    again.hooks.append(
        lambda now: setattr(rig.world, "fail_from", None) if len(again.slept) == 8 else None
    )
    assert again.runner.loop(300) == cli.EXIT_NEWS
    lines = again.lines()
    assert [line["novedad"] for line in lines] == ["linea-base", "conexion-recuperada"]
    assert lines[0]["escalados"] == [20]
    assert not (tmp_path / store.OUTAGE_FILE).exists()


def test_once_that_reaches_github_forgets_an_early_outage(tmp_path: Path) -> None:
    rig = Rig()
    store.save_outage(tmp_path, {"desde": "2026-12-30T08:00:00Z", "avisado": True, "tipo": "red"})
    assert Loop(rig, tmp_path).runner.once() == cli.EXIT_NEWS
    assert not (tmp_path / store.OUTAGE_FILE).exists()
    loop = Loop(rig, tmp_path)
    loop.hooks.append(lambda now: escalation(rig.world, 20, 10) if len(loop.slept) == 1 else None)
    assert loop.runner.loop(300) == cli.EXIT_NEWS
    assert [line["novedad"] for line in loop.lines()] == ["escalado"]


def test_no_session_in_gh_goes_to_the_phone(tmp_path: Path) -> None:
    rig = Rig()
    store.save(tmp_path, rig.watcher.baseline()[0])
    rig.world.fail_from = 1
    rig.world.fail_with = "gh: Bad credentials (HTTP 401)"
    loop = Loop(rig, tmp_path)
    loop.runner.loop(300)
    assert loop.lines()[0]["novedad"] == "gh-sin-sesion"
    assert loop.lines()[0]["aviso"] == "ya"


def test_once_without_github_exits_4_and_changes_nothing(tmp_path: Path) -> None:
    rig = Rig()
    saved = rig.watcher.baseline()[0]
    store.save(tmp_path, saved)
    rig.world.fail_from = 1
    loop = Loop(rig, tmp_path)
    assert loop.runner.once() == cli.EXIT_OFFLINE
    assert loop.out.getvalue() == ""
    assert "GitHub no responde" in loop.err.getvalue()
    assert store.load(tmp_path) == saved


def test_once_flushes_what_was_waiting(tmp_path: Path) -> None:
    rig = Rig()
    s = rig.watcher.baseline()[0]
    s["pendientes"] = [{"novedad": "pausa-puesta", "despierta": False}]
    store.save(tmp_path, s)
    loop = Loop(rig, tmp_path)
    assert loop.runner.once() == cli.EXIT_NEWS
    assert [line["novedad"] for line in loop.lines()] == ["pausa-puesta"]
    assert store.load(tmp_path)["pendientes"] == []


def test_a_broken_state_starts_again_and_says_so(tmp_path: Path) -> None:
    rig = Rig()
    escalation(rig.world, 83, -60)
    (tmp_path / store.STATE_FILE).write_text("{roto")
    loop = Loop(rig, tmp_path)
    assert loop.runner.once() == cli.EXIT_NEWS
    line = loop.lines()[0]
    assert line["novedad"] == "linea-base"
    assert line["texto"].startswith("Estado roto")
    assert line["escalados"] == [83]


def test_first_start_tells_an_escalation_from_before() -> None:
    rig = Rig()
    escalation(rig.world, 83, -24 * 60)
    data = rig.start()[0].as_dict()
    assert data["escalados"] == [83]


# ── the program itself ─────────────────────────────────────────────────────


def git_project(tmp_path: Path, remote: str = "https://github.com/dueno/repo.git") -> Path:
    project = tmp_path / "proyecto"
    project.mkdir()
    subprocess.run(["git", "init", "-q", str(project)], check=True)
    subprocess.run(["git", "-C", str(project), "remote", "add", "origin", remote], check=True)
    return project


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(WATCHER), *args], capture_output=True, text=True, timeout=30
    )


def test_without_tracking_file_it_exits_2_with_one_line(tmp_path: Path) -> None:
    project = git_project(tmp_path)
    done = run(["--proyecto", str(project), "--una-vez"])
    assert done.returncode == cli.EXIT_CONFIG
    line = json.loads(done.stdout)
    assert line["novedad"] == "seguimiento-ilegible"
    assert "no existe" in line["texto"]


def test_without_a_github_remote_it_exits_2(tmp_path: Path) -> None:
    project = git_project(tmp_path, remote="https://example.com/x.git")
    done = run(["--proyecto", str(project), "--una-vez"])
    assert done.returncode == cli.EXIT_CONFIG


def test_the_state_goes_inside_git_by_default(tmp_path: Path) -> None:
    project = git_project(tmp_path)
    assert store.default_dir(project) == (project / ".git" / "director-vigilante").resolve()


def test_a_second_watcher_exits_3(tmp_path: Path) -> None:
    project = git_project(tmp_path)
    tracking = tmp_path / "seg.json"
    tracking.write_text(json.dumps({"version": 1, "hito": 1, "desde": "2026-12-30"}))
    folder = tmp_path / "estado"
    handle = store.lock(folder)
    try:
        done = run(
            [
                "--proyecto",
                str(project),
                "--estado",
                str(folder),
                "--seguimiento",
                str(tracking),
                "--una-vez",
            ]
        )
    finally:
        handle.close()
    assert done.returncode == cli.EXIT_BUSY
    assert json.loads(done.stdout)["novedad"] == "ya-vigila"


def test_main_runs_once_with_an_injected_github(tmp_path: Path, capsys) -> None:
    project = git_project(tmp_path)
    tracking = tmp_path / "seg.json"
    tracking.write_text(json.dumps({"version": 1, "hito": HITO, "desde": "2026-12-29"}))
    world = World()
    escalation(world, 83, -60)
    rig = Rig(world)
    code = cli.main(
        [
            "--proyecto",
            str(project),
            "--estado",
            str(tmp_path / "e"),
            "--seguimiento",
            str(tracking),
            "--una-vez",
        ],
        gh=Gh(runner=world),
        clock=Clock(now=rig.time, zone=UTC),
    )
    assert code == cli.EXIT_NEWS
    assert json.loads(capsys.readouterr().out)["escalados"] == [83]
    code = cli.main(
        [
            "--proyecto",
            str(project),
            "--estado",
            str(tmp_path / "e"),
            "--seguimiento",
            str(tracking),
            "--resumen",
        ],
        gh=Gh(runner=world),
        clock=Clock(now=rig.time, zone=UTC),
    )
    figures = json.loads(capsys.readouterr().out)
    assert figures["aproximado"] is True and figures["hito"] == HITO


@pytest.mark.parametrize("flag", ["--una-vez", "--ping-ya", "--resumen"])
def test_help_and_modes_parse(flag: str) -> None:
    args = cli.parser().parse_args([flag])
    assert args is not None


def test_watcher_settings_dataclass_is_plain() -> None:
    settings = Settings("dueno/repo", Path("/p"), Path("/p/s.json"), Path("/h"))
    assert Watcher(Gh(), settings).repo == "dueno/repo"
    assert mark("aviso", 1, "cierre", "orquestador").startswith("<!-- menairos")
    assert config().milestone == HITO
