"""The watcher's pieces: the gh wrapper, Menairos's marks, the config, the spend and the state."""

from __future__ import annotations

import json
import os
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from fake_github import mark
from vigil import config, marks, state, usage
from vigil.gh import Gh, GhError, command

# ── gh: only `gh api` GET on a repo path ───────────────────────────────────


def test_the_command_is_always_gh_api_get() -> None:
    assert command("repos/dueno/repo/issues?state=open&per_page=100") == [
        "gh",
        "api",
        "-H",
        "Accept: application/vnd.github+json",
        "repos/dueno/repo/issues?state=open&per_page=100",
    ]


@pytest.mark.parametrize(
    "path",
    [
        "-X POST repos/dueno/repo/issues",
        "repos/dueno/repo/issues -f body=x",
        "repos/dueno/repo/issues --method=PATCH",
        "graphql",
        "user",
        "repos/dueno/repo/../../orgs/x",
        "repos/dueno/repo/issues?q=a b",
        "/repos/dueno/repo/issues",
        "repos/dueno/repo/issues\n-X",
    ],
)
def test_anything_else_is_refused_before_running(path: str) -> None:
    ran = []
    gh = Gh(runner=lambda args: ran.append(args) or (0, "[]", ""))
    with pytest.raises(ValueError):
        gh.get(path)
    assert ran == []


def test_a_404_is_none_only_where_asked() -> None:
    gh = Gh(runner=lambda args: (1, "", "gh: Not Found (HTTP 404)"))
    assert gh.optional("repos/dueno/repo/actions/variables/X") is None
    with pytest.raises(GhError) as caught:
        gh.get("repos/dueno/repo/issues")
    assert caught.value.kind == "no-encontrado"


def test_not_logged_in_is_its_own_kind() -> None:
    gh = Gh(runner=lambda args: (4, "", "To get started with GitHub CLI, run: gh auth login"))
    with pytest.raises(GhError) as caught:
        gh.get("repos/dueno/repo/issues")
    assert caught.value.kind == "sesion"


def test_pages_stop_at_a_short_page() -> None:
    def runner(args):
        page = int(args[-1].rsplit("page=", 1)[1])
        return 0, json.dumps([{"n": i} for i in range(100 if page == 1 else 3)]), ""

    gh = Gh(runner=runner)
    assert len(gh.pages("repos/dueno/repo/issues?state=all")) == 103
    assert gh.calls == 2


# ── marks ──────────────────────────────────────────────────────────────────


def test_the_mark_is_only_the_whole_first_line() -> None:
    line = mark("escalado", 4, "T-05", "implementar", 2, 123)
    found = marks.read_mark(line + "\ntexto")
    assert found == marks.Mark("escalado", 4, "T-05", "implementar", 2, 123, "0123456789abcdef")
    assert marks.read_mark("x\n" + line) is None
    assert marks.read_mark(line + " ") is None
    assert marks.read_mark(line.replace("T-05", "T-005")) is None
    assert marks.read_mark(line.replace("escalado", "inventado")) is None


def test_lines_inside_code_blocks_are_skipped() -> None:
    body = "a\n````text\n```\n- Motivo: `x` (y)\n```\n````\nb\n~~~\nc\n~~~\n"
    assert marks.outside_code(body) == ["a", "b", ""]


def test_closed_notice_codes_by_their_digest() -> None:
    day = "2026-12-30"
    digest = marks.output_digest(f"aviso plazas-ilegibles hito=4 dia={day}")
    found = marks.Mark("aviso", 4, "cierre", "orquestador", 1, 9, digest)
    body = "marca\n**El orquestador no lanzó nada** (2026-12-30): x. Mira la ejecución 9."
    assert marks.notice_code(found, body, day) == "plazas-ilegibles"
    other = marks.Mark("aviso", 4, "cierre", "orquestador", 1, 9, "f" * 16)
    assert marks.notice_code(other, body, day) == "sin-decidir"
    assert marks.notice_code(other, "marca\nalgo", day) == "desconocido"


