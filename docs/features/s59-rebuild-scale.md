# S59: rebuild scale handling

## Goal

Keep `Store.rebuild()` bounded in memory as `events.jsonl` grows without dropping the
regenerable-truth promise or changing the applied result.

## Scope

- `bench/bench_rebuild.py`: seeds 10k/300k synthetic events, measures `Store.rebuild()`
  wall time and `tracemalloc` peak, and exits 1 when the row count does not match.
- `docs/DECISIONS.md`: chose the in-memory path up to 16 MiB and a validated SQLite
  temp table applied `ORDER BY (ts, line)` above it, with no event/size cap.
- `src/cairn_mem/store.py`: `rebuild()` routes `events.jsonl` over 16 MiB through
  `_rebuild_streamed()`, which reads lines sequentially, validates each with
  `parse_event` (UTF-8 BOM, torn-tail and conflict-marker behavior preserved), inserts
  `(sort_ts, line, event)` in batches and applies them ordered inside one transaction;
  fingerprint and L0 regeneration stay identical.
- `tests/test_store.py`: streaming tests cover ordering/pin/archive parity with the
  in-memory path without `Path.read_bytes`, torn tail tolerance and mid-file invalid
  UTF-8 rejection.

## Acceptance criteria

1. `bench/bench_rebuild.py` reports 10k and 300k wall time and tracemalloc peak.
2. Decision recorded with the S59a baseline numbers and reopening thresholds.
3. Rebuild result unchanged for existing cases; new streaming tests pass.
4. Before/after numbers recorded in `docs/BENCHMARKS.md`.
5. Repo gate green: `pytest -q --cov=src --cov-report=term-missing`, `ruff`, `mypy`,
   `git diff --check`.

## Evidence

- Bench (`python bench/bench_rebuild.py --reps 1 --json`, 2026-12-18):
  - 10k: 2,604.5 ms / 25.19 MiB before → 2,534.1 ms / 25.19 MiB after;
  - 300k: 86,566.9 ms / 749.00 MiB before → 103,611.3 ms / 1.06 MiB after;
  - rows 10,000/10,000 and 300,000/300,000, exit 0.
- Focused: `python -m pytest tests/test_store.py -q` → 201 passed.
- Full gate (2026-12-18): `pytest -q --cov=src --cov-report=term-missing` → 948
  passed, 11 skipped, 4 xfailed; coverage 94.90% (80% gate); `ruff check src tests bench`
  clean; `mypy src` no issues; `git diff --check` clean.
