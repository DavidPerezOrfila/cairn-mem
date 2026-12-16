# S45: measure `search --stale`, share the parallel anchor prewarm

## Goal

Measure `search --stale` end-to-end at 10k records and remove the serial anchor-hash
cost if it breaches the 350 ms SLO.

## Scope

- `bench/bench_cli.py`: `--stale` seeds 10 KB fresh anchors on 10 % of records and
  measures `search --limit 5 --stale` end-to-end and in-process. The stale p95 counts
  toward the 350 ms SLO; the JSON/text output includes `search_stale` and
  `internal_search_stale` only with `--stale`.
- `src/cairn_mem/anchor.py`: `prewarm(rows, project_root)` moved from `render.py`
  (same 8-thread pool, one hash per file, no cache between commands).
- `src/cairn_mem/render.py`: reuses `anchor.prewarm`.
- `src/cairn_mem/store.py`: `search(stale=True)` reuses `anchor.prewarm` and passes the
  hash cache to `is_stale`, so a rank sweep hashes every anchor once in parallel.
- `tests/test_anchor.py`: render prewarm test retargeted to `anchor.file_hash`;
  `search --stale` test asserts one hash per anchor per sweep, same-size rewrite still
  detected, no cache between calls.
- `tests/test_bench_hygiene.py`: `--stale` variant exits 0 under a loose SLO, 1 under
  a failing one, and leaks no temp directories.

## Acceptance criteria

1. `bench_cli.py --stale` measures the stale variant at 1k and 10k records.
2. Parallel prewarm is shared by `render.py` and `Store.search` with parity tests.
3. Numbers recorded in `docs/BENCHMARKS.md`.
4. Repo gate green: `pytest -q`, coverage ≥ 80 %, `ruff`, `mypy`, `git diff --check`.

## Evidence

- `python bench/bench_cli.py --stale --reps 20 --json` at 10k: stale e2e p95
  2224.9 ms, stale internal p50 922.4 / p95 1316.2 ms; normal search e2e p95
  1438.7 ms, internal p95 16.7 ms. Startup floor on this machine: `python -c pass`
  334.5 ms, `python -m cairn_mem.cli --help` 858.0 ms, so every e2e SLO fails here
  from the environment (same as S15).
- Serial vs prewarm, in process, 10k with 1000 anchors of 10 KB, 10 reps:
  serial p50 1325.6 ms (min 1180.1) → prewarm p50 1178.0 ms (min 1073.3).
- Full gate: 900 passed, 11 skipped, 4 xfailed; coverage 94.83 %; `ruff check src
  tests bench` clean; `mypy src` clean; `git diff --check` clean.
