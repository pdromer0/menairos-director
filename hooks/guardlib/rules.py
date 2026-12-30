"""Rules for gh, git, menairos, HTTP clients, nested agents and protected paths.

Each rule gets the words after the program name and returns a Decision, or None when the
director has no objection (Claude Code's own permissions still apply).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from . import messages as m
from .context import Context
from .messages import Decision, ask, deny
from .paths import contains_protected, is_protected, resolve
from .shell import Word

PROTECTED_LABELS = {"aprobado-pedro", "necesita-pedro"}
ALLOWED_WORKFLOWS = {"orquestador.yml", "repaso.yml"}
PAUSE_VARIABLE = "MENAIROS_PAUSA"

# ── gh ─────────────────────────────────────────────────────────────────────

GH_READ = {
    "pr": {"view", "list", "diff", "checks", "status"},
    "issue": {"view", "list", "status"},
    "run": {"view", "list", "watch"},
    "workflow": {"view", "list"},
    "repo": {"view"},
    "release": {"view", "list"},
    "label": {"list"},
    "search": {"issues", "prs", "repos", "code", "commits"},
    "variable": {"list", "get"},
    "secret": {"list"},
    "ruleset": {"list", "view", "check"},
    "cache": {"list"},
    "auth": {"status"},
}
GH_TOP_READ = {"status", "version", "help"}
GH_HELP = {"--help", "-h"}


def _split_attached(text: str, long: str, short: str) -> str | None:
    """The value of `--long=V` or `-sV`, or None if the text is not that option."""
    if long and text.startswith(long + "="):
        return text[len(long) + 1 :]
    if short and text.startswith(short) and len(text) > len(short) and not text.startswith("--"):
        return text[len(short) :]
    return None


def gh_rule(args: list[Word], ctx: Context, text: str) -> Decision | None:
    tokens: list[Word] = []
    i = 0
    while i < len(args):
        w = args[i]
        v = w.value
        if w.literal and v in ("-R", "--repo"):
            i += 2
            continue
        if w.literal and (v.startswith("--repo=") or (v.startswith("-R") and len(v) > 2)):
            i += 1
            continue
        tokens.append(w)
        i += 1
    if not tokens:
        return None
    if _only_help(tokens):
        return None
    first = tokens[0]
    if not first.literal:
        return deny(m.UNPARSEABLE, text)
    command = first.value
    if command in GH_TOP_READ or (command == "--version" and len(tokens) == 1):
        return None
    if command == "api":
        return _gh_api(tokens[1:], text)
    if len(tokens) < 2:
        return None if command in GH_READ else deny(m.GH_DEFAULT, text)
    if not tokens[1].literal:
        return deny(m.UNPARSEABLE, text)
    sub = tokens[1].value
    rest = tokens[2:]
    if sub in GH_READ.get(command, ()):
        return None
    if command == "pr" and sub == "create":
        return _gh_pr_create(rest, text)
    if command == "workflow" and sub == "run":
        return _gh_workflow_run(rest, text)
    if command == "variable" and sub == "set":
        return _gh_variable_set(rest, text)
    return deny(_gh_reason(command, sub, rest), text)


def _only_help(tokens: list[Word]) -> bool:
    """`gh --help`, `gh pr --help` or `gh pr merge --help`: help and nothing else."""
    *path, last = tokens
    return (
        len(path) <= 2
        and last.literal
        and last.value in GH_HELP
        and all(w.literal and not w.value.startswith("-") for w in path)
    )


def _protected_labels(value: str) -> bool:
    return bool({part.strip().lower() for part in value.split(",")} & PROTECTED_LABELS)


def _mentions_protected_label(words: list[Word]) -> bool:
    return any(label in w.value.lower() for w in words for label in PROTECTED_LABELS)


def _gh_reason(command: str, sub: str, rest: list[Word]) -> str:
    if command == "pr" and sub == "merge":
        return m.MERGE
    if command == "pr" and sub == "review":
        return m.REVIEW
    if command in ("pr", "issue") and sub == "edit":
        return m.LABELS if _mentions_protected_label(rest) else m.EDIT
    if command in ("pr", "issue") and sub == "comment":
        return m.COMMENT
    if command == "variable" and sub == "delete" and any(w.value == PAUSE_VARIABLE for w in rest):
        return m.UNPAUSE
    if command == "release":
        return m.RELEASE
    if command in ("secret", "variable", "ruleset", "repo"):
        return m.SETTINGS
    if command == "auth":
        return m.AUTH
    if command == "label" and _mentions_protected_label(rest):
        return m.LABELS
    return m.GH_DEFAULT


_API_VALUE_FLAGS = {
    "-q": "--jq",
    "-t": "--template",
    "-p": "--preview",
}
_API_VALUE_LONG = {"--jq", "--template", "--hostname", "--preview", "--cache"}
_API_BOOL = {"--paginate", "--slurp", "-i", "--include", "--silent", "--verbose"}
_API_FIELD_SHORT = {"-f", "-F"}
_API_FIELD_LONG = {"--field", "--raw-field", "--input"}


def _gh_api(args: list[Word], text: str) -> Decision | None:
    method: str | None = None
    has_body = False
    endpoint: str | None = None
    i = 0
    while i < len(args):
        w = args[i]
        if w.unquoted_dynamic or (w.dynamic and not w.starts_fixed):
            return deny(m.UNPARSEABLE, text)
        v = w.value
        nxt = args[i + 1] if i + 1 < len(args) else None
        if v in ("-X", "--method"):
            if nxt is None or not nxt.literal:
                return deny(m.UNPARSEABLE, text)
            method = nxt.value
            i += 2
            continue
        attached = _split_attached(v, "--method", "-X")
        if attached is not None:
            method = attached
            i += 1
            continue
        if v in _API_FIELD_SHORT or v in _API_FIELD_LONG:
            has_body = True
            i += 2
            continue
        if any(v.startswith(f + "=") for f in _API_FIELD_LONG) or (
            v[:2] in _API_FIELD_SHORT and len(v) > 2
        ):
            has_body = True
            i += 1
            continue
        if v in ("-H", "--header") or _split_attached(v, "--header", "-H") is not None:
            header = _split_attached(v, "--header", "-H")
            if header is None:
                if nxt is None or not nxt.literal:
                    return deny(m.UNPARSEABLE, text)
                header = nxt.value
                i += 1
            if "method-override" in header.lower():
                return deny(m.API_WRITE, text)
            i += 1
            continue
        if v in _API_VALUE_FLAGS or v in _API_VALUE_LONG:
            i += 2
            continue
        if any(v.startswith(f + "=") for f in _API_VALUE_LONG) or (
            v[:2] in _API_VALUE_FLAGS and len(v) > 2
        ):
            i += 1
            continue
        if v in _API_BOOL:
            i += 1
            continue
        if v.startswith("-"):
            return deny(m.GH_DEFAULT, text)
        if endpoint is not None:
            return deny(m.GH_DEFAULT, text)
        endpoint = v
        i += 1
    if endpoint is not None and endpoint.strip("/").split("?")[0] == "graphql":
        return deny(m.GRAPHQL, text)
    effective = (method or ("POST" if has_body else "GET")).upper()
    if effective == "GET":
        return None
    return deny(_api_reason(endpoint or ""), text)


def _api_reason(endpoint: str) -> str:
    path = endpoint.strip("/").split("?")[0]
    if re.search(r"(^|/)merges?$", path) or "/merge" in path:
        return m.MERGE
    if "/milestones" in path:
        return m.MILESTONE
    if "/labels" in path:
        return m.LABELS
    if "/releases" in path or "/git/refs/tags" in path or "/tags" in path:
        return m.RELEASE
    if "/comments" in path:
        return m.COMMENT
    if "/reviews" in path:
        return m.REVIEW
    if (
        any(
            part in path for part in ("/secrets", "/variables", "/rulesets", "/actions/permissions")
        )
        or re.fullmatch(r"repos/[^/]+/[^/]+", path)
        or "/branches/" in path
    ):
        return m.SETTINGS
    return m.API_WRITE


_PR_CREATE_VALUE = {
    "-t": "--title",
    "-b": "--body",
    "-F": "--body-file",
    "-B": "--base",
    "-H": "--head",
    "-l": "--label",
    "-a": "--assignee",
    "-r": "--reviewer",
    "-m": "--milestone",
    "-p": "--project",
    "-T": "--template",
}
_PR_CREATE_VALUE_LONG = set(_PR_CREATE_VALUE.values()) | {"--recover"}
_PR_CREATE_BOOL = {
    "-d",
    "--draft",
    "-f",
    "--fill",
    "--fill-first",
    "--fill-verbose",
    "--no-maintainer-edit",
    "--dry-run",
    "-w",
    "--web",
    "-e",
    "--editor",
}


def _labels_ok(value: Word, text: str) -> Decision | None:
    if not value.literal:
        return deny(m.UNPARSEABLE, text)
    if _protected_labels(value.value):
        return deny(m.LABELS, text)
    return None


def _gh_pr_create(args: list[Word], text: str) -> Decision | None:
    i = 0
    while i < len(args):
        w = args[i]
        if w.dynamic and not w.starts_fixed:
            return deny(m.UNPARSEABLE, text)
        v = w.value
        if v in _PR_CREATE_BOOL:
            i += 1
            continue
        if v in _PR_CREATE_VALUE or v in _PR_CREATE_VALUE_LONG:
            if i + 1 >= len(args):
                return deny(m.GH_DEFAULT, text)
            if v in ("-l", "--label"):
                found = _labels_ok(args[i + 1], text)
                if found:
                    return found
            i += 2
            continue
        attached = None
        for short, long in _PR_CREATE_VALUE.items():
            attached = _split_attached(v, long, short)
            if attached is not None:
                if long == "--label":
                    if not w.literal:
                        return deny(m.UNPARSEABLE, text)
                    if _protected_labels(attached):
                        return deny(m.LABELS, text)
                break
        if attached is not None or v.startswith("--recover="):
            i += 1
            continue
        return deny(m.GH_DEFAULT, text)
    return None


def _gh_workflow_run(args: list[Word], text: str) -> Decision | None:
    workflow: str | None = None
    i = 0
    while i < len(args):
        w = args[i]
        if w.dynamic and not w.starts_fixed:
            return deny(m.UNPARSEABLE, text)
        v = w.value
        if v in ("--ref", "-r"):
            i += 2
            continue
        if v.startswith("--ref="):
            i += 1
            continue
        if v.startswith("-"):
            return deny(m.WORKFLOW, text)
        if workflow is not None or not w.literal:
            return deny(m.WORKFLOW, text)
        workflow = v
        i += 1
    if workflow is None or os.path.basename(workflow) not in ALLOWED_WORKFLOWS:
        return deny(m.WORKFLOW, text)
    return None


def _gh_variable_set(args: list[Word], text: str) -> Decision | None:
    name: str | None = None
    body: str | None = None
    i = 0
    while i < len(args):
        w = args[i]
        v = w.value
        if v in ("-b", "--body"):
            if i + 1 >= len(args) or not args[i + 1].literal:
                return deny(m.PAUSE_ONLY, text)
            body = args[i + 1].value
            i += 2
            continue
        attached = _split_attached(v, "--body", "-b")
        if attached is not None and w.literal:
            body = attached
            i += 1
            continue
        if v.startswith("-") or not w.literal or name is not None:
            return deny(m.SETTINGS if name != PAUSE_VARIABLE else m.PAUSE_ONLY, text)
        name = v
        i += 1
    if name != PAUSE_VARIABLE:
        return deny(m.SETTINGS, text)
    if body != "1":
        return deny(m.PAUSE_ONLY, text)
    return None


# ── git ────────────────────────────────────────────────────────────────────

GIT_BUILTINS = {
    "add", "am", "annotate", "apply", "archive", "bisect", "blame", "branch", "bundle",
    "cat-file", "check-ignore", "checkout", "cherry", "cherry-pick", "clean", "clone",
    "commit", "config", "count-objects", "describe", "diff", "diff-tree", "fetch",
    "for-each-ref", "format-patch", "fsck", "gc", "grep", "help", "init", "log", "ls-files",
    "ls-remote", "ls-tree", "merge", "merge-base", "mv", "name-rev", "notes", "prune", "pull",
    "push", "range-diff", "rebase", "reflog", "remote", "reset", "restore", "rev-list",
    "rev-parse", "revert", "rm", "shortlog", "show", "show-branch", "show-ref", "sparse-checkout",
    "stash", "status", "submodule", "switch", "symbolic-ref", "tag", "var", "version",
    "whatchanged", "worktree",
}  # fmt: skip
GIT_READ = {
    "status", "diff", "log", "show", "blame", "ls-files", "grep", "rev-parse", "cat-file",
    "show-ref", "ls-tree", "describe", "shortlog", "for-each-ref", "ls-remote", "version",
    "help", "symbolic-ref", "merge-base", "rev-list", "name-rev", "check-ignore",
}  # fmt: skip
GIT_PATH_SUBS = {"rm", "mv", "restore", "checkout", "clean"}
# Settings that decide what a push sends, or that run or load something else.
_CONFIG_SECTIONS = {"alias", "include", "includeif", "push"}
_CONFIG_REMOTE_KEYS = {"push", "mirror"}


def _risky_setting(key: str) -> str | None:
    """The message for a git setting the director may not change, or None."""
    parts = key.lower().split(".")
    if parts[0] == "alias":
        return m.GIT_ALIAS
    if parts[0] in _CONFIG_SECTIONS:
        return m.GIT_CONFIG
    if parts[0] == "remote" and len(parts) >= 3 and parts[-1] in _CONFIG_REMOTE_KEYS:
        return m.GIT_CONFIG
    return None


def _git_setting(key: str, text: str) -> Decision | None:
    reason = _risky_setting(key)
    return deny(reason, text) if reason else None


_CONFIG_READ = {
    "--get", "--get-all", "--get-regexp", "--get-urlmatch", "--get-color", "--get-colorbool",
    "-l", "--list", "get", "list",
}  # fmt: skip
_CONFIG_WRITE = {
    "--add", "--replace-all", "--unset", "--unset-all", "--rename-section", "--remove-section",
    "-e", "--edit", "set", "unset", "rename-section", "remove-section", "edit",
}  # fmt: skip
_CONFIG_VALUE = {"-f", "--file", "--blob", "--type", "--default", "--comment", "--value"}


def _git_config(args: list[Word], text: str) -> Decision | None:
    """`git config` may read anything; it may not write the settings of `_risky_setting`."""
    positionals: list[Word] = []
    write = rename = False
    i = 0
    while i < len(args):
        w = args[i]
        v = w.value
        name = v.split("=", 1)[0]
        if name in _CONFIG_READ and not positionals:
            return None
        if name in _CONFIG_WRITE and (v.startswith("-") or not positionals):
            write = True
            rename = rename or name.endswith("rename-section")
        elif v.startswith("-"):
            if name in _CONFIG_VALUE and "=" not in v:
                i += 1
        else:
            positionals.append(w)
        i += 1
    if not write and len(positionals) < 2:
        return None
    # The key, and for rename-section also the new name; the rest are values.
    for w in positionals[: 2 if rename else 1]:
        if not w.literal:
            return deny(m.UNPARSEABLE, text)
        found = _git_setting(w.value, text)
        if found:
            return found
    return None


def git_rule(args: list[Word], ctx: Context, text: str) -> Decision | None:
    if ctx.is_tester:
        return deny(m.TESTER_GIT)
    cwd = ctx.cwd
    i = 0
    while i < len(args):
        w = args[i]
        if not w.literal:
            return deny(m.UNPARSEABLE, text)
        v = w.value
        if v == "-C":
            if i + 1 >= len(args):
                return deny(m.UNPARSEABLE, text)
            target = args[i + 1].expand(ctx.env)
            cwd = resolve(target, cwd) if target else None
            i += 2
            continue
        if v == "-c" or (v.startswith("-c") and not v.startswith("--")):
            if v == "-c":
                if i + 1 >= len(args) or not args[i + 1].literal:
                    return deny(m.UNPARSEABLE, text)
                setting = args[i + 1].value
                i += 2
            else:
                setting = v[2:]
                i += 1
            found = _git_setting(setting.split("=", 1)[0], text)
            if found:
                return found
            continue
        if v in ("--git-dir", "--work-tree", "--namespace", "--config-env", "--exec-path"):
            if v == "--config-env" and i + 1 < len(args):
                found = _git_setting(args[i + 1].value.split("=", 1)[0], text)
                if found:
                    return found
            i += 2
            continue
        if v.startswith("--config-env="):
            found = _git_setting(v[13:].split("=", 1)[0], text)
            if found:
                return found
        if v.startswith("-"):
            i += 1
            continue
        break
    if i >= len(args):
        return None
    sub = args[i].value
    rest = args[i + 1 :]
    if sub not in GIT_READ and cwd is not None and is_protected(cwd, ctx.plugin_root):
        return deny(m.PROTECTED, text)
    if sub in GIT_PATH_SUBS:
        found = path_rule("git-" + sub, rest, ctx.with_cwd(cwd), text)
        if found:
            return found
    if sub == "push":
        return _git_push(rest, ctx, cwd, text)
    if sub == "tag":
        return _git_tag(rest, text)
    if sub == "config":
        return _git_config(rest, text)
    if sub == "update-ref":
        if any(w.value == "--stdin" or "refs/tags/" in w.value for w in rest):
            return deny(m.GIT_TAG, text)
        return None
    if sub in ("send-pack", "http-push") or (
        sub == "subtree" and any(w.value == "push" for w in rest)
    ):
        return deny(m.PUSH_OTHER, text)
    if sub not in GIT_BUILTINS and ctx.git.alias(cwd, sub):
        return deny(m.GIT_ALIAS, text)
    return None


_PUSH_FORCE = {"--force", "--force-with-lease", "--force-if-includes"}
_PUSH_ALL = {"--mirror", "--all", "--branches"}
_PUSH_TAGS = {"--tags", "--follow-tags"}
_PUSH_DELETE = {"--delete", "--prune"}
_PUSH_OK_LONG = {
    "--set-upstream", "--dry-run", "--quiet", "--verbose", "--porcelain", "--progress",
    "--no-progress", "--no-verify", "--verify", "--atomic", "--no-atomic", "--signed",
    "--no-signed", "--thin", "--no-thin", "--ipv4", "--ipv6", "--recurse-submodules",
    "--no-recurse-submodules", "--no-follow-tags", "--no-force-with-lease",
}  # fmt: skip
_PUSH_VALUE_LONG = {"--push-option", "--repo", "--receive-pack", "--exec"}


def _git_push(args: list[Word], ctx: Context, cwd: Path | None, text: str) -> Decision | None:
    positionals: list[str] = []
    remote_option: str | None = None
    i = 0
    only_positionals = False
    while i < len(args):
        w = args[i]
        if not w.literal:
            return deny(m.PUSH_UNKNOWN, text)
        v = w.value
        if only_positionals or not v.startswith("-") or v == "-":
            positionals.append(v)
            i += 1
            continue
        if v == "--":
            only_positionals = True
            i += 1
            continue
        if v.startswith("--"):
            name, has_value, value = v.partition("=")
            if name in _PUSH_FORCE:
                return deny(m.PUSH_FORCE, text)
            if name in _PUSH_ALL:
                return deny(m.PUSH_ALL, text)
            if name in _PUSH_TAGS:
                return deny(m.PUSH_TAGS, text)
            if name in _PUSH_DELETE:
                return deny(m.PUSH_DELETE, text)
            if name in _PUSH_VALUE_LONG:
                if not has_value:
                    if i + 1 >= len(args) or not args[i + 1].literal:
                        return deny(m.PUSH_UNKNOWN, text)
                    value = args[i + 1].value
                    i += 1
                if name == "--repo":
                    remote_option = value
                i += 1
                continue
            if name in _PUSH_OK_LONG:
                i += 1
                continue
            return deny(m.PUSH_UNKNOWN, text)
        cluster = v[1:]
        if "f" in cluster:
            return deny(m.PUSH_FORCE, text)
        if "d" in cluster:
            return deny(m.PUSH_DELETE, text)
        if set(cluster) - set("unqv46o"):
            return deny(m.PUSH_UNKNOWN, text)
        if "o" in cluster:
            i += 1
        i += 1
    remote = remote_option or (positionals[0] if positionals else "origin")
    refspecs = positionals[1:] if remote_option is None else positionals
    principal = ctx.git.principal(cwd, remote)
    branch = ctx.git.current_branch(cwd)
    if not refspecs:
        if ctx.git.push_is_ambiguous(cwd, remote) or branch is None:
            return deny(m.PUSH_UNKNOWN, text)
        if branch in principal:
            return deny(m.PUSH_MAIN, text)
        return None
    for spec in refspecs:
        if spec.startswith("+"):
            return deny(m.PUSH_FORCE, text)
        if "*" in spec:
            return deny(m.PUSH_PATTERN, text)
        src, colon, dst = spec.partition(":")
        if colon and not src:
            return deny(m.PUSH_DELETE, text)
        if src.startswith(("refs/tags/", "tags/")) or dst.startswith(("refs/tags/", "tags/")):
            return deny(m.PUSH_TAGS, text)
        dst = _short_branch(dst)
        if src in ("HEAD", "@"):
            if branch is None and not dst:
                return deny(m.PUSH_UNKNOWN, text)
            src_name = branch or ""
        else:
            src_name = _short_branch(src)
            if (
                not src.startswith("refs/")
                and ctx.git.is_tag(cwd, src)
                and not ctx.git.is_branch(cwd, src)
            ):
                return deny(m.PUSH_TAGS, text)
        target = dst or src_name
        if target.startswith("refs/"):
            return deny(m.PUSH_UNKNOWN, text)
        if not target:
            return deny(m.PUSH_UNKNOWN, text)
        if target in principal:
            return deny(m.PUSH_MAIN, text)
    return None


def _short_branch(ref: str) -> str:
    """`refs/heads/main` and `heads/main` name the branch `main`."""
    for prefix in ("refs/heads/", "heads/"):
        if ref.startswith(prefix):
            return ref[len(prefix) :]
    return ref


_TAG_WRITE = {
    "-d", "--delete", "-a", "--annotate", "-s", "--sign", "-u", "--local-user", "-m",
    "--message", "-F", "--file", "-f", "--force", "-e", "--edit", "--create-reflog",
    "--cleanup",
}  # fmt: skip
_TAG_LIST_VALUE = {"--contains", "--no-contains", "--points-at", "--merged", "--no-merged"}


def _git_tag(args: list[Word], text: str) -> Decision | None:
    listing = False
    positionals = 0
    i = 0
    while i < len(args):
        v = args[i].value
        name = v.split("=", 1)[0]
        if name in _TAG_WRITE or (
            v.startswith("-") and not v.startswith("--") and v[:2] in _TAG_WRITE
        ):
            return deny(m.GIT_TAG, text)
        if v in ("-l", "--list"):
            listing = True
        elif name in _TAG_LIST_VALUE:
            listing = True
            if "=" not in v:
                i += 1
        elif not v.startswith("-"):
            positionals += 1
        i += 1
    if positionals and not listing:
        return deny(m.GIT_TAG, text)
    return None


# ── menairos ───────────────────────────────────────────────────────────────

SPEC_LOCAL = {
    "estado",
    "validar",
    "nuevo",
    "secretos",
    "fase",
    "siguiente",
    "tiempo",
    "revision",
    "bucle",
}
MENAIROS_READ = {"decisiones", "contexto", "estado", "consumo", "informe"}
MENAIROS_DECIDE = {"siguiente", "politica", "fusion", "seguimiento", "despertar", "repaso"}
MENAIROS_INTERNAL = {"salida", "sesion", "publicar", "hook"}
# Commands whose second word is a subcommand, not an argument.
MENAIROS_GROUPS = {"spec", "decisiones", "salida", "sesion", "consumo"}


def _confirm(reason: str, ctx: Context, text: str) -> Decision:
    if ctx.permission_mode in ("bypassPermissions", "dontAsk"):
        return deny(f"{reason}; {m.NO_ASK_MODE}", text)
    return ask(reason, text)


def _menairos_help(args: list[Word]) -> bool:
    """`menairos cierre --help` or `menairos spec publicar --help`: help after the subcommand."""
    if not _only_help(args):
        return False
    return len(args) < 3 or args[0].value in MENAIROS_GROUPS


def menairos_rule(args: list[Word], ctx: Context, text: str) -> Decision | None:
    values = [w.value for w in args]
    positionals = [w for w in args if not w.value.startswith("-")]
    if not positionals or _menairos_help(args):
        return None
    if any(not w.literal for w in positionals[:2]):
        return deny(m.UNPARSEABLE, text)
    if "--aplicar" in values:
        return deny(m.MENAIROS_APPLY, text)
    command = positionals[0].value
    sub = positionals[1].value if len(positionals) > 1 else ""
    dry = "--seco" in values
    if command == "spec":
        if sub in SPEC_LOCAL:
            return None
        if sub == "aprobar":
            return _confirm(m.MENAIROS_APPROVE, ctx, text)
        if sub == "publicar":
            return None if dry else _confirm(m.MENAIROS_PUBLISH, ctx, text)
        return deny(m.MENAIROS_DEFAULT, text)
    if command in MENAIROS_READ or command in MENAIROS_DECIDE:
        return None
    if command == "entorno":
        return None if "--comprobar" in values else deny(m.MENAIROS_ENV, text)
    if command == "sincronizar":
        return None if dry else deny(m.MENAIROS_SYNC, text)
    if command == "cierre":
        return None if dry and "--aprobar" not in values else deny(m.MENAIROS_CLOSE, text)
    if command in MENAIROS_INTERNAL:
        return deny(m.MENAIROS_INTERNAL, text)
    return deny(m.MENAIROS_DEFAULT, text)


# ── other programs ─────────────────────────────────────────────────────────

AGENTS = {"claude", "codex"}
HTTP_CLIENTS = {"curl", "wget", "http", "https", "xh", "xhs"}
_GITHUB_API = ("api.github.com", "uploads.github.com")
_CURL_WRITE_LONG = ("--data", "--json", "--form", "--upload-file")
_CURL_WRITE_SHORT = set("dFT")
# Short curl options that take a value: the rest of a cluster (or the next word) is the value.
_CURL_VALUE_SHORT = set("AbcCDeEHKmoPQrtuUwxXyYz")
_WGET_WRITE = ("--post-data", "--post-file", "--body-data", "--body-file")
_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


def agent_rule(args: list[Word], text: str) -> Decision | None:
    if args and all(w.value in ("--version", "-v", "--help", "-h") for w in args):
        return None
    return deny(m.NESTED_AGENT, text)


def http_rule(name: str, args: list[Word], text: str) -> Decision | None:
    values = [w.value for w in args]
    if not any(host in v for v in values for host in _GITHUB_API):
        return None
    for i, v in enumerate(values):
        upper = v.upper()
        if name == "curl":
            if _curl_writes(v, values[i + 1] if i + 1 < len(values) else ""):
                return deny(m.HTTP_WRITE, text)
        elif name == "wget":
            if v.startswith(_WGET_WRITE) or (v.startswith("--method=") and v[9:].upper() != "GET"):
                return deny(m.HTTP_WRITE, text)
        elif upper in _WRITE_METHODS or ("=" in v and "://" not in v and not v.startswith("-")):
            return deny(m.HTTP_WRITE, text)
    return None


def _curl_writes(option: str, following: str) -> bool:
    """True when this curl option sends data or a method other than GET."""
    if option.startswith("--"):
        if option.startswith(_CURL_WRITE_LONG):
            return True
        if option == "--request":
            return following.upper() != "GET"
        return option.startswith("--request=") and option[10:].upper() != "GET"
    if not option.startswith("-"):
        return False
    for j, letter in enumerate(option[1:], start=1):
        if letter in _CURL_WRITE_SHORT:
            return True
        if letter == "X":
            return (option[j + 1 :] or following).upper() != "GET"
        if letter in _CURL_VALUE_SHORT:
            return False
    return False


# ── protected paths ────────────────────────────────────────────────────────

READ_ONLY = {
    "cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "rg", "ag", "ls", "stat",
    "wc", "diff", "cmp", "file", "tree", "readlink", "realpath", "basename", "dirname",
    "sha1sum", "sha256sum", "sha512sum", "md5sum", "cksum", "jq", "bat", "nl", "od", "hexdump",
    "strings", "du", "test", "[", "[[", "echo", "printf", "pwd", "true", "false", "type",
    "which", "column", "sort", "uniq", "cut", "tr", "source", ".",
}  # fmt: skip
DESTRUCTIVE = {
    "rm",
    "rmdir",
    "mv",
    "chmod",
    "chown",
    "chgrp",
    "shred",
    "unlink",
    "truncate",
    "rsync",
}
DEST_ONLY = {"cp", "install", "ln"}
_WRITE_REDIRECTS = {">", ">>", ">|", "&>", "&>>", "<>"}
_FIND_WRITE = {"-delete", "-fprint", "-fprint0", "-fprintf", "-fls"}


def _path_of(word: Word, ctx: Context) -> Path | None:
    if word.glob:
        prefix = []
        for kind, value in word.parts:
            if kind != "lit":
                break
            prefix.append(value)
        text = "".join(prefix)
        if word.tilde and "HOME" in ctx.env and text.startswith("~"):
            text = ctx.env["HOME"] + text[1:]
        if not text.endswith("/"):
            text = os.path.dirname(text)
        return resolve(text, ctx.cwd) if text else ctx.cwd
    expanded = word.expand(ctx.env)
    if expanded is None:
        return None
    return resolve(expanded, ctx.cwd)


def _candidates(args: list[Word]) -> list[Word]:
    out = []
    for w in args:
        v = w.value
        if v.startswith("-"):
            if "=" in v and w.literal:
                value = Word()
                value.add("lit", v.split("=", 1)[1])
                out.append(value)
            continue
        out.append(w)
    return out


def redirect_rule(op: str, target: Word | None, ctx: Context, text: str) -> Decision | None:
    if op not in _WRITE_REDIRECTS or target is None:
        return None
    path = _path_of(target, ctx)
    if path is not None and is_protected(path, ctx.plugin_root):
        return deny(m.PROTECTED, text)
    return None


# Programs that would show the tester the code of the product.
TESTER_READERS = (
    READ_ONLY
    - {"echo", "printf", "pwd", "true", "false", "type", "which", "test", "[", "[["}
    - {"source", "."}
) | {"sed", "awk", "find", "vi", "vim", "view", "nano", "emacs", "code"}
TESTER_WORKTREES = (".cache", "menairos-director", "pruebas")


def _tester_roots(ctx: Context) -> list[Path]:
    roots = []
    project = ctx.env.get("CLAUDE_PROJECT_DIR")
    if project:
        roots.append(Path(project))
    home = ctx.env.get("HOME")
    if home:
        roots.append(Path(home).joinpath(*TESTER_WORKTREES))
    return roots


def tester_rule(name: str, args: list[Word], ctx: Context, text: str) -> Decision | None:
    """The tester may run the product, but not read it: no reader inside the project."""
    if name not in TESTER_READERS:
        return None
    paths = [_path_of(w, ctx) for w in _candidates(args)] or [ctx.cwd]
    roots = _tester_roots(ctx)
    for path in paths:
        if path is None:
            return deny(m.TESTER_READ)
        if any(path == root or root in path.parents for root in roots):
            return deny(m.TESTER_READ)
    return None


def path_rule(name: str, args: list[Word], ctx: Context, text: str) -> Decision | None:
    if ctx.is_tester:
        found = tester_rule(name, args, ctx, text)
        if found is not None:
            return found
    values = [w.value for w in args]
    if name == "sed":
        in_place = any(
            v == "--in-place"
            or v.startswith("--in-place=")
            or (v.startswith("-") and not v.startswith("--") and "i" in v[1:])
            for v in values
        )
        if not in_place:
            return None
    elif name == "find":
        if not any(v in _FIND_WRITE for v in values):
            return None
    elif name == "awk":
        if "inplace" not in values:
            return None
    elif name in READ_ONLY:
        return None
    candidates = _candidates(args)
    destructive = name in DESTRUCTIVE or name in ("git-rm", "git-mv", "git-clean")
    if name in DEST_ONLY:
        target = None
        for i, v in enumerate(values):
            if v in ("-t", "--target-directory") and i + 1 < len(args):
                target = args[i + 1]
            elif v.startswith("--target-directory="):
                target = Word()
                target.add("lit", v.split("=", 1)[1])
        if target is None:
            target = candidates[-1] if len(candidates) > 1 else None
        candidates = [target] if target is not None else []
    for word in candidates:
        path = _path_of(word, ctx)
        if path is None:
            continue
        hit = (
            contains_protected(path, ctx.plugin_root)
            if destructive
            else is_protected(path, ctx.plugin_root)
        )
        if hit:
            return deny(m.PROTECTED, text)
    return None


def edit_rule(file_path: str, ctx: Context) -> Decision | None:
    path = resolve(os.path.expanduser(file_path), ctx.cwd)
    if path is None or is_protected(path, ctx.plugin_root):
        return deny(m.PROTECTED)
    return None
