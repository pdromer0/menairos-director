"""A fake GitHub for the watcher's tests: answers `gh api` paths from a small world.

Synthetic data only (`dueno/repo`). It honours `since`, `per_page` and `page`, filters by label
and status, and can fail on purpose (network, 401, rate limit) from a given call on.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from urllib.parse import parse_qs, urlsplit

REPO = "dueno/repo"
APP = {"login": "menairos-agente[bot]", "type": "Bot"}
PEDRO = {"login": "persona", "type": "User"}
T0 = datetime(2026, 12, 30, 9, 0, tzinfo=UTC)


def at(minutes: float) -> str:
    return (T0 + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


def mark(kind: str, hito: int, tarea: str, papel: str, intento: int = 1, run: int = 1) -> str:
    return (
        f"<!-- menairos:comentario tipo={kind} hito={hito} tarea={tarea} papel={papel} "
        f"intento={intento} ejecucion={run} huella=0123456789abcdef -->"
    )


@dataclass
class World:
    comments: list[dict[str, Any]] = field(default_factory=list)
    issues: list[dict[str, Any]] = field(default_factory=list)
    pulls: list[dict[str, Any]] = field(default_factory=list)
    runs: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    live_runs: dict[int, str] = field(default_factory=dict)
    checks: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    pause: str | None = None
    fail_from: int | None = None
    fail_with: str = "error connecting to api.github.com"
    calls: list[str] = field(default_factory=list)
    _next_id: int = 1000

    def new_id(self) -> int:
        self._next_id += 1
        return self._next_id

    # ── building ────────────────────────────────────────────────────────────

    def comment(self, issue: int, body: str, minutes: float, user: dict | None = None) -> dict:
        item = {
            "id": self.new_id(),
            "issue_url": f"https://api.github.com/repos/{REPO}/issues/{issue}",
            "user": user or APP,
            "body": body,
            "created_at": at(minutes),
            "updated_at": at(minutes),
        }
        self.comments.append(item)
        return item

    def issue(self, number: int, minutes: float, labels=(), body="", user=None, **extra) -> dict:
        item = {
            "number": number,
            "user": user or APP,
            "labels": [{"name": name} for name in labels],
            "state": "open",
            "body": body,
            "title": f"T · {number}",
            "created_at": at(minutes),
            "updated_at": at(minutes),
            **extra,
        }
        self.issues = [i for i in self.issues if i["number"] != number] + [item]
        return item

    def pull(self, number: int, minutes: float, closes: int, sha: str, ref="feat/x", **extra):
        body = f"## Resumen\n\nAlgo.\n\n## Closes #{closes}\n"
        item = self.issue(
            number,
            minutes,
            body=body,
            pull_request={"merged_at": None},
            title=extra.pop("title", f"feat: tarea (#{closes})"),
            **extra,
        )
        self.pulls = [p for p in self.pulls if p["number"] != number] + [
            {**item, "head": {"sha": sha, "ref": ref}}
        ]
        return item

    def merge(self, number: int, minutes: float) -> None:
        for item in self.issues:
            if item["number"] == number:
                item["pull_request"] = {"merged_at": at(minutes)}
                item["state"] = "closed"
                item["updated_at"] = at(minutes)
        self.pulls = [p for p in self.pulls if p["number"] != number]

    def run(self, workflow: str, run_id: int, minutes: float, status="completed", conclusion=None):
        item = {
            "id": run_id,
            "status": status,
            "conclusion": conclusion,
            "created_at": at(minutes),
            "updated_at": at(minutes + 1),
            "html_url": f"https://github.com/{REPO}/actions/runs/{run_id}",
        }
        self.runs.setdefault(workflow, []).append(item)
        if status != "completed":
            self.live_runs[run_id] = status
        return item

    def check(self, sha: str, name: str, status="completed", conclusion=None, title=None):
        app = {"slug": "menairos-agente" if name in ("politica", "revision") else "github-actions"}
        item = {
            "id": self.new_id(),
            "name": name,
            "status": status,
            "conclusion": conclusion,
            "app": app,
            "output": {"title": title},
        }
        self.checks.setdefault(sha, []).append(item)
        return item

    # ── answering ───────────────────────────────────────────────────────────

    def __call__(self, args) -> tuple[int, str, str]:
        assert list(args[:4]) == ["gh", "api", "-H", "Accept: application/vnd.github+json"]
        assert len(args) == 5
        path = args[4]
        self.calls.append(path)
        if self.fail_from is not None and len(self.calls) >= self.fail_from:
            return 1, "", self.fail_with
        try:
            data = self.answer(path)
        except LookupError:
            return 1, "", "gh: Not Found (HTTP 404)"
        return 0, json.dumps(data), ""

    def answer(self, path: str) -> Any:
        parts = urlsplit(path)
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        tail = parts.path.removeprefix(f"repos/{REPO}/")
        page = int(query.get("page", "1"))
        size = int(query.get("per_page", "30"))

        def paged(items: list[Any]) -> list[Any]:
            return items[(page - 1) * size : page * size]

        since = query.get("since")
        if tail == "issues/comments":
            items = [c for c in self.comments if not since or c["updated_at"] >= since]
            return paged(sorted(items, key=lambda c: (c["updated_at"], c["id"])))
        if tail.startswith("issues/") and tail.endswith("/comments"):
            number = int(tail.split("/")[1])
            return paged([c for c in self.comments if c["issue_url"].endswith(f"/{number}")])
        if tail == "issues":
            items = [i for i in self.issues if not since or i["updated_at"] >= since]
            if query.get("state") == "open":
                items = [i for i in items if i["state"] == "open"]
            if "labels" in query:
                items = [
                    i for i in items if query["labels"] in {lab["name"] for lab in i["labels"]}
                ]
            return paged(items)
        if tail.startswith("issues/"):
            number = int(tail.split("/")[1])
            for item in self.issues:
                if item["number"] == number:
                    return item
            raise LookupError
        if tail == "pulls":
            return paged(self.pulls)
        if tail.startswith("actions/workflows/"):
            workflow = tail.split("/")[2]
            if workflow not in self.runs:
                raise LookupError
            items = sorted(self.runs[workflow], key=lambda r: r["created_at"], reverse=True)
            return {"workflow_runs": paged(items)}
        if tail == "actions/runs":
            status = query.get("status")
            alive = [{"id": k, "status": v} for k, v in self.live_runs.items() if v == status]
            return {"workflow_runs": alive}
        if tail.startswith("actions/runs/"):
            run_id = int(tail.split("/")[2])
            if run_id in self.live_runs:
                return {"id": run_id, "status": self.live_runs[run_id]}
            for runs in self.runs.values():
                for run in runs:
                    if run["id"] == run_id:
                        return {"id": run_id, "status": run["status"]}
            return {"id": run_id, "status": "completed"}
        if tail == "actions/variables/MENAIROS_PAUSA":
            if self.pause is None:
                raise LookupError
            return {"name": "MENAIROS_PAUSA", "value": self.pause}
        if tail.startswith("commits/") and tail.endswith("/check-runs"):
            sha = tail.split("/")[1]
            return {"check_runs": paged(self.checks.get(sha, []))}
        raise AssertionError(f"ruta no simulada: {path}")
