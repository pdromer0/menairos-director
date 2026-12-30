"""One cycle of the watcher: read GitHub, compare with the saved state, give the news.

Everything is read first; the state is changed on a copy that is only kept when every call
answered, so a failed call changes nothing and gives no news.
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from . import marks, usage
from .config import Config, ConfigError
from .gh import NOT_FOUND, Gh, GhError
from .news import News

OVERLAP = timedelta(minutes=2)
RECOVERY = timedelta(minutes=10)
PING_EVERY = timedelta(hours=1)
CONFIRM = timedelta(minutes=10)
USAGE_EVERY = timedelta(hours=1)
PENDING_MAX = 200
SEEN_KEEP = timedelta(days=2)
ORCHESTRATOR = "orquestador.yml"
SWEEP = "repaso.yml"
NEEDS_PEDRO = "necesita-pedro"
IN_PROGRESS = "en-curso"
TASK_LABEL = "tipo:tarea"
CHECKS = ("politica", "revision", "ci", "CodeQL")
# Head states looked at again every cycle, until they settle (or while held).
WATCHED_HEADS = ("pendiente", "retenido", "retenido-espera", "cierre-pendiente")
# Head states told to Pedro, once per head.
TOLD_HEADS = ("retenido", "cierre-listo")
APP_CHECKS = ("politica", "revision")
APP_SLUG = "menairos-agente"
HELD_PREFIX = "Retenido"
CLOSING_TITLE = re.compile(r"chore: cierre del hito ([0-9]+)")
SPEND_TARGET = 0.25


def iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def moment(text: str | None) -> datetime | None:
    if not text:
        return None
    try:
        value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def new_state(repo: str, now: datetime) -> dict[str, Any]:
    return {
        "version": 1,
        "repo": repo,
        "creado": iso(now),
        "cursor": iso(now),
        "vistos": {},
        "ejecuciones": {ORCHESTRATOR: iso(now), SWEEP: iso(now)},
        "ejecuciones_vistas": {},
        "prs": {},
        "cabezas": {},
        "pausa": None,
        "ultimos": {},
        "avisos": None,
        "recuperaciones": [],
        "hito": None,
        "sesiones": [],
        "tokens": {},
        "sin_metricas": 0,
        "umbrales": [],
        "esperas": {},
        "paradas": {},
        "pendientes": [],
        "dia": {"fecha": None, "cuenta": {}},
        "resumen": None,
        "gasto_aviso": None,
        "ping": {"siguiente": iso(now + PING_EVERY)},
        "seguimiento_issue": None,
        "tareas_hechas": None,
        "director": None,
        "config_error": None,
        "sin_red": {"desde": None, "avisado": False, "tipo": None},
        "fallos": {},
        "recontar": False,
        "linea_base": None,
        "desde_resumen": {},
    }


@dataclass
class Clock:
    now: Callable[[], datetime] = lambda: datetime.now(UTC)
    zone: Any = None  # None: the machine's local time

    def local(self, value: datetime) -> datetime:
        return value.astimezone(self.zone) if self.zone else value.astimezone()


@dataclass
class Settings:
    repo: str
    project: Path
    tracking: Path
    home: Path


ConfigLoader = Callable[[Path], Config]
UsageReader = Callable[[Path, Path, date], usage.Usage]


class Watcher:
    def __init__(
        self,
        gh: Gh,
        settings: Settings,
        clock: Clock | None = None,
        load_config: ConfigLoader | None = None,
        read_usage: UsageReader | None = None,
    ) -> None:
        from . import config as config_module

        self.gh = gh
        self.settings = settings
        self.clock = clock or Clock()
        self.load_config = load_config or config_module.load
        self.read_usage = read_usage or usage.director_usage
        self.repo = settings.repo

    # ── paths ──────────────────────────────────────────────────────────────

    def _path(self, tail: str) -> str:
        return f"repos/{self.repo}/{tail}"

    def _url(self, number: int | None, pull: bool = False) -> str | None:
        if number is None:
            return None
        kind = "pull" if pull else "issues"
        return f"https://github.com/{self.repo}/{kind}/{number}"

    # ── config ─────────────────────────────────────────────────────────────

    def _config(self, s: dict[str, Any], news: list[News]) -> Config | None:
        try:
            config = self.load_config(self.settings.tracking)
        except ConfigError as error:
            text = str(error)
            if s.get("config_error") != text:
                s["config_error"] = text
                news.append(News("seguimiento-ilegible", f"seguimiento.json no vale: {text}", {}))
            return None
        s["config_error"] = None
        if s.get("hito") != config.milestone:
            s["hito"] = config.milestone
            s["sesiones"], s["tokens"], s["sin_metricas"] = [], {}, 0
            s["umbrales"], s["tareas_hechas"], s["seguimiento_issue"] = [], None, None
            s["recontar"] = True
        return config

    # ── the baseline ───────────────────────────────────────────────────────

    def baseline(self, since: datetime | None = None) -> tuple[dict[str, Any], list[News]]:
        """A first state. With `since`, a replay from then; without, now plus what is waiting."""
        now = self.clock.now()
        s = new_state(self.repo, now)
        news: list[News] = []
        config = self._config(s, news)
        if since is not None:
            s["cursor"] = iso(since)
            s["ejecuciones"] = {ORCHESTRATOR: iso(since), SWEEP: iso(since)}
            s["recontar"] = config is not None
            s["linea_base"] = False
            return s, news
        waiting: list[str] = []
        fields: dict[str, Any] = {}
        escalated = [
            item
            for item in self.gh.pages(self._path(f"issues?state=open&labels={NEEDS_PEDRO}"))
            if "pull_request" not in item
        ]
        fields["escalados"] = [item["number"] for item in escalated]
        for item in escalated:
            waiting.append(f"escalado #{item['number']}")
        pulls = self.gh.pages(self._path("pulls?state=open"))
        held, ready = [], []
        for pull in pulls:
            if not marks.is_app(pull):
                continue
            state = self._head_state(pull, config)
            s["cabezas"][str(pull["number"])] = {
                "sha": pull["head"]["sha"],
                "estado": state,
                "avisado": state in TOLD_HEADS,
            }
            if state == "retenido":
                held.append(pull["number"])
            if state == "cierre-listo":
                ready.append(pull["number"])
        fields["retenidos"] = held
        fields["cierres_listos"] = ready
        waiting += [f"PR #{number} retenido" for number in held]
        waiting += [f"PR de cierre #{number} listo" for number in ready]
        stalled = []
        for item in self.gh.pages(self._path(f"issues?state=open&labels={IN_PROGRESS}")):
            if "pull_request" in item:
                continue
            number = item["number"]
            if self._has_open_pull(number, pulls):
                continue
            comments = self.gh.pages(self._path(f"issues/{number}/comments"))
            last = None
            for comment in comments:
                mark = marks.app_mark(comment)
                if mark and mark.kind == "lanzamiento":
                    last = mark
            if not self._alive(last.run if last else None):
                stalled.append(number)
        fields["en_curso_sin_ejecucion"] = stalled
        waiting += [f"#{number} en-curso sin ejecución viva" for number in stalled]
        pause = self._pause()
        s["pausa"] = pause
        fields["pausa"] = pause
        if config is not None:
            self._find_tracking(s, config)
            self._recount(s, config, mark_seen=True)
            s["recontar"] = False
        s["cursor"] = iso(now)
        pause_text = {"no": "sin pausa", "1": "pausa puesta"}.get(pause, "pausa ilegible")
        text = f"Línea base: {pause_text}; " + (
            "esperando: " + ", ".join(waiting) if waiting else "nada esperando"
        )
        kind = "linea-base-con-esperas" if escalated or held or ready or stalled else "linea-base"
        news.append(News(kind, text, fields))
        s["linea_base"] = True
        return s, news

    # ── one cycle ──────────────────────────────────────────────────────────

    def cycle(
        self, state: dict[str, Any], force_ping: bool = False
    ) -> tuple[dict[str, Any], list[News]]:
        """The new state and this cycle's news (not yet split by whether they wake)."""
        now = self.clock.now()
        s = copy.deepcopy(state)
        news: list[News] = []
        config = self._config(s, news)
        since = (moment(s["cursor"]) or now) - OVERLAP
        stamp = iso(since)
        comments = self.gh.pages(
            self._path(f"issues/comments?since={stamp}&sort=updated&direction=asc")
        )
        issues = self.gh.pages(
            self._path(f"issues?state=all&since={stamp}&sort=updated&direction=asc")
        )
        pulls = self.gh.pages(self._path("pulls?state=open"))
        runs = {wf: self._runs(wf, s) for wf in (ORCHESTRATOR, SWEEP)}
        pause = self._pause()
        checks = {
            pull["number"]: self._checks(pull["head"]["sha"])
            for pull in pulls
            if marks.is_app(pull) and self._needs_checks(pull, s, config)
        }
        if config is not None and s.get("recontar"):
            self._recount(s, config)
            s["recontar"] = False
        newest = s["cursor"]
        for comment in sorted(comments, key=lambda c: (c.get("created_at", ""), c["id"])):
            newest = max(newest, comment.get("updated_at") or newest)
            self._comment(comment, s, config, news)
        for item in issues:
            newest = max(newest, item.get("updated_at") or newest)
            self._issue(item, s, config, news, since)
        self._pulls(pulls, checks, s, config, news)
        for workflow, items in runs.items():
            self._workflow_runs(workflow, items, s, news)
        self._recoveries(s, news, now)
        self._pause_news(pause, s, news)
        if config is not None:
            self._waits(config, s, news, now)
            self._budget(config, s, news, now)
        due = moment(s["ping"].get("siguiente")) or now
        if force_ping or now >= due:
            self._ping(s, config, pulls, news, now, confirm=not force_ping)
        self._count_day(s, news, now)
        self._daily(config, s, news, now)
        s["cursor"] = min(newest, iso(now))
        self._prune(s, now)
        return s, news

    # ── reading ────────────────────────────────────────────────────────────

    def _runs(self, workflow: str, s: dict[str, Any]) -> list[dict[str, Any]]:
        floor = s["ejecuciones"].get(workflow) or s["cursor"]

        def older(chunk: list[Any]) -> bool:
            return any((run.get("created_at") or "") < floor for run in chunk)

        try:
            return self.gh.pages(
                self._path(f"actions/workflows/{workflow}/runs?"),
                key="workflow_runs",
                stop=older,
            )
        except GhError as error:
            if error.kind == NOT_FOUND:
                return []
            raise

    def _pause(self) -> str:
        data = self.gh.optional(self._path("actions/variables/MENAIROS_PAUSA"))
        if data is None:
            return "no"
        if not isinstance(data, dict) or not isinstance(data.get("value"), str):
            return "ilegible"
        value = data["value"].strip()
        if value == "":
            return "no"
        return "1" if value == "1" else "ilegible"

    def _checks(self, sha: str) -> dict[str, dict[str, Any]]:
        runs = self.gh.pages(self._path(f"commits/{sha}/check-runs?"), key="check_runs")
        latest: dict[str, dict[str, Any]] = {}
        for run in runs:
            name = run.get("name")
            if name not in CHECKS:
                continue
            if name in APP_CHECKS and (run.get("app") or {}).get("slug") != APP_SLUG:
                continue
            if name not in latest or run.get("id", 0) > latest[name].get("id", 0):
                latest[name] = run
        return latest

    def _alive(self, run: int | None) -> bool:
        if run is None:
            return False
        data = self.gh.optional(self._path(f"actions/runs/{run}"))
        return bool(data) and data.get("status") != "completed"

    @staticmethod
    def _has_open_pull(issue: int, pulls: list[dict[str, Any]]) -> bool:
        return any(marks.closes(pull.get("body")) == issue for pull in pulls)

    # ── comments ───────────────────────────────────────────────────────────

    def _last(self, s: dict[str, Any], issue: int | None) -> dict[str, Any]:
        return s["ultimos"].setdefault(str(issue), {})

    def _comment(
        self, comment: dict[str, Any], s: dict[str, Any], config: Config | None, news: list[News]
    ) -> None:
        ident = str(comment["id"])
        if ident in s["vistos"]:
            return
        s["vistos"][ident] = comment.get("created_at") or s["cursor"]
        mark = marks.app_mark(comment)
        if mark is None:
            return
        issue = marks.issue_number(comment)
        when = comment.get("created_at") or iso(self.clock.now())
        body = comment.get("body") or ""
        data = {"hito": mark.milestone, "tarea": mark.task, "issue": issue, "url": self._url(issue)}
        last = self._last(s, issue)
        if mark.kind == "lanzamiento":
            last["lanzamiento"] = when
            last["lanzamiento_run"] = mark.run
        elif mark.kind == "escalado":
            last["escalado"] = when
            news.append(
                News("escalado", f"{mark.task} escalada (#{issue}): necesita a Pedro", data)
            )
        elif mark.kind == "recordatorio":
            news.append(
                News(
                    "recordatorio",
                    f"Recordatorio: el escalado de {mark.task} (#{issue}) sigue sin respuesta",
                    data,
                )
            )
        elif mark.kind == "fallo":
            reason = marks.failure_reason(body) or "desconocido"
            last["fallo"] = when
            last["fallo_run"] = mark.run
            s["fallos"][str(mark.run)] = {"issue": issue, "cuando": when}
            data = {**data, "motivo": reason, "ejecucion": mark.run}
            urgent = reason in marks.URGENT_FAILURES
            text = f"Intento {mark.attempt} de {mark.task} ({mark.role}) fallido: {reason}"
            news.append(
                News("intento-fallido-urgente" if urgent else "intento-fallido", text, data)
            )
        elif mark.kind == "aviso" and mark.role == "orquestador":
            s["avisos"] = max(s.get("avisos") or "", when)
            code = marks.notice_code(mark, body, when[:10])
            data = {**data, "codigo": code}
            kind = "aviso-menairos-menor" if code == "presupuesto-aviso" else "aviso-menairos"
            news.append(News(kind, f"Aviso de Menairos en el hito {mark.milestone}: {code}", data))
        if config is not None and mark.milestone == config.milestone:
            self._session(mark, issue, body, s)

    def _session(self, mark: marks.Mark, issue: int | None, body: str, s: dict[str, Any]) -> None:
        if mark.kind not in ("metricas", "fallo"):
            return
        key = f"{issue}|{mark.role}|{mark.run}|{mark.attempt}|{mark.digest}"
        if key not in s["sesiones"]:
            s["sesiones"].append(key)
        if mark.kind == "metricas":
            rows = marks.metrics_models(body)
            if not rows:
                s["sin_metricas"] += 1
            for model, *counts in rows:
                total = s["tokens"].setdefault(model, [0, 0, 0, 0])
                for index, value in enumerate(counts):
                    total[index] += value

    def _recount(self, s: dict[str, Any], config: Config, mark_seen: bool = False) -> None:
        """The milestone's sessions from its start (`desde`): once, paged. `mark_seen` (only
        the baseline) also takes those comments as already told."""
        stamp = f"{config.since.isoformat()}T00:00:00Z"
        comments = self.gh.pages(
            self._path(f"issues/comments?since={stamp}&sort=created&direction=asc"), limit=30
        )
        for comment in comments:
            mark = marks.app_mark(comment)
            issue = marks.issue_number(comment)
            if mark is None:
                continue
            when = comment.get("created_at") or ""
            last = self._last(s, issue)
            if mark.kind == "lanzamiento":
                last["lanzamiento"], last["lanzamiento_run"] = when, mark.run
            elif mark.kind == "escalado":
                last["escalado"] = when
            elif mark.kind == "fallo":
                last["fallo"], last["fallo_run"] = when, mark.run
                s["fallos"][str(mark.run)] = {"issue": issue, "cuando": when}
            if mark.milestone == config.milestone:
                self._session(mark, issue, comment.get("body") or "", s)
            if mark_seen:
                s["vistos"][str(comment["id"])] = when

    # ── issues and pull requests ───────────────────────────────────────────

    def _issue(
        self,
        item: dict[str, Any],
        s: dict[str, Any],
        config: Config | None,
        news: list[News],
        since: datetime,
    ) -> None:
        number = item["number"]
        if "pull_request" in item:
            if marks.is_app(item):
                self._app_pull(item, s, config, news, since)
            return
        mark = marks.app_mark(item)
        if mark is None or mark.kind != "seguimiento" or config is None:
            return
        if mark.milestone != config.milestone:
            return
        s["seguimiento_issue"] = number
        rows = marks.tracking_rows(item.get("body") or "")
        done = bool(rows) and all(row.state == "hecha" for row in rows)
        if done and not s.get("tareas_hechas"):
            news.append(
                News(
                    "tareas-hechas",
                    f"Todas las tareas del hito {config.milestone} están hechas ({len(rows)})",
                    {"hito": config.milestone, "issue": number, "url": self._url(number)},
                )
            )
        s["tareas_hechas"] = done

    def _app_pull(
        self,
        item: dict[str, Any],
        s: dict[str, Any],
        config: Config | None,
        news: list[News],
        since: datetime,
    ) -> None:
        number = item["number"]
        key = str(number)
        merged = bool((item.get("pull_request") or {}).get("merged_at"))
        closing = CLOSING_TITLE.fullmatch(item.get("title") or "")
        task_issue = marks.closes(item.get("body"))
        previous = s["prs"].get(key)
        s["prs"][key] = {"fusionado": merged, "issue": task_issue}
        created = moment(item.get("created_at"))
        merged_at = moment((item.get("pull_request") or {}).get("merged_at"))
        data = {"pr": number, "issue": task_issue, "url": self._url(number, pull=True)}
        if previous is None and not merged and created and created >= since:
            label = f"el cierre del hito {closing[1]}" if closing else f"#{task_issue}"
            news.append(News("pr-abierto", f"La App abrió el PR #{number} de {label}", data))
        was_merged = bool(previous and previous.get("fusionado"))
        if merged and not was_merged and merged_at and merged_at >= since:
            if closing:
                news.append(
                    News(
                        "hito-cerrado",
                        f"Hito {closing[1]} cerrado: PR de cierre #{number} fusionado",
                        {**data, "hito": int(closing[1])},
                    )
                )
            else:
                news.append(
                    News("tarea-fusionada", f"PR #{number} fusionado (issue #{task_issue})", data)
                )

    def _needs_checks(self, pull: dict[str, Any], s: dict[str, Any], config: Config | None) -> bool:
        head = s["cabezas"].get(str(pull["number"]))
        if head is None or head.get("sha") != pull["head"]["sha"]:
            return True
        return head.get("estado") in WATCHED_HEADS

    def _closing_branch(self, pull: dict[str, Any], config: Config | None) -> bool:
        ref = (pull.get("head") or {}).get("ref") or ""
        return bool(re.fullmatch(r"chore/h[0-9]+-cierre", ref))

    def _evaluate(self, checks: dict[str, dict[str, Any]], closing: bool) -> str:
        def done(name: str) -> bool:
            return name in checks and checks[name].get("status") == "completed"

        def conclusion(name: str) -> str | None:
            return checks[name].get("conclusion") if name in checks else None

        politica = checks.get("politica")
        held = (
            politica is not None
            and politica.get("status") == "completed"
            and politica.get("conclusion") == "failure"
            and ((politica.get("output") or {}).get("title") or "").startswith(HELD_PREFIX)
        )
        pending = not done("politica") or any(name in checks and not done(name) for name in CHECKS)
        if closing:
            if pending or not done("revision") or not done("ci"):
                return "cierre-pendiente"
            ok = (
                all(conclusion(name) == "success" for name in ("ci", "CodeQL") if name in checks)
                and conclusion("revision") in ("success", "neutral")
                and conclusion("politica") in ("success", "failure")
            )
            return "cierre-listo" if ok else "cierre-otro"
        if held:
            green = (
                conclusion("revision") in ("success", "neutral")
                and conclusion("ci") == "success"
                and ("CodeQL" not in checks or conclusion("CodeQL") == "success")
                and all(done(name) for name in ("revision", "ci"))
                and ("CodeQL" not in checks or done("CodeQL"))
            )
            # Only Pedro is missing: anything else (a review asking for changes, a check
            # still running) would bring a new head and void his approval.
            return "retenido" if green else "retenido-espera"
        return "pendiente" if pending else "libre"

    def _head_state(self, pull: dict[str, Any], config: Config | None) -> str:
        checks = self._checks(pull["head"]["sha"])
        return self._evaluate(checks, self._closing_branch(pull, config))

    def _pulls(
        self,
        pulls: list[dict[str, Any]],
        checks: dict[int, dict[str, dict[str, Any]]],
        s: dict[str, Any],
        config: Config | None,
        news: list[News],
    ) -> None:
        open_numbers = set()
        for pull in pulls:
            if not marks.is_app(pull):
                continue
            number = pull["number"]
            open_numbers.add(str(number))
            if number not in checks:
                continue
            sha = pull["head"]["sha"]
            closing = self._closing_branch(pull, config)
            state = self._evaluate(checks[number], closing)
            previous = s["cabezas"].get(str(number)) or {}
            told = bool(previous.get("avisado")) and previous.get("sha") == sha
            tell = state in TOLD_HEADS and not told
            s["cabezas"][str(number)] = {"sha": sha, "estado": state, "avisado": told or tell}
            if not tell:
                continue
            issue = marks.closes(pull.get("body"))
            data = {"pr": number, "issue": issue, "cabeza": sha, "url": self._url(number, True)}
            if state == "retenido":
                news.append(
                    News("retenido", f"PR #{number} retenido por politica: falta tu aprobado", data)
                )
            else:
                text = f"PR de cierre #{number}: checks hechos, te toca el siguiente paso"
                news.append(News("cierre-listo", text, data))
        for number in list(s["cabezas"]):
            if number not in open_numbers:
                del s["cabezas"][number]

    # ── runs and recoveries ────────────────────────────────────────────────

    @staticmethod
    def _picked_up(s: dict[str, Any], issue: Any, since: str) -> bool:
        """Something came after `since` in that issue: a new launch or an escalation."""
        last = s["ultimos"].get(str(issue), {})
        return max(last.get("lanzamiento") or "", last.get("escalado") or "") > since

    def _pending_failures(self, s: dict[str, Any]) -> list[int]:
        """Issues whose last failure has no launch nor escalation after it."""
        found = []
        for issue, last in s["ultimos"].items():
            failure = last.get("fallo")
            if not failure or not issue.isdigit():
                continue
            later = max(last.get("lanzamiento") or "", last.get("escalado") or "")
            if later < failure:
                found.append(int(issue))
        return sorted(found)

    def _workflow_runs(
        self, workflow: str, runs: list[dict[str, Any]], s: dict[str, Any], news: list[News]
    ) -> None:
        seen = s["ejecuciones_vistas"]
        floor = s["ejecuciones"].get(workflow) or s["cursor"]
        oldest_open = None
        newest = floor
        for run in sorted(runs, key=lambda r: r.get("created_at") or ""):
            created = run.get("created_at") or ""
            if created < floor:
                continue
            newest = max(newest, created)
            if run.get("status") != "completed":
                oldest_open = created if oldest_open is None else min(oldest_open, created)
                continue
            ident = str(run["id"])
            if ident in seen:
                continue
            seen[ident] = created
            if run.get("conclusion") != "failure":
                continue
            when = run.get("updated_at") or created
            url = run.get("html_url")
            if workflow == ORCHESTRATOR:
                issue = (s["fallos"].get(str(run["id"])) or {}).get("issue")
                s["recuperaciones"].append({"ejecucion": run["id"], "issue": issue, "desde": when})
            else:
                failed = s["fallos"].get(str(run["id"]))
                if failed:
                    picked = self._picked_up(s, failed["issue"], failed["cuando"])
                    pending = [] if picked else [failed["issue"]]
                else:
                    pending = self._pending_failures(s)
                data = {"ejecucion": run["id"], "issues": pending, "url": url}
                if pending:
                    listed = ", ".join(f"#{number}" for number in pending)
                    news.append(
                        News(
                            "repaso-fallido",
                            f"El repaso falló con sesiones fallidas sin recoger ({listed})",
                            data,
                        )
                    )
                else:
                    news.append(
                        News(
                            "repaso-fallido-sin-pendiente",
                            "El repaso falló (sin nada pendiente)",
                            data,
                        )
                    )
        s["ejecuciones"][workflow] = oldest_open or newest

    def _recoveries(self, s: dict[str, Any], news: list[News], now: datetime) -> None:
        left = []
        for item in s["recuperaciones"]:
            since = item["desde"]
            issue = item.get("issue")
            if issue is None:
                issue = (s["fallos"].get(str(item["ejecucion"])) or {}).get("issue")
                item["issue"] = issue
            lasts = [s["ultimos"].get(str(issue), {})] if issue else list(s["ultimos"].values())
            recovered = (
                any(
                    max(last.get("lanzamiento") or "", last.get("escalado") or "") > since
                    for last in lasts
                )
                or (s.get("avisos") or "") > since
            )
            if recovered:
                continue
            started = moment(since) or now
            if now - started >= RECOVERY:
                where = f" (#{issue})" if issue else ""
                news.append(
                    News(
                        "orquestador-sin-recuperar",
                        f"El orquestador falló{where} y en 10 min nada lo ha recogido",
                        {"ejecucion": item["ejecucion"], "issue": issue, "url": self._url(issue)},
                    )
                )
                continue
            left.append(item)
        s["recuperaciones"] = left

    # ── pause, waits, budget ───────────────────────────────────────────────

    def _pause_news(self, pause: str, s: dict[str, Any], news: list[News]) -> None:
        before = s.get("pausa")
        s["pausa"] = pause
        if before is None or before == pause:
            return
        if pause == "ilegible":
            news.append(News("pausa-ilegible", "MENAIROS_PAUSA tiene un valor que no es 1", {}))
        elif pause == "1":
            news.append(News("pausa-puesta", "Pausa puesta (MENAIROS_PAUSA=1)", {}))
        else:
            news.append(News("pausa-quitada", "Pausa quitada", {}))

    def _waits(self, config: Config, s: dict[str, Any], news: list[News], now: datetime) -> None:
        for wait in config.waits:
            if wait.state != "activa" or now < wait.due:
                continue
            fired = s["esperas"].setdefault(wait.id, [])
            due = iso(wait.due)
            if due in fired:
                continue
            fired.append(due)
            times = len(fired)
            kind = "espera-vencida" if times == 1 else "espera-vencida-otra-vez"
            text = f"Vencida ({times}.ª vez): {wait.what}. Si no: {wait.otherwise}"
            data = {"id": wait.id, "vez": times, "para": due, "tarea": wait.task}
            news.append(News(kind, text, data))

    def director(self, config: Config, s: dict[str, Any], now: datetime) -> dict[str, Any]:
        cached = s.get("director")
        fresh = cached and (moment(cached.get("leido")) or now) > now - USAGE_EVERY
        if cached and fresh and cached.get("desde") == config.since.isoformat():
            return cached
        found = self.read_usage(self.settings.home, self.settings.project, config.since)
        data = {
            "leido": iso(now),
            "desde": config.since.isoformat(),
            "sesiones": found.sessions if found.readable else None,
            "usd": found.usd() if found.readable else None,
        }
        s["director"] = data
        return data

    def spend(self, config: Config, s: dict[str, Any], now: datetime) -> dict[str, Any]:
        director = self.director(config, s, now)
        menairos_usd: float | None = 0.0
        for model, counts in s["tokens"].items():
            value = usage.cost(model, counts)
            menairos_usd = None if value is None or menairos_usd is None else menairos_usd + value
        menairos_sessions = len(s["sesiones"])
        director_sessions = director.get("sesiones")
        total = menairos_sessions + (director_sessions or 0)
        share = None
        if director.get("usd") is not None and menairos_usd is not None:
            whole = director["usd"] + menairos_usd
            share = round(director["usd"] / whole, 3) if whole > 0 else None
        return {
            "hito": config.milestone,
            "sesiones_menairos": menairos_sessions,
            "sesiones_director": director_sessions,
            "sesiones": total,
            "limite": config.limit,
            "sin_metricas": s["sin_metricas"],
            "parte_director": share,
            "aproximado": True,
            "precios": f"{usage.PRICES_URL} ({usage.PRICES_DATE})",
        }

    def _budget(self, config: Config, s: dict[str, Any], news: list[News], now: datetime) -> None:
        if not config.limit:
            return
        figures = self.spend(config, s, now)
        used = figures["sesiones"]
        for percent in (80, 100):
            mark = str(percent)
            if mark in s["umbrales"] or used * 100 < percent * config.limit:
                continue
            s["umbrales"].append(mark)
            text = (
                f"Presupuesto del hito {config.milestone} al {percent} %: {used} de "
                f"{config.limit} sesiones ({figures['sesiones_menairos']} de Menairos y "
                f"{figures['sesiones_director'] or 0} del director)"
            )
            news.append(News(f"presupuesto-{percent}", text, figures))

    # ── ping ───────────────────────────────────────────────────────────────

    def _ping(
        self,
        s: dict[str, Any],
        config: Config | None,
        pulls: list[dict[str, Any]],
        news: list[News],
        now: datetime,
        confirm: bool,
    ) -> None:
        live = []
        for status in ("in_progress", "queued"):
            data = self.gh.get(self._path(f"actions/runs?status={status}&per_page=100")) or {}
            live += data.get("workflow_runs") or []
        excluded: set[str] = set()
        for item in s["recuperaciones"]:
            excluded.add(str(item.get("issue")))
        if config is not None:
            for wait in config.waits:
                if wait.state == "activa" and wait.task:
                    excluded.add(wait.task.lstrip("#"))
        suspects: dict[str, tuple[str, dict[str, Any]]] = {}
        for item in self.gh.pages(self._path(f"issues?state=open&labels={IN_PROGRESS}")):
            if "pull_request" in item:
                continue
            number = item["number"]
            if self._has_open_pull(number, pulls) or str(number) in excluded:
                continue
            run = self._last(s, number).get("lanzamiento_run")
            alive = self._alive(run) if run else bool(live)
            if not alive:
                suspects[f"en-curso:{number}"] = (
                    f"Parada: #{number} en-curso sin ninguna ejecución viva",
                    {"issue": number, "url": self._url(number)},
                )
        tracking = s.get("seguimiento_issue")
        if config is not None and tracking is None:
            tracking = self._find_tracking(s, config)
        if tracking and s.get("pausa") == "no" and not live and not s["recuperaciones"]:
            item = self.gh.optional(self._path(f"issues/{tracking}")) or {}
            rows = marks.tracking_rows(item.get("body") or "") if marks.is_app(item) else []
            ready = [
                row
                for row in rows
                if row.state == "pendiente"
                and row.step == "lista"
                and row.task not in excluded
                and str(row.issue) not in excluded
            ]
            if ready:
                names = ", ".join(row.task for row in ready)
                suspects["listas"] = (
                    f"Parada: {len(ready)} tareas listas ({names}), sin pausa y nada en marcha",
                    {"tareas": [row.task for row in ready]},
                )
        stops = s["paradas"]
        again = False
        for key, (text, data) in suspects.items():
            entry = stops.setdefault(key, {"visto": iso(now), "avisado": False})
            first = moment(entry["visto"]) or now
            if entry["avisado"]:
                continue
            if confirm and now - first < CONFIRM:
                again = True
                continue
            entry["avisado"] = True
            news.append(News("parada", text, data))
        for key in list(stops):
            if key not in suspects:
                del stops[key]
        s["ping"]["siguiente"] = iso(now + (CONFIRM if again else PING_EVERY))

    def _find_tracking(self, s: dict[str, Any], config: Config) -> int | None:
        for item in self.gh.pages(self._path("issues?state=open"), limit=3):
            mark = marks.app_mark(item)
            if (
                mark
                and mark.kind == "seguimiento"
                and mark.milestone == config.milestone
                and "pull_request" not in item
            ):
                s["seguimiento_issue"] = item["number"]
                return item["number"]
        return None

    # ── daily summary and housekeeping ─────────────────────────────────────

    def _count_day(self, s: dict[str, Any], news: list[News], now: datetime) -> None:
        today = self.clock.local(now).date().isoformat()
        day = s["dia"]
        if day.get("fecha") != today:
            day["fecha"], day["cuenta"] = today, {}
        for item in news:
            day["cuenta"][item.public] = day["cuenta"].get(item.public, 0) + 1
            s["desde_resumen"][item.public] = s["desde_resumen"].get(item.public, 0) + 1

    def _daily(
        self, config: Config | None, s: dict[str, Any], news: list[News], now: datetime
    ) -> None:
        local = self.clock.local(now)
        at = config.summary_at if config else None
        if at is None or local.time() < at or s.get("resumen") == local.date().isoformat():
            return
        counts = dict(s.get("desde_resumen") or {})
        s["resumen"] = local.date().isoformat()
        figures = self.spend(config, s, now)
        share = figures["parte_director"]
        if share is not None and share > SPEND_TARGET and s.get("gasto_aviso") != s["resumen"]:
            s["gasto_aviso"] = s["resumen"]
            text = f"El director lleva el {share:.0%} del gasto del hito (aprox.; objetivo ≤ 25 %)"
            news.append(News("gasto-director", text, {"parte_director": share}))
            counts["gasto-director"] = counts.get("gasto-director", 0) + 1
        if not counts:
            return
        listed = ", ".join(f"{name} {times}" for name, times in sorted(counts.items()))
        limit = f" de {figures['limite']}" if figures["limite"] else ""
        part = f"; director {share:.0%} (aprox.)" if share is not None else ""
        text = f"Resumen del día: {listed}. Sesiones {figures['sesiones']}{limit}{part}"
        news.append(News("resumen-dia", text, {"cuenta": counts, **figures}))
        s["desde_resumen"] = {}

    def _prune(self, s: dict[str, Any], now: datetime) -> None:
        floor = iso(now - SEEN_KEEP)
        s["vistos"] = {k: v for k, v in s["vistos"].items() if v >= floor}
        s["ejecuciones_vistas"] = {k: v for k, v in s["ejecuciones_vistas"].items() if v >= floor}
        week = iso(now - timedelta(days=7))
        s["fallos"] = {k: v for k, v in s["fallos"].items() if (v.get("cuando") or "") >= week}

    # ── after a cycle ──────────────────────────────────────────────────────

    @staticmethod
    def split(s: dict[str, Any], found: list[News], flush: bool) -> list[dict[str, Any]]:
        """What to print now: nothing if no news wakes (they wait in the state), unless `flush`."""
        if not found and not (flush and s["pendientes"]):
            return []
        if flush or any(item.wakes for item in found):
            out = s["pendientes"] + [item.as_dict() for item in found]
            s["pendientes"] = []
            return out
        s["pendientes"] = (s["pendientes"] + [item.as_dict() for item in found])[-PENDING_MAX:]
        return []
