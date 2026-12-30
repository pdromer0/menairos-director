# AGENTS.md

Instrucciones para cualquier agente que trabaje en este repositorio.

## Qué es

El director de Menairos: un plugin de Claude Code (skill `director` y un hook `PreToolUse`) que
conversa con Pedro, lanza Menairos y le informa. Versión de prueba: Menairos no se toca; su repo
(`~/proyectos/menairos`) solo se lee. Se abre con `claude --plugin-dir`, nunca instalado.

## Dónde está cada cosa

- `.claude-plugin/plugin.json`: el manifiesto.
- `skills/director/SKILL.md`: corto; el detalle, en `skills/director/referencias/`, un fichero por
  tema. Lo nuevo va en un fichero propio y una línea en el índice de `SKILL.md`.
- `hooks/hooks.json` y `hooks/guard.py` con `hooks/guardlib/`: el hook, solo con la biblioteca
  estándar.
- `tests/`: pytest. Toda orden que el hook permite o deniega va en la tabla de
  `tests/test_guard_table.py`, también los intentos de esquivarlo.

## Órdenes

```bash
uv sync                       # dependencias de desarrollo
uv run ruff check .           # lint
uv run ruff format --check .  # formato
uv run pytest -q              # tests
claude plugin validate .      # manifiesto, skill y hook
```

## Idiomas

- En español: documentación, skill, mensajes del hook, commits y PR.
- En inglés: código, nombres y docstrings.

## Git

- Ramas con prefijo `feat/`, `fix/`, `docs/`, `test/`, `chore/` o `ci/`; commits convencionales
  en español.
- Nunca push a `main` ni forzado; nunca fusionar un PR: lo hace Pedro.

## Contenido

- Nada personal ni claves: datos sintéticos en los tests. El repo es público.
