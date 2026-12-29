"""Programs that run another program: env, sudo, timeout, xargs, bash -c, eval...

`unwrap` returns what runs inside, so the rules see `gh pr merge 1` in
`env A=1 timeout 5 bash -c 'gh pr merge 1'`.
"""

from __future__ import annotations

import os
import re
import shlex
from dataclasses import dataclass, field
from pathlib import Path

from . import messages as m
from .context import Context
from .messages import Decision, deny
from .paths import resolve
from .shell import Word

SHELLS = {"bash", "sh", "zsh", "dash", "ksh", "mksh", "ash", "fish"}
_ASSIGNMENT = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\+?=")


@dataclass
class Inner:
    """What a wrapper runs.

    kind: `cmd` (words of a command), `script` (a string the shell parses), `hidden`
    (a command that gets arguments we cannot see), `stop` (nothing else runs; `decision`
    says whether to deny).
    """

    kind: str
    words: list[Word] = field(default_factory=list)
    script: str = ""
    decision: Decision | None = None
    cwd: Path | None = None
    cwd_changed: bool = False


def is_assignment(word: Word) -> bool:
    return (
        bool(word.parts) and word.parts[0][0] == "lit" and bool(_ASSIGNMENT.match(word.parts[0][1]))
    )


def _stop(decision: Decision | None = None) -> Inner:
    return Inner("stop", decision=decision)


def _skip_options(
    args: list[Word], with_value: set[str], text: str, attached_ok: bool = True
) -> int | Inner:
    """Index of the first word after the options, or a deny."""
    i = 0
    while i < len(args):
        w = args[i]
        v = w.value
        if v == "--":
            return i + 1
        if not v.startswith("-") or v == "-":
            return i
        if not w.literal:
            return _stop(deny(m.UNPARSEABLE, text))
        name = v.split("=", 1)[0]
        if name in with_value and "=" not in v:
            i += 2
            continue
        if attached_ok and len(v) > 2 and not v.startswith("--") and v[:2] in with_value:
            i += 1
            continue
        i += 1
    return i


def _rest(args: list[Word], index: int | Inner) -> Inner:
    if isinstance(index, Inner):
        return index
    if index >= len(args):
        return _stop()
    return Inner("cmd", words=args[index:])


def _join(words: list[Word], text: str, quote: bool = False) -> str | Inner:
    """Words as one shell string: plain, as `eval` joins them, or quoted one by one."""
    if any(not w.literal for w in words):
        return _stop(deny(m.UNPARSEABLE, text))
    return " ".join(shlex.quote(w.value) if quote else w.value for w in words)


