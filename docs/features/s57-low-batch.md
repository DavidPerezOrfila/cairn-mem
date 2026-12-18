# S57: low batch — MCP personal read, L0 replace, README extras

## Goal

Close three local-audit leftovers without changing the storage contract:
`search scope="personal"` on a missing home no longer creates `~/.cairn`, a transient
Windows lock during `write_l0` no longer prints a false failure warning, and the README
lists the real `dev` extra.

## Scope

- `src/cairn_mem/mcp.py`: `_search` opens the personal store only when
  `personal_dir().exists()` (also for an explicit `scope="personal"`), returning an
  empty result list when the home is absent.
- `src/cairn_mem/store.py`: `write_l0` retries `os.replace` up to 5 times (20 ms apart)
  on `OSError`, removing the temp file and warning only after the last failure.
- `README.md`: the `dev` extra adds pytest, pytest-cov, ruff and mypy; the Development
  block runs `mypy src`. The command table already matches the CLI parser
  (`tests/test_docs.py`).
- `tests/test_mcp.py`: read-only MCP `search scope="personal"` leaves a missing home
  absent and returns `[]`.
- `tests/test_store.py`: a transient `os.replace` failure is retried with no stderr
  warning; the existing always-failing case still warns.
- `tests/test_s40.py`: the 10-process missing-DB first-run test asserts no
  `could not update MEMORY.md` warning on stderr.

## Acceptance criteria

1. Read-only MCP `search scope="personal"` on a missing home returns `[]` and the home
   stays absent.
2. A concurrent first run (`test_s40`) prints no L0 replace warning; a real persistent
   replace failure still warns once.
3. README dev extras mention pytest-cov and mypy; the command table stays pinned to the
   parser.
4. Repo gate green: `pytest -q --cov`, `ruff`, `mypy`, `git diff --check`.

## Slices

Single slice: MCP guard, L0 retry, README, tests.

## Evidence

- Red before fix: focused new tests failed (2 failed):
  `test_read_only_search_personal_does_not_create_missing_home` (home created) and
  `test_l0_replace_retries_a_transient_lock` (`len(calls) == 1`, warning printed).
- Green after fix: `pytest tests/test_mcp.py tests/test_store.py -q` → 246 passed;
  `pytest tests/test_s40.py -q` → 1 passed; `pytest tests/test_docs.py tests/test_setup.py -q`
  → 42 passed, 10 skipped.
- Full gate (2026-12-18): `pytest -q --cov=src --cov-report=term-missing` → 910 passed,
  11 skipped, 4 xfailed; coverage 94.91 %; `ruff check src tests bench` clean;
  `mypy src` no issues; `git diff --check` clean.
