# S47: document structural limits

## Goal

Record the two known scaling/correctness limits of the JSONL sync path with their
reopen conditions, so nobody optimizes or rewrites them on speculation.

## Scope

- `docs/DESIGN.md`: new "Structural limits (documented, not fixed)" subsection under the
  JSONL sync section:
  - coarse `(size, mtime_ns)` fingerprint can miss a same-size external edit on
    coarse-mtime filesystems (FAT/exFAT, some network shares); reopen if a real corpus
    on such a filesystem loses updates.
  - `_remember_fingerprint` hashes the full applied prefix on every save, so `save` time
    grows O(events.jsonl size); reopen if `save` p95 at 10k or a real log approaches the
    500 ms SLO.
- `PLAN.md` §6: both risks with mitigation and reopen condition.
- `PLAN.md` §8: tick S47 with evidence link.
- `AGENTS.md`: state line through S47.
- No runtime change.

## Acceptance criteria

1. Both limits appear in `docs/DESIGN.md` and `PLAN.md` §6, each with a reopen condition.
2. No runtime, test or config file changes.
3. Repo gate green: `pytest --cov`, `ruff`, `mypy`, `git diff --check`.

## Slices

Single docs-only slice.

## Evidence

- Full gate (2026-12-17): `pytest -q --cov=src --cov-report=term-missing` → 903 passed,
  11 skipped, 4 xfailed; coverage 94.85 %; `ruff check src tests bench` clean;
  `mypy src` no issues; `git diff --check` clean.
- Scope: `docs/DESIGN.md`, `PLAN.md`, `AGENTS.md` and this feature file only; no runtime
  or test changes.