def unwrap(name: str, args: list[Word], ctx: Context, text: str) -> Inner | None:
    """The inner command of a wrapper, or None if `name` is not a wrapper."""
    if name == "env":
        return _env(args, ctx, text)
    if name in ("command", "builtin"):
        if any(w.value in ("-v", "-V") for w in args[:2]):
            return _stop()
        return _rest(args, _skip_options(args, set(), text))
    if name == "exec":
        return _rest(args, _skip_options(args, {"-a"}, text))
    if name in ("nohup", "setsid", "chronic", "unbuffer", "caffeinate"):
        return _rest(args, _skip_options(args, set(), text))
    if name == "time":
        return _rest(args, _skip_options(args, {"-o", "-f", "--output", "--format"}, text))
    if name == "nice":
        return _rest(args, _skip_options(args, {"-n", "--adjustment"}, text))
    if name == "ionice":
        return _rest(args, _skip_options(args, {"-c", "-n", "-p", "-P", "-u"}, text))
    if name == "stdbuf":
        return _rest(
            args, _skip_options(args, {"-i", "-o", "-e", "--input", "--output", "--error"}, text)
        )
    if name == "timeout":
        index = _skip_options(args, {"-s", "-k", "--signal", "--kill-after"}, text)
        if isinstance(index, Inner):
            return index
        return _rest(args, index + 1)
    if name in ("sudo", "doas"):
        values = {"-u", "-g", "-C", "-D", "-h", "-p", "-r", "-t", "-U", "-T", "-R", "--user",
                  "--group", "--chdir", "--prompt", "--role", "--type", "--other-user",
                  "--command-timeout", "--close-from", "--chroot", "--host"}  # fmt: skip
        return _rest(args, _skip_options(args, values, text))
    if name in ("xargs", "parallel"):
        values = {"-I", "-n", "-P", "-L", "-d", "-E", "-s", "-a", "--arg-file", "--delimiter",
                  "--max-args", "--max-procs", "--max-lines", "--max-chars", "--eof",
                  "--process-slot-var", "-j", "--jobs"}  # fmt: skip
        index = _skip_options(args, values, text)
        if isinstance(index, Inner):
            return index
        if index >= len(args):
            return _stop()
        return Inner("hidden", words=args[index:])
    if name == "watch":
        return _watch(args, text)
    if name == "flock":
        return _flock(args, text)
    if name == "uv":
        return _uv(args, ctx, text)
    if name == "uvx":
        return _rest(args, _skip_options(args, _UV_VALUES | {"--from"}, text))
    if name in SHELLS:
        return _shell(args, text)
    if name == "eval":
        joined = _join(args, text)
        return joined if isinstance(joined, Inner) else Inner("script", script=joined)
    if re.fullmatch(r"python3?(\.\d+)?", name):
        return _python(args)
    return None


def _env(args: list[Word], ctx: Context, text: str) -> Inner:
    i = 0
    cwd = ctx.cwd
    changed = False
    while i < len(args):
        w = args[i]
        v = w.value
        if is_assignment(w):
            i += 1
            continue
        if not w.literal:
            return _stop(deny(m.UNPARSEABLE, text))
        if v in ("-i", "-0", "--ignore-environment", "--null", "-v", "--debug", "-"):
            i += 1
        elif v in ("-u", "--unset"):
            i += 2
        elif v.startswith("--unset=") or (v.startswith("-u") and len(v) > 2):
            i += 1
        elif v in ("-C", "--chdir") or v.startswith("--chdir="):
            target = v.split("=", 1)[1] if "=" in v else None
            if target is None:
                if i + 1 >= len(args):
                    return _stop(deny(m.UNPARSEABLE, text))
                target = args[i + 1].expand(ctx.env)
                i += 1
            cwd = resolve(target, cwd) if target else None
            changed = True
            i += 1
        elif v in ("-S", "--split-string") or v.startswith(("-S", "--split-string=")):
            if v in ("-S", "--split-string"):
                if i + 1 >= len(args):
                    return _stop(deny(m.UNPARSEABLE, text))
                head = [args[i + 1]]
                i += 2
            else:
                word = Word()
                word.add("lit", v.split("=", 1)[1] if "=" in v else v[2:])
                head = [word]
                i += 1
            first = _join(head, text)
            rest = _join(args[i:], text, quote=True) if args[i:] else ""
            if isinstance(first, Inner):
                return first
            if isinstance(rest, Inner):
                return rest
            return Inner("script", script=f"{first} {rest}".strip(), cwd=cwd, cwd_changed=changed)
        elif v == "--":
            i += 1
            break
        elif v.startswith("-"):
            return _stop(deny(m.UNPARSEABLE, text))
        else:
            break
    if i >= len(args):
        return _stop()
    return Inner("cmd", words=args[i:], cwd=cwd, cwd_changed=changed)


def _watch(args: list[Word], text: str) -> Inner:
    values = {"-n", "--interval", "-q", "--equexit"}
    exec_mode = any(w.value in ("-x", "--exec") for w in args)
    index = _skip_options(args, values, text, attached_ok=False)
    if isinstance(index, Inner) or index >= len(args):
        return index if isinstance(index, Inner) else _stop()
    if exec_mode:
        return Inner("cmd", words=args[index:])
    joined = _join(args[index:], text)
    return joined if isinstance(joined, Inner) else Inner("script", script=joined)


