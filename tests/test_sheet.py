"""The comparison sheet: sealed before Pedro answers, revealed after, and tamper-evident."""

from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest
import sheet as s
from conftest import REPO


@pytest.fixture
def run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("MENAIROS_HOJA_DIR", str(tmp_path))

    def call(*argv: str) -> tuple[int, str]:
        return s.run(["--proyecto", "demo", *argv])

    call.path = tmp_path / "demo.jsonl"
    return call


def record(run, choice: int = 2, question: str = "¿Dónde se guardan las notas?") -> str:
    code, text = run(
        "apuntar", "--pregunta", question, "--opcion", "navegador", "--opcion", "fichero",
        "--decision", str(choice), "--motivo", "sin servidor",
    )  # fmt: skip
    assert code == 0, text
    return text


def test_record_shows_only_the_number_and_the_huella(run) -> None:
    text = record(run)
    assert re.fullmatch(r"Apuntada D-01 · huella [0-9a-f]{12}", text), text
    raw = run.path.read_text()
    assert "sin servidor" not in raw, "the decision is sealed, not readable at a glance"
    assert oct(run.path.stat().st_mode)[-3:] == "600"


def test_numbers_follow_each_other(run) -> None:
    record(run)
    assert record(run).startswith("Apuntada D-02")


def test_no_reveal_before_pedro_answers(run) -> None:
    record(run)
    code, text = run("revelar", "D-01")
    assert code == 1 and "no se revela" in text
    _, summary = run("resumen")
    assert "1 sin responder" in summary
    assert "sin servidor" not in summary and "fichero" not in summary


def test_reveal_after_the_answer(run) -> None:
    huella = record(run).rsplit(" ", 1)[1]
    assert run("responder", "D-01", "--opcion", "2")[0] == 0
    code, text = run("revelar", "D-01")
    assert code == 0
    assert "Director: 2. fichero" in text and "Motivo: sin servidor" in text
    assert "Pedro: 2. fichero" in text and "Coinciden: sí" in text
    assert f"Huella: {huella}" in text and "Sello: intacto" in text


def test_the_answer_is_not_changed(run) -> None:
    record(run)
    run("responder", "D-01", "--opcion", "1")
    code, text = run("responder", "D-01", "--opcion", "2")
    assert code == 1 and "no se cambia" in text


def test_other_answer_needs_pedro_to_judge(run) -> None:
    record(run)
    run("responder", "D-01", "--otra", "en los dos")
    assert "a juzgar" in run("revelar", "D-01")[1]
    assert run("valorar", "D-01", "--coincide", "no")[0] == 1, "falta la gravedad"
    assert run("valorar", "D-01", "--coincide", "no", "--gravedad", "grave")[0] == 0
    _, summary = run("resumen")
    assert "❌ Graves equivocadas: 1" in summary


def test_a_listed_option_decides_the_match(run) -> None:
    record(run, choice=2)
    run("responder", "D-01", "--opcion", "1")
    code, text = run("valorar", "D-01", "--coincide", "si")
    assert code == 1 and "lo dice la hoja" in text
    assert run("valorar", "D-01", "--gravedad", "media")[0] == 0
    assert "Valorada D-01 (corrige" in run("valorar", "D-01", "--gravedad", "leve")[1]
    assert "(valoración corregida)" in run("resumen")[1]


def test_summary_criteria(run) -> None:
    for i in range(1, 6):
        record(run, choice=1, question=f"P{i}")
        run("responder", f"D-0{i}", "--opcion", "1" if i < 5 else "2")
    run("valorar", "D-05", "--gravedad", "leve")
    for question in ("¿Sigo?", "¿Te parece bien?", "¿Color?"):
        run("sobra", "--pregunta", question)
    _, text = run("resumen")
    assert "✅ Coincidencia: 4/5 (80%" in text
    assert "✅ Graves equivocadas: 0" in text
    assert "✅ Preguntas que sobraban: 3" in text
    run("sobra", "--pregunta", "P1", "--id", "D-01")
    run("sobra", "--pregunta", "P1 otra vez", "--id", "D-01")
    assert "❌ Preguntas que sobraban: 4" in run("resumen")[1], "one per decision"
    assert "Integridad: correcta" in text


