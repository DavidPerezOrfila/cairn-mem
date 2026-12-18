# S55: unify the stale marker

## Goal

The L0 and `cairn search` must print the same stale marker (`⚠ review`), matching the
README and the agent snippet, so an agent reacts to a marker the L0 actually emits.

## Scope

- `src/cairn_mem/render.py`: `STALE_MARK = " ⚠ review"` (was `" ⚠ stale"`).
- `src/cairn_mem/cli.py`: `_cmd_search` builds the stale suffix from `render.STALE_MARK`
  (`t(STALE_MARK, " ⚠ revisar")` keeps the Spanish label).
- `tests/test_render.py`: new test renders a stale L0 and runs `cairn search` on the same
  anchor, asserting `render.STALE_MARK` appears in both and contains `⚠ review`.
- README, `docs/AGENT_SNIPPET.md`, `docs/DESIGN.md` and `setup.py` already said `⚠ review`;
  no doc text change needed.

## Acceptance criteria

1. A stale L0 line ends with `" ⚠ review"`.
2. A stale CLI search line contains the same `render.STALE_MARK` string.
3. Repo gate green: `pytest -q`, `ruff`, `mypy`, `git diff --check`.

## Slices

Single slice: constant, CLI import, test, docs.

## Evidence

- Red before fix: `pytest tests/test_render.py -q` → 1 failed (`'⚠ review' in ' ⚠ stale'`),
  14 passed.
- Green after fix: `pytest tests/test_render.py tests/test_anchor.py tests/test_cli.py -q`
  → 73 passed.
- Grep for the canonical marker in product docs (`README.md`, `docs/AGENT_SNIPPET.md`,
  `src/cairn_mem/setup.py`, `docs/DESIGN.md`): all four say `⚠ review`.
- Full gate: `pytest -q` → 908 passed, 11 skipped, 4 xfailed in 175.43 s; `ruff check src
  tests bench` clean; `mypy src` no issues; `git diff --check` clean.
