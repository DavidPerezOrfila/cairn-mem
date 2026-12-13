# Hook de Claude Code: parser Bash troceado por unidad (F6)

Audit [`docs/audit-2026-12-03.md`](../audit-2026-12-03.md) F6/H10: el hook es correcto
(92 % de cobertura de fichero) pero `_bash_analysis` medía **372 de complejidad en 867
líneas**, frente a las 29 del siguiente más alto del repo. El riesgo no es un bug conocido:
es que el siguiente cambio se revise mal y una atribución falsa de proyecto silencie el
empujón de otra sesión (el contrato tri-estado de `DECISIONS.md` 2026-11-28).

## Restricción que manda

El asset se instala como **un solo fichero** (`.claude/hooks/cairn_stop.py`), byte a byte el
mismo que el del paquete, y `bench/ab_write.py` instala por la misma ruta que `setup`. Un
paquete de módulos importables cambiaría el radio de instalación y la medición. Por eso el
troceo es **de unidades dentro del mismo fichero**, no de módulos.

## Diseño aceptado (preservar comportamiento)

Unidades nuevas, todas privadas y con el `_BashState` inmutable como único estado:

| Unidad | Responsabilidad |
|---|---|
| `_Loop` | estado mutable del recorrido: grupos, tuberías, pipeline y veredicto |
| `_Command` | prefijo normalizado del comando simple (`builtin`/`command`, `!`, asignaciones, opciones, ámbito) |
| `_CairnFacts` / `_cairn_facts` | qué describe el comando sobre `CAIRN_DIR`, sin tocar el estado |
| `_UvFacts` / `_uv_facts` | lo mismo para `UV_WORKING_DIR` |
| `_apply_cairn_scope` | transición de `CAIRN_DIR` (export/unset/readonly/nameref/array, locales vs persistentes) |
| `_apply_uv_scope` | transición de `UV_WORKING_DIR` |
| `_apply_control_flow` | `set`, `errexit`, `pipefail`, `exit`/`cd` y palabras de control |
| `_resolve_save` | save del segmento: subshell anidada, `eval` literal o `cairn save` directo |
| `_arbitrate` | veredicto del segmento (definitivo, ambiguo, no-proyecto) |
| `_finish_statement` / `_finish_pipeline` | cierre de grupo y de tubería (estados `errexit`) |
| `_verdict` | resultado final tri-estado |
| `_bash_analysis` | sólo el bucle de tokens y el reparto entre las unidades |

## Verificación

1. **Fotografía del parser.** `bench/hook_snapshot.py` escribe
   `tests/hook_bash_snapshot.json`: 149 comandos con la salida de `_bash_tokens` y el
   `_BashState` completo de `_bash_analysis`. La fotografía se generó con el asset **de
   HEAD** (pre-refactor), no con el nuevo, así que es un oráculo y no una foto del cambio.
   `tests/test_hook_snapshot.py` la compara; `python bench/hook_snapshot.py --check` falla
   si queda obsoleta.
2. **Techo estructural.** `tests/test_hook_structure.py` mide complejidad y líneas por
   función del asset instalado: ninguna puede pasar de 60 ramas ni de 160 líneas.
3. **Suite completa.** `tests/test_claude_hook.py` (407 casos) sin cambios.
4. **Diferencial de una vez.** En el refactor se ejecutaron 6400 comandos aleatorios (más el
   producto de dos tokens sobre 20 piezas) contra el asset de HEAD y el nuevo: 0 diferencias
   en `_bash_tokens`, `saved` y el `_BashState` completo. No se commitea porque necesita el
   asset viejo; la fotografía es la versión permanente.

## Medición (2026-12-13)

| Métrica | Antes | Después |
|---|---:|---:|
| `_bash_analysis` | 372 ramas / 867 líneas | 20 / 64 |
| Función más compleja del fichero | 372 | 54 (`_cairn_facts`, 90 líneas) |
| Funciones del fichero | 44 | 64 |
| Líneas del fichero | 1942 | 2124 |
| Fotografía (149 casos) | — | idéntica byte a byte con el asset de HEAD |
| Gate | — | `1059 passed, 11 skipped, 4 xfailed`; `ruff` y `mypy` limpios |

El fichero crece 182 líneas por las firmas y los estados intermedios; lo que baja es la
unidad que se revisa. H10 (refactor de comportamiento con paridad de banco) sigue abierto.

## Cómo cambiar el parser

1. Toca la unidad, no el bucle.
2. Añade el comando a `CORPUS` en `bench/hook_snapshot.py` y regenera la fotografía **sólo**
   si el cambio es intencionado; en un refactor la fotografía no se regenera, se compara.
3. Revisa que sigue sin ejecutar nunca un comando del transcript: toda duda devuelve `None`
   y el hook cae al delta de `events.jsonl`.
