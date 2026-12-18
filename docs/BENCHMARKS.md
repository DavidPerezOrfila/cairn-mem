# Benchmarks (M4)

Measured on **2026-11-02** on the real machine.

- Windows 11 Pro 10.0.26300, 16 GB RAM, Python 3.14.10.
- Command: `python bench/bench_cli.py --reps 20` (seed through JSONL plus rebuild; the
  CLI is measured with `python -m cairn_mem.cli`, Python startup included).

## End-to-end latency

| Records | Load | rebuild | search p50 | search p95 | save p50 | save p95 | internal search p95 |
|---|---|---|---|---|---|---|---|
| 1,000 | 54 % | 212 ms | 353 ms | 378 ms | 387 ms | 398 ms | 1.1 ms |
| 10,000 | 54 % | 1,816 ms | 361 ms | 390 ms | 534 ms | 636 ms | 4.8 ms |
| 1,000 | 16 % | 172 ms | 292 ms | 317 ms | 318 ms | 331 ms | 0.8 ms |
| 10,000 | 16 % | 1,303 ms | 283 ms | 304 ms | 439 ms | 451 ms | 5.9 ms |

The first pass ran with the editor and agent using the CPU. The second pass ran with the
machine idle (16 %).

## MCP (in-process tool call, 10k records)

`python bench/bench_mcp.py --reps 20` (2026-11-02, same machine):

| Tool | p50 | p95 |
|---|---|---|
| `search` | 3.4 ms | 4.0 ms |
| `save` | 28.4 ms | 37.4 ms |
| `context` (L0) | 14.5 ms | 18.4 ms |

The new SLO is a tool call p95 < 50 ms. It **passes**, with no Python startup.

## Precision@3

`python -m pytest tests/test_golden.py` gives **30/30 = 1.00**. The golden set has 20
memories and 30 queries, with no LLM involved.

## Startup floor

Measured on an idle machine (10 runs, p50):

| Process | p50 |
|---|---|
| `python -c pass` | 72 ms |
| `import sqlite3, json, re` | 138 ms |
| `import sqlite3, json, re, secrets, hashlib, pathlib` | 169 ms |
| `import cairn_mem.cli` | 178 ms |

The original SLO (`search` < 150 ms) is below the cost of importing the standard library
you need before touching the database. You cannot reach it without changing the
architecture (a daemon or a native binary). That measurement is why §2 of PLAN.md now
sets `search` p95 < 350 ms and `save` p95 < 500 ms on an idle machine with 10k records.

## Verdict against §2 of PLAN.md (revised)

- Internal `search`: **passes** (< 10 ms).
- Precision@3: **passes** (≥ 0.8).
- End-to-end `search` on an idle machine: **passes** (304 ms < 350 ms). `save`:
  **passes** (451 ms < 500 ms).
- 10k rebuild: 1.3 s (PLAN.md asked us to measure it, with no target).

## Decision

We did not touch the L0, the ranking or the save rules. The internal query and precision
pass, and the remaining margin sits in process startup, not in the memory design.
Optimizing startup (a custom parser, lazy imports) stays in the backlog, and only if the
A/B test or real usage shows it hurts.

L0 with 1k memories: 2,944 characters (≤ 3,000) and byte-identical when reopened (see
`PLAN.md`, M2).

## L0 round-robin (S1, 2026-11-04)

`python bench/bench_mcp.py --reps 20` with 10k records, same machine:

| Tool | p50 | p95 |
|---|---|---|
| `search` | 6.7 ms | 10.6 ms |
| `save` | 24.2 ms | 27.6 ms |
| `context` (L0) | 18.0 ms | 23.0 ms |

- `active_ordered` with 10k: 8.2 ms p50 (13.3 ms p50 before).
- `cairn render` end-to-end: 288-393 ms (315-376 ms earlier that day).
- Repository L0: 2,919 characters and 15 `decision` lines became 2,991 characters with
  5 `decision`, 5 `gotcha` and 5 `fact`.
- Details and criteria: [`docs/features/l0-fair-share.md`](features/l0-fair-share.md).

## S2: topic and anchor in FTS (2026-11-04)

