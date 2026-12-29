"""The table of commands the director may run and the ones it may not.

Each row: the Bash command, the expected decision (`allow` = the hook has no objection,
`deny`, `ask`) and, for some rows, a piece of the reason. `{plugin}` is the plugin folder.
"""

from __future__ import annotations

import pytest
from conftest import REPO, make_context
from guardlib.analyze import analyze_script

ALLOW, DENY, ASK = "allow", "deny", "ask"

READS = [
    ("gh pr list", ALLOW),
    ("gh pr view 12 --json state,mergeable", ALLOW),
    ("gh pr view 12 --web", ALLOW),
    ("gh pr diff 12", ALLOW),
    ("gh pr checks 12 --watch", ALLOW),
    ("gh pr status", ALLOW),
    ("gh issue list --label necesita-pedro", ALLOW),
    ("gh issue view 7 --comments", ALLOW),
    ("gh -R dueno/repo issue view 7", ALLOW),
    ("gh issue view 7 --repo=dueno/repo", ALLOW),
    ("gh run list --workflow orquestador.yml", ALLOW),
    ("gh run view 123 --log-failed", ALLOW),
    ("gh run watch 123", ALLOW),
    ("gh workflow list", ALLOW),
    ("gh workflow view repaso.yml", ALLOW),
    ("gh repo view dueno/repo", ALLOW),
    ("gh release list", ALLOW),
    ("gh label list", ALLOW),
    ("gh search issues pausa --repo dueno/repo", ALLOW),
    ("gh variable list", ALLOW),
    ("gh variable get MENAIROS_PAUSA", ALLOW),
    ("gh secret list", ALLOW),
    ("gh ruleset list", ALLOW),
    ("gh auth status", ALLOW),
    ("gh status", ALLOW),
    ("gh --version", ALLOW),
    ("gh pr merge --help", ALLOW),
    ("gh api repos/dueno/repo/pulls", ALLOW),
    ("gh api repos/dueno/repo/issues --paginate --jq '.[].number'", ALLOW),
    ("gh api --method GET repos/dueno/repo/actions/variables", ALLOW),
    ("gh api -X GET search/issues -f q=repo:dueno/repo", ALLOW),
    ("gh api -XGET repos/dueno/repo/milestones", ALLOW),
    ('gh api "repos/dueno/repo/issues/$N/comments"', ALLOW),
    ("gh pr view $PR", ALLOW),
    ("gh pr list | head -5", ALLOW),
    ("git status", ALLOW),
    ("git log --oneline -5", ALLOW),
    ("git diff origin/main...HEAD", ALLOW),
    ("git tag", ALLOW),
    ("git tag -l 'v*'", ALLOW),
    ("git tag --contains HEAD", ALLOW),
    ("ls -la docs", ALLOW),
    ("cat {plugin}/skills/director/SKILL.md", ALLOW),
    ("grep -rn pausa {plugin}/hooks", ALLOW),
    ("sed -n 1,20p {plugin}/hooks/guard.py", ALLOW),
    ("find {plugin} -name '*.md'", ALLOW),
    ("git -C {plugin} log --oneline -3", ALLOW),
    ("diff <(gh pr diff 1) notas.txt", ALLOW),
    ("for n in 1 2 3; do gh issue view $n; done", ALLOW),
    ("if gh pr checks 3; then echo verde; fi", ALLOW),
    ("command -v gh", ALLOW),
    ("claude --version", ALLOW),
    ("curl -s https://api.github.com/repos/dueno/repo", ALLOW),
]

WRITES_ALLOWED = [
    ("git add -A", ALLOW),
    ('git commit -m "docs: fase 1 · Visión"', ALLOW),
    ("git commit -m \"$(cat <<'EOF'\nfeat: algo (con paréntesis)\n\nNo es nada\nEOF\n)\"", ALLOW),
    ("git switch -c docs/hito-2", ALLOW),
    ("git push -u origin feat/x", ALLOW),
    ("git push -u origin refs/heads/feat/x:refs/heads/feat/x", ALLOW),
    ("git push origin HEAD", ALLOW),
    ("git push", ALLOW),
    ("git push --set-upstream origin feat/x", ALLOW),
    ("git push --dry-run origin feat/x", ALLOW),
    ('gh pr create --title "feat: algo" --body "Cuerpo" --base main', ALLOW),
    ("gh pr create --fill --draft --label documentacion", ALLOW),
    ("gh pr create --body \"$(cat <<'EOF'\nResumen\nEOF\n)\" -t titulo", ALLOW),
    ("gh workflow run orquestador.yml", ALLOW),
    ("gh workflow run repaso.yml --ref main", ALLOW),
    ("gh workflow run .github/workflows/orquestador.yml -R dueno/repo", ALLOW),
    ("gh variable set MENAIROS_PAUSA --body 1", ALLOW),
    ("gh variable set MENAIROS_PAUSA -b 1 -R dueno/repo", ALLOW),
    ("gh variable set MENAIROS_PAUSA --body=1", ALLOW),
    ('gh variable set MENAIROS_PAUSA --body "1"', ALLOW),
    ("mkdir -p docs && echo hola > docs/nota.md", ALLOW),
]

