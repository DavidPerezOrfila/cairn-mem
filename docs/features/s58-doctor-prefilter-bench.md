# S58: bound `doctor` with a prefilter and bench

## Goal

Keep `cairn doctor` fast and flat-memory as `events.jsonl` grows, and pin that
behaviour with a bench and a budget.

## Scope

- `src/cairn_mem/store.py`:
  - `_might_have_secret` cheap prefilter before the 19 `SECRET_PATTERNS` regexes:
    separators `:=@~-`, any uppercase character, underscore token prefixes
    (`ghp_`, `github_pat_`, `sk_live_`, `sk_test_`, ...), or `bearer`.
  - `Store.anchor_rows()` streams active `anchor_path`/`anchor_hash` rows from SQL
    instead of `dump()` materializing every `mem` row.
  - `_control_char` skips `unicodedata.category` for ASCII (was calling it for
    every character).
- `src/cairn_mem/doctor.py`:
  - `_events` streams `events.jsonl` in 1 MiB chunks (`EVENT_CHUNK_BYTES`) with the
    same torn-tail and UTF-8 tolerance as `decode_jsonl`, keeping line numbering.
  - `_Hits` counts every failure and stores only `MAX_DETAIL_ITEMS` samples;
    `_locations` appends `...` from the total.
  - `_anchors` iterates `store.anchor_rows()`.
- `bench/bench_doctor.py`: seeds synthetic events with every scanned field, times
  `doctor.run` and records the `tracemalloc` peak; budget 2000 ms per 10k events
  (linear in `--events`), exit 1 on failure in text and `--json` paths.
- `src/cairn_mem/doctor.py` (`run`) closes its `Store` and `_db`/`_sqlite` close
  their SQLite connections via `closing`, so the bench temp dir is removable on
  Windows.
- `tests/test_doctor.py`: secret detected in title, body, why, source, topic_key,
  keywords and anchor_path; events read in bounded chunks.
- `tests/test_secrets_corpus.py`: every `MUST_REJECT` case passes the prefilter.
- `tests/test_bench_hygiene.py`: `bench_doctor` exits 1 when the budget fails and
  cleans its temp dir.

## Acceptance criteria

1. `doctor` reports a secret in all seven save fields.
2. `_might_have_secret` returns true for every corpus `MUST_REJECT` case.
3. `bench/bench_doctor.py --events 10000` passes the budget.
4. Before/after at 10k and 300k events (time and peak memory) recorded in
   `docs/BENCHMARKS.md`.
5. Repo gate green: `pytest -q --cov`, `ruff`, `mypy`, `git diff --check`.

## Evidence

- Bench (`python bench/bench_doctor.py --events 10000 --json`):
  10k 4,769.8 ms / 12.64 MiB → 1,188.6 ms / 4.25 MiB;
  300k 274,986.8 ms / 369.11 MiB → 39,317.2 ms / 4.25 MiB.
- Focused: `pytest tests/test_doctor.py tests/test_secrets_corpus.py -q` → 99
  passed, 4 xfailed; with `tests/test_store.py` → 297 passed, 4 xfailed.
- Full gate (2026-12-18): `pytest -q --cov=src --cov-report=term-missing` → 942
  passed, 11 skipped, 4 xfailed; `ruff check src tests bench` clean; `mypy src`
  no issues; `git diff --check` clean.
