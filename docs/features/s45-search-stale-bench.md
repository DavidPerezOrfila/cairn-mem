# S45: measure `search --stale`, share the parallel anchor prewarm

## Goal

Measure `search --stale` end-to-end at 10k records and remove the serial anchor-hash
cost if it breaches the 350 ms SLO.

## Scope

- `bench/bench_cli.py`: `--stale` seeds fresh 10 KB anchors on the `oauth` matches
  (10 % of records) shared across 8 files and measures `search --limit 5 --stale`
  end-to-end and in-process. The stale p95 counts toward the 350 ms SLO; the JSON/text
  output includes `search_stale` and `internal_search_stale` only with `--stale`.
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

- `python bench/bench_cli.py --stale --reps 20 --json` at 10k: stale e2e p50
  803.3 / p95 876.4 ms, stale internal p50 101.1 / p95 111.6 ms; normal search e2e
  p95 797.6 ms, internal p95 10.4 ms. Startup floor on this machine: `python -c pass`
  p50 152.8 ms (min 136.9; baseline 72 ms), `python -m cairn_mem.cli --help` p50
  487.2 ms, so every e2e SLO fails here from the environment (same as S15).
- Serial vs prewarm, in process, 10k with 1,000 anchors over 8 files, 10 reps:
  serial p50 407.9 ms (min 316.0) → prewarm p50 80.4 ms (min 62.6), 5.1x.
- Full gate: 900 passed, 11 skipped, 4 xfailed; coverage 94.83 %; `ruff check src
  tests bench` clean; `mypy src` clean; `git diff --check` clean.
