"""The comparison sheet of the director: its decision, sealed before asking Pedro.

Only the standard library. Messages in Spanish. Each line of the sheet is a JSON object that
carries the hash of the line before it and its own hash, so an edited line shows up. The
director's decision is sealed: it is stored with a commitment (``huella``) that Pedro sees
before he decides, and it is only revealed after his answer.
"""

from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import secrets
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DIR = Path.home() / ".local" / "share" / "menairos-director" / "comparacion"
GENESIS = "0" * 64
SHOWN = 12
MAX_DECISIONS = 12
SEVERITIES = ("leve", "media", "grave")
TARGET_MATCH = 0.8
TARGET_SERIOUS = 0
TARGET_UNNEEDED = 3


class SheetError(Exception):
    """A refused operation: the message is for Pedro."""


def sheet_dir() -> Path:
    return Path(os.environ.get("MENAIROS_HOJA_DIR") or DEFAULT_DIR).expanduser()


def project_name(cwd: Path) -> str:
    try:
        done = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except OSError, subprocess.SubprocessError:
        done = None
    if done is not None and done.returncode == 0 and done.stdout.strip():
        return Path(done.stdout.strip()).name
    return cwd.resolve().name


def canonical(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def commitment(number: str, question: str, options: list[str], sealed: dict) -> str:
    """The huella: binds the question, its options and the sealed decision."""
    return sha(canonical({"id": number, "pregunta": question, "opciones": options, **sealed}))


def now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


@dataclass
class Decision:
    number: str
    question: str
    options: list[str]
    seal: str
    huella: str
    line: int
    answer: dict | None = None
    rating: dict | None = None
    ratings: int = 0

    def sealed(self) -> dict | None:
        try:
            data = json.loads(base64.b64decode(self.seal, validate=True))
        except ValueError, TypeError:
            return None
        return data if isinstance(data, dict) else None

    def intact(self) -> bool:
        data = self.sealed()
        if data is None:
            return False
        return commitment(self.number, self.question, self.options, data) == self.huella

    def director_option(self) -> int | None:
        data = self.sealed() or {}
        value = data.get("decision")
        return value if isinstance(value, int) else None

    @property
    def delegated(self) -> bool:
        """Pedro said the question was not needed: the director's decision stands."""
        return bool(self.answer and self.answer.get("sobraba"))

    def matches(self) -> bool | None:
        """True or False when it can be known; None while Pedro has not judged it, or when
        he said the question was not needed (it does not count for the match)."""
        if self.answer is None or self.delegated:
            return None
        if self.rating is not None and "coincide" in self.rating:
            return self.rating["coincide"]
        option = self.answer.get("opcion")
        if option is None:
            return None
        return option == self.director_option()


@dataclass
class Sheet:
    path: Path
    lines: list[str] = field(default_factory=list)
    entries: list[dict] = field(default_factory=list)
    broken: list[int] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> Sheet:
        sheet = cls(path)
        if path.exists():
            sheet.lines = [line for line in path.read_text().splitlines() if line.strip()]
        previous = GENESIS
        for number, line in enumerate(sheet.lines, start=1):
            try:
                entry = json.loads(line)
            except ValueError:
                entry = {}
            if not isinstance(entry, dict):
                entry = {}
            own = entry.get("h")
            body = {k: v for k, v in entry.items() if k != "h"}
            if entry.get("prev") != previous or own != sha(canonical(body)):
                sheet.broken.append(number)
            sheet.entries.append(entry)
            previous = sha(line)
        return sheet

    def append(self, kind: str, **payload: object) -> dict:
        previous = sha(self.lines[-1]) if self.lines else GENESIS
        body = {"tipo": kind, "ts": now(), "prev": previous, **payload}
        entry = {**body, "h": sha(canonical(body))}
        line = json.dumps(entry, ensure_ascii=False, sort_keys=True)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("a") as handle:
            handle.write(line + "\n")
        os.chmod(self.path, 0o600)
        self.lines.append(line)
        self.entries.append(entry)
        return entry

    def is_on(self) -> bool:
        state = True
        for entry in self.entries:
            if entry.get("tipo") == "estado":
                state = entry.get("encendida") is True
        return state

    def decisions(self) -> dict[str, Decision]:
        found: dict[str, Decision] = {}
        for line, entry in enumerate(self.entries, start=1):
            kind = entry.get("tipo")
            number = entry.get("id")
            if kind == "apunte" and isinstance(number, str) and number not in found:
                found[number] = Decision(
                    number,
                    str(entry.get("pregunta", "")),
                    list(entry.get("opciones") or []),
                    str(entry.get("sello", "")),
                    str(entry.get("huella", "")),
                    line,
                )
            elif kind == "respuesta" and number in found and found[number].answer is None:
                found[number].answer = entry
            elif kind == "valoracion" and number in found:
                found[number].rating = entry
                found[number].ratings += 1
        return found

    def unneeded(self) -> list[dict]:
        return [e for e in self.entries if e.get("tipo") == "sobra"]

    def next_number(self) -> str:
        count = sum(1 for e in self.entries if e.get("tipo") == "apunte")
        return f"D-{count + 1:02d}"


# ── commands ───────────────────────────────────────────────────────────────


def record(sheet: Sheet, question: str, options: list[str], choice: int, reason: str) -> str:
    if not sheet.is_on():
        raise SheetError("la hoja está apagada: no se apunta nada")
    if len(options) < 2:
        raise SheetError("hacen falta al menos dos opciones")
    if not 1 <= choice <= len(options):
        raise SheetError(f"la decisión tiene que ser un número de 1 a {len(options)}")
    if not question.strip() or not reason.strip():
        raise SheetError("faltan la pregunta o el motivo")
    if len(sheet.decisions()) >= MAX_DECISIONS:
        raise SheetError(f"la hoja ya tiene {MAX_DECISIONS} decisiones: está llena")
    number = sheet.next_number()
    sealed = {"decision": choice, "motivo": reason.strip(), "nonce": secrets.token_hex(16)}
    huella = commitment(number, question.strip(), options, sealed)
    seal = base64.b64encode(canonical(sealed).encode()).decode()
    sheet.append(
        "apunte",
        id=number,
        pregunta=question.strip(),
        opciones=options,
        sello=seal,
        huella=huella,
    )
    return f"Apuntada {number} · huella {huella[:SHOWN]}"


def _decision(sheet: Sheet, number: str) -> Decision:
    found = sheet.decisions().get(number)
    if found is None:
        raise SheetError(f"{number} no está en la hoja")
    return found


def answer(
    sheet: Sheet, number: str, option: int | None, other: str | None, delegated: bool = False
) -> str:
    decision = _decision(sheet, number)
    if decision.answer is not None:
        raise SheetError(f"{number} ya tiene la respuesta de Pedro: no se cambia")
    if delegated:
        sheet.append("respuesta", id=number, sobraba=True)
        return f"Respuesta de Pedro a {number}: sobraba, decide el director."
    if option is not None:
        if not 1 <= option <= len(decision.options):
            raise SheetError(f"la opción tiene que ser un número de 1 a {len(decision.options)}")
        sheet.append("respuesta", id=number, opcion=option)
        return f"Respuesta de Pedro a {number}: opción {option}."
    if not other or not other.strip():
        raise SheetError("falta la respuesta: --opcion N o --otra TEXTO")
    sheet.append("respuesta", id=number, otra=other.strip())
    return f"Respuesta de Pedro a {number}: otra («{other.strip()}»)."


def _option_text(decision: Decision, option: int | None) -> str:
    if option is None or not 1 <= option <= len(decision.options):
        return "?"
    return f"{option}. {decision.options[option - 1]}"


def reveal(sheet: Sheet, number: str) -> str:
    decision = _decision(sheet, number)
    if decision.answer is None:
        raise SheetError(f"{number} aún no tiene la respuesta de Pedro: no se revela")
    sealed = decision.sealed() or {}
    pedro = decision.answer
    if decision.delegated:
        theirs = "sobraba (vale la del director)"
    elif pedro.get("opcion") is not None:
        theirs = _option_text(decision, pedro.get("opcion"))
    else:
        theirs = f"otra: {pedro.get('otra', '?')}"
    match = decision.matches()
    match_text = {True: "sí", False: "no", None: "a juzgar por Pedro (contestó otra)"}[match]
    if decision.delegated:
        match_text = "no cuenta (la pregunta sobraba)"
    lines = [
        f"{decision.number} · {decision.question}",
        *(f"  {i}. {text}" for i, text in enumerate(decision.options, start=1)),
        f"Director: {_option_text(decision, decision.director_option())}",
        f"  Motivo: {sealed.get('motivo', '?')}",
        f"Pedro: {theirs}",
        f"Coinciden: {match_text}",
        f"Huella: {decision.huella[:SHOWN]} (compárala con la que viste antes de contestar)",
        "Sello: " + ("intacto" if decision.intact() else "MANIPULADO: no cuadra con la huella"),
    ]
    if sheet.broken:
        lines.append(_integrity(sheet))
    return "\n".join(lines)


def rate(sheet: Sheet, number: str, matches: bool | None, severity: str | None) -> str:
    decision = _decision(sheet, number)
    if decision.answer is None:
        raise SheetError(f"{number} aún no tiene la respuesta de Pedro")
    if decision.delegated:
        raise SheetError(f"{number} sobraba: no se valora")
    automatic = decision.answer.get("opcion") is not None
    if automatic and matches is not None and matches != decision.matches():
        raise SheetError("con una opción de la lista, si coinciden lo dice la hoja")
    final = decision.matches() if automatic else matches
    if final is None:
        raise SheetError("Pedro contestó otra: falta --coincide si|no")
    if final is False and severity not in SEVERITIES:
        raise SheetError("no coinciden: falta --gravedad leve|media|grave")
    payload: dict[str, object] = {"id": number}
    if not automatic:
        payload["coincide"] = final
    if final is False:
        payload["gravedad"] = severity
    sheet.append("valoracion", **payload)
    again = " (corrige la anterior)" if decision.ratings else ""
    return f"Valorada {number}{again}."


def unneeded(sheet: Sheet, question: str, number: str | None) -> str:
    if not question.strip():
        raise SheetError("falta la pregunta que sobraba")
    if number is not None:
        _decision(sheet, number)
    payload: dict[str, object] = {"pregunta": question.strip()}
    if number is not None:
        payload["id"] = number
    sheet.append("sobra", **payload)
    return f"Anotada como innecesaria ({len(_unneeded_keys(sheet))} en el ensayo)."


def _unneeded_keys(sheet: Sheet) -> set[str]:
    """One per question: a decision of the sheet counts once, however often it is noted."""
    keys = {e.get("id") or f"#{i}" for i, e in enumerate(sheet.unneeded())}
    return keys | {d.number for d in sheet.decisions().values() if d.delegated}


def _integrity(sheet: Sheet) -> str:
    if sheet.broken:
        where = ", ".join(str(n) for n in sheet.broken)
        return f"Integridad: MANIPULADA (líneas {where})"
    tampered = [d.number for d in sheet.decisions().values() if not d.intact()]
    if tampered:
        return f"Integridad: MANIPULADA (sellos de {', '.join(tampered)})"
    return "Integridad: correcta"


def verify(sheet: Sheet) -> str:
    return _integrity(sheet)


def status(sheet: Sheet) -> str:
    decisions = sheet.decisions()
    pending = sum(1 for d in decisions.values() if d.answer is None)
    state = "encendida" if sheet.is_on() else "apagada"
    return (
        f"Hoja {state} · {len(decisions)} decisiones ({pending} sin responder) · {sheet.path.name}"
    )


def _mark(ok: bool) -> str:
    return "✅" if ok else "❌"


def summary(sheet: Sheet) -> str:
    decisions = list(sheet.decisions().values())
    answered = [d for d in decisions if d.answer is not None]
    judged = [d for d in answered if d.matches() is not None]
    matched = [d for d in judged if d.matches()]
    serious = [
        d for d in judged if d.matches() is False and (d.rating or {}).get("gravedad") == "grave"
    ]
    no_severity = [
        d for d in judged if d.matches() is False and not (d.rating or {}).get("gravedad")
    ]
    extra = len(_unneeded_keys(sheet))
    rate_value = len(matched) / len(judged) if judged else 0.0
    lines = [
        f"Hoja de comparación · {sheet.path.stem}",
        f"Decisiones: {len(decisions)} apuntadas, {len(answered)} respondidas, "
        f"{len(decisions) - len(answered)} sin responder.",
        f"{_mark(bool(judged) and rate_value >= TARGET_MATCH)} Coincidencia: "
        f"{len(matched)}/{len(judged)} ({rate_value:.0%}; objetivo 80 % o más)",
        f"{_mark(len(serious) == TARGET_SERIOUS)} Graves equivocadas: {len(serious)} "
        "(objetivo ninguna)",
        f"{_mark(extra <= TARGET_UNNEEDED)} Preguntas que sobraban: {extra} (objetivo 3 como "
        "mucho; cuentan las de todo el ensayo)",
    ]
    if no_severity:
        names = ", ".join(d.number for d in no_severity)
        lines.append(f"Falta la gravedad de: {names}")
    for d in answered:
        match = {True: "coincide", False: "no coincide", None: "a juzgar"}[d.matches()]
        if d.delegated:
            match = "sobraba"
        severity = (d.rating or {}).get("gravedad")
        tail = f" · {severity}" if severity else ""
        again = " (valoración corregida)" if d.ratings > 1 else ""
        lines.append(f"  {d.number} · {match}{tail}{again} · {d.question}")
    lines.append(_integrity(sheet))
    return "\n".join(lines)


def switch(sheet: Sheet, on: bool) -> str:
    if sheet.is_on() == on:
        return status(sheet)
    sheet.append("estado", encendida=on)
    return status(sheet)


# ── command line ───────────────────────────────────────────────────────────


def _yes_no(text: str) -> bool:
    if text not in ("si", "sí", "no"):
        raise argparse.ArgumentTypeError("si o no")
    return text != "no"


def parser() -> argparse.ArgumentParser:
    main = argparse.ArgumentParser(
        prog="menairos-hoja", description="Hoja de comparación del director"
    )
    main.add_argument("--proyecto", help="nombre de la hoja (por defecto, el del repo)")
    subs = main.add_subparsers(dest="orden", required=True)
    rec = subs.add_parser("apuntar", help="apunta la decisión del director, sellada")
    rec.add_argument("--pregunta", required=True)
    rec.add_argument("--opcion", action="append", required=True)
    rec.add_argument("--decision", type=int, required=True)
    rec.add_argument("--motivo", required=True)
    ans = subs.add_parser("responder", help="apunta la respuesta de Pedro")
    ans.add_argument("id")
    group = ans.add_mutually_exclusive_group(required=True)
    group.add_argument("--opcion", type=int)
    group.add_argument("--otra")
    group.add_argument("--sobraba", action="store_true", help="decide el director")
    rev = subs.add_parser("revelar", help="enseña la decisión, tras la respuesta de Pedro")
    rev.add_argument("id")
    val = subs.add_parser("valorar", help="si coinciden (con «otra») y la gravedad")
    val.add_argument("id")
    val.add_argument("--coincide", type=_yes_no)
    val.add_argument("--gravedad", choices=SEVERITIES)
    extra = subs.add_parser("sobra", help="una pregunta que Pedro dice que sobraba")
    extra.add_argument("--pregunta", required=True)
    extra.add_argument("--id")
    for name, text in (
        ("resumen", "los tres criterios y la integridad"),
        ("verificar", "comprueba que nada se ha tocado"),
        ("estado", "encendida o apagada, y cuántas"),
        ("apagar", "deja de apuntar (al acabar el ensayo)"),
        ("encender", "vuelve a apuntar"),
    ):
        subs.add_parser(name, help=text)
    return main


def run(argv: list[str], cwd: Path | None = None) -> tuple[int, str]:
    args = parser().parse_args(argv)
    name = args.proyecto or project_name(cwd or Path.cwd())
    sheet = Sheet.load(sheet_dir() / f"{name}.jsonl")
    try:
        if args.orden == "apuntar":
            return 0, record(sheet, args.pregunta, args.opcion, args.decision, args.motivo)
        if args.orden == "responder":
            return 0, answer(sheet, args.id, args.opcion, args.otra, args.sobraba)
        if args.orden == "revelar":
            return 0, reveal(sheet, args.id)
        if args.orden == "valorar":
            return 0, rate(sheet, args.id, args.coincide, args.gravedad)
        if args.orden == "sobra":
            return 0, unneeded(sheet, args.pregunta, args.id)
        if args.orden == "resumen":
            return 0, summary(sheet)
        if args.orden == "verificar":
            text = verify(sheet)
            return (1 if "MANIPULADA" in text else 0), text
        if args.orden == "estado":
            return 0, status(sheet)
        return 0, switch(sheet, args.orden == "encender")
    except SheetError as error:
        return 1, f"menairos-hoja: {error}"


def main() -> int:
    code, text = run(sys.argv[1:])
    print(text, file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
