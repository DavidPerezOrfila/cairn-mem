# Coverage gate

## Goal

Keep statement coverage of `src/` at or above 80 % in every CI matrix cell,
without excluding shipped assets or removing existing tests.

## Scope

- Add direct tests for the Claude Code Stop hook, the least-covered critical path.
- Keep the existing subprocess integration tests for the installed hook.
- Configure one coverage threshold in `pyproject.toml` and enable coverage in CI.

## Acceptance criteria

- [x] Baseline measured: 535 passed, 11 skipped, 4 xfailed; 86 % coverage.
- [x] Critical hook paths covered: command parsing, project/personal saves, failed
      tool results, transcript offsets, per-session baselines, symlink defenses and
      one-nudge-per-session behavior.
- [x] No source file omitted and no existing test removed or weakened.
- [x] Full suite passes locally with the exact CI command and `fail_under = 80`.
- [x] CI applies the same coverage command and threshold in all six matrix cells.
- [x] Coverage and final test counts recorded in `docs/BENCHMARKS.md`.

## Slices

1. Measure baseline and identify uncovered critical paths.
2. Add direct hook tests and verify them alongside the subprocess tests.
3. Enable the CI coverage gate, update project state and run all quality gates.

## Evidence

- Baseline: `python -m pytest --cov=src --cov-report=term-missing -q` →
  535 passed, 11 skipped, 4 xfailed; 2,244 statements, 309 missed, 86 %.
- Focused hook tests: `python -m pytest tests/test_claude_hook.py -q` →
  82 passed, no skips.
- Focused hook coverage: 228 statements, 4 missed, 98 %.
- Hook plus existing subprocess tests: 145 passed, 1 existing host skip.
- Full suite with the CI command: 617 passed, 11 skipped, 4 xfailed;
  2,244 statements, 109 missed, 95.14 %; `fail_under = 80` reached.
- Negative control: `coverage report --fail-under=96` exits 1.
- `ruff check src tests bench` and `mypy src` pass.
- Remote GitHub Actions not run: this branch has not been pushed.
