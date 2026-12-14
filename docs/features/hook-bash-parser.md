# Hook de Claude Code: gramática Bash segura (S41; antes F6)

Audit [`docs/audit-2026-12-03.md`](../audit-2026-12-03.md) F6/H10: el hook era correcto
pero el parser acumulaba una máquina de estados de shell (`_bash_analysis`, 372 ramas y
867 líneas en la versión S40) y el riesgo de revisión era una atribución falsa de
proyecto que silenciara el empujón de otra sesión. F6 (2026-12-13) solo troceó unidades
sin cambiar semántica; S41/H10 (2026-12-14) sustituye esa semántica por una gramática
segura pequeña con `None` explícito para todo lo demás.

## Restricción que manda

El asset se instala como **un solo fichero** (`.claude/hooks/cairn_stop.py`), byte a byte el
mismo que el del paquete, y `bench/ab_write.py` instala por la misma ruta que `setup`. Un
paquete de módulos importables cambiaría el radio de instalación y la medición.

## Diseño (S41)

| Unidad | Responsabilidad |
|---|---|
| `_bash_tokens` y helpers | tokenizer heredado: comentarios, redirecciones, continuaciones, sustituciones, rechazo de comillas adyacentes/heredoc/aritmética |
| `_split_commands` | acepta solo segmentos separados por `;` o `\n`; `&&`, `\|\|`, `\|`, `\|&`, `&`, `(` y `)` devuelven `None` |
| `_strip_command_prefixes` | quita `builtin`/`command` (`-p`, `--`) al principio de un segmento |
| `_saving_substitution` | clasifica `$()`/backtick con recursión acotada por `MAX_PARSE_DEPTH` (32) |
| `_cairn_save_segment` | decide `cairn save`: `_personal_option` y `_cairn_dir_override` |
| `_segment_save` | `True`/`False`/`None` para un segmento; comandos fuera de la gramática -> `None` |
| `_bash_save` | recorre los segmentos: cualquier `None` gana; luego cualquier `True`; si no, `False` |

La gramática atribuye un `cairn save` directo (o tras `builtin`/`command`), con
`--personal`/`--pers`/abreviaturas citadas o escapadas, comparando un `CAIRN_DIR` local al
comando con `<repo>/.cairn`. Las palabras de control, builtins que mutan estado, `eval`,
shells anidadas, `uv`/`pipx`, `env`/`xargs`, expansiones en comando u opciones y cualquier
duda devuelven `None`; el delta de eventos del proyecto decide, como fija el contrato
tri-estado de `DECISIONS.md`. `False` queda reservado para personal/non-cairn definitivo.

## Verificación

1. **Fotografía del parser.** `bench/hook_snapshot.py` escribe
   `tests/hook_bash_snapshot.json` (versión 2): 149 comandos con la salida de
   `_bash_tokens` y `_bash_save`. La versión 1 de F6 guardaba también `_BashState`, que
   ya no existe; la regeneración de S41 es intencionada y va acompañada de los tests de
   caracterización de `tests/test_claude_hook.py`.
2. **Techo estructural.** `tests/test_hook_structure.py` mide complejidad y líneas por
   función del asset instalado: ninguna puede pasar de 60 ramas ni de 160 líneas.
3. **Caracterización y fallback.** `tests/test_claude_hook.py` cubre la gramática segura,
   el contrato tri-estado y que un comando ambiguo usa el delta del proyecto (con evento
   suprime; sin evento empuja). `tests/test_ab_write.py` cubre la integración de
   transcript.
4. **Paridad medida.** Ronda 7 de `bench/ab_write_protocol.md` (Claude Code 2.1.346,
   `--model claude-sonnet-5-5`, n = 60 por brazo, criterios 1-6): `stop` 60/60
   (0.940-1.000) frente a `empty` 27/60 (0.331-0.575), 1.18x tokens, 28 sesiones con
   un aviso único y guardado después, 120/120 `exit == 0`. Los seis criterios pasan;
   números en `docs/AB_RESULTS.md`.

## Medición (2026-12-14)

| Métrica | F6 (2026-12-13) | S41 |
|---|---:|---:|
| Líneas del fichero | 2124 | 783 |
| Funciones del fichero | 64 | 30 |
| Función más compleja del fichero | 54 (`_cairn_facts`, 90 líneas) | 29 (`_transcript_save`, 56 líneas) |
| `_bash_analysis` | 20 ramas / 64 líneas | eliminada |
| Sentencias del asset | 1150 | 575 |
| Cobertura del asset | 92 % | 97 % |

## Cómo cambiar el parser

1. Toca la unidad de la gramática, no el tokenizer, salvo que el fallo sea de tokens.
2. Añade el comando a `CORPUS` en `bench/hook_snapshot.py` y regenera la fotografía **sólo**
   si el cambio es intencionado; añade su expectativa en `tests/test_claude_hook.py`.
3. Revisa que sigue sin ejecutar nunca un comando del transcript: toda duda devuelve `None`
   y el hook cae al delta de `events.jsonl`.