`SCHEMA_VERSION=3`: `mem_fts` indexes `title, body, why, topic_key, anchor_path` with
weights `5.0, 1.0, 0.5, 3.0, 2.0`. Measured on the same machine on an idle system (the M4
pass ran with the agent using the CPU, which explains the difference):

`python bench/bench_cli.py --reps 20`:

| Records | rebuild | search p95 | save p95 | internal search p95 |
|---|---|---|---|---|
| 1,000 | 92 ms | 156.4 ms | 147.2 ms | 0.3 ms |
| 10,000 | 570 ms | 150.6 ms | 137.8 ms | 2.2 ms |

`python bench/bench_mcp.py --reps 20` with 10k:

| Tool | p50 | p95 |
|---|---|---|
| `search` | 1.8 ms | 2.3 ms |
| `save` | 8.1 ms | 9.4 ms |
| `context` (L0) | 4.6 ms | 5.8 ms |

- Precision@3: 30/30 (`pytest -q tests/test_golden.py`).
- Repository L0: 2,927 characters, 14 lines, all with `[topic]`.
- Topic baseline on the real store: 39 active memories, 39 with `topic_key`, 4 repeated
  keys when superseded entries are counted (5 superseded).
- Details and criteria: [`docs/features/topic-visibility.md`](features/topic-visibility.md).

## S3: cross-scope search and project session (2026-11-04)

`cairn search` queries the project and the personal scope, then interleaves results by
ranking position. `context` only injects project sessions. Measured on the same machine
with the real personal scope (18 memories) and the agent loading the CPU, so the absolute
numbers are not comparable with the idle S2 pass:

`python bench/bench_cli.py --reps 40`:

| Records | rebuild | search p95 | save p95 | internal search p95 |
|---|---|---|---|---|
| 1,000 | 219 ms | 336.9 ms | 391.4 ms | 3.0 ms |
| 10,000 | 2,989 ms | 309.3 ms | 329.6 ms | 4.5 ms |

`python bench/bench_mcp.py --reps 40` with 10k and the real personal scope:

| Tool | p50 | p95 |
|---|---|---|
| `search` | 4.3 ms | 6.6 ms |
| `save` | 15.3 ms | 17.9 ms |
| `context` (L0 + project session) | 9.0 ms | 12.4 ms |

- Cost of the second database: with 20 repetitions, MCP `search` p95 was 7.4 ms with the
  real personal scope and 4.7 ms without `~/.cairn`. The internal query does not change.
- A later `bench_mcp` run with the agent loading the CPU gave search 13.5 / save 29.9 /
  context 31.0 ms p95. The 50 ms SLO still holds.
- With 20 repetitions on that busy machine, an end-to-end `search` p95 of 624-683 ms
  appeared because of a slow process startup (p50 stayed around 300 ms). With 40
  repetitions, both sizes pass.
- Precision@3: 30/30. Details and criteria:
  [`docs/features/transversal-search.md`](features/transversal-search.md).

## S6: retrieval quality (2026-11-08)

Baseline measured **before** the S6.1 query-side fix, kept for comparison.

The legacy precision@3 uses queries built from title words: 30/30 only proves the search
works. `python bench/bench_retrieval.py` measures against a corpus with confusables and a
grep baseline (52 memories, 37 queries, no LLM):

| Category | n | System | Hit@3 | R@5 | MRR |
|---|---|---|---|---|---|
| lexical | 12 | cairn | 1.00 | 1.00 | 1.00 |
| lexical | 12 | grep | 1.00 | 1.00 | 1.00 |
| paraphrase | 10 | cairn | 0.90 | 0.90 | 0.80 |
| paraphrase | 10 | grep | 0.90 | 0.90 | 0.85 |
| multi | 7 | cairn | 1.00 | 0.95 | 1.00 |
| multi | 7 | grep | 1.00 | 0.95 | 1.00 |
| no_answer | 8 | cairn | abstained 5/8 | | |
| no_answer | 8 | grep | abstained 5/8 | | |
| overall | 29 | cairn | 0.97 | 0.95 | 0.93 |
| overall | 29 | grep | 0.97 | 0.95 | 0.95 |

- BM25 shows no measurable advantage over word-count grep on this set: equal Hit@3 and
  Recall@5, worse MRR (0.93 vs 0.95).
