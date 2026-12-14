# Bash save-attribution: gramática segura (S41)

## Goal

Mantener la atribución tri-estado del hook de Claude Code sin ejecutar nunca un comando
del transcript, con una gramática pequeña que atribuya `cairn save` directos y delegue
todo lo demás al delta de eventos del proyecto.

## Scope

- Conservar el tokenizer y sus normalizaciones: comentarios, redirecciones `>&`/`&>`/etc.,
  `|&`, continuaciones de línea, opciones escapadas y citadas, sustituciones de comando.
- Gramática segura: separar por `;` y salto de línea; quitar prefijos `builtin`/`command`;
  atribuir `cairn save` directo; reconocer `--personal`/`--pers` citados o escapados y
  comparar un `CAIRN_DIR` local al comando con `<repo>/.cairn`.
- Mantener el resultado tri-estado: `True` proyecto, `False` personal/no-cairn definitivo,
  `None` ambiguo. Las sustituciones `$()`/backtick se clasifican con recursión acotada.
- Devolver `None` para todo lo que quede fuera de la gramática: `&&`, `||`, `|`, `|&`,
  `&`, subshells, llaves, palabras de control, builtins que mutan estado (`cd`, `export`,
  `declare`, `set`, `shopt`, `eval`, `exit`, `trap`, `read`, `printf`, ...), shells
  anidadas, `uv`/`pipx`, envoltorios (`env`, `xargs`), expansiones en comando u opciones,
  comillas mal formadas, heredocs, aritmética y ámbitos inciertos.
- El delta de eventos del proyecto es el fallback: un comando ambiguo suprime si hay
  evento nuevo y empuja si no lo hay; un `False` definitivo empuja aunque haya evento.

## Acceptance criteria

- [x] Quoted `--personal` and `--pers` never satisfy a project session.
- [x] Comments and redirections do not flip the detected save scope.
- [x] `CAIRN_DIR` targets `<repo>/.cairn`; conditional, subshell, pipeline, and
  background assignments do not leak persistent scope.
- [x] Expansions, nested shells, subshells, and conditional saves are attributed
  conservatively (`None`) instead of producing a false project save.
- [x] Saves after `cd` do not count as direct project attribution.
- [x] A project event still suppresses the nudge through the fallback.
- [x] Without a project event, an ambiguous save still nudges.
- [x] Malformed shell quoting is ambiguous, not a false negative.
- [x] Runnable suite, coverage gate, lint, and types pass.
- [x] Final independent review has no HIGH findings.
- [x] Security verification has no open false project-attribution findings.
- [x] Wheel/sdist byte parity is reverified for the final source.

## Evidence

- S41 RED/GREEN: the safe-grammar contract failed before the rewrite when the old
  advanced parser classified ambiguous constructs as definite; the new contract tests
  and `bench/hook_snapshot.py` (version 2) pin `True`/`False`/`None` per command.
- Focused Claude Code hook suite: 224 passed.
- Full suite: 878 passed, 11 skipped, 4 xfailed, 0 failed; 2,699 statements, 129 missed,
  95.22 % coverage; the hook is 97 % (575 statements, 19 missed). `fail_under = 80` reached.
- `ruff check src tests bench`, `mypy src`, `git diff --check`, and
  `python bench/hook_snapshot.py --check` pass.
- Round 7 bench (Claude Code 2.1.346, `claude-sonnet-5-5`, n = 60 per arm): `stop` 60/60
  (0.940-1.000) against `empty` 27/60 (0.331-0.575), 1.18x tokens, 28 sessions nudged
  once and saved after, 120/120 `exit == 0`, all six criteria pass. The result and
  evidence are recorded in [`docs/AB_RESULTS.md`](../AB_RESULTS.md),
  `docs/features/s41-hook-safe-grammar.md` and the S41 commit. Read-only Opus review of
  the safe-grammar core (post-merge, 2026-12-15): APPROVE, HIGH: NONE, MEDIUM: NONE.
