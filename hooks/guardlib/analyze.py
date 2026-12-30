"""Walk a command line and apply the rules to every command it would run."""

from __future__ import annotations

import os
from pathlib import Path

from . import messages as m
from . import rules
from .context import Context
from .messages import DENY, Decision, deny, strongest
from .paths import resolve
from .shell import Command, ParseError, Word, parse
from .unwrap import SHELLS, is_assignment, program_name, unwrap

MAX_DEPTH = 8
_STRIP = {"!", "{", "}", "if", "then", "else", "elif", "fi", "while", "until", "do", "done"}
_SKIP = {"for", "select"}
_HIDDEN_DANGEROUS = {"gh", "git", "menairos", "eval", "env", "sudo", "doas", "xargs"} | (
    rules.AGENTS | SHELLS
)


class _State:
    """The folder that `cd` leaves for the commands that follow."""

    def __init__(self, ctx: Context) -> None:
        self.ctx = ctx


def analyze_script(source: str, ctx: Context, depth: int = 0) -> Decision | None:
    if depth > MAX_DEPTH:
        return deny(m.UNPARSEABLE, source.strip())
    try:
        commands = parse(source)
    except ParseError:
        return deny(m.UNPARSEABLE, source.strip())
    return _analyze_commands(commands, _State(ctx), depth)


def _analyze_commands(commands: list[Command], state: _State, depth: int) -> Decision | None:
    found: list[Decision | None] = []
    for command in commands:
        decision = _analyze_command(command, state, depth)
        if decision is not None and decision.kind == DENY:
            return decision
        found.append(decision)
    return strongest(found)


def _analyze_command(command: Command, state: _State, depth: int) -> Decision | None:
    found: list[Decision | None] = []
    words = [*command.words, *(r.target for r in command.redirects if r.target is not None)]
    for word in words:
        for sub in word.subs:
            inner = _analyze_commands(sub, _State(state.ctx), depth + 1)
            if inner is not None and inner.kind == DENY:
                return inner
            found.append(inner)
    for redirect in command.redirects:
        decision = rules.redirect_rule(redirect.op, redirect.target, state.ctx, command.text)
        if decision is not None:
            return decision
    found.append(_analyze_words(command.words, state, command, depth))
    return strongest(found)


def _analyze_words(
    words: list[Word], state: _State, command: Command, depth: int
) -> Decision | None:
    text = command.text
    words = _strip_syntax(list(words))
    if not words:
        return None
    head = words[0]
    if head.literal and head.value == "case":
        return deny(m.UNPARSEABLE, text)
    if head.literal and head.value in _SKIP:
        return None
    ctx = state.ctx
    for _ in range(MAX_DEPTH):
        if not head.literal:
            return deny(m.UNPARSEABLE, text)
        name = program_name(head)
        args = words[1:]
        if name in ("cd", "pushd"):
            state.ctx = ctx.with_cwd(_cd_target(args, ctx))
            return None
        if name == "find":
            return _find(args, ctx, text)
        inner = unwrap(name, args, ctx, text)
        if inner is None:
            return _apply_rules(name, args, ctx, text)
        if inner.cwd_changed:
            ctx = ctx.with_cwd(inner.cwd)
        if inner.kind == "stop":
            return inner.decision
        if inner.kind == "script":
            return analyze_script(inner.script, ctx, depth + 1)
        if inner.kind == "hidden":
            return _hidden(inner.words, ctx, text)
        words = inner.words
        while words and is_assignment(words[0]):
            words.pop(0)
        if not words:
            return None
        head = words[0]
    return deny(m.UNPARSEABLE, text)


def _strip_syntax(words: list[Word]) -> list[Word]:
    """Drop assignments and shell keywords before the command that actually runs.

    `function f { gh ...; }` and `coproc NAME { gh ...; }` keep the body; `coproc gh ...`
    keeps the command.
    """
    while words:
        head = words[0]
        if is_assignment(head) or (head.literal and head.value in _STRIP):
            words = words[1:]
        elif head.literal and head.value == "function" and len(words) >= 2:
            words = words[2:]
        elif head.literal and head.value == "coproc":
            named = len(words) >= 3 and words[2].literal and words[2].value == "{"
            words = words[2:] if named else words[1:]
        else:
            break
    return words


def _apply_rules(name: str, args: list[Word], ctx: Context, text: str) -> Decision | None:
    if name == "gh":
        return rules.gh_rule(args, ctx, text)
    if name == "git":
        return rules.git_rule(args, ctx, text)
    if name == "menairos":
        return rules.menairos_rule(args, ctx, text)
    if name in rules.AGENTS:
        return rules.agent_rule(args, text)
    if name in rules.HTTP_CLIENTS:
        found = rules.http_rule(name, args, text)
        if found:
            return found
    return rules.path_rule(name, args, ctx, text)


def _hidden(words: list[Word], ctx: Context, text: str) -> Decision | None:
    """A command run by xargs or find -exec: it gets arguments we cannot see."""
    if not words or not words[0].literal:
        return deny(m.UNPARSEABLE, text)
    name = program_name(words[0])
    if name in _HIDDEN_DANGEROUS or name.startswith("python"):
        return deny(m.UNPARSEABLE, text)
    command = Command(words=words, text=text)
    return _analyze_words(words, _State(ctx), command, MAX_DEPTH - 1)


def _find(args: list[Word], ctx: Context, text: str) -> Decision | None:
    own: list[Word] = []
    found: list[Decision | None] = []
    i = 0
    while i < len(args):
        v = args[i].value
        if v in ("-exec", "-execdir", "-ok", "-okdir"):
            j = i + 1
            while j < len(args) and args[j].value not in (";", "+"):
                j += 1
            decision = _hidden(args[i + 1 : j], ctx, text)
            if decision is not None and decision.kind == DENY:
                return decision
            found.append(decision)
            i = j + 1
            continue
        own.append(args[i])
        i += 1
    found.append(rules.path_rule("find", own, ctx, text))
    return strongest(found)


def _cd_target(args: list[Word], ctx: Context) -> Path | None:
    rest = [w for w in args if not w.value.startswith("-") or w.value == "-"]
    if not rest:
        home = ctx.env.get("HOME")
        return Path(home) if home else None
    if rest[0].value == "-":
        return None
    target = rest[0].expand(ctx.env)
    if target is None:
        return None
    return resolve(os.path.expanduser(target) if target.startswith("~") else target, ctx.cwd)