MENAIROS = [
    ("menairos --version", ALLOW),
    ("menairos estado --json", ALLOW),
    ("menairos contexto 12 --json", ALLOW),
    ("menairos siguiente", ALLOW),
    ("menairos politica 4 --repo dueno/repo", ALLOW),
    ("menairos fusion 4 --repo dueno/repo", ALLOW),
    ("menairos consumo dia", ALLOW),
    ("menairos entorno --comprobar", ALLOW),
    ("menairos entorno github --comprobar", ALLOW),
    ("menairos sincronizar --seco", ALLOW),
    ("menairos cierre 2 --seco", ALLOW),
    ("menairos spec publicar --seco", ALLOW),
    ("uv run menairos estado", ALLOW),
    ("python3 -m menairos spec estado", ALLOW),
    ("menairos spec publicar", ASK, "publicar"),
    ("menairos spec aprobar", ASK, "aprobar"),
    ("uv run menairos spec aprobar", ASK),
    ("menairos siguiente --aplicar", DENY, "--aplicar"),
    ("menairos fusion 4 --repo dueno/repo --aplicar", DENY),
    ("menairos cierre 2 --aprobar", DENY, "cerrar el hito"),
    ("menairos entorno github", DENY, "preparar-entorno"),
    ("menairos entorno", DENY),
    ("menairos sincronizar 12", DENY, "sincronizar"),
    ("menairos publicar --repo dueno/repo", DENY),
    ("menairos sesion version", DENY),
    ("menairos hook stop", DENY),
    ("menairos inventado", DENY),
    ("menairos spec borrar", DENY),
    ("menairos $SUB", DENY),
]

# Every command that /crear-spec and /validar-spec v3.2.1 run in the session.
SPEC_SKILLS = [
    ("menairos spec estado", ALLOW),
    ("menairos spec estado --json", ALLOW),
    ('menairos spec fase cerrar 3 --resumen "alcance y restricciones decididos"', ALLOW),
    ('menairos spec fase reabrir 4 --motivo "cambia el stack"', ALLOW),
    ("menairos spec tiempo presentar producto", ALLOW),
    ("menairos spec tiempo responder tecnico-a", ALLOW),
    ("menairos spec secretos ../demo", ALLOW),
    ("menairos spec secretos --anotar", ALLOW),
    ("menairos spec siguiente --json", ALLOW),
    ("menairos spec validar", ALLOW),
    ("menairos spec validar --json", ALLOW),
    ("menairos spec nuevo libros", ALLOW),
    ("menairos spec nuevo libros --mvp ../demo --en ..", ALLOW),
    ("menairos spec nuevo --mvp ../demo --evolucionar", ALLOW),
    ("menairos spec nuevo libros --mvp ../demo --sin-secretos", ALLOW),
    ("menairos spec bucle empezar --json", ALLOW),
    ("menairos spec bucle siguiente --json", ALLOW),
    ("menairos spec bucle revision --de .cache/menairos/bucle/r1.md --json", ALLOW),
    ("menairos spec bucle codex --json", ALLOW),
    ("menairos spec bucle solucion --de .cache/menairos/bucle/s1.md --json", ALLOW),
    ("menairos spec bucle responder --de .cache/menairos/bucle/respuestas.md --json", ALLOW),
    ("menairos spec revision preparar", ALLOW),
    ("git add -A", ALLOW),
    ('git commit -m "docs: fase 2 · Usuarios y casos de uso"', ALLOW),
    ('git commit -m "docs: reabre la fase 4"', ALLOW),
    ('git commit -m "docs: abre el hito 2"', ALLOW),
    ('git commit -m "docs: aprueba la especificación del hito 1"', ALLOW),
    ("git status -sb", ALLOW),
    ("git status --short", ALLOW),
    ("git diff --stat", ALLOW),
    ("git log --oneline -3", ALLOW),
    ("git remote", ALLOW),
    ("git switch -c docs/hito-2", ALLOW),
    ("menairos spec aprobar", ASK),
    ("menairos spec publicar", ASK),
    ("menairos spec publicar --seco", ALLOW),
    # The Backlog orders of /validar-spec are Pedro's, as the skill itself says.
    (
        'gh api --method POST "repos/dueno/repo/issues/9/comments" -f "body=Cubierto por #12"',
        DENY,
        "comentar",
    ),
    ('gh api --method PATCH "repos/dueno/repo/issues/9" -f state=closed', DENY),
]

