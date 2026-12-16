# S46: doctor reports every failure, not only the first

## Goal

A corrupt `events.jsonl` or a file with several stored secrets should show the whole
picture in one `doctor` run: total count and the first few locations, not just the first
bad line.

## Scope

- `src/cairn_mem/doctor.py`: `_events` collects every invalid event line (torn tail still
  tolerated) and every secret hit; `_sessions` collects session secret hits instead of
  returning on the first. `run` appends one `fail`/`secrets` across both files with the
  total count and the first 3 locations plus `...` when there are more. The `events`
  failure reports the count and first 3 invalid-line errors. Exit code stays 1 on any
  `fail`; `warn` keeps it 0.
- `tests/test_doctor.py`: every invalid event line counted and truncated to 3, secret hits
  from `events.jsonl` and `sessions.jsonl` merged into one check, > 3 secret hits truncated.
- No changes to `sessions.py`, `parse_event` or the text/JSON output format.

## Acceptance criteria

1. Four invalid event lines produce one `fail  events` with the count 4 and lines 1-3.
2. Secret hits in both JSONLs produce exactly one `fail  secrets` with the total count.
3. More than three hits keep the count and show the first 3 locations plus `...`.
4. Repo gate green: `pytest --cov`, `ruff`, `mypy`, `git diff --check`.
5. Security review (`advisor`) approves the change.

## Slices

Single slice: doctor accumulation, tests, docs.

## Evidence

- Red before fix: `pytest tests/test_doctor.py -q` → 3 failed, 24 passed.
- Green after fix: `pytest tests/test_doctor.py -q` → 27 passed.
- Full gate: `pytest -q --cov=src --cov-report=term` → 903 passed,
  11 skipped, 4 xfailed; coverage 94.85 %; `ruff check src tests bench` clean;
  `mypy src` no issues; `git diff --check` clean.
- Security review (`advisor`): APPROVE. One non-blocking observation verified before
  merge: every `reject_secrets` error message (`store.py:279-289`) is generic and never
  embeds the rejected text, so aggregated locations cannot leak a secret value. Output is
  bounded to 3 items per check and `parse_event` errors never echo the raw line.