- Paraphrase failures are morphological and two-directional: FTS5 prefix matching only
  grows a token, so `caducan`, `enlaces` and `tokens` do not reach `caducidad`, `enlace`
  and `token`.
- Abstention is 5/8: the system abstains only when every term is absent. The AND→OR
  fallback answers `kafka consumer lag`, `terraform state locking` and `kubernetes
  ingress tls` with a partial match.
- Decision: keep the ranking. Details and criteria:
  [`docs/features/s6-benchmark-retrieval.md`](features/s6-benchmark-retrieval.md).

## S6.1: query stemming and stopwords (2026-11-09)

`Store.search` trims plural queries to the singular (5-character floor) and drops
stopwords before FTS5. No schema change, no rebuild. Same command and dataset:

| Category | n | System | Hit@3 | R@5 | MRR |
|---|---|---|---|---|---|
| lexical | 12 | cairn | 1.00 | 1.00 | 1.00 |
| lexical | 12 | grep | 1.00 | 1.00 | 1.00 |
| paraphrase | 10 | cairn | 0.90 | 1.00 | 0.88 |
| paraphrase | 10 | grep | 0.90 | 0.90 | 0.85 |
| multi | 7 | cairn | 1.00 | 1.00 | 1.00 |
| multi | 7 | grep | 1.00 | 0.95 | 1.00 |
| no_answer | 8 | cairn | abstained 5/8 | | |
| no_answer | 8 | grep | abstained 5/8 | | |
| overall | 29 | cairn | 0.97 | 1.00 | 0.96 |
| overall | 29 | grep | 0.97 | 0.95 | 0.95 |

- Recall@5 0.95 → 1.00 and MRR 0.93 → 0.96. Every expected memory enters the top 5.
- The 5-character floor on the stem is measured: with 4, `redis` became `redi` and
  matched `redirect_uri`.
- A two-root quorum for the OR fallback lifted abstention to 8/8 but cut paraphrase
  Hit@3 to 0.40 and overall Hit@3 to 0.79. A "2 roots or 5+ character root" variant gave
  0.94 MRR and 7/8 with an arbitrary length threshold. Both rejected; the fallback stays
  AND→OR.
- `python bench/bench_cli.py --reps 20`: search p95 135 ms, save p95 139 ms with 10k
  (idle), internal search p95 1.4 ms. SLOs unchanged.
- Details and criteria:
  [`docs/features/query-stemming-stopwords.md`](features/query-stemming-stopwords.md).

## S7: incremental sync (2026-11-09)

Two `Store` instances alternate a save and a read over 10,000 seeded memories.
`python bench/bench_sync.py --reps 40`:

| Op | p50 | p95 | max |
|---|---|---|---|
| `save` | 11.6 ms | 13.6 ms | 30.6 ms |
| `search` | 3.2 ms | 4.8 ms | 5.1 ms |

Before S7, the second writer found an unseen fingerprint and ran a full rebuild. Re-running
the alternation with an explicit `rebuild()` before each operation (10 repetitions):

| Op | p50 | p95 |
|---|---|---|
| `save` | 3,294 ms | 3,773 ms |
| `search` | 3,200 ms | 5,508 ms |

- A rebuild alone with 10k measured 3.3-3.9 s in this run. The machine is slower than the
  1.3 s pass above, so compare the two rows of this section, not against S2.
- `save` syncs before appending and applies only the new JSONL suffix. The guard is
  `jsonl_offset` plus the sha1 of the applied prefix; truncation, same-size replacement,
  a different prefix, `archive` and updates of an existing id still rebuild.
- 190 tests pass; `ruff` is clean. Details and criteria:
  [`docs/features/s7-incremental-sync.md`](features/s7-incremental-sync.md).

## 0.9.1: S7.1 and S9 verification (2026-11-10)

The gates from `AGENTS.md` were run on the release commit, on the real Windows machine:
`pytest -q` (197), `ruff check src tests bench`, `bench_cli.py --reps 20`,
`bench_mcp.py --reps 20`, `bench_sync.py --reps 40`, `bench_retrieval.py` and the golden
set.

