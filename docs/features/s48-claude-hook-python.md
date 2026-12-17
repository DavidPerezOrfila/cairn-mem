# S48: portable Claude Code hook interpreter

## Goal

Stop `cairn setup claude-code` from committing an absolute `sys.executable` path into
`.claude/settings.json`, so a hook installed from a pipx/uv venv still runs after a
teammate pulls the repo.

## Scope

- `src/cairn_mem/setup.py`: the Claude hook command is bare `python` on Windows and
  `python3` elsewhere; an existing `cairn_stop.py` hook entry is updated in place
  (preserving extra keys such as `timeout`) instead of duplicated.
- `tests/test_setup.py`, `tests/test_ab_write.py`: update the four hook pins and add a
  replacement test for an older absolute-interpreter entry.
- `docs/DECISIONS.md`, `PLAN.md`, `AGENTS.md`: record the decision and close S48.

## Acceptance criteria

1. Fresh `setup claude-code` writes the bare interpreter name, never `sys.executable`.
2. Re-running setup on an older absolute-interpreter hook replaces it once, keeping
   unrelated hooks and extra keys.
3. Repo gate green: `pytest -q --cov`, `ruff`, `mypy`, `git diff --check`.

## Slices

Single slice: setup command, tests, docs.

## Evidence

- Red before fix: focused `pytest tests/test_setup.py tests/test_ab_write.py` failed
  the 6 hook pins (5 in `test_setup.py`, 1 in `test_ab_write.py`).
- Green after fix: focused suite 122 passed, 11 skipped.
- Full gate (2026-12-17): `pytest -q --cov=src --cov-report=term-missing` → 904 passed,
  11 skipped, 4 xfailed; coverage 94.92 %; `ruff check src tests bench` clean;
  `mypy src` no issues; `git diff --check` clean.
