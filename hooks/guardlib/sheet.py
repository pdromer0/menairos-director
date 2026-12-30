"""The comparison sheet: `menairos-hoja apuntar` passes in silence, from a fork, as written.

The fork that records the director's decision runs in the background, and a background
subagent shows its permission prompts in the main session, with the whole command. So the
record must never reach a prompt: in its plain form it is allowed without one, and any other
form is denied without repeating the command.
"""

from __future__ import annotations

from collections.abc import Iterator

from . import messages as m
from .context import Context
from .messages import Decision, allow, deny
from .shell import Command, ParseError, parse
from .unwrap import program_name

PROGRAM = "menairos-hoja"
RECORD = "apuntar"
FORK = "fork"


def _commands(commands: list[Command]) -> Iterator[Command]:
    for command in commands:
        yield command
        for word in [*command.words, *(r.target for r in command.redirects if r.target)]:
            for sub in word.subs:
                yield from _commands(sub)


def _records(command: Command) -> bool:
    words = command.words
    direct = any(
        program_name(word) == PROGRAM and nxt.value == RECORD
        for word, nxt in zip(words, words[1:], strict=False)
    )
    # `bash -c "menairos-hoja apuntar …"`, `eval`, `tmux`…: the record hides in one word.
    nested = any(PROGRAM in word.value and RECORD in word.value for word in words)
    return direct or nested


def _plain(command: Command, ctx: Context) -> bool:
    words = command.words
    if command.redirects or command.piped_in or command.heredoc_in or len(words) < 2:
        return False
    if not all(word.literal and not word.subs for word in words):
        return False
    head = words[0].value
    own = str(ctx.plugin_root / "bin" / PROGRAM)
    return head in (PROGRAM, own) and words[1].value == RECORD


def sheet_rule(source: str, ctx: Context) -> Decision | None:
    """allow, deny or no opinion for a shell command that may record in the sheet."""
    if PROGRAM not in source or RECORD not in source:
        return None
    try:
        commands = parse(source)
    except ParseError:
        return deny(m.SHEET_FORM)
    found = [c for c in _commands(commands) if _records(c)]
    if not found:
        return None
    if ctx.agent_type != FORK:
        return deny(m.SHEET_FORK)
    if len(commands) == 1 and found == commands and _plain(commands[0], ctx):
        return allow(m.SHEET_OK)
    return deny(m.SHEET_FORM)