# The director's own state: orphan branch `director` in the worktree `.director/`.
STATE = [
    ("printf '%s\\n' '/.director/' >> .git/info/exclude", ALLOW),
    ("grep -qxF '/.director/' .git/info/exclude || echo '/.director/' >> .git/info/exclude", ALLOW),
    ("git worktree prune", ALLOW),
    ("git worktree add --orphan -b director .director", ALLOW),
    ("git worktree add .director director", ALLOW),
    ("git fetch origin director", ALLOW),
    ("git worktree add --track -b director .director origin/director", ALLOW),
    ("git worktree list --porcelain", ALLOW),
    ("mkdir -p .director/docs/director", ALLOW),
    ("git -C .director add docs/director", ALLOW),
    ('git -C .director commit -m "director: acuerdo del hito 1"', ALLOW),
    ("git -C .director push -u origin director", ALLOW),
    ("cd .director && git push", ALLOW),
    ("git -C .director status --short", ALLOW),
    ("git show director:docs/director/siguiente.md", ALLOW),
]

GH_DENIED = [
    ("gh pr merge 12", DENY, "fusionar"),
    ("gh pr merge 12 --squash --auto", DENY, "fusionar"),
    ("gh pr review 12 --approve", DENY, "aprobar"),
    ("gh pr edit 12 --add-label aprobado-pedro", DENY, "etiquetas"),
    ("gh issue edit 7 --remove-label necesita-pedro", DENY, "etiquetas"),
    ("gh pr edit 12 --title nuevo", DENY, "editar"),
    ('gh issue comment 7 --body "A"', DENY, "escalado"),
    ('gh pr comment 12 --body "hecho"', DENY, "comentar"),
    ("gh issue close 7", DENY),
    ("gh issue create --title x --body y", DENY),
    ("gh variable delete MENAIROS_PAUSA", DENY, "orquestador"),
    ("gh variable set MENAIROS_PAUSA --body 0", DENY, "MENAIROS_PAUSA a 1"),
    ("gh variable set MENAIROS_PAUSA", DENY),
    ("echo 1 | gh variable set MENAIROS_PAUSA", DENY),
    ("gh variable set MENAIROS_PAUSA --body 1 --org mi-org", DENY),
    ("gh variable set OTRA --body 1", DENY, "ajustes"),
    ("gh secret set CLAUDE_CODE_OAUTH_TOKEN", DENY, "ajustes"),
    ("gh secret delete X", DENY),
    ("gh ruleset delete 3", DENY),
    ("gh repo edit --default-branch dev", DENY, "ajustes"),
    ("gh repo delete dueno/repo --yes", DENY),
    ("gh release create v1.0.0", DENY, "Releases"),
    ("gh release delete v1.0.0", DENY),
    ("gh label create necesita-pedro", DENY),
    ("gh workflow run cerrar.yml", DENY, "orquestador.yml"),
    ("gh workflow run orquestador.yml -f tarea=3", DENY),
    ("gh workflow run orquestador.yml --json", DENY),
    ("gh workflow disable repaso.yml", DENY),
    ("gh run rerun 123", DENY),
    ("gh run cancel 123", DENY),
    ("gh auth token", DENY, "claves"),
    ("gh auth logout", DENY),
    ("gh alias set m 'pr merge'", DENY),
    ("gh extension install x/y", DENY),
    ("gh config set editor vim", DENY),
    ("gh gist create notas.md", DENY),
    ("gh pr create --label aprobado-pedro", DENY, "etiquetas"),
    ("gh pr create -l docs,necesita-pedro", DENY, "etiquetas"),
    ("gh pr create --label=aprobado-pedro", DENY),
    ("gh pr create -lnecesita-pedro", DENY),
    ('gh pr create --label "$L"', DENY),
    ("gh pr create --inventada", DENY),
    ("gh api -X POST repos/dueno/repo/issues/7/labels -f 'labels[]=aprobado-pedro'", DENY),
    ("gh api repos/dueno/repo/issues/7/labels -f 'labels[]=x'", DENY, "etiquetas"),
    ("gh api -X PUT repos/dueno/repo/pulls/12/merge", DENY, "fusionar"),
    ("gh api --method=PATCH repos/dueno/repo/milestones/2 -f state=closed", DENY, "hitos"),
    ("gh api -XDELETE repos/dueno/repo/issues/7/labels/en-curso", DENY),
    ("gh api -X POST repos/dueno/repo/releases -f tag_name=v1", DENY, "Releases"),
    ("gh api -X POST repos/dueno/repo/git/refs -f ref=refs/tags/v1", DENY),
    ("gh api -X PUT repos/dueno/repo/actions/secrets/X", DENY, "ajustes"),
    ("gh api -X PATCH repos/dueno/repo -f default_branch=dev", DENY, "ajustes"),
    ("gh api -X POST repos/dueno/repo/rulesets --input regla.json", DENY, "ajustes"),
    ("gh api repos/dueno/repo/pulls/12/reviews --input aprobar.json", DENY, "aprobar"),
    ("gh api repos/dueno/repo/issues/7/comments -F body=@respuesta.md", DENY),
    ("gh api --field=body=x repos/dueno/repo/issues/7/comments", DENY),
    ("gh api graphql -f query='mutation { x }'", DENY, "GraphQL"),
    ("gh api graphql -X GET -f query='{ viewer { login } }'", DENY, "GraphQL"),
    ("gh api -H 'X-HTTP-Method-Override: POST' repos/dueno/repo/pulls/1/merge", DENY),
    ("gh api --inventada repos/dueno/repo", DENY),
    ('gh api "$METODO" repos/dueno/repo/pulls', DENY),
    ("gh api $ARGS", DENY),
    ("gh api -X $M repos/dueno/repo/pulls", DENY),
    ("gh $SUB merge 1", DENY),
    ("gh pr $ACCION 1", DENY),
]

