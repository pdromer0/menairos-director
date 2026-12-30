"""A small shell parser: turns a Bash command line into simple commands.

It is not a full shell. It understands what an agent usually writes (quotes, escapes,
`$(...)`, backticks, heredocs, pipes, lists, subshells, redirections) and raises
`ParseError` on what it cannot follow, so the caller can deny it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

METACHARS = " \t\n;&|<>()"
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_SPECIAL_PARAMS = "@*#?$!-0123456789"
_BRACE = re.compile(r"\{[^{}]*(,|\.\.)[^{}]*\}")


class ParseError(Exception):
    """The command line cannot be analysed."""


@dataclass
class Word:
    """One shell word, after quote removal.

    `parts` holds (kind, value) pairs: `lit` (literal text, quoted or not), `pat` (an
    unquoted glob character), `var` (a parameter name), `sub` (a command substitution)
    and `arith` (an arithmetic expansion).
    """

    parts: list[tuple[str, str]] = field(default_factory=list)
    subs: list[list[Command]] = field(default_factory=list)
    unquoted_dynamic: bool = False
    tilde: bool = False
    unquoted_text: str = ""

    def add(self, kind: str, value: str) -> None:
        if kind == "lit" and self.parts and self.parts[-1][0] == "lit":
            self.parts[-1] = ("lit", self.parts[-1][1] + value)
        else:
            self.parts.append((kind, value))

    @property
    def literal(self) -> bool:
        """True when the word has one fixed value (no expansion of any kind)."""
        return all(kind == "lit" for kind, _ in self.parts) and not self.glob

    @property
    def glob(self) -> bool:
        return any(kind == "pat" for kind, _ in self.parts) or bool(
            _BRACE.search(self.unquoted_text)
        )

    @property
    def dynamic(self) -> bool:
        return not self.literal

    @property
    def starts_fixed(self) -> bool:
        """True when the word starts with literal text that is not an option dash."""
        if not self.parts or self.parts[0][0] != "lit":
            return False
        return not self.parts[0][1].startswith("-")

    @property
    def value(self) -> str:
        """The text of the word; expansions are shown as `$NAME` or `$(...)`."""
        out = []
        for kind, value in self.parts:
            if kind in ("lit", "pat"):
                out.append(value)
            elif kind == "var":
                out.append("$" + value)
            elif kind == "sub":
                out.append("$(" + value + ")")
            else:
                out.append("$((" + value + "))")
        return "".join(out)

    def expand(self, env: dict[str, str]) -> str | None:
        """The value with known variables replaced, or None if it cannot be known."""
        out = []
        for kind, value in self.parts:
            if kind == "lit":
                out.append(value)
            elif kind == "var" and value in env:
                out.append(env[value])
            else:
                return None
        text = "".join(out)
        if self.tilde and "HOME" in env:
            if text == "~":
                text = env["HOME"]
            elif text.startswith("~/"):
                text = env["HOME"] + text[1:]
        return text


@dataclass
class Redirect:
    op: str
    target: Word | None


@dataclass
class Command:
    """A simple command: its words, its redirections and where its input comes from."""

    words: list[Word] = field(default_factory=list)
    redirects: list[Redirect] = field(default_factory=list)
    piped_in: bool = False
    heredoc_in: bool = False
    text: str = ""


def parse(source: str) -> list[Command]:
    """Parse a whole command line. Raises ParseError when it cannot be followed."""
    parser = _Parser(source)
    commands = parser.parse_list(stop=None)
    return commands


def _decode_ansi_c(text: str) -> str:
    simple = {
        "a": "\a",
        "b": "\b",
        "e": "\x1b",
        "E": "\x1b",
        "f": "\f",
        "n": "\n",
        "r": "\r",
        "t": "\t",
        "v": "\v",
        "\\": "\\",
        "'": "'",
        '"': '"',
        "?": "?",
    }
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        if c != "\\" or i + 1 >= len(text):
            out.append(c)
            i += 1
            continue
        n = text[i + 1]
        if n in simple:
            out.append(simple[n])
            i += 2
        elif n == "x":
            m = re.match(r"[0-9A-Fa-f]{1,2}", text[i + 2 :])
            if m:
                out.append(chr(int(m.group(0), 16)))
                i += 2 + len(m.group(0))
            else:
                out.append("\\x")
                i += 2
        elif n in "uU":
            size = 4 if n == "u" else 8
            m = re.match(rf"[0-9A-Fa-f]{{1,{size}}}", text[i + 2 :])
            if m:
                out.append(chr(int(m.group(0), 16)))
                i += 2 + len(m.group(0))
            else:
                out.append("\\" + n)
                i += 2
        elif n in "01234567":
            m = re.match(r"[0-7]{1,3}", text[i + 1 :])
            assert m is not None
            out.append(chr(int(m.group(0), 8)))
            i += 1 + len(m.group(0))
        elif n == "c" and i + 2 < len(text):
            out.append(chr(ord(text[i + 2]) & 0x1F))
            i += 3
        else:
            out.append("\\" + n)
            i += 2
    return "".join(out)


class _Parser:
    def __init__(self, source: str) -> None:
        self.s = source
        self.i = 0
        self.pending: list[tuple[str, bool, bool, Word]] = []

    # ── lists of commands ──────────────────────────────────────────────────

    def parse_list(self, stop: str | None) -> list[Command]:
        s = self.s
        commands: list[Command] = []
        current = Command()
        start = self.i
        depth = 0
        piped = False

        def finish(end: int) -> None:
            nonlocal current, start, piped
            if current.words or current.redirects:
                current.text = s[start:end].strip()
                current.piped_in = piped
                commands.append(current)
            current = Command()
            start = end
            piped = False

        while True:
            self._skip_blanks()
            if self.i >= len(s):
                if stop is not None:
                    raise ParseError("falta cerrar una sustitución $(...)")
                if self.pending:
                    raise ParseError("heredoc sin cerrar")
                if depth:
                    raise ParseError("paréntesis sin cerrar")
                finish(self.i)
                return commands
            c = s[self.i]
            if c == "#" and self._at_word_start():
                while self.i < len(s) and s[self.i] != "\n":
                    self.i += 1
                continue
            if c == "\\" and s.startswith("\\\n", self.i):
                self.i += 2
                continue
            if c == "\n":
                finish(self.i)
                self.i += 1
                start = self.i
                self._read_heredocs()
                start = self.i
                continue
            if c == ")":
                if depth:
                    depth -= 1
                    finish(self.i)
                    self.i += 1
                    start = self.i
                    continue
                if stop == ")":
                    finish(self.i)
                    self.i += 1
                    return commands
                raise ParseError("paréntesis de cierre suelto")
            if c == "(":
                if current.words and s.startswith("()", self.i):
                    # A function definition: `name () { ...; }`.
                    finish(self.i)
                    self.i += 2
                    start = self.i
                    continue
                if current.words:
                    raise ParseError("paréntesis inesperado")
                depth += 1
                self.i += 1
                start = self.i
                continue
            if c in "<>" and s.startswith("(", self.i + 1):
                current.words.append(self._read_process_substitution())
                continue
            if c == "&" and s.startswith("&>", self.i):
                self._read_redirect(current)
                continue
            if c in ";&|":
                op = self._read_operator()
                if op == ";;" or op == ";&" or op == ";;&":
                    raise ParseError("bloque case")
                finish(self.i - len(op))
                start = self.i
                piped = op in ("|", "|&")
                continue
            if c in "<>" or (c.isdigit() and self._digits_then_redirect()):
                self._read_redirect(current)
                continue
            current.words.append(self._read_word())

    def _skip_blanks(self) -> None:
        while self.i < len(self.s) and self.s[self.i] in " \t":
            self.i += 1

    def _at_word_start(self) -> bool:
        return self.i == 0 or self.s[self.i - 1] in METACHARS

    def _digits_then_redirect(self) -> bool:
        j = self.i
        while j < len(self.s) and self.s[j].isdigit():
            j += 1
        return j < len(self.s) and self.s[j] in "<>" and self._at_word_start()

    def _read_operator(self) -> str:
        s = self.s
        for op in (";;&", ";;", ";&", "&&", "||", "|&", ";", "&", "|"):
            if s.startswith(op, self.i):
                self.i += len(op)
                return op
        raise ParseError("operador desconocido")  # pragma: no cover

    def _read_redirect(self, command: Command) -> None:
        s = self.s
        while self.i < len(s) and s[self.i].isdigit():
            self.i += 1
        for op in ("<<<", "<<-", "<<", "&>>", "&>", ">>", ">|", ">&", "<&", "<>", ">", "<"):
            if s.startswith(op, self.i):
                self.i += len(op)
                break
        else:  # pragma: no cover
            raise ParseError("redirección desconocida")
        self._skip_blanks()
        if self.i >= len(s) or s[self.i] in "\n;&|()<>":
            raise ParseError("redirección sin destino")
        begin = self.i
        target = self._read_word()
        if op in ("<<", "<<-"):
            raw = s[begin : self.i]
            quoted = any(ch in raw for ch in "'\"\\")
            if not target.literal and not quoted:
                raise ParseError("delimitador de heredoc con expansiones")
            delimiter = "".join(v for k, v in target.parts if k in ("lit", "pat"))
            if not delimiter:
                raise ParseError("heredoc sin delimitador")
            body = Word()
            self.pending.append((delimiter, op == "<<-", quoted, body))
            command.heredoc_in = True
            command.redirects.append(Redirect(op, body))
            return
        if op == "<<<":
            command.heredoc_in = True
        command.redirects.append(Redirect(op, target))

    def _read_heredocs(self) -> None:
        s = self.s
        while self.pending:
            delimiter, strip_tabs, quoted, body = self.pending.pop(0)
            lines = []
            while True:
                if self.i >= len(s):
                    raise ParseError("heredoc sin cerrar")
                end = s.find("\n", self.i)
                line = s[self.i :] if end == -1 else s[self.i : end]
                self.i = len(s) if end == -1 else end + 1
                check = line.lstrip("\t") if strip_tabs else line
                if check == delimiter:
                    break
                lines.append(line)
            text = "\n".join(lines)
            if quoted:
                body.add("lit", text)
            else:
                inner = _Parser(text)
                inner._read_double_quoted_body(body, len(text))
            body.unquoted_text = ""

    # ── words ──────────────────────────────────────────────────────────────

    def _read_word(self) -> Word:
        s = self.s
        word = Word()
        begin = self.i
        if s.startswith("~", self.i):
            word.tilde = True
        while self.i < len(s):
            c = s[self.i]
            if c in METACHARS:
                break
            if c == "\\":
                if s.startswith("\\\n", self.i):
                    self.i += 2
                    continue
                if self.i + 1 >= len(s):
                    raise ParseError("barra invertida al final")
                word.add("lit", s[self.i + 1])
                self.i += 2
            elif c == "'":
                end = s.find("'", self.i + 1)
                if end == -1:
                    raise ParseError("comilla simple sin cerrar")
                word.add("lit", s[self.i + 1 : end])
                self.i = end + 1
            elif c == "$" and s.startswith("$'", self.i):
                j = self.i + 2
                while j < len(s) and s[j] != "'":
                    j += 2 if s[j] == "\\" else 1
                if j >= len(s):
                    raise ParseError("comilla $'...' sin cerrar")
                word.add("lit", _decode_ansi_c(s[self.i + 2 : j]))
                self.i = j + 1
            elif c == '"':
                self.i += 1
                self._read_double_quoted(word)
            elif c == "`":
                self._read_backticks(word)
                word.unquoted_dynamic = True
            elif c == "$":
                if self._read_dollar(word):
                    word.unquoted_dynamic = True
                else:
                    word.add("lit", "$")
                    self.i += 1
            elif c in "*?[":
                word.add("pat", c)
                self.i += 1
            else:
                word.add("lit", c)
                self.i += 1
        word.unquoted_text = _unquoted_skeleton(s[begin : self.i])
        return word

    def _read_double_quoted(self, word: Word) -> None:
        """Read from after the opening quote up to the closing one."""
        s = self.s
        while True:
            if self.i >= len(s):
                raise ParseError("comilla doble sin cerrar")
            c = s[self.i]
            if c == '"':
                self.i += 1
                return
            self._read_double_quoted_char(word)

    def _read_double_quoted_body(self, word: Word, end: int) -> None:
        while self.i < end:
            self._read_double_quoted_char(word)

    def _read_double_quoted_char(self, word: Word) -> None:
        s = self.s
        c = s[self.i]
        if c == "\\" and self.i + 1 < len(s):
            n = s[self.i + 1]
            if n == "\n":
                self.i += 2
            elif n in '$`"\\':
                word.add("lit", n)
                self.i += 2
            else:
                word.add("lit", "\\")
                self.i += 1
        elif c == "`":
            self._read_backticks(word)
        elif c == "$":
            if not self._read_dollar(word):
                word.add("lit", "$")
                self.i += 1
        else:
            word.add("lit", c)
            self.i += 1

    def _read_dollar(self, word: Word) -> bool:
        """Read an expansion that starts at `$`. False if the `$` is literal."""
        s = self.s
        nxt = s[self.i + 1] if self.i + 1 < len(s) else ""
        if s.startswith("$((", self.i):
            j = self.i + 3
            depth = 2
            while j < len(s) and depth:
                if s[j] == "(":
                    depth += 1
                elif s[j] == ")":
                    depth -= 1
                j += 1
            if depth:
                raise ParseError("expansión aritmética sin cerrar")
            inner = s[self.i + 3 : j - 2]
            if "$(" in inner or "`" in inner:
                raise ParseError("sustitución dentro de una expansión aritmética")
            word.add("arith", inner)
            self.i = j
            return True
        if nxt == "(":
            self.i += 2
            begin = self.i
            inner = _Parser(s)
            inner.i = self.i
            commands = inner.parse_list(stop=")")
            self.i = inner.i
            word.add("sub", s[begin : self.i - 1])
            word.subs.append(commands)
            return True
        if nxt == "{":
            end = s.find("}", self.i + 2)
            if end == -1:
                raise ParseError("${...} sin cerrar")
            inner = s[self.i + 2 : end]
            if "$(" in inner or "`" in inner or "{" in inner:
                raise ParseError("sustitución dentro de ${...}")
            name = _NAME.match(inner)
            word.add("var", name.group(0) if name else inner)
            self.i = end + 1
            return True
        if nxt and nxt in _SPECIAL_PARAMS:
            word.add("var", nxt)
            self.i += 2
            return True
        name = _NAME.match(s, self.i + 1)
        if name:
            word.add("var", name.group(0))
            self.i = name.end()
            return True
        return False

    def _read_backticks(self, word: Word) -> None:
        s = self.s
        j = self.i + 1
        chars = []
        while j < len(s) and s[j] != "`":
            if s[j] == "\\" and j + 1 < len(s) and s[j + 1] in "`$\\":
                chars.append(s[j + 1])
                j += 2
            else:
                chars.append(s[j])
                j += 1
        if j >= len(s):
            raise ParseError("comilla invertida sin cerrar")
        inner = "".join(chars)
        word.add("sub", inner)
        word.subs.append(parse(inner))
        self.i = j + 1

    def _read_process_substitution(self) -> Word:
        word = Word()
        begin = self.i + 2
        inner = _Parser(self.s)
        inner.i = begin
        commands = inner.parse_list(stop=")")
        self.i = inner.i
        word.add("sub", self.s[begin : self.i - 1])
        word.subs.append(commands)
        word.unquoted_dynamic = True
        return word


def _unquoted_skeleton(raw: str) -> str:
    """The raw word with quoted parts blanked out, to look for brace expansion."""
    out = []
    i = 0
    quote = ""
    while i < len(raw):
        c = raw[i]
        if quote:
            if c == quote:
                quote = ""
            elif c == "\\" and quote == '"':
                i += 1
            out.append(" ")
        elif c == "\\":
            out.append(" ")
            i += 1
        elif c in "'\"":
            quote = c
            out.append(" ")
        else:
            out.append(c)
        i += 1
    return "".join(out)