| Metric | SLO | Measured |
|---|---|---|
| `search` end-to-end p95, 10k idle | < 350 ms | **314.5 ms** |
| `save` end-to-end p95, 10k idle (L0 included) | < 500 ms | **324.7 ms** |
| Internal `search` p95, 10k | < 10 ms | **5.7 ms** |
| MCP tool call p95, 10k (`search` / `save` / `context`) | < 50 ms | **8.3 / 21.8 / 14.8 ms** |
| Two writers, 10k (`save` / `search`) p95 | < 50 ms | **35.9 / 12.7 ms** |
| L0 `MEMORY.md` | <= 3000 chars | **2938** (1k) / **2962** (10k) |
| Precision@3, golden set | >= 0.8 | **30/30** |
| Retrieval Hit@3 / Recall@5 / MRR | report | **0.97 / 1.00 / 0.96** (grep: 0.97 / 0.95 / 0.95) |
| Abstention, 8 no-answer queries | report | **5/8** (grep: 5/8) |
| Rebuild, 10k | measure | **1.19 s** (`bench_cli`); 3.3 s on a second run under load |
| Dependencies / LLM calls | 0 / 0 | **0 / 0** |

- End-to-end at 1k: `search` p95 301.7 ms, `save` p95 336.3 ms. The floor is Python
  startup, not the store.
- **Regression found and fixed in this release:** the S9 anchor hash cache lived in the
  process and keyed on `(size, mtime_ns)`. NTFS updates `mtime` late, so a file rewritten
  with the same size reused the old hash and the L0 stopped marking it stale. The suite
  caught it on `main`; the cache now lasts one render, which still avoids reading the same
  anchor twice, and a regression test rewrites a file to the same size.
- The S7.1 re-stat is covered by a test that replaces the JSONL between the append and the
  prefix sha1: without the fix the index kept memories absent from the file.
- Details: [`docs/features/s7-incremental-sync.md`](features/s7-incremental-sync.md) and
  [`docs/DECISIONS.md`](DECISIONS.md).

## S9.1: integrity audit fixes (2026-11-11)

The audit found and this round fixes five integrity bugs: an unterminated JSONL tail was
certified without being applied (the event was lost forever), a valid session recap over
64 KB was skipped or truncated, `cairn init` wrote CRLF into `.cairn/.gitignore`, MCP `save`
could not re-anchor a memory without `topic_key`, and a malformed event surfaced as a
`KeyError` or as a CHECK `IntegrityError`. Gates re-run on the fix commit:

| Metric | SLO | Measured |
|---|---|---|
| `search` end-to-end p95, 10k idle | < 350 ms | **133.9 ms** |
| `save` end-to-end p95, 10k idle (L0 included) | < 500 ms | **141.7 ms** |
| Internal `search` p95, 10k | < 10 ms | **1.9 ms** |
| MCP tool call p95, 10k (`search` / `save` / `context`) | < 50 ms | **3.6 / 12.7 / 6.5 ms** |
| Two writers, 10k (`save` / `search`) p95 | < 50 ms | **12.6 / 4.0 ms** |
| Rebuild, 10k | measure | **565 ms** |
| Tests / ruff | — | **210 passed / clean** |

- `_catch_up` now applies a complete tail without `\n` (another writer, a `git checkout`)
  and certifies only the bytes it applied, so the incremental path keeps its cost.
- `Sessions.last` accumulates 64 KB windows backwards: a 20k recap with escapes reaches
  ~120 KB, and returning an older recap as "the last session" broke `context`.

## S10: doctor (2026-11-11)

`cairn doctor` adds no latency to other commands (the module is imported lazily). Gates
re-run on the release commit of 0.10.0:

| Metric | SLO | Measured |
|---|---|---|
| `search` end-to-end p95, 10k | < 350 ms | **308.4 ms** |
| `save` end-to-end p95, 10k (L0 included) | < 500 ms | **330.0 ms** |
| Internal `search` p95, 10k | < 10 ms | **4.3 ms** |
| MCP tool call p95, 10k (`search` / `save` / `context`) | < 50 ms | **7.0 / 28.1 / 16.2 ms** |
| Rebuild, 10k | measure | **1.31 s** |
| `cairn doctor` end-to-end, this repo (79 events, 9 stale anchors) | — | **379 ms** |
| Tests / ruff | — | **224 passed / clean** |