def test_metrics_closes_and_tracking_rows() -> None:
    body = "| ` claude-opus-5-5 ` | 10 | 20 | 30 | 40 |\n```text\n| ` x ` | 1 | 1 | 1 | 1 |\n```"
    assert marks.metrics_models(body) == [("claude-opus-5-5", 10, 20, 30, 40)]
    assert marks.closes("## Resumen\n\n## Closes #12\n") == 12
    assert marks.closes("```\n## Closes #12\n```") is None
    rows = marks.tracking_rows("| T-05 · #12 | pendiente | lista | 0 | — |\n| Tarea | x | y |")
    assert rows == [marks.Row("T-05", 12, "pendiente", "lista")]


# ── config ─────────────────────────────────────────────────────────────────


def valid() -> dict:
    return {
        "version": 1,
        "hito": 2,
        "desde": "2026-12-30",
        "limite_sesiones": 14,
        "resumen_diario": "21:00",
        "esperas": [
            {
                "id": "orq-T-03",
                "que": "PR de T-03",
                "para": "2026-12-30T18:00:00Z",
                "si_no": "relanzar",
                "estado": "activa",
                "tarea": "T-03",
            }
        ],
    }


def test_a_valid_tracking_file() -> None:
    found = config.parse(valid())
    assert found.milestone == 2 and found.limit == 14
    assert found.waits[0].due == datetime(2026, 12, 30, 18, tzinfo=UTC)


@pytest.mark.parametrize(
    "change",
    [
        {"version": 2},
        {"hito": "2"},
        {"desde": "30/12/2026"},
        {"limite_sesiones": 0},
        {"resumen_diario": "25:00"},
        {"esperas": [{"id": "x", "que": "a", "si_no": "b", "para": "2026-12-30T18:00:00"}]},
        {"esperas": [{"id": "x y", "que": "a", "si_no": "b", "para": "2026-12-30T18:00:00Z"}]},
        {
            "esperas": [
                {
                    "id": "x",
                    "que": "a",
                    "si_no": "b",
                    "para": "2026-12-30T18:00:00Z",
                    "estado": "rara",
                }
            ]
        },
    ],
)
def test_a_bad_tracking_file_says_what(change: dict) -> None:
    with pytest.raises(config.ConfigError):
        config.parse({**valid(), **change})


def test_a_missing_or_broken_file(tmp_path: Path) -> None:
    with pytest.raises(config.ConfigError, match="no existe"):
        config.load(tmp_path / "seguimiento.json")
    (tmp_path / "seguimiento.json").write_text("{")
    with pytest.raises(config.ConfigError, match="JSON"):
        config.load(tmp_path / "seguimiento.json")


# ── spend ──────────────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("model", "output"),
    [
        ("claude-opus-5-5", 20),
        ("claude-sonnet-5-5", 10),
        ("claude-haiku-4-5-20251001", 5),
        ("claude-opus-4-8", 25),
        ("claude-fable-5-2", 40),
        ("claude-opus-7", 20),
    ],
)
def test_list_prices_by_model(model: str, output: float) -> None:
    assert usage.price(model)[1] == output


def test_unknown_models_have_no_price() -> None:
    assert usage.cost("gpt-x", [1, 1, 1, 1]) is None


def transcript(folder: Path, name: str, lines: list[dict]) -> Path:
    path = folder / f"{name}.jsonl"
    path.write_text("".join(json.dumps(line) + "\n" for line in lines) + "no es json\n")
    return path


def assistant(ident: str, when: str, output: int = 100) -> dict:
    return {
        "type": "assistant",
        "timestamp": when,
        "message": {
            "id": ident,
            "model": "claude-opus-5-5",
            "usage": {
                "input_tokens": 1,
                "output_tokens": output,
                "cache_read_input_tokens": 10,
                "cache_creation_input_tokens": 5,
                "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 5},
            },
        },
    }