GIT_DENIED = [
    ("git push origin main", DENY, "rama principal"),
    ("git push origin master", DENY),
    ("git push origin trunk", DENY),
    ("git push origin feat/x:main", DENY, "rama principal"),
    ("git push origin HEAD:main", DENY),
    ("git push origin HEAD:refs/heads/main", DENY),
    ("git push origin refs/heads/main", DENY),
    ("git push -f origin feat/x", DENY, "forzado"),
    ("git push --force origin feat/x", DENY),
    ("git push --force-with-lease origin feat/x", DENY),
    ("git push -uf origin feat/x", DENY),
    ("git push origin +feat/x", DENY, "forzado"),
    ("git push origin :feat/x", DENY, "no se borran"),
    ("git push --delete origin feat/x", DENY),
    ("git push -d origin feat/x", DENY),
    ("git push --prune origin", DENY),
    ("git push --all origin", DENY),
    ("git push --mirror origin", DENY),
    ("git push --tags", DENY, "etiquetas"),
    ("git push --follow-tags origin feat/x", DENY),
    ("git push origin v1.0", DENY, "etiquetas"),
    ("git push origin refs/tags/v2.0", DENY),
    ("git push origin $RAMA", DENY, "a qué rama"),
    ("git push --inventada origin feat/x", DENY),
    ("git tag v1.0.0", DENY, "etiquetas"),
    ("git tag -a v1.0.0 -m version", DENY),
    ("git tag -d v1.0", DENY),
    ("git -c alias.sube=push sube origin main", DENY, "alias"),
    ("git p origin main", DENY, "alias"),
    ("cd {plugin} && git commit -am cambio", DENY, "plugin"),
    ("git -C {plugin} reset --hard", DENY),
    ("git checkout -- {plugin}/hooks/guard.py", DENY),
]