- The machine was busier than in the S9.1 pass (same search p50, higher p95); every SLO
  still holds with margin.
- Doctor cost is dominated by hashing the 9 anchored files once.
- 13 adversarial scenarios outside the suite passed: torn tails in both JSONL files,
  desynced DB, two installs, `CAIRN_DIR` pointing nowhere, `events.jsonl` byte-identical
  before/after, valid `--json`.

## S14: bench hygiene (2026-11-16)

The benches used `mkdtemp` and never removed their store; `bench_retrieval` and
`bench_anchors` used `ignore_cleanup_errors=True`, which swallowed the failure because
Windows keeps an open SQLite file undeletable. `%TEMP%` had **224 `cairn-*` directories**
(68 `cairn-bench-*`, 22 `cairn-anchors-*`, 134 `cairn-retrieval-*`). After the change the
same runs add zero: every bench measures inside a `TemporaryDirectory` and closes its
`Store`.

`bench_cli`, `bench_mcp` and `bench_sync` now exit 1 when their SLO fails, in the text and
`--json` paths. Observed on the same machine:

| Bench | Exit | p95 |
|---|---|---|
| `bench_cli --reps 20` | **1** | 1k: search 350.4 / save 464.5 ms (FALLA); 10k: search 310.1 / save 355.5 ms |
| `bench_mcp --reps 20` | 0 | search 3.4 / save 12.3 / context 5.1 ms |
| `bench_sync --reps 20` | 0 | save 19.8 / search 5.9 ms |

The 1k failure is machine load (p50 297-410 ms across three runs while the 10k case passed
twice; internal query 4.1 ms p95). No product code path changed, so the SLO numbers are the
same as 0.12.0; only `Store.close()` was added. `pytest -q` 268 passed, `ruff` clean.
A second pass of the four other benches (mcp, sync, retrieval, anchors) left the `%TEMP%`
count at 272 before and after: `ignore_cleanup_errors=True` is gone, the directories are
really deleted.
Details: [`docs/features/s14-bench-hygiene.md`](features/s14-bench-hygiene.md).

## Backlog triggers (2026-11-16)

Measured on Windows 11, Python 3.14.10, machine not idle (the SLO-e2e numbers of this
machine fail even without anchors, so the anchor section uses in-process p50 and the
retrieval section uses ranking metrics, which do not depend on load).

### Retrieval at scale

`python bench/bench_retrieval.py --distractors 10000` adds 10k deterministic filler
memories with no relation to the queries (same 37 queries, same 52 real memories):

| Corpus | System | Hit@3 | Recall@5 | MRR | Paraphrase Hit@3 | Abstention |
|---|---|---|---|---|---|---|
| 52 | cairn | 0.97 | 1.00 | 0.96 | 0.90 | 5/8 |
| 10,052 | cairn | 0.97 | 1.00 | 0.94 | 0.90 | 5/8 |
| 10,052 | grep | 0.97 | 0.95 | 0.95 | 0.90 | 5/8 |

Index size alone does not hurt ranking (MRR −0.02). Paraphrase Hit@3 is 0.90, above the
0.8 that `sqlite-vec` required. Filler does not enter the answers: the test suite asserts
the cairn metrics are identical with 500 distractors.

### Anchor cost on save (`anchor_cache` trigger)

`python bench/bench_anchors.py --reps 30`, 10k memories, 200 anchored files placed on the
newest memories (the ones that fit in the L0), p50 in process:

| Anchors | KiB each | L0 p50 | save p50 | Marginal |
|---|---|---|---|---|
| 0 | — | 11.9 ms | 22.3 ms | — |
| 200 | 10 | 50.9 ms | 61.9 ms | +39.6 ms |
| 200 | 100 | 57.6 ms | 69.5 ms | +47.2 ms |
| 200 | 256 | 67.5 ms | 80.8 ms | +58.5 ms |

