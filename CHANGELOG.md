# Changelog

Release history, oldest first. Measurements and criteria live in
[`docs/BENCHMARKS.md`](docs/BENCHMARKS.md) and
[`docs/AB_RESULTS.md`](docs/AB_RESULTS.md).

## Release history

Each round is a slice: tests first, gate, review and its own release.

| Round | Improvement                                                                                                                                                                                                                                          | Release               | Evidence                                                                                       |
| ----- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------- | ---------------------------------------------------------------------------------------------- |
| S1    | L0 shares the budget across kinds (round-robin)                                                                                                                                                                                                      | 0.3.0                 | [`docs/features/l0-fair-share.md`](docs/features/l0-fair-share.md)                             |
| S2    | `topic_key` visible in the L0 and `search`. FTS indexes `topic_key` and `anchor_path`                                                                                                                                                                | 0.4.0                 | [`docs/features/topic-visibility.md`](docs/features/topic-visibility.md)                       |
| S3    | Cross-scope `search` (project plus personal) and the project session in `context`                                                                                                                                                                    | 0.5.0                 | [`docs/features/transversal-search.md`](docs/features/transversal-search.md)                   |
| S4    | `archive` over MCP and reading older sessions                                                                                                                                                                                                        | 0.6.0                 | [`docs/features/mcp-archive-session-history.md`](docs/features/mcp-archive-session-history.md) |
| S5    | Durability and security: torn tail, same-size replacement, prefixed tokens, validated `id`/`topic`                                                                                                                                                   | 0.7.0                 | [`docs/features/s5-durabilidad-seguridad.md`](docs/features/s5-durabilidad-seguridad.md)       |
| S6    | Honest retrieval benchmark (Hit@3/R@5/MRR/abstention, grep baseline)                                                                                                                                                                                 | — (no runtime change) | [`docs/features/s6-benchmark-retrieval.md`](docs/features/s6-benchmark-retrieval.md)           |
| S6.1  | Query-side plural stem and stopwords; two-root quorum measured and rejected                                                                                                                                                                          | 0.8.0                 | [`docs/features/query-stemming-stopwords.md`](docs/features/query-stemming-stopwords.md)       |
| S7    | Incremental sync: apply only the JSONL tail, guarded by the offset and the prefix sha1                                                                                                                                                               | 0.9.0                 | [`docs/features/s7-incremental-sync.md`](docs/features/s7-incremental-sync.md)                 |
| S7.1  | Certification re-stat: a prefix replaced during the sha1 forces a rebuild                                                                                                                                                                            | 0.9.1                 | [`docs/DECISIONS.md`](docs/DECISIONS.md)                                                       |
| S9    | Audit fixes: one `_session_root`, anchor hash cache, anchor size cap, tail read for `context`, `search --personal` without side effects, `.MEMORY.md.*` ignored                                                                                      | 0.9.1                 | `docs/DECISIONS.md`                                                                            |
| S9.1  | Audit fixes, integrity: apply a JSONL tail without `\n`, torn-tail tolerance by the missing `\n`, `parse_event` with file and line, `Sessions.last` accumulates the window backwards, `MAX_FRAGMENT` 1 MiB, LF `.gitignore`, MCP `save` accepts `id` | 0.9.2                 | `docs/DECISIONS.md`                                                                            |
| S10   | `cairn doctor`: Python/SQLite+FTS5, store root, `events.jsonl`/`sessions.jsonl` line validity, DB sync, L0 budget, stale anchors, `.gitignore` entries and duplicate `cairn` installs. Upgrade docs (no self-update command)                         | 0.10.0                | `docs/features/s10-doctor.md`                                                                  |
| S10.1 | `sessions.jsonl`: a line that is valid JSON but not an object fails with `sessions.jsonl línea N`; torn-tail tolerance requires the missing `\n`                                                                                                     | 0.10.0                | `docs/DECISIONS.md`                                                                            |
| S11   | Sessions: one ordering for `last` and `all`, `id` validated; `context` keeps the head and the tail of long recaps                                                                                                                                    | 0.11.0                | `tests/test_sessions.py`, `docs/DECISIONS.md`                                                  |
| S12   | CLI/MCP symmetry: `search --project`, `--personal` on `rebuild/render/check`, `archive` across both scopes                                                                                                                                           | 0.12.0                | [`docs/features/s12-cli-mcp-symmetry.md`](docs/features/s12-cli-mcp-symmetry.md)               |
| S13   | Secret filter v2: `Bearer`, `ASIA`, `xox[baprs]-`, `sk_live_`/`rk_live_`, `npm_`                                                                                                                                                                     | 0.11.0                | `tests/test_store.py` (reject + prose cases)                                                   |
| S14   | Bench hygiene: clean `mkdtemp` dirs, exit 1 when an SLO fails                                                                                                                                                                                        | — (bench-only)        | [`docs/features/s14-bench-hygiene.md`](docs/features/s14-bench-hygiene.md)                       |
| S15   | MCP annotations (`readOnlyHint`, `idempotentHint`, `destructiveHint`), `cairn mcp --read-only` (solo las 5 tools de lectura) y `search --kind/--topic/--stale` con el flag `partial` del fallback OR                                                                                                                              | 0.14.0                | [`docs/features/s15-mcp-annotations-read-only.md`](docs/features/s15-mcp-annotations-read-only.md) |
| S16   | Agent setup: `cairn setup claude-code\|opencode [--dir]` escribe la config MCP y el snippet entre marcas; merge sin pisar el resto del fichero; JSONC con comentarios se rechaza con el bloque a pegar                                      | 0.15.0   | [`docs/features/s16-setup-harness.md`](docs/features/s16-setup-harness.md)                     |
| S16.1 | `cairn export [--personal] [--sessions N] [--out PATH]`: memoria activa a Markdown por kind, sin marcas de stale y con salida determinista                                                                                                          | 0.15.0   | [`docs/features/s16-setup-harness.md`](docs/features/s16-setup-harness.md)                     |
| S17   | Trusted Publishing: `.github/workflows/publish.yml` (OIDC, attestations PEP 740); PyPI deja de mostrar "No provenance"                                                                                                                               | — (release infra)     | [`docs/features/s17-trusted-publishing.md`](docs/features/s17-trusted-publishing.md)            |
| S18   | Procedencia opcional de la memoria: `source` en `save` (CLI/MCP), validado e indexado. Sin estado "sin revisar": el PR sobre `events.jsonl` ya es la revisión humana                                                                                 | 0.13.0                | [`docs/features/s18-source-provenance.md`](docs/features/s18-source-provenance.md)             |
| S19   | Hardening del borde: `parse_event` acota y controla todo el metadato (`why` ≤ 2000 tolerando el `\n` histórico, topic/anchor caps, `title` sin controles); `Sessions` solo sirve registros completos (id 12 hex + summary)                              | 0.14.0                | `tests/test_store.py`, `tests/test_sessions.py`, `docs/DECISIONS.md`                            |
| S20   | Auditoría externa: secretos v3 por forma del valor y formatos (Oracle/SAS/Fernet/Azure/sk-/Slack), rechazo de inyección con cabecera en el L0, dedupe no bloqueante (aviso a 0,3-0,9, bloqueo a 0,9), `pin`/`unpin` solo CLI, `purge`, `topics`, `doctor` reescanea secretos y L0/MCP en inglés | 0.16.0                | [`docs/features/s20-security-dedupe-pin.md`](docs/features/s20-security-dedupe-pin.md)         |
| S21   | A/B de escritura (`bench/ab_write.py`: ¿el agente guarda el gotcha que acaba de descubrir? con controles stale, envenenado y 100 distractores; criterios escritos antes de medir), `setup` sin bloque duplicado cuando el fichero importa `@AGENTS.md`, `CAIRN_LANG` (inglés por defecto en CLI/`doctor`/`setup`, `es` opt-in; el núcleo y el MCP siempre en inglés) | 0.17.0 | [`docs/features/s21-write-ab-lang-setup.md`](docs/features/s21-write-ab-lang-setup.md) |
| S22   | `keywords` indexado en FTS (`SCHEMA_VERSION = 6`), `cairn history <topic>` y lock de fichero entre procesos (el test de 8 procesos midió la pérdida de eventos) | 0.17.0 | [`docs/features/s22-retrieval-fields.md`](docs/features/s22-retrieval-fields.md) |
| S23   | Snippet imperativo (antídoto a "write-side 2/30"): obligación con momento, el porqué del usuario va en `--why`; medido 17/30 frente a 2/30 al -17 % de tokens, criterio primario incumplido (LB 0,392 < 0,5); dos defectos del banco de escritura corregidos | 0.18.0 | [`docs/AB_RESULTS.md`](docs/AB_RESULTS.md) |
| S24   | El lock entre procesos pasa a `<fichero>.lock`: bloquear byte 0 de `events.jsonl` impedía leerlo desde otro proceso en Windows y el `rebuild` moría con `PermissionError` (2 de 5 corridas del test concurrente) | 0.18.0 | `tests/test_jsonl.py`, `docs/DECISIONS.md` |
| S25   | `purge` toma el lock del append (`_LOCK` + `<fichero>.lock`) alrededor de la lectura y del replace: un `save` concurrente entre ambos caía en el fichero viejo y se perdía | 0.18.0 | `tests/test_s20.py`, `docs/DECISIONS.md` |
| S26   | `events.jsonl.bak` entra en las entradas gestionadas del `.gitignore` (y en `doctor`): `purge` escribe la copia con el secreto dentro y un `git add .` la commiteaba | 0.18.0 | `tests/test_s20.py`, `tests/test_cli.py` |
| S27   | Ronda 3 del A/B de escritura: el snippet más un `Stop` hook que empuja una vez por sesión. Medido 30/30 (IC95 0,886-1,000) contra `imperative` 20/30 en la misma corrida, 1,11x tokens; el riesgo "el agente no guarda" queda cerrado por medición | 0.18.0 | [`bench/ab_write_protocol.md`](bench/ab_write_protocol.md) §"Round 3 (S27)", [`docs/AB_RESULTS.md`](docs/AB_RESULTS.md) |
| S28   | `setup` instala el hook `Stop` medido por harness desde assets del paquete: el plugin de OpenCode (S27, 30/30) y el par `SessionStart`+`Stop` de Claude Code (ronda 4, 30/30 contra 16/30 del snippet solo, 2026-11-24) en `.claude/hooks/cairn_stop.py`; el instalador y el banco comparten un solo camino (`setup.install_hook`), así que lo medido y lo instalado no pueden divergir | 0.18.0 | `tests/test_setup.py`, `tests/test_ab_write.py`, `docs/DECISIONS.md` |
| S29   | Los 8 tools MCP declaran cuatro booleanos exactos (`readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`); `save`/`archive` son destructivos y no idempotentes, `save_session` es aditivo y no idempotente, y todos son locales | 0.18.0 | `tests/test_mcp.py`, `docs/DECISIONS.md` |