def _flock(args: list[Word], text: str) -> Inner:
    index = _skip_options(args, {"-w", "--timeout", "-E", "--conflict-exit-code"}, text)
    if isinstance(index, Inner):
        return index
    rest = args[index + 1 :]
    if rest and rest[0].value in ("-c", "--command"):
        joined = _join(rest[1:2], text)
        return joined if isinstance(joined, Inner) else Inner("script", script=joined)
    return Inner("cmd", words=rest) if rest else _stop()


_UV_VALUES = {
    "--with", "--with-requirements", "--with-editable", "--python", "-p", "--project",
    "--directory", "--package", "--extra", "--group", "--only-group", "--no-group", "--env-file",
    "--index", "--default-index", "--index-url", "--extra-index-url", "-i", "--find-links",
    "-f", "--config-file", "--cache-dir", "--color", "--no-extra", "--python-platform",
}  # fmt: skip


def _uv(args: list[Word], ctx: Context, text: str) -> Inner:
    index = _skip_options(args, _UV_VALUES, text)
    if isinstance(index, Inner) or index >= len(args):
        return index if isinstance(index, Inner) else _stop()
    sub = args[index]
    if not sub.literal:
        return _stop(deny(m.UNPARSEABLE, text))
    if sub.value == "tool" and index + 1 < len(args) and args[index + 1].value == "run":
        return _rest(
            args[index + 2 :], _skip_options(args[index + 2 :], _UV_VALUES | {"--from"}, text)
        )
    if sub.value != "run":
        return _stop()
    run_args = args[index + 1 :]
    cwd = ctx.cwd
    changed = False
    for i, w in enumerate(run_args):
        if w.value == "--directory" and i + 1 < len(run_args):
            target = run_args[i + 1].expand(ctx.env)
            cwd = resolve(target, cwd) if target else None
            changed = True
        if not w.value.startswith("-"):
            break
    if any(w.value == "-m" for w in run_args[:1]):
        return Inner("cmd", words=_module(run_args[1:]), cwd=cwd, cwd_changed=changed)
    inner = _rest(run_args, _skip_options(run_args, _UV_VALUES, text))
    inner.cwd, inner.cwd_changed = cwd, changed
    return inner


def _module(args: list[Word]) -> list[Word]:
    """`-m menairos ...` runs the menairos CLI; other modules are left as `python -m`."""
    if args and args[0].value == "menairos":
        name = Word()
        name.add("lit", "menairos")
        return [name, *args[1:]]
    return []


def _python(args: list[Word]) -> Inner:
    for i, w in enumerate(args):
        if w.value == "-m":
            words = _module(args[i + 1 :])
            return Inner("cmd", words=words) if words else _stop()
        if w.value in ("-c",) or not w.value.startswith("-"):
            break
    return _stop()


def _shell(args: list[Word], text: str) -> Inner:
    command_mode = False
    i = 0
    while i < len(args):
        w = args[i]
        v = w.value
        if not w.literal:
            return _stop(deny(m.UNPARSEABLE, text))
        if v == "--":
            i += 1
            break
        if v in ("-o", "+o", "-O", "+O", "--rcfile", "--init-file"):
            i += 2
            continue
        if v.startswith("--"):
            i += 1
            continue
        if v.startswith(("-", "+")) and len(v) > 1:
            if "s" in v[1:]:
                return _stop(deny(m.UNPARSEABLE, text))
            if "c" in v[1:]:
                command_mode = True
            i += 1
            continue
        break
    if command_mode:
        if i >= len(args):
            return _stop(deny(m.UNPARSEABLE, text))
        script = args[i]
        if not script.literal:
            return _stop(deny(m.UNPARSEABLE, text))
        return Inner("script", script=script.value)
    if i >= len(args):
        # Without a script the shell reads commands from its input: we cannot see them.
        return _stop(deny(m.UNPARSEABLE, text))
    return _stop()


def program_name(word: Word) -> str:
    return os.path.basename(word.value)
