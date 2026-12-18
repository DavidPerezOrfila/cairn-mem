# S56: keep pins monotonic

## Goal

A `pin`/`unpin` on a memory whose `ts` is in the future (for example an imported event)
must not be lost when `rebuild()` re-sorts `events.jsonl` by `(ts, line)`.

## Scope

- `src/cairn_mem/store.py`: `Store._set_pin` stamps its `save`-shaped event with
  `min(max(time.time_ns(), int(memory["ts"]) + 1), MAX_TS)`, the same rule `archive`
  already uses. No future-`ts` rejection was added: clock skew stays documented and a
  `doctor` warning.
- `tests/test_store.py`: `test_pin_survives_rebuild_with_future_save` pins a memory saved
  with `ts = 9_999_999_999_999_999_999`, rebuilds and asserts `pinned == 1`.

## Acceptance criteria

1. The R3 repro (`pin(a); rebuild(); get(a)["pinned"] == 1`) passes.
2. The pin event still travels as a `save` event with the same id (no new `op`).
3. Repo gate green: `pytest -q`, `ruff`, `mypy`, `git diff --check`.

## Slices

Single slice: `_set_pin` timestamp, test, docs.

## Evidence

- Red before fix: `pytest tests/test_store.py -q -k future_save` → 1 failed
  (`assert 0 == 1`), 1 passed.
- Green after fix: same command → 2 passed.
- Full gate: `pytest -q` → 908 passed, 11 skipped, 4 xfailed in 175.43 s; `ruff check src
  tests bench` clean; `mypy src` no issues; `git diff --check` clean.