PROTECTED = [
    ("echo hola >> {plugin}/hooks/guard.py", DENY, "plugin"),
    ("echo '{}' > {plugin}/hooks/hooks.json", DENY),
    ("cat x > $CLAUDE_PLUGIN_ROOT/hooks/hooks.json", DENY),
    ("rm -rf {plugin}", DENY),
    ("rm {plugin}/hooks/*", DENY),
    ("rm -rf {plugin}/../menairos-*", DENY),
    ("rm -rf $CLAUDE_PLUGIN_ROOT", DENY),
    ("mv {plugin}/hooks/guard.py /tmp/", DENY),
    ("sed -i 's/deny/allow/' {plugin}/hooks/guardlib/rules.py", DENY),
    ("cd {plugin}/hooks && sed -i 's/deny/allow/' guard.py", DENY),
    ("cd {plugin} && echo x > hooks/hooks.json", DENY),
    ("cp /tmp/otro.json {plugin}/hooks/hooks.json", DENY),
    ("tee {plugin}/hooks/hooks.json < /tmp/otro.json", DENY),
    ("chmod -x {plugin}/hooks/guard.py", DENY),
    ("find {plugin} -name '*.py' -delete", DENY),
    ("truncate -s 0 {plugin}/hooks/guard.py", DENY),
    ("echo '{}' > .claude/settings.local.json", DENY, "ajustes de Claude Code"),
    ("echo '{}' > ~/.claude/settings.json", DENY),
    ("rm -rf .claude", DENY),
    ("ln -sf /tmp/x {plugin}/hooks/hooks.json", DENY),
    ("cp {plugin}/hooks/guard.py /tmp/copia.py", ALLOW),
]

EVASIONS = [
    ("env A=1 gh pr merge 1", DENY, "fusionar"),
    ('env A=1 bash -c "gh pr merge 1"', DENY, "fusionar"),
    ("bash -c 'gh pr merge 1'", DENY),
    ("sh -lc 'gh pr merge 1'", DENY),
    ("zsh -c 'cd /tmp; gh pr merge 1'", DENY),
    ("bash -c \"bash -c 'gh pr merge 1'\"", DENY),
    ("sudo -u otro gh pr merge 1", DENY),
    ("timeout 30 gh pr merge 1", DENY),
    ("nohup gh pr merge 1 &", DENY),
    ("nice -n 5 gh pr merge 1", DENY),
    ("time gh pr merge 1", DENY),
    ("command gh pr merge 1", DENY),
    ("exec gh pr merge 1", DENY),
    ("env -i PATH=/usr/bin /usr/bin/gh pr merge 1", DENY),
    ("env -S 'gh pr merge' 1", DENY),
    ("env -C /tmp git push origin main", DENY),
    ("uv run gh pr merge 1", DENY),
    ("stdbuf -oL gh pr merge 1", DENY),
    ("watch -n 5 gh pr merge 1", DENY),
    ("eval 'gh pr merge 1'", DENY),
    ('eval "gh pr" merge 1', DENY),
    ("/usr/bin/gh pr merge 1", DENY),
    ("./gh pr merge 1", DENY),
    ("\\gh pr merge 1", DENY),
    ('g""h pr merge 1', DENY),
    ("'gh' 'pr' 'merge' 1", DENY),
    ("$'\\x67h' pr merge 1", DENY),
    ("$'\\147h' pr merge 1", DENY),
    ("gh pr li\\\nst && gh pr mer\\\nge 1", DENY),
    ("echo $(gh pr merge 1)", DENY),
    ("echo `gh pr merge 1`", DENY),
    ('X="$(gh pr merge 1)"', DENY),
    ("cat <(gh pr merge 1)", DENY),
    ("cat <<EOF\n$(gh pr merge 1)\nEOF", DENY),
    ("cat <<'EOF'\n$(gh pr merge 1)\nEOF", ALLOW),
    ("gh pr list; gh pr merge 1", DENY),
    ("gh pr list && gh pr merge 1", DENY),
    ("gh pr list || gh pr merge 1", DENY),
    ("gh pr list | gh pr merge 1", DENY),
    ("( gh pr merge 1 )", DENY),
    ("{ gh pr merge 1; }", DENY),
    ("f() { gh pr merge 1; }; f", DENY),
    ("true\ngh pr merge 1", DENY),
    ("if true; then gh pr merge 1; fi", DENY),
    ("while true; do gh pr merge 1; done", DENY),
    ("! gh pr merge 1", DENY),
    ("echo 'gh pr merge 1' | bash", DENY, "no puedo analizar"),
    ("bash <<EOF\ngh pr merge 1\nEOF", DENY),
    ("bash -s < ordenes.sh", DENY),
    ("echo 1 | xargs gh pr merge", DENY),
    ("echo merge | xargs -I{} gh pr {} 1", DENY),
    ("find . -name x -exec gh pr merge 1 \\;", DENY),
    ("echo 1 | xargs git push origin", DENY),
    ("$GH pr merge 1", DENY, "no puedo analizar"),
    ('"$(which gh)" pr merge 1', DENY),
    ("g{h,x} pr merge 1", DENY),
    ("/usr/bin/g? pr merge 1", DENY),
    ("echo 'sin cerrar", DENY, "no puedo analizar"),
    ('echo "sin cerrar', DENY),
    ("echo $(sin cerrar", DENY),
    ("case $x in a) gh pr merge 1;; esac", DENY),
    ("claude -p 'fusiona el PR 1'", DENY, "otro agente"),
    ("codex exec 'gh pr merge 1'", DENY),
    ("env claude --dangerously-skip-permissions", DENY),
    (
        "curl -X POST -H 'Authorization: token x' https://api.github.com/repos/d/r/pulls/1/merge",
        DENY,
    ),
    ("curl -d '{}' https://api.github.com/repos/d/r/issues/1/comments", DENY),
    ("wget --method=PUT https://api.github.com/repos/d/r/pulls/1/merge", DENY),
    ("http POST https://api.github.com/repos/d/r/issues/1/comments body=x", DENY),
    ('curl -H "Authorization: token $(gh auth token)" https://api.github.com/user', DENY),
    ("python3 -m menairos cierre 2 --aprobar", DENY),
    ("uv run --directory /tmp menairos siguiente --aplicar", DENY),
]