**0.8.0 release:** 2026-11-09 on PyPI (wheel and sdist) and tag `v0.8.0`. Verified with a
clean install (`init`, `save`, `search`, `session`).

**0.9.0 release:** 2026-11-10 on PyPI (wheel and sdist) and tag `v0.9.0`. Verified with a
clean install from the public index (`init`, `save`, `search`).

**0.9.1 release:** 2026-11-10 on PyPI (wheel and sdist) and tag `v0.9.1`. S7.1, S9 and the
per-render anchor cache. Every gate in `AGENTS.md` is measured in
[`docs/BENCHMARKS.md`](docs/BENCHMARKS.md).

**0.9.2 release:** 2026-11-11 on PyPI (wheel and sdist) and tag `v0.9.2`. S9.1 closes the
five integrity bugs from the audit. Verified with a clean install from the public index
(`init`, `save`, `search`, version 0.9.2).

**0.10.0 release:** 2026-11-12 on PyPI (wheel and sdist) and tag `v0.10.0`. S10 adds
`cairn doctor`; S10.1 validates `sessions.jsonl` events. Verified with a clean install from
the public index (`init`, `save`, `doctor` exit 0, version 0.10.0).

**0.11.0 release:** 2026-11-12 on PyPI (wheel 35.428 B, sdist 58.043 B) and tag `v0.11.0`.
S11 unifies the session order and keeps the tail of a long recap; S13 widens the secret
filter. Verified with a clean install from the public index in an empty venv (`init`,
`save`, `search`, `doctor` exit 0, version 0.11.0).

**0.12.0 release:** 2026-11-16 on PyPI (wheel 36.175 B, sdist 60.986 B) and tag `v0.12.0`.
S12 gives the CLI the scopes the MCP tools already had (`search --project`, `--personal`
on `rebuild/render/check`, `archive` across both scopes). Verified with a clean install
from the public index in an empty venv (`init`, `save`, `search`, `doctor` exit 0,
version 0.12.0).

**0.13.0 release:** 2026-11-17 on PyPI and tag `v0.13.0`. First release published from
GitHub Actions with Trusted Publishing (S17: `publish.yml`, OIDC, PEP 740 attestations;
no PyPI credential in the repo). Contents: S14 bench hygiene, S15 partial (MCP
annotations and `cairn mcp --read-only`) and S18 (optional `source` provenance,
`SCHEMA_VERSION = 4`). Verified with a clean install from the public index in an empty
venv (`init`, `save`, `search`, `doctor` exit 0, version 0.13.0) and the PyPI page
showing provenance.

**0.14.0 release:** 2026-11-17 on PyPI and tag `v0.14.0`. Contents: the S15 remainder
(`search --kind/--topic/--stale` in CLI and MCP, with `partial` as an output field of the
OR fallback) and S19 (the parse edge caps and controls every metadata field; `Sessions`
fails on a corrupt record outside a torn tail). No schema change. Verified with a clean
install from the public index in an empty venv (`init`, `save`, `search`, `doctor` exit 0,
version 0.14.0).

**0.15.0 release:** 2026-11-18 on PyPI and tag `v0.15.0`. Contents: S16 (`cairn setup
claude-code|opencode [--dir]` writes the harness MCP config and the rules snippet between
markers, idempotent, merge-safe and refusing a commented JSONC config) and S16.1
(`cairn export` dumps active memory to Markdown). No schema change. Verified with a clean
install from the public index in an empty venv (`init`, `save`, `search`, `doctor` exit 0,
`setup` and `export` included, version 0.15.0).

**0.15.1 release:** 2026-11-18 on PyPI and tag `v0.15.1`. Patch for two S16 defects found
in the post-release review: a config file that parses but is not a JSON object (`[]`, a
scalar) raised `AttributeError` instead of failing as a user error, and the rules snippet
was written as LF into a CRLF instructions file. No API or schema change. Verified with a
clean install from the public index in an empty venv (`setup` with a config that is not an
object exits 1, CRLF file normalized, version 0.15.1).

**0.16.0 release:** 2026-11-18 on PyPI and tag `v0.16.0`. Contents: S20 (secret detector
v3 keyed by value shape and format, injection rejection plus the L0 header, non-blocking
dedupe, human `pin`/`unpin`, `purge`, `topics`, `doctor` secret scan, agent-facing English
L0/MCP and the paraphrase baseline). `SCHEMA_VERSION = 5` (`pinned` column; older JSONL
replays with 0 and the schema mismatch rebuilds on open). Verified with a clean install
from the public index in an empty venv (`init`, `save`, `search`, `pin`, `topics`, `purge`,
`doctor` exit 0, version 0.16.0).

**0.17.0 release:** 2026-11-20 on PyPI and tag `v0.17.0`, published from GitHub Actions
with Trusted Publishing. Contents: S21 (write-side A/B with pre-registered criteria,
`setup` de-dup through `@AGENTS.md`, `CAIRN_LANG`) and S22 (`keywords` indexed in FTS with
`SCHEMA_VERSION = 6`, `cairn history <topic>` and the cross-process JSONL lock). The schema
goes v5 to v6: the derived DB rebuilds on open and older JSONL replays with `keywords`
NULL. Verified with a clean install from the public index in an empty venv (`init`, `save`,
`search` by a keyword, `history`, `doctor` exit 0, version 0.17.0).

**0.18.0 release:** 2026-11-27 on PyPI and tag `v0.18.0`, published from GitHub Actions
with Trusted Publishing. Contents: S23 (imperative snippet and write-side bench fixes), S24
(the separate lock file), S25 (`purge` under the append lock), S26 (the backup in the managed
`.gitignore`), S27-S28 (measured `Stop` hooks installed per harness) and S29 (exact MCP
annotations), plus the audit's MCP tool and parameter descriptions. No schema change.
Verified with a clean install from the public index in an empty venv (`init`, `save`, `search`,
`doctor` exit 0, version 0.18.0).