def test_missing_severity_is_shown(run) -> None:
    record(run, choice=1)
    run("responder", "D-01", "--opcion", "2")
    assert "Falta la gravedad de: D-01" in run("resumen")[1]


def test_editing_a_line_is_noticed(run) -> None:
    record(run)
    record(run, question="Otra")
    lines = run.path.read_text().splitlines()
    run.path.write_text("\n".join([lines[0].replace("navegador", "Navegador"), lines[1]]) + "\n")
    code, text = run("verificar")
    assert code == 1 and "MANIPULADA (líneas 1, 2)" in text
    assert "MANIPULADA" in run("resumen")[1]


def test_editing_the_last_line_is_noticed(run) -> None:
    record(run)
    run.path.write_text(run.path.read_text().replace("D-01", "D-09"))
    assert "MANIPULADA" in run("verificar")[1]


def test_a_rewritten_seal_breaks_the_huella(run) -> None:
    import base64

    huella = record(run).rsplit(" ", 1)[1]
    entry = json.loads(run.path.read_text())
    sealed = json.loads(base64.b64decode(entry["sello"]))
    sealed["decision"] = 1
    entry["sello"] = base64.b64encode(s.canonical(sealed).encode()).decode()
    body = {k: v for k, v in entry.items() if k != "h"}
    entry["h"] = s.sha(s.canonical(body))  # even with the line hash redone
    run.path.write_text(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")
    run("responder", "D-01", "--opcion", "1")
    text = run("revelar", "D-01")[1]
    assert "Sello: MANIPULADO" in text and f"Huella: {huella}" in text
    assert "MANIPULADA (sellos de D-01)" in run("verificar")[1]


def test_switch_off_and_on(run) -> None:
    assert "encendida" in run("estado")[1]
    assert "apagada" in run("apagar")[1]
    code, text = run(
        "apuntar", "--pregunta", "p", "--opcion", "a", "--opcion", "b", "--decision", "1",
        "--motivo", "m",
    )  # fmt: skip
    assert code == 1 and "apagada" in text
    assert "encendida" in run("encender")[1]
    assert record(run).startswith("Apuntada D-01")


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--opcion", "a", "--decision", "1"], "dos opciones"),
        (["--opcion", "a", "--opcion", "b", "--decision", "3"], "de 1 a 2"),
    ],
)
def test_bad_records(run, argv: list[str], message: str) -> None:
    code, text = run("apuntar", "--pregunta", "p", "--motivo", "m", *argv)
    assert code == 1 and message in text


def test_the_sheet_is_full_at_twelve(run) -> None:
    for i in range(s.MAX_DECISIONS):
        record(run, question=f"P{i}")
    code, text = run(
        "apuntar", "--pregunta", "p", "--opcion", "a", "--opcion", "b", "--decision", "1",
        "--motivo", "m",
    )  # fmt: skip
    assert code == 1 and "llena" in text


def test_launcher_runs_from_the_plugin_bin(tmp_path: Path) -> None:
    launcher = REPO / "bin" / "menairos-hoja"
    assert os.access(launcher, os.X_OK)
    env = {**os.environ, "MENAIROS_HOJA_DIR": str(tmp_path)}
    done = subprocess.run(
        [str(launcher), "--proyecto", "demo", "estado"],
        capture_output=True,
        text=True,
        env=env,
        check=False,
        timeout=60,
    )
    assert done.returncode == 0, done.stderr
    assert done.stdout.startswith("Hoja encendida")


def test_a_question_that_was_not_needed(run) -> None:
    record(run, choice=2)
    assert "sobraba" in run("responder", "D-01", "--sobraba")[1]
    text = run("revelar", "D-01")[1]
    assert "Pedro: sobraba (vale la del director)" in text and "no cuenta" in text
    assert run("valorar", "D-01", "--gravedad", "leve")[0] == 1
    run("sobra", "--pregunta", "la misma", "--id", "D-01")
    summary = run("resumen")[1]
    assert "Coincidencia: 0/0" in summary and "Preguntas que sobraban: 1" in summary
    assert "D-01 · sobraba" in summary