Before the parallel render (same scenarios, measured on the then-current sequential
version): +36.9 / +64.9 / +81.0 ms. Hashing in 8 threads removed 23 ms of the worst case.
The trigger (50 MB of anchors, +81 ms over the SLO margin at 10k) fired, but the remaining
fix would be a cross-command hash cache keyed by `(size, mtime_ns)`, which the stale
guarantee forbids. Closed; see `docs/DECISIONS.md`.

## S15 remainder: search filters (2026-11-17)

`search --kind/--topic/--stale` only adds WHERE terms to the same query; `--stale` walks
the bm25 order without the SQL LIMIT and stops at `limit` stale rows, so it does not hash
the whole corpus. `python bench/bench_cli.py --reps 20` on a loaded machine (startup floor
`python -c pass` 138.7 ms against 72 ms in the M4 pass):

| Records | search p95 | save p95 | internal search p95 |
|---|---|---|---|
| 1,000 | 555.7 ms | 597.1 ms | 1.4 ms |
| 10,000 | 629.6 ms | 635.5 ms | 5.5 ms |

The end-to-end SLO fails on this run and it is the environment, not the change: `python -m
cairn_mem.cli --help` takes 442.7 ms with the change and 451.2 ms with `src/` stashed, and
the internal query stays at 1.4-5.5 ms (5.9 ms in the baseline pass).

## S20: detector de secretos, dedupe y pin (2026-11-18)

Baseline de paráfrasis medido **antes** de tocar ranking, dedupe o pin
(`bench/paraphrase.jsonl`, 14 memorias, 26 consultas; 10k distractores no
cambian las métricas porque el set es pequeño y el ranking aguanta el índice):

| Categoría   | n  | cairn Hit@3 | grep Hit@3 |
|-------------|----|-------------|------------|
| léxico      | 8  | 1.00        | 1.00       |
| flexión     | 8  | 1.00        | 0.88       |
| paráfrasis  | 10 | 0.90        | 0.80       |
| overall     | 26 | 0.96        | 0.88       |

La única paráfrasis que falla es `"dónde guardo las contraseñas"` → devuelve
`Hash de contrasenas con Argon2id` en vez de `Cifrado de secretos en reposo`:
el mismo caso que reportó la auditoría. Este fichero es la referencia de P@3
(Hit@3 con una sola respuesta esperada) para cada cambio futuro de ranking o
`--keywords`.

El dedupe añade una consulta FTS (sin LIMIT de SQL, top 10 por bm25) dentro de
`save`; el render del L0 no cambia de orden de coste. Medido con
`python bench/bench_cli.py --reps 20` en la misma máquina:

| Registros | search p95 | save p95 | búsqueda interna p95 |
|-----------|------------|----------|----------------------|
| 1,000     | 197.6 ms   | 212.4 ms | 0.5 ms               |
| 10,000    | 209.1 ms   | 213.3 ms | 2.6 ms               |

`bench_mcp` (10k, en proceso): search p95 3.4 ms, save p95 16.1 ms, context
6.1 ms. `bench_sync` (10k, 2 escritores): save p95 16.7 ms, search 3.8 ms.
Los tres SLO se cumplen. El corpus de secretos mide la corrección, no latencia:
38 casos verdes y 4 huecos documentados como `xfail`.

## S22: `--keywords` en el FTS (2026-11-20)

Gate del plan: el set duro de paráfrasis no puede retroceder y debe mejorar P@3.
`python bench/bench_retrieval.py --file bench/paraphrase.jsonl` con la 6ª columna
FTS (`keywords`, peso 3.0 como `topic_key`):

| Categoría   | n  | antes Hit@3 | después Hit@3 | R@5  | MRR  |
|-------------|----|-------------|---------------|------|------|
| léxico      | 8  | 1.00        | 1.00          | 1.00 | 1.00 |
| flexión     | 8  | 1.00        | 1.00          | 1.00 | 1.00 |
| paráfrasis  | 10 | 0.90        | 1.00          | 1.00 | 0.95 |
| overall     | 26 | 0.96        | 1.00          | 1.00 | 0.98 |