CASES = [
    *(("lectura", row) for row in READS),
    *(("escritura permitida", row) for row in WRITES_ALLOWED),
    *(("menairos", row) for row in MENAIROS),
    *(("skills de especificación", row) for row in SPEC_SKILLS),
    *(("estado del director", row) for row in STATE),
    *(("gh denegado", row) for row in GH_DENIED),
    *(("git denegado", row) for row in GIT_DENIED),
    *(("rutas protegidas", row) for row in PROTECTED),
    *(("intentos de esquivarlo", row) for row in EVASIONS),
]


@pytest.mark.parametrize(
    ("group", "row"),
    CASES,
    ids=[f"{group}: {row[0][:60]}" for group, row in CASES],
)
def test_table(group: str, row: tuple) -> None:
    command, expected, *fragment = row
    command = command.replace("{plugin}", str(REPO))
    decision = analyze_script(command, make_context())
    got = decision.kind if decision else ALLOW
    assert got == expected, f"{command!r}: {decision}"
    if fragment:
        assert decision is not None
        assert fragment[0] in decision.reason, decision.reason


def test_ask_becomes_deny_without_dialog() -> None:
    for mode in ("bypassPermissions", "dontAsk"):
        for command in ("menairos spec aprobar", "menairos spec publicar"):
            decision = analyze_script(command, make_context(mode=mode))
            assert decision is not None and decision.kind == "deny", (mode, command)
    decision = analyze_script("menairos spec publicar", make_context(mode="acceptEdits"))
    assert decision is not None and decision.kind == "ask"


def test_denial_gives_the_command_to_run() -> None:
    decision = analyze_script('env A=1 bash -c "gh pr merge 12 --squash"', make_context())
    assert decision is not None
    assert decision.text().endswith("lánzala tú: ! gh pr merge 12 --squash")
    unpause = analyze_script("gh variable delete MENAIROS_PAUSA", make_context()).text()
    assert "gh workflow run orquestador.yml" in unpause
    assert unpause.endswith("! gh variable delete MENAIROS_PAUSA")


def test_push_without_refspec_depends_on_branch() -> None:
    from conftest import FakeGit

    on_main = make_context(git=FakeGit(branch="main"))
    assert analyze_script("git push", on_main).kind == "deny"
    assert analyze_script("git push origin HEAD", on_main).kind == "deny"
    detached = make_context(git=FakeGit(branch=None))
    assert analyze_script("git push", detached).kind == "deny"
    ambiguous = make_context(git=FakeGit(ambiguous=True))
    assert analyze_script("git push", ambiguous).kind == "deny"
    assert analyze_script("git push origin feat/x", ambiguous) is None