def test_director_usage_from_synthetic_transcripts(tmp_path: Path) -> None:
    project = Path("/tmp/proyecto-ficticio")
    folder = usage.project_folder(tmp_path, project)
    folder.mkdir(parents=True)
    skill = {"type": "attachment", "content": "skill menairos-director:director"}
    transcript(
        folder,
        "uno",
        [
            skill,
            assistant("m1", "2026-12-30T10:00:00Z"),
            assistant("m1", "2026-12-30T10:00:00Z"),
            assistant("m0", "2026-12-28T10:00:00Z"),
        ],
    )
    transcript(folder, "otra", [assistant("m2", "2026-12-30T10:00:00Z")])
    found = usage.director_usage(tmp_path, project, date(2026, 12, 29))
    assert found.sessions == 1
    assert found.tokens == {"claude-opus-5-5": [1, 100, 10, 0, 5]}
    assert found.usd() == pytest.approx((1 * 4 + 100 * 20 + 10 * 0.2 + 5 * 8) / 1e6)


def test_subagents_add_tokens_to_the_director_session_not_sessions(tmp_path: Path) -> None:
    project = Path("/tmp/proyecto-ficticio")
    folder = usage.project_folder(tmp_path, project)
    folder.mkdir(parents=True)
    skill = {"type": "attachment", "content": "skill menairos-director:director"}
    transcript(folder, "sesion", [skill, assistant("m1", "2026-12-30T10:00:00Z")])
    children = folder / "sesion" / "subagents"
    children.mkdir(parents=True)
    transcript(children, "agent-a1", [assistant("s1", "2026-12-30T10:05:00Z", output=50)])
    transcript(children, "agent-a2", [assistant("s2", "2026-12-30T10:06:00Z", output=30)])
    (children / "agent-a2.meta.json").write_text("{}")
    # a session that is not the director's: its subagents do not count either
    transcript(folder, "otra", [assistant("m2", "2026-12-30T10:00:00Z")])
    (folder / "otra" / "subagents").mkdir(parents=True)
    transcript(folder / "otra" / "subagents", "agent-b", [assistant("s3", "2026-12-30T10:00:00Z")])
    found = usage.director_usage(tmp_path, project, date(2026, 12, 29))
    assert found.sessions == 1
    assert found.tokens == {"claude-opus-5-5": [3, 180, 30, 0, 15]}


def test_director_usage_with_no_folder_is_zero(tmp_path: Path) -> None:
    found = usage.director_usage(tmp_path, Path("/tmp/nada"), date(2026, 12, 29))
    assert found.sessions == 0 and found.readable


def test_old_transcripts_are_not_read(tmp_path: Path) -> None:
    project = Path("/tmp/proyecto-ficticio")
    folder = usage.project_folder(tmp_path, project)
    folder.mkdir(parents=True)
    path = transcript(
        folder, "vieja", [{"x": "menairos-director"}, assistant("m", "2026-12-30T10:00:00Z")]
    )
    old = datetime(2026, 12, 1, tzinfo=UTC).timestamp()
    os.utime(path, (old, old))
    assert usage.director_usage(tmp_path, project, date(2026, 12, 29)).sessions == 0


# ── state ──────────────────────────────────────────────────────────────────


def test_state_round_trip_and_broken_file(tmp_path: Path) -> None:
    assert state.load(tmp_path) is None
    state.save(tmp_path, {"version": 1, "x": "ñ"})
    assert state.load(tmp_path) == {"version": 1, "x": "ñ"}
    (tmp_path / state.STATE_FILE).write_text("{roto")
    with pytest.raises(state.StateError):
        state.load(tmp_path)
    (tmp_path / state.STATE_FILE).write_text('{"version": 9}')
    with pytest.raises(state.StateError):
        state.load(tmp_path)
    assert not list(tmp_path.glob("*.tmp"))


def test_one_lock_per_project(tmp_path: Path) -> None:
    first = state.lock(tmp_path)
    assert first is not None
    assert state.lock(tmp_path) is None
    first.close()
    again = state.lock(tmp_path)
    assert again is not None
    again.close()