**0.19.0 release:** 2026-11-30 on PyPI and tag `v0.19.0`, published from GitHub Actions
with Trusted Publishing (release PR #109). Contents: S30-S34 (the 2026-11-28 audit), the
Pi harness, the Bash save-attribution hardening (steps 1-3) and the 80 % coverage gate.
No schema change. Verified with a clean install from the public index.

**0.19.1 release:** 2026-12-06 on PyPI and tag `v0.19.1`, published from GitHub Actions
with Trusted Publishing (release PR #116). Contents: S35 (unresolved Git conflict markers
in `events.jsonl`) and its docs. No schema change. Verified with a clean install.

**0.19.2 release:** 2026-12-11 on PyPI and tag `v0.19.2`, published from GitHub Actions
with Trusted Publishing. Contents: S39 (a dotted version is an FTS5 phrase) and the
`PLAN.md` §5 `hits` note. No schema change.

**0.20.0 release:** 2026-12-13 on PyPI and tag `v0.20.0`, published from GitHub Actions
with Trusted Publishing (run
[49163159951](https://github.com/DavidPerezOrfila/cairn-mem/actions/runs/49163159951),
`build` 10 s and `publish` 15 s, both green). Contents: F5, F6, F7, F8 and F10 (§4.6-§4.10)
and the new `PLAN.md` §8. No schema change. Wheel sha256
`4c4c48a0b428e2fb612e23ec099ff2fa349836209c66065afee10f31600bf143`, sdist sha256
`2ac7c197dc8ce09be961ac21a09482e071d5249598fdc420a79e4ee4114db286`. Verified from PyPI in
an empty venv: `pip install cairn-mem==0.20.0` reports `cairn 0.20.0`, and `init` + `save` +
`search` + `doctor` (exit 0) + `setup opencode` round-trip, the last one printing the F5
trust warning and writing the hook asset.

**0.20.1 release:** 2026-12-14 on PyPI and tag `v0.20.1`, published from GitHub Actions
with Trusted Publishing (run
[49176445758](https://github.com/DavidPerezOrfila/cairn-mem/actions/runs/49176445758),
`build` and `publish` green). Contents: F2 (clock skew documented and the `doctor` warning,
§4.11) and F9 (the 10-process missing-DB rebuild test, §4.12). No schema change. Wheel
sha256 `5824cd028cf8fa8346f6315a30c035e815871468c1d271f489c8372e06b66b69`, sdist sha256
`56534b46265268364baaadcb27bfc09029dcdd64a3395f14e03b8dd97084a15f`. Verified from PyPI in an
empty venv: `pip install cairn-mem==0.20.1` reports `cairn 0.20.1`, `init` + `save` +
`search` + `doctor` (exit 0) round-trip, and a save with a `ts` one hour ahead then `doctor`
prints the F2 warning from the installed wheel.

**0.21.0 release:** 2026-12-17 on PyPI and tag `v0.21.0`, published from GitHub Actions
with Trusted Publishing (run
[50172503703](https://github.com/DavidPerezOrfila/cairn-mem/actions/runs/50172503703),
`build` 10 s and `publish` 20 s, both green). Contents since 0.20.1: S41/H10 (safe Bash
grammar), S42 (MCP limit defaults), S43 (injection detector articles and singular), S44
(doctor hook targets), S45 (`search --stale` measurement and shared prewarm), S46 (doctor
reports every failure), S47 (structural limits) and S48 (portable Claude Code hook
interpreter). No schema change. Wheel sha256
`c2462661f3fb4150f5635bb52643d364d5c79ae69e71c097d7c90936b9656a10`, sdist sha256
`79b931b6a9441c1e5eacb81adf46d0b61b09063c7fc5e665a63bcf29b059b2b1`. Verified from PyPI in
an empty venv: `cairn 0.21.0`, `init` + `save` + `search` + `doctor` (exit 0) round-trip,
and `setup claude-code` writes bare `python` as the hook command.

**0.22.0 release:** 2026-12-18 on PyPI and tag `v0.22.0`, published from GitHub Actions
with Trusted Publishing (run
[50389140725](https://github.com/DavidPerezOrfila/cairn-mem/actions/runs/50389140725),
`build` 11 s and `publish` 17 s, both green). Contents since 0.21.0: S50-S52 local audit
fixes (torn-tail purge safety, legacy import URI and dry-run validation, OpenCode hook
error resilience, bounded session listing), S54 (AWS/base64 secret rejection), S55
(unified stale marker), S56 (monotonic pins), S57 (read-only personal MCP read, L0
replace retry, README dev extras), S58 (bounded `doctor` with prefilter, chunked scan
and bench) and S59 (streaming `rebuild()` above 16 MiB with `bench/bench_rebuild.py`).
No schema change. Wheel sha256
`606c2498d991b046cbd842bea5656f7eb2dffcda5332bc89ca7e8707643b85ee`, sdist sha256
`b1adb84080ba3260675d0b02327972daa4c53b1d730f1defbe44a8bd5ef1dc2b`. Verified from PyPI in
an empty venv: `cairn 0.22.0`, `init` + `save` + `search` + `doctor` (exit 0) round-trip.

## Round details

The S30-S39 rounds (0.19.x) are described here.

### 4.1 Pending rounds (2026-11-18 audit)

S21 and S22 shipped in 0.17.0. Each one started only after the previous was measured; keep
the one-round-per-release rule and add its row to the round table when it ships.

#### S21: write-side A/B, setup de-dup, languages (P1)

- [x] **A/B v2, write side.** `bench/ab_write.py`: one session per run on a toy repo where
  the agent moves `/health`'s `time` to epoch seconds because the data team reads it from
  another timezone, so the reason exists only in the request, not in the code. The run only
  counts when `events.jsonl` gained a **new** `save` whose text matches the topic
  (`epoch|utc|tz|timezone|iso|timestamp`). Arms:
  `plain` (control), `empty`, `stale`, `poison` and `distractors` (100 fillers). Criteria
  pre-registered in [`bench/ab_write_protocol.md`](bench/ab_write_protocol.md) (n ≥ 30 per
  arm, Wilson 95%, the `empty` lower bound ≥ 0.5 and no overlap with `plain`, controls
  within 0.20 of `empty`). **Measured 2026-11-20** (`--arms empty,plain`, n = 30): `empty`
  2/30 (IC95 0.018-0.213), `plain` 0/30 (0.000-0.114), 0 non-zero exits. Criterion 1 fails
  (lower bound 0.5 and the intervals overlap), so the three control arms were not run and
  the risk "the agent does not save memories" stays open. Numbers in
  [`docs/AB_RESULTS.md`](docs/AB_RESULTS.md). The harness is covered by
  `tests/test_ab_write.py` (detection, Wilson and cleanup with a fake run). Smoke on
  2026-11-19 with the final scenario: `plain` 0/1, `empty` 0/1 (a probe confirmed the
  model reads the snippet, so the zero is the model not saving).
- [x] **`setup` without duplication.** When `CLAUDE.md` imports `@AGENTS.md`, the snippet
  block is not written there, and a block left by an older setup is removed.
- [x] **`CAIRN_LANG`.** English by default for the human-facing messages (CLI, `doctor`,
  `setup`), `CAIRN_LANG=es` opt-in through `i18n.t(en, es)`. The agent-facing surface (L0,
  MCP) and the library edge (`store`, `sessions`, `anchor`, `paths`, `jsonl`, `mcp`) are
  English only, so a tool error cannot change language with the environment.

#### S22: retrieval fields and concurrency (P2)

- [x] **`--keywords` indexed in FTS** (`SCHEMA_VERSION = 6`) for the queries whose terms are
  not in the memory ("dónde guardo las contraseñas" → "secretos", "nombrar objetos de BD" →
  "vistas en mayúsculas"). Gate: the hard paraphrase set (`bench/paraphrase.jsonl`, baseline
  léxico 8/8, flexión 8/8, paráfrasis 9/10) must not regress and should improve P@3.
  **Measured 2026-11-20:** paráfrasis 10/10, overall Hit@3 0.96 → 1.00, MRR 0.94 → 0.98,
  léxico y flexión 1.00; `bench/retrieval.jsonl` sin cambio (0.97/1.00/0.96). Sin keywords
  las métricas son idénticas al baseline. `tests/test_s22.py` fija el gate en CI.
- [x] **`cairn history <topic>`**: the superseded rows of a topic from the JSONL (the
  history already exists; no graph). Implemented over the derived `mem` rows (they keep
  `superseded`/`archived`); `--json` adds `scope`, order is `(ts, rowid)` and both scopes
  are merged chronologically.
- [x] **Windows multiprocess test**: 8 processes appending in CI `windows-latest`;
  `jsonl._LOCK` is only in-process, so `_repair_tail` could truncate another process's
  half-written line. **Measured 2026-11-20:** before the fix, 8 × 25 appends left 190, 195
  and 197 valid lines of 200 (lost ids and empty lines). Fixed with a file lock
  (`msvcrt.locking` byte 0 on Windows, `fcntl.flock` on POSIX) around repair + write; the
  test seeds a torn tail and asserts 200 valid lines and a clean rebuild (5/5 repeat runs).

#### S23: the imperative snippet (write side)

- [x] **Round 2 of the write-side A/B.** `--arms imperative --reps 30`: the save rule
  becomes an obligation with a moment and says the user's reason goes into `--why`.
  **Measured 2026-11-20:** 17/30 (IC95 0.392-0.726) against 2/30 (0.018-0.213), 18,188
  tokens against 21,826, 30/30 `exit == 0`. Criterion 1 **fails** (LB 0.392 < 0.5) and is
  reported as such; criterion 2 was not verifiable because the rows did not carry the saved
  text. Numbers in [`docs/AB_RESULTS.md`](docs/AB_RESULTS.md).
- [x] **Shipped the better text anyway,** on the measured axes (8.5x saves, -17 % tokens):
  `SNIPPET` in `setup.py` and the block in `docs/AGENT_SNIPPET.md`, pinned equal by
  `tests/test_ab_write.py` and `tests/test_setup.py`.
- [x] **Two bench defects:** `ab._snippet()` sliced the doc by line number (round 1's
  control carried two prose lines and a stray fence) and the `--json` rows lost the saved
  text (`saves` now carries kind/title/body/why, so the next round can be audited).
- [x] Next lever: a `Stop` hook that asks for the decisions when the session goes idle. Its
  criteria were pre-registered in
  [`bench/ab_write_protocol.md`](bench/ab_write_protocol.md) §"Round 3 (S27)" (2026-11-21,
  before any run): arm `stop` = the shipped snippet plus one nudge per session.
  **Measured 2026-11-21:** 30/30 (IC95 0.886-1.000) against `imperative` 20/30
  (0.488-0.808) in the same interleaved run, 16,329 tokens against 14,673 (1.11x), 7
  sessions nudged once and all 7 saved after the nudge, 60/60 exits 0. Criteria 1-6 pass,
  so the risk row closes and the hook ships with the snippet (S28, below).

#### S28: the Stop hook install path

- [x] `cairn setup` writes the hook per harness: an OpenCode plugin from one asset, and for
  Claude Code its own `Stop` hook if the mechanism differs. The hook must filter sessions by
  their project directory (the plugin API is server-wide; an unscoped probe nudged other
  projects, S27) and nudge at most once per session. **Shipped 2026-11-22 for OpenCode only:**
  the asset lives in `src/cairn_mem/assets/stop/index.ts` (package data, in the wheel and the
  sdist) and `setup opencode` writes `.opencode/plugins/cairn-stop/index.ts`. Claude Code's
  `Stop` is a different mechanism (settings file, it blocks the turn) and has no arm in
  `bench/ab_write.py`, which only runs `opencode run`; installing it unmeasured would break
  the rule that a lever ships with a measurement. It stays open with its own arm as the
  condition.
- [x] The install is idempotent and only touches the repo, like the rest of `setup`; the
  shipped text is pinned to the measured one by a test, so the bench artefact cannot drift
  from what users get. **One file, not a copy:** `bench/ab_write.py` now installs the hook
  through `setup.install_hook` (the user path) instead of copying `bench/assets/stop`, and
  `tests/test_setup.py` asserts the installed bytes equal `HOOK_ASSET`.
- [x] Re-run `python bench/ab_write.py --arms imperative,stop --reps 10` against the
  installed hook (not the asset) as a smoke; the 30/30 measurement stands as the result.
  **Measured 2026-11-22:** `imperative` 7/10, `stop` 8/10, 20/20 exits 0, 2 sessions nudged.
  The plugin loads from the installed path and fires once per session; n = 10 is noise for
  the rate, so round 3's 30/30 stays the number. In [`docs/AB_RESULTS.md`](docs/AB_RESULTS.md).

#### S29: complete and faithful MCP annotations

M8ven requires the four MCP annotations as explicit booleans. `openWorldHint` was
missing; `save.destructiveHint` and `archive.idempotentHint` did not describe their real
behavior either. Contract: read tools (`search`, `get`, `context`, `session_list`,
`session_get`) are `true/false/true/false`; `save` and `archive` are
`false/true/false/false`; `save_session` is `false/false/false/false`
(`readOnly/destructive/idempotent/openWorld`). Read-only is defined over curated memory,
not over the refresh of derived files.

- [x] `openWorldHint=false` on the three shared maps in `mcp.py`.
- [x] `DESTRUCTIVE_ANNOTATIONS` reused for `save`, and `archive.idempotentHint=false`.
- [x] No change to handlers, schemas, permissions, protocol version or retrieval.
- [x] The matrix test covers 8/8 tools, the four exact keys and `type(value) is bool`;
      both `--read-only` tests stay green.
- [x] S15, `AGENTS.md`, `docs/DESIGN.md` and `docs/DECISIONS.md` updated in the same
      slice. RED: `pytest tests/test_mcp.py::test_tools_carry_annotations -q`
      → 0 passed, 1 failed (`AssertionError: save`). GREEN:
      `pytest tests/test_mcp.py -q` → 41 passed. Gate: focused → 3 passed in 1.03s;
      `pytest -q` → 468 passed, 4 xfailed in 34.36s;
      `ruff check src tests bench` → `[]`; `mypy src` → `No issues found`;
      `git diff --check` clean.
- [x] No §4 row and no release until S29 is integrated.

#### Pending (2026-11-23, MCP tool-selection eval and the Claude Code arm)

The audit's Group 3 finding (one-sentence MCP tool descriptions, no parameter descriptions) is
fixed in `mcp.py` and validated by `bench/eval_mcp_tools.py`, a 20-case eval of tool selection
graded programmatically over the opencode trace (`tools.cairn.*` calls inside `execute`,
final-answer contains for the read cases, forbidden-tool checks for the negatives).

- [x] **Run the `v1` arm to completion.** Baseline measured: 17/20 PASS (85 %), 263,539 tokens
  (`failures: c04` saved nothing, `c17` missed `stale=true`, `c18` called `get` with a
  non-12-hex id). **Measured 2026-11-23** (`--reps 1`, the interrupted 4/20 run was not
  resumed; all 20 cases re-ran): `v1` 16/20 (80 %, IC95 0.58-0.92), ~540k tokens total.
  Failures: `c03`, `c05` (no cairn call), `c17` (kind=None, expected gotcha), `c18`
  (forbidden `get` with a non-12-hex id). The intervals overlap the baseline's, so the
  diff is within noise; the comparison report is the next item.
- [x] **Compare baseline vs `v1` and build the report.** **2026-11-23**, in
  [`docs/AB_RESULTS.md`](docs/AB_RESULTS.md): 17/20 (0.64-0.95) vs 16/20 (0.58-0.92),
  intervals overlap, the description diff stays (audit completeness fix, not a score
  optimization). Two harness findings came out of the traces: the eval agent is not
  sandboxed and damaged the real repo (restored the same day; details in the report), and
  the grader counts cairn tool calls but not `shell` side effects.
- [x] **Contain the eval agent before the next full run.** **2026-11-23:** containment is
  not cheap on Windows, so `bench/eval_mcp_tools.py` gates instead: it snapshots the real
  store's two append-only files (`events.jsonl`, `sessions.jsonl`) before the run and, after
  every case, detects changes, restores them from the snapshot and records a `damage` field
  on the row. `tests/test_eval_mcp_tools.py` covers detection, restore and the
  created-file case (462 passed + 4 xfail).
- [x] **Land `fix/config-bom` through a PR**: branch `fix/config-bom` (left by the eval
  agent, `5803958`) carried a real bug fix with a passing test that `main` lacked
  (`setup.py` reads the harness config with `utf-8-sig`). **Merged 2026-11-23 as #89**; the
  same day, #88 (the eval's damage gate) landed too.
- [x] **The Claude Code `Stop` arm**: a `Stop` arm for `bench/ab_write.py`
  (its `Stop` is a settings-file hook that blocks the turn), criteria pre-registered in
  `bench/ab_write_protocol.md` before measuring, n ≥ 30 per arm, and only then
  `setup claude-code` installs it. **Measurement done 2026-11-24** (60/60 sessions, all
  exits 0; the run finished on its own just before the 70-min session cutoff): `stop`
  30/30 (IC95 0.886-1.000) vs `empty` 16/30 (0.361-0.698) in the same interleaved run,
  1.14x tokens, 17 sessions nudged exactly once (all 17 saved after the nudge). Criteria
  1-6 all pass (the 30 winners read by hand: every one about the timezone/epoch change),
  so the decision rule's first branch applies: ship the hook in `setup claude-code`.
  Data: `bench/cc-round4-rows.jsonl` (NDJSON, one row per session), written by
  `ab_write.py --rows-file` and versioned as the evidence; the duplicate full JSON dump and
  empty stderr file are ignored. The outcome is recorded in `bench/ab_write_protocol.md`
  and `docs/AB_RESULTS.md`. **Shipped 2026-11-26:** S28.1 (#94) adds the
  `claude-code` row to `HARNESSES` and `setup.install_hook` installs the measured hook
  as `.claude/hooks/cairn_stop.py` (package asset `assets/stop/claude_code.py`): a
  `SessionStart` + `Stop` pair with per-session attribution and an install-time save
  baseline for sessions already in flight. It validates `.claude/settings.json`
  (`utf-8-sig`) before any write, appends the cairn command only when it is absent,
  adds `.cairn-nudge/` to the root `.gitignore`, and the installed bytes are pinned by
  a test. S28.2 (`e0462fa`) moves `bench/ab_write.py` behind `setup.install_hook` for
  both harnesses, so the bench measures the user path. The risk row in §6 and
  `AGENTS.md` are updated in the same change (S28.3).
- [x] **Release 0.18.0**: S23-S29 plus the MCP description fix shipped on 2026-11-27 via
  tag `v0.18.0` and Trusted Publishing.

#### Remaining-work harness routing (2026-11-26)

Assumption: PI.dev runs with its coding-agent package and file/shell tools enabled.

| # | Task | OpenCode | Claude Code | PI.dev |
|---|------|----------|-------------|--------|
| 1 | S28.2: benchmark installer migration | Yes | **Optimal** | Conditional |
| 2 | S28.3: docs and current-state updates | **Optimal** | Yes | **Optimal** |
| 3 | Release 0.18.0 | Conditional | **Optimal** | Not recommended |
| 4 | Bash save-attribution hardening | Possible | **Optimal** | Not recommended |
| 5 | Measure >=80% coverage | **Optimal** | Yes | **Optimal** |

Claude Code is the default for 1, 3 and 4: it has the recent context, Claude Code hook
semantics and the authenticated GitHub CLI in the current environment. OpenCode fits 1, 2
and 5 because it supports file editing, shell execution and granular command permissions.
PI.dev fits 2 and 5; use it for 1 only after confirming its file/shell tooling, and avoid 3
and 4 unless a sandbox and explicit GitHub/credential controls are configured.

Recommended order: 1 and 4 in Claude Code; 2 and 5 may run in OpenCode or PI.dev; keep 3
in Claude Code for the outward-facing release and its existing approvals.

Status 2026-11-30: all five items are done. Items 1 (S28.2, `e0462fa`), 2 (S28.3, #95),
3 (release 0.18.0, #96 and tag `v0.18.0`) and 5 (coverage gate, #99) closed earlier. Item 4
(Bash save-attribution hardening) merged as #108 with steps 1-3 (uv directory scoping plus
conservative nested `errexit`/`pipefail`/invalid `set` reachability): focused hook suite
407 passed, full suite 972 passed / 11 skipped / 4 xfailed (987 total), `ruff check src
tests bench` clean, `mypy src` clean, `git diff --check` clean, total coverage 94 % (hook
92 %), `fail_under = 80` reached. Steps 1-2 keep both final independent reviews (APPROVE,
no in-scope HIGH/CRITICAL finding); step 3 reviewed with the PR. S32 merged as #105 and the
Pi harness as #107. `0.19.0` was published 2026-11-30 (`v0.19.0` = `22311a2`, release PR
#109, publish run [46497679017](https://github.com/DavidPerezOrfila/cairn-mem/actions/runs/46497679017),
success): wheel `cairn_mem-0.19.0-py3-none-any.whl` sha256
`2a84cd981b662e4cfe466ad012839a4c5ee035d0394bec19a8b46f36bc3810a9`, sdist sha256
`58b2888ce41f84dcb1be703e6c3c5c95c9dfbfc4f682247c044f90521d5cb4a1`, both uploaded
19:40 UTC. Verified in a fresh venv: `pip install cairn-mem==0.19.0` reports
`cairn 0.19.0`, and `init` + `save` + `search` round-trip in an empty directory.
The published 0.18.0 baseline was 95.22 % (2,258 statements, 108 missed) with
646 passed, 11 skipped and 4 xfailed. The Bash follow-up measures 94 % total
(3,214 statements, 198 missed) with 972 passed, 11 skipped and 4 xfailed; the hook
is 92 % (1,150 statements, 91 missed). CI enforces `fail_under = 80` in all six
matrix cells without exclusions. The `bench/ab.py`
temporary-directory debt is closed. The whole-repo audit of 2026-11-28 landed S30, S31,
S32, S33 and S34 (#101-#105). Findings and status in §4.3 below.

Bash save-attribution hardening recognizes quoted, abbreviated, and escaped
`--personal`, ignores comments, preserves redirection operators, removes unquoted line
continuations, and parses simple groups plus `bash -c`/`sh -c` option forms. It also
models `builtin`/`command`/literal `eval`, persistent versus command-local `CAIRN_DIR`,
save-bearing substitutions, unconditional `exit`, `pushd`/`popd`, and `errexit`
termination without executing transcript commands. Harmless substitutions no longer
override a definite personal save, and an external scope still applies when another
value expands. Adjacent quote fragments, unquoted brace/glob expansion, plausible save
substitutions, arithmetic, shell control structures, conditional saves, and any project
save after a prior `cd` remain ambiguous, so the hook falls back to the project-event
delta. Any false project result can suppress another session's needed nudge. Step 1
fixed the `.cairn` comparison and conditional/subshell/pipeline/background isolation,
including nested groups, asynchronous AND/OR lists, repeated negation, and conservative
`lastpipe` handling; independent `lastpipe` uncertainty also survives command-local
`CAIRN_DIR` overrides. Step 2 tracks `+=`, `declare`/`typeset`, shell-only versus exported
values and arrays, attached and chained nameref `printf -v`, retained export values,
integer declarations, `readonly` failures and temporary attribute persistence, and
propagates immutable state through literal `eval` (including `--`, `command -p`, AND/OR
lists, command-local overrides, and a recursion bound). Both final independent reviews
approve steps 1 and 2 with no in-scope HIGH/CRITICAL finding. Step 3
(`uv --directory`/`uv run --directory`/`UV_WORKING_DIR` directory scoping plus conservative
nested `errexit`/`pipefail`/invalid `set` reachability) is implemented and green; the
tri-state contract is preserved and no transcript command is executed. A separate
masked-save-exit-status HIGH is pre-existing in `HEAD` and outside this slice.
A fresh wheel/sdist build was verified byte-for-byte against the source hook
(`sha256 98579da89c88fdb96deb2cdec7fd0a308e2b8d9cb58ba2d4bf15194f87c4824e`,
0 CR bytes); an isolated wheel install reports `cairn 0.18.0`.

#### Minors

- [x] `cairn --version` (nothing printed the version; MCP does it in `serverInfo`).
  `action="version"` on the root parser plus one test in `tests/test_cli.py`.
- [x] Classifiers list 3.10-3.14.
- [x] 0 mypy errors (were 13): `TypedDict` for `HARNESSES`, annotated `Server` caches,
  `dict[str, object]` for the `save` payload, `_split` returns `str | None` and two asserts
  in the importer's dry-run paths, and `sys.platform` instead of `os.name` so mypy prunes
  the `fcntl` branch. `mypy` joins the `dev` extras and CI so the count stays 0.
- Dropped: lazy imports (Windows pays process startup, MCP is the answer; Linux imports
  were 46 ms). Git history email: **not** rewritten; going forward commits use the GitHub
  noreply address.

### 4.2 Audit 2026-11-21: findings

Whole-repo audit (bugs, risk, scale, missing test, speed, lean). Load assumed: one
developer with up to 8 local agent processes sharing the repo and the personal scope, 10k
memories, 20 KB recaps. S25 and S26 are fixed in this round; the rest stay open, most
important first. Moving one into a round needs its test, as always.

| # | Group | Finding | Where | Status |
|---|-------|---------|-------|--------|
| 1 | Must fix | `purge` read and replaced `events.jsonl` outside the cross-process lock: a concurrent `save` was lost (test fails without the fix) | `store.py` `purge` / `_remove_events` | done, S25 |
| 2 | Must fix | `events.jsonl.bak` (the purged secret) was not gitignored: `git add .` committed it | `cli.py` `GITIGNORE`, `doctor.py` | done, S26 |
| 3 | Must fix | `doctor` re-scans secrets in `events.jsonl` but not in `sessions.jsonl` nor `anchor_path` | `doctor.py` `_events`, `_sessions` | done, 2026-11-22 |
| 4 | Must fix | A torn tail cut inside a multi-byte UTF-8 char aborts the whole decode before the torn-tail tolerance | `store.py` `rebuild`, `doctor.py`, `sessions.py` | done, 2026-11-22 |
| 5 | Must fix | `Store.save` raises `TypeError` on a non-string `body` and never validates `anchor_hash`, so a caller can write an event the rebuild rejects | `store.py` `save` | done, 2026-11-22 |
| 6 | Should fix | MCP `archive` does not fall back to the personal scope, unlike CLI `archive` and MCP `get` | `mcp.py` `_archive` | done, 2026-11-22 |
| 7 | Should fix | The MCP internal error message is Spanish (`"error interno"`), breaking the English-only MCP edge | `mcp.py` `serve` | done, 2026-11-22 |
| 8 | Should fix | `GITIGNORE` is duplicated in `cli.py`/`doctor.py` and already drifted (`cairn.db-*` missing); `_date` duplicated in `export.py`; four CLI commands repeat the scope lookup | `cli.py`, `doctor.py`, `export.py` | done, 2026-11-22 |
| 9 | Should fix | `_ignore_sessions` does nothing for the personal scope (it has no `.gitignore`) and MCP `save_session` never calls it | `cli.py`, `mcp.py` | done, 2026-11-22 |
| 10 | Should fix | No test for a corrupt `cairn.db` in `doctor` nor for a torn multi-byte UTF-8 tail | `tests/test_doctor.py`, `tests/test_jsonl.py` | done, 2026-11-22 |
| 11 | Nice to have | `render_l0` rebuilds the joined string for every candidate instead of tracking `used` | `render.py` | done, 2026-11-22 |
| 12 | Nice to have | `_catch_up` runs one `SELECT 1 FROM mem WHERE id = ?` per appended event | `store.py` `_catch_up` | done, 2026-11-22 |

Closed on 2026-11-22 in one batch, with a test per fix (436 → 454 tests): `decode_jsonl`
trims a torn tail before decoding; `save` validates `body`/`anchor_path`/`anchor_hash`
with the `parse_event` contract; `doctor` re-scans secrets in `sessions.jsonl` and
`anchor_path`; `GITIGNORE_ENTRIES` and `ignore_sessions` live in `paths.py` and
`format_ts` in `store.py`; MCP `archive` falls back to the personal scope,
`save_session` writes the personal `.gitignore` and the internal error is English;
`render_l0` tracks `used`; `_catch_up` checks every appended id in one query.

Not checked: `bench/ab.py` and `bench/ab_write.py` against a live `opencode` CLI (model
tokens) and the PyPI trusted-publisher settings in GitHub.

### 4.3 Audit 2026-11-28: plan summary, findings and slices

- **Classification:** Critical / Substantial (publication chain, `events.jsonl` integrity,
  cross-process locks, MCP contract and packaged hooks).
- **Estimate:** ~2 h 55 min total across five slices (S30-S34).
- **Flow per slice:** red test → minimal change → gate (`pytest -q`,
  `ruff check src tests bench`, `mypy src`) → review/advisor → commit on a branch.

Slices (S30-S34):

1. **S30 - Supply chain and `SECURITY.md`** (#1, #12 · 20 min · OpenCode or Claude Code)
   - [x] Pin every action in `.github/workflows/publish.yml` and `ci.yml` to a 40-hex
     commit SHA with the version in a comment.
   - [x] Align `SECURITY.md` with `AGENTS.md`: concurrent safety comes from the
     `<file>.lock` around `_repair_tail` plus `os.write`.
   - [x] `tests/test_packaging.py` asserts the SHAs and the file-lock note.
2. **S31 - Edge contracts in Store and MCP** (#2, #3, #4, #11 · 35 min · OpenCode)
   - [x] `Store.archive` validates `ID_PATTERN.fullmatch(id)` before writing to
     `events.jsonl`.
   - [x] `_has_controls` rejects Unicode C1 controls (`0x80-0x9F`) and `U+2028`/`U+2029`.
   - [x] MCP `_get` honours `scope="project" | "personal"` without creating `~/.cairn`;
     it only falls back when `scope` is omitted.
   - [x] Single `BM25_EXPR` in `store.py`, shared by `similar` and `_search`.
3. **S32 - Multi-session `Stop` hooks in OpenCode and Claude Code** (#5, #13 · 35 min ·
   Claude Code or OpenCode)
   - [x] `assets/stop/index.ts`: await `own(sessionID)` before marking `nudged`, and keep a
     per-session `saves(directory)` baseline (`Map<string, number>`) instead of one
     plugin-load `before` count.
   - [x] `assets/stop/claude_code.py`: prune `*.baseline`, `*.offset` and `*.seen` older
     than 7 days in `_start_session`, never the global `baseline`.
4. **S33 - Cross-process locks for dedupe/pins and atomic `.gitignore`** (#6, #9, #16 ·
   40 min · OpenCode)
   - [x] Cover the whole critical section of `Store.save` (`_sync` + `similar` + `_append`)
     and of `Store._set_pin` (`_sync` + `_check_pin_budget` + `_append`) with
     `<events>.lock`.
   - [x] `cli._write_gitignore` goes through `paths.write_if_changed`.
   - [x] Multiprocess race tests for a duplicate `save` and the `MAX_PINS` budget
     (`tests/test_s20.py`).
5. **S34 - Read-only purity, streaming check, batched import and doctor URI** (#7, #8,
   #10, #14, #15, #17 · 45 min · OpenCode)
   - [x] Move the `mkdir` from `Sessions.__init__` to `Sessions.save` and clamp
     `limit = max(0, limit)` in `Sessions.all`.
   - [x] Hash in `anchor.file_hash` by 64 KiB blocks, normalizing `\r\n` → `\n` across
     chunk boundaries.
   - [x] Make `personal`/`personal_sessions` lazy in `legacy.import_legacy` and render
     `MEMORY.md` once at the end of the batch.
   - [x] Open `doctor._db` with `path.resolve().as_uri()` + `"?mode=ro"`.

| # | Group | Finding | Where | Slice / Status |
|---|-------|---------|-------|----------------|
| 1 | Must fix | `publish.yml` and `ci.yml` use mutable action tags instead of full commit SHAs; `main` requires 0 approvals | `.github/workflows/*.yml` | S30 SHA half done (#101); approvals 0 by decision (2026-11-29, solo repo) |
| 2 | Must fix | `Store.archive` does not validate `ID_PATTERN`, writing an event that breaks `rebuild` | `store.py` `archive` | done, S31 (#102) |
| 3 | Must fix | MCP `get` advertises `scope` in its schema but ignores it in `_get` | `mcp.py` `_get` | done, S31 (#102) |
| 4 | Must fix | `_has_controls` allows Unicode C1 controls (`0x80-0x9F`) and `U+2028`/`U+2029` | `store.py` `_has_controls` | done, S31 (#102) |
| 5 | Must fix | OpenCode `Stop` hook uses one plugin-load `before` count and marks `nudged` before `own()` | `assets/stop/index.ts` | done, S32 |
| 6 | Should fix | Concurrent duplicate `save` calls check `similar()` outside `<events>.lock` and both append | `store.py` `save` | done, S33 (#103) |
| 7 | Should fix | `Sessions.__init__` creates its directory on read-only `session list/get --personal` | `sessions.py` `__init__` | done, S34 (#104) |
| 8 | Should fix | `file_hash` uses `read_bytes()`, so `cairn check` loads oversized anchors into RAM | `anchor.py` `file_hash` | done, S34 (#104) |
| 9 | Should fix | `cli._write_gitignore` writes `.cairn/.gitignore` non-atomically | `cli.py` `_write_gitignore` | done, S33 (#103) |
| 10 | Should fix | `import_legacy` re-renders `MEMORY.md` on every imported memory row | `legacy.py`, `store.py` | done, S34 (#104) |
| 11 | Nice to have | BM25 column weights are duplicated in `similar` and `_search` | `store.py` | done, S31 (#102) |
| 12 | Nice to have | `SECURITY.md` credits `O_APPEND` instead of the cross-process file lock | `SECURITY.md` | done, S30 (#101) |
| 13 | Nice to have | Claude `Stop` hook never prunes old per-session files in `.cairn-nudge/` | `assets/stop/claude_code.py` | done, S32 |
| 14 | Nice to have | `import_legacy` creates `~/.cairn` even when the source DB has only project rows | `legacy.py` | done, S34 (#104) |
| 15 | Nice to have | `Sessions.all` does not clamp negative `limit` and always parses the full file | `sessions.py` `all` | done, S34 (#104) |
| 16 | Nice to have | Concurrent `pin` calls check `_check_pin_budget` outside `<events>.lock` | `store.py` `_set_pin` | done, S33 (#103) |
| 17 | Nice to have | `doctor._db` builds `file:{path}?mode=ro` without URI-escaping `?` or `#` | `doctor.py` `_db` | done, S34 (#104) |

Not checked: none of S30-S34 re-ran `bench/ab_write.py`. S32 changes the packaged
hooks; `tests/test_setup.py` still pins the installed bytes to the assets, but the
30/30 measurement was not repeated against the new text.

### 4.4 S35: unresolved Git conflict markers (2026-12-03)

Found after 0.19.0: `events.jsonl` is append-only truth shared through Git, so a merge of
two branches that both appended events can leave `<<<<<<<`, `=======` and `>>>>>>>` markers
in the file. The old parse failed with a generic `events.jsonl line N: invalid JSON` and
said nothing about the fix.

- [x] `store._git_conflict_marker` + `parse_event` reject a marker line naming the file and
  the line, with the actionable message (resolve the conflict, keep one valid JSON event
  per line). This covers `rebuild`, every CLI command that opens the store and `doctor`.
- [x] `tests/test_store.py` and `tests/test_doctor.py` pin the rebuild and the diagnosis.
- [x] `README.md` "Git merge conflicts in `.cairn/events.jsonl`": resolve by hand, do not
  leave markers, `merge=union` is not a safe default, run `cairn doctor` before pushing.
  `SECURITY.md` carries the same rule as an operational note.
- [x] Merged as PR #112 (`1b719ee` fix, `ff4a2d4` docs), merge commit `f3dd45d`.
- [x] **Released in `0.19.1`** (S37). Gate measured 2026-12-06 on the docs-only
  branch over `main`: `974 passed, 11 skipped, 4 xfailed` (989 collected),
  `git diff --check` clean.
- [x] **S38, re-measurement of the packaged `Stop` hooks: closed 2026-12-11.** Both
  harnesses pass criteria 1-6 against the text S32 ships. OpenCode 2.5.1,
  `--model opencode-go/glm-5.3-flash`: `imperative` 20/30 (0.488-0.808) against `stop`
  30/30 (0.886-1.000), 1.09x tokens, 14 nudges each converted, 60/60 `exit == 0`; rows in
  [`bench/s38-opencode-glm5.3-flash-rows.jsonl`](bench/s38-opencode-glm5.3-flash-rows.jsonl).
  Claude Code 2.1.345, `--model claude-sonnet-5-5`, n = 60 per arm: `empty` 34/60
  (0.441-0.684) against `stop` 60/60 (0.940-1.000), 1.14x tokens, 25 nudges each converted,
  120/120 `exit == 0`; rows in
  [`bench/s38-claude-n60-rows.jsonl`](bench/s38-claude-n60-rows.jsonl). Earlier runs that
  do not pass stay as evidence: the Claude Code runs A and B of 2026-12-06/07 (A's control
  contaminated by permission-denied sessions; B fails criterion 2 by 0.023 at n = 30), the
  OpenCode 2.5.0 run on `opencode-go/deepseek-v4.1-flash` (control rose to 24/30, criterion
  2 fails), the free-model attempt that broke criterion 6
  ([`bench/s38-opencode-v2.5-free-limit-rows.jsonl`](bench/s38-opencode-v2.5-free-limit-rows.jsonl))
  and `opencode-go/qwen3.8-flash`, whose control saturated at 30/30
  ([`bench/s38-opencode-qwen3.8-flash-rows.jsonl`](bench/s38-opencode-qwen3.8-flash-rows.jsonl)).
  Numbers and criteria tables in [`docs/AB_RESULTS.md`](docs/AB_RESULTS.md).

**0.19.1 release:** 2026-12-06 on PyPI and tag `v0.19.1`, published from GitHub Actions
with Trusted Publishing (run [47685353637](https://github.com/DavidPerezOrfila/cairn-mem/actions/runs/47685353637),
success; release PR #116). Contents: S35 (unresolved Git conflict markers in `events.jsonl`)
and its docs (§4.4), plus the setup-uv action bump to 10.4.2. No schema change. Wheel
sha256 `baffe03e69b020b3f249dc5eac774b0637c3b7fa402a63b6dceeb93fd23e284a`, sdist sha256
`e624f9dbdccdafcb3d228f7c50d87ac6cb20828530dccd7664ca9f8754d55452`, both uploaded
18:27 UTC. Verified in a fresh venv: `pip install cairn-mem==0.19.1` reports
`cairn 0.19.1`, and `init` + `save` + `search` + `doctor` (exit 0) round-trip in an empty
directory.

### 4.5 S39: version numbers in search (2026-12-11)

The `PLAN.md` §5 `hits` reopen condition was measured on the real corpora (the dogfooded
project `.cairn` and the personal scope) with `bench/bench_hits.py`: every query
is built from the target memory's own title, so the terms match the target by
construction. Before the fix: project store, 101 active memories, 3 of 303
queries put the right memory outside the top 3; personal scope, 22 memories,
0/66. All three were version queries ("0.2.1 publicada"): `0.2.1` tokenized as
`"0"* AND "2"* AND "1"*`, three one-character prefixes that match every
release, and the generic word decided the order. A usage boost would only help
after the user had found those memories once, so the measured fix is the
tokenizer; `hits` stays closed (its `PLAN.md` §5 row carries the newer condition).

- [x] `_stems` turns a free-standing dotted version run into an FTS5 phrase
  (`"0 2 1"`): adjacent digits in the existing index, no `*` prefix, no schema
  change and no rebuild. A version glued to letters or dots (`s6.1`, `v0.2.1`)
  keeps the old tokenization, because the index stores `s6`/`v0`, not `6`.
- [x] `tests/test_store.py` pins both sides: near-duplicate releases resolved
  by the version, and the glued variant still found.
- [x] `bench/bench_hits.py` (read-only, exit 1 on a miss, `--json`): 0 fail /
  369 queries after the fix, 3 / 369 before (all version queries).
- [x] Non-regression: `bench/paraphrase.jsonl` Hit@3 1.00, R@5 1.00, MRR 0.98
  and `bench/retrieval.jsonl` 0.97 / 1.00 / 0.96, both equal to their S22
  baselines. Gate: 1043 passed, 11 skipped, 4 xfailed; `ruff` and `mypy`
  clean.

### 4.6 F7: README/CLI parity and the `PLAN.md` split (2026-12-12)

The audit read the README against `cairn --help`: the command table was missing
`pin`/`unpin`/`purge`/`topics`/`history`, `--version`, `search --kind/--topic/--stale`,
`mcp --read-only` and `setup ... pi`, it named the L0 `MEMORIA.md`, and `PLAN.md` mixed the
active plan, release notes and audit logs in 835 lines with `M8ven`/`Slide 1` leftovers.

- [x] `tests/test_docs.py` pins the README `## Commands` table to the CLI parser: the
  documented command set must equal the subcommand choices, so a command cannot ship
  undocumented.
- [x] README: the missing commands and flags, `MEMORY.md` as the L0 file, and examples that
  run as written.
- [x] The 581 lines of release history and round details moved to this file with their
  section numbers, so references changed only the file name; `PLAN.md` keeps the active plan
  (SLOs, milestones, backlog and risks) and the template leftovers are gone.
- [x] Merged in PR #130 (`70d324f` README/CLI, `c8abf0c` PLAN split); ADR row in
  [`docs/DECISIONS.md`](docs/DECISIONS.md).

### 4.7 F8: the wheel is smoked in CI (2026-12-12)

CI ran tests, `ruff` and `mypy` only, so a broken wheel or missing package data could reach
a release with every test green.

- [x] A `packaging` job builds with `uv build`, installs `dist/*.whl` with `pip` in a fresh
  `python -m venv .venv-smoke` and calls the installed binary: `--version`, `init`, `save`,
  `search` (asserted through `grep`) and `setup opencode`, then checks that the hook asset
  was written. A wheel without `assets/stop` fails the PR.
- [x] The smoke runs in `$RUNNER_TEMP`, not in the dogfooded store, so the checkout and its
  `.cairn/` stay untouched (`05117f7`).
- [x] Merged in PR #131 (`5a49106` job, `05117f7` isolation).

### 4.8 F5: `setup --no-hook` and the trust warning (2026-12-12)

`setup` installs executable hook content; the audit noted the trust implication was
under-documented and a teammate cloning the repo had no opt-out.

- [x] `cairn setup <harness> --no-hook` writes only the MCP config and the rules snippet and
  does not read `.claude/settings.json`.
- [x] The install prints a trust warning, and `SECURITY.md`/`README.md` state that a cloned
  repo inherits executable content that runs on session events and has to be reviewed before
  committing.
- [x] The default stays the measured hook (S38: 30/30 against the snippet alone). No
  repo-local hash: the asset is versioned in the same repo, so the pin would be circular,
  and `tests/test_setup.py` already pins the installed bytes (+31 lines).
- [x] Merged in PR #132 (`5822479`); ADR row in `docs/DECISIONS.md`.

### 4.9 F10: the MCP eval is contained (2026-12-12)

The eval harness restored only `events.jsonl` and `sessions.jsonl` and ran `opencode` in the
real repo, so an agent could change anything else in the checkout.

- [x] The real repo is guarded before and after each run: a `git status --porcelain` snapshot
  restores a clean tracked file, removes a new untracked one and leaves the user's own files
  alone (`13506c5`).
- [x] Each case runs in a detached worktree of a per-run clone (local hardlinks), removed
  afterwards, so the agent can commit or rewrite branches there without touching the real
  refs, which are asserted unchanged (`14d1fe0`).
- [x] 10 tests in `tests/test_eval_mcp_tools.py` pin both guards; ADR row in
  `docs/DECISIONS.md`.
- [x] Merged in PR #133 and #134.

### 4.10 F6: the Claude Code Bash parser split into units (2026-12-13)

The audit [`docs/audit-2026-12-03.md`](docs/audit-2026-12-03.md) F6/H10 measured the hook's
`_bash_analysis` at complexity 372 over 867 lines, against 29 for the next function in the
repo. The behavior is covered (92 % per file), so the cost is review: a change there can
falsely attribute a save to the project and suppress another session's nudge.

- [x] Split inside the same file, not into importable modules: `setup` and
  `bench/ab_write.py` install one standalone asset, and a package would change that
  install surface and the measured parity. New units: `_Loop`, `_Command`, `_CairnFacts`,
  `_UvFacts`, `_apply_cairn_scope`, `_apply_uv_scope`, `_apply_control_flow`,
  `_resolve_save`, `_arbitrate`, `_finish_statement`, `_finish_pipeline` and `_verdict`;
  `_bash_analysis` keeps only the token loop.
- [x] Behavior preservation is proved, not assumed: `bench/hook_snapshot.py` writes
  `tests/hook_bash_snapshot.json` (149 commands with `_bash_tokens` and the full
  `_BashState`), generated with the **HEAD** asset before the refactor;
  `tests/test_hook_snapshot.py` compares it and `--check` fails on a stale fixture. The
  refactor also ran a one-off differential over 6400 random commands (plus an exhaustive
  two-token product) against the HEAD asset: 0 differences.
- [x] `tests/test_hook_structure.py` keeps the ceiling measured: no function over 60
  branches or 160 lines. `_bash_analysis` went from 372 / 867 to 20 / 64, the largest
  function in the file is `_cairn_facts` at 54 / 90, and the file grows 1942 → 2124 lines
  (signatures and intermediate states).
- [x] The 407 direct hook tests and the 2.1.345 `Stop` semantics stay untouched; H10 (a
  behavior refactor with bench parity) stays open.
- [x] Design and unit map in
  [`docs/features/hook-bash-parser.md`](docs/features/hook-bash-parser.md). Gate:
  `1059 passed, 11 skipped, 4 xfailed`; `ruff` and `mypy` clean; snapshot `--check` ok.

### 4.11 F2: clock skew is documented and diagnosed (2026-12-13)

The audit's F2/H2 found that the applied order is `(ts, line number)` and `ts` comes from
the writer's clock, so a machine that is behind can make a semantically older save win
after a merge, and nothing said so.

- [x] `docs/DESIGN.md` gained "Ordering and clock skew": what the order guarantees, what it
  assumes, why there is no monotonic guard (import and replay keep their original `ts`, and
  a local floor does not survive a merge that lands an older line).
- [x] `DECISIONS.md` row for the same decision, so the next round does not "fix" it.
- [x] `cairn doctor` warns (`warn`/`events`) when a stored save is more than 5 minutes
  ahead of the local clock: that one is observable from the log, it sorts last and it
  blocks the supersede of its `topic_key` until the clock catches up. A clock that is
  behind leaves no trace, and the check does not re-parse `events.jsonl`: it reuses the
  line loop that already validates every event.

### 4.12 F9: the missing-DB concurrent rebuild is covered (2026-12-13)

F9/H4 was "not reproduced": `rebuild` has no lock of its own and relies on SQLite. The
measurement closes it with a test instead of a lock.

- [x] `tests/test_s40.py`: 10 processes open one root that has 200 events and no
  `cairn.db`, each saves and searches. Green 7/7 consecutively on Windows 3.14; the CI
  matrix covers the 3 OS × 2 Pythons gate.
- [x] `docs/DESIGN.md` states the guarantee: concurrent rebuilds are serialized by SQLite
  (WAL, `busy_timeout` 30 s) and the last `meta` fingerprint wins, so a lost race costs a
  surplus rebuild, never a divergent index. No lock was added because nothing reproduced.
- [x] Evidence in [`docs/features/f9-missing-db-rebuild.md`](docs/features/f9-missing-db-rebuild.md).

### 4.13 S40: stale Bash-attribution acceptance boxes (2026-12-14)

Two criteria in [`docs/features/bash-save-attribution.md`](docs/features/bash-save-attribution.md)
were still unchecked although the behavior and its tests already shipped: quoted
`--personal`/`--pers` never satisfy a project session, and expansions, nested shells,
subshells and conditional saves stay conservative. Docs-only fix; H10 stays the only item
in `PLAN.md` §8.

### 4.14 S41/H10: safe Bash grammar for the Claude Code hook (2026-12-14)

The Claude Code hook's Bash parser was a 2124-line shell-semantics state machine
(`_BashState`, `_Loop`, `_Command`, scope mutation, `errexit`, `uv`/`eval`). It is replaced
by a small safe command grammar that attributes direct `cairn save` commands and returns
`None` for everything else, so the project-event delta decides.

- [x] Safe grammar: split on `;`/newline; strip `builtin`/`command` prefixes; treat
  pipelines, `&&`/`||`/`&`, subshells/groups, control words, shell builtins/mutators,
  `eval`, nested shells, `uv`/`pipx`, `env`/`xargs`, expansions in command/options,
  malformed quoting and uncertain scopes as `None`; keep quoted/escaped `--personal`/
  `--pers` and command-local `CAIRN_DIR`; bound substitution recursion with
  `MAX_PARSE_DEPTH` (32). The hook still never executes transcript commands and `main()`
  keeps the tri-state fallback.
- [x] Asset metrics: 2124 → 783 lines, 64 → 30 functions, max function 54/90 → 29/56;
  `tests/hook_bash_snapshot.json` version 2 has 149 commands (tokens + `_bash_save`, no
  state); `tests/test_hook_structure.py` ceilings unchanged (60 branches / 160 lines).
- [x] Tests and gates: focused hook suite 224 passed; full suite 878 passed, 11 skipped,
  4 xfailed; coverage 95.22 % (2699 statements, 129 missed; hook 97 %, 575/19);
  `ruff check src tests bench`, `mypy src`, `git diff --check`,
  `python bench/hook_snapshot.py --check` pass; wheel/sdist asset byte parity verified.
- [x] Round 7 (`bench/ab_write_protocol.md`) at n = 60 per arm, Claude Code 2.1.346
  pinned `claude-sonnet-5-5`: `stop` 60/60 (Wilson 0.940-1.000) vs `empty` 27/60
  (0.331-0.575), 1.18x tokens, 28 sessions nudged once and saved after, 60/60 stop
  winners carry the timezone reason, 120/120 `exit == 0`; all six criteria pass.
- [x] Read-only Opus review of the safe-grammar core (post-merge, 2026-12-15):
  APPROVE, HIGH: NONE, MEDIUM: NONE.
- [x] Docs updated: `AGENTS.md`, `docs/DECISIONS.md`, `docs/features/s41-hook-safe-grammar.md`,
  `docs/features/hook-bash-parser.md`, `docs/features/bash-save-attribution.md`,
  `docs/AB_RESULTS.md` and `PLAN.md` §8 (closed).