Sin `keywords` en la memoria las métricas son idénticas a S20 (la columna vacía
no cambia el ranking): el cambio solo suma cuando el autor declara sinónimos.
Los dos añadidos al fixture son los dos casos que pide el plan: `m08` ("Cifrado
de secretos en reposo") → `guardo contraseñas almacenar gestionar` (arregla q17,
la única paráfrasis que fallaba) y `m09` ("Vistas Oracle en mayusculas") →
`nombrar objetos BD vistas mayúsculas`.

`bench/retrieval.jsonl` (37 consultas, 52 memorias) sigue en overall Hit@3 0.97,
R@5 1.00, MRR 0.96, igual que el baseline. `tests/test_s22.py` fija el gate de
paráfrasis en CI y `tests/test_golden.py` sigue midiendo el golden set.

## S39: versiones en la query (2026-12-11)

Condición de reapertura de `hits` (§5 de PLAN.md) medida sobre los stores reales
con `python bench/bench_hits.py`: cada consulta se construye con las palabras del
título de su propia memoria (título completo, 2 primeras palabras, 2 más raras),
así que los términos matchean el objetivo por construcción.

| Store    | Memorias activas | Consultas | Fallos top-3 antes | después |
|----------|------------------|-----------|--------------------|---------|
| proyecto | 101              | 303       | 3                  | **0**   |
| personal | 22               | 66        | 0                  | 0       |

Los 3 fallos eran de versión (`"0.2.1 publicada"` → rank 8): `0.2.1` se
tokenizaba como `"0"* AND "2"* AND "1"*`, tres prefijos de un carácter que
alcanzan cualquier release, y ordenaba la palabra genérica. El índice FTS5 ya
guarda `0.2.1` como tokens adyacentes, así que la frase `"0 2 1"` (sin prefijo)
lo resuelve sin cambio de esquema ni rebuild; las formas pegadas (`s6.1`,
`v0.2.1`) conservan la tokenización anterior porque el índice guarda `s6`/`v0`.

Sin regresión: `bench/paraphrase.jsonl` overall Hit@3 1.00, R@5 1.00, MRR 0.98 y
`bench/retrieval.jsonl` 0.97 / 1.00 / 0.96, iguales a sus baselines de S22.

## S45: `search --stale` a 10k (2026-12-16)

`python bench/bench_cli.py --stale --reps 20 --json` con anclas frescas de 10 KB en
el 10 % de las memorias (`oauth`), compartidas en 8 ficheros (1.000 anclas a 10k,
125 memorias por fichero). En esta máquina el arranque de Python ya domina:
`python -c pass` p50 152,8 ms (mín 136,9; línea base 72 ms) y
`python -m cairn_mem.cli --help` p50 487,2 ms, así que los SLO end-to-end fallan
por entorno (como en S15); la búsqueda interna sin `--stale` sigue en 10,4 ms p95.

| Registros | stale e2e p50 / p95 | stale interno p50 / p95 | search interno p95 |
|---|---|---|---|
| 1.000 | 659.7 / 740.7 ms | 20.8 / 23.0 ms | 5.3 ms |
| 10.000 | 803.3 / 876.4 ms | 101.1 / 111.6 ms | 10.4 ms |

El prewarm paralelo de `render.py` se movió a `anchor.prewarm` y lo comparten el
render y `Store.search(stale=True)`: un hash por ancla única y barrido, sin caché
entre comandos. En proceso, 10k con 1.000 anclas sobre 8 ficheros, 10 reps:
serial p50 407.9 ms (mín 316.0) → prewarm p50 80.4 ms (mín 62.6), 5,1x.

## Cobertura del test suite (2026-11-28)

Medición con `python -m pytest --cov=src --cov-report=term-missing -q` y
`pytest-cov` en las dev extras (Windows 11, Python 3.14.10). El baseline fue 86 %;
la ruta crítica menos cubierta era el hook de Claude Code (10 %), porque sus tests
de integración lo ejecutan en subprocesos y pytest-cov no recoge esa cobertura.

| Métrica | Baseline | Final |
|---|---|---|
| Sentencias / perdidas | 2.244 / 309 | 2.258 / 108 |
| Cobertura total | 86 % | **95,22 %** |
| Tests | 535 passed, 11 skipped, 4 xfailed | 646 passed, 11 skipped, 4 xfailed |
| Hook Claude Code | 10 % | **98 %** (4/242 sin cubrir) |

`tests/test_claude_hook.py` añade 103 tests directos del asset instalado: parsing de
comandos, saves de proyecto/personales, resultados fallidos, offsets de transcript,
baselines por sesión, defensas de symlinks y un empujón como máximo. Los tests de
subproceso existentes se conservan. No se omite ningún fichero de `src/`.

El umbral único es `[tool.coverage.report] fail_under = 80` en `pyproject.toml`.
CI ejecuta `pytest -q --cov=src --cov-report=term-missing` en las seis celdas de
ubuntu/macos/windows × Python 3.10/3.14. El comando local exacto termina con
`Required test coverage of 80.0% reached. Total coverage: 95.22%`. Como control
negativo, `python -m coverage report --fail-under=96` sale 1 y confirma que el gate
no es decorativo.

## S58: `doctor` acotado con prefilter y bench (2026-12-18)

`bench/bench_doctor.py` mide `doctor.run` en proceso sobre un `events.jsonl`
sintético con todos los campos que escanea (title, body, why, source, topic_key,
keywords), con `tracemalloc` activo para el pico de memoria. El presupuesto es
2000 ms por cada 10k eventos (escala lineal para `--events`). Baseline medido en
`main` antes de S58 (`f14d21d`, 0.21.0 + S54-S57) con el mismo bench:

| Eventos | Tiempo antes | Pico antes | Tiempo después | Pico después |
|---------|--------------|------------|----------------|--------------|
| 10,000 | 4,769.8 ms | 12.64 MiB | 1,188.6 ms | 4.25 MiB |
| 300,000 | 274,986.8 ms | 369.11 MiB | 39,317.2 ms | 4.25 MiB |

`python bench/bench_doctor.py --events 10000 --json` → 1188.6 ms (< 2000 ms),
pico 4.25 MiB, exit 0. `--events 300000 --json` → 39317.2 ms (< 60000 ms),
pico 4.25 MiB, exit 0.

Antes: `_events` leía el JSONL entero con `decode_jsonl` y pasaba 7 campos de
cada save por las 19 regex de `reject_secrets`; `_anchors` hacía `store.dump()`
de toda la tabla `mem` (el pico de 369 MiB a 300k). Después: `reject_secrets`
hace un prefilter barato (`_might_have_secret`: separadores `:=@~-`, mayúsculas,
prefijos con `_` o `bearer`) antes de las regex; `doctor` lee en chunks de 1 MiB
(`EVENT_CHUNK_BYTES`) y `_Hits` acumula el total guardando solo 3 muestras;
`Store.anchor_rows()` itera solo `anchor_path`/`anchor_hash` activos sin
materializar `mem`; y `_control_char` tiene fast path ASCII sin
`unicodedata.category` (3.5M llamadas a `ord` a 10k). El corpus de secretos
(`MUST_REJECT`) prueba que el prefilter nunca descarta un caso marcado.

## S59: `rebuild` a 10k y 300k (2026-12-18)

`bench/bench_rebuild.py` mide `Store.rebuild()` en proceso sobre un `events.jsonl`
sintético con `title`, `body`, `why`, `source`, `topic_key` y `keywords`, con
`tracemalloc` activo para el pico. Baseline en `main` (posterior a 0.21.0 y previo
a S59c) y después de S59c (tabla temporal SQLite por encima de 16 MiB), ambos con
`python bench/bench_rebuild.py --reps 1 --json`:

| Eventos | Tiempo antes | Pico antes | Tiempo después | Pico después |
|---------|--------------|------------|----------------|--------------|
| 10,000 | 2,604.5 ms | 25.19 MiB | 2,534.1 ms | 25.19 MiB |
| 300,000 | 86,566.9 ms | 749.00 MiB | 103,611.3 ms | 1.06 MiB |

A 10k el fichero (~3.3 MiB) queda por debajo del umbral de 16 MiB y usa el camino
en memoria, sin cambio de pico. A 300k (~98 MiB) el camino con tabla temporal
mantiene el pico plano en 1.06 MiB frente a 749.00 MiB (menos de 0.15 %). Las filas
reconstruidas coinciden con los eventos en ambos casos (`rows` 10,000 y 300,000),
exit 0.
