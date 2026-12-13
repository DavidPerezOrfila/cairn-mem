# F9: concurrent rebuild of a root without `cairn.db`

## Goal

Prove that several processes opening the same store at once, with `events.jsonl` present
and no derived database, converge on one index instead of racing it.

## Scope

- In: the multi-process stress test and the documentation of the guarantee.
- Out: a rebuild lock or an atomic temp-db swap. They are only justified if the race
  reproduces; a surplus rebuild is cheap and the fingerprint makes it self-healing.

## Acceptance criteria

- 10 child processes open a root that has 200 events and no `cairn.db`, each saves one
  memory and searches the preloaded ones.
- Every child exits 0; the final index holds 200 + 10 rows, all ids unique, and
  `PRAGMA user_version` is current.
- Non-flaky: the test repeats green locally before it ships and runs on the CI matrix.

## Slices

1. `tests/test_s40.py`: the stress test, modeled on the 8-process append test.
2. `docs/DESIGN.md`: concurrent rebuilds are allowed, serialized by SQLite, and a lost
   race only costs a surplus rebuild.

## Evidence

- Windows 11, Python 3.14.10, `python -m pytest tests/test_s40.py -q`: 7 consecutive runs
  green, 1.56-3.59 s each.
- Manual probe before writing the test, same shape, 20 workers × 5 rounds: 0 failures,
  320 rows every round (300 preloaded + 20 saves).
- CLI variant, 20 concurrent `cairn search` processes on a root without `cairn.db`:
  20/20 exit 0.
- The audit's F9 was marked "not reproduced"; this test is the evidence that keeps it that
  way, and the 3 OS × 2 Pythons gate is covered by `.github/workflows/ci.yml`.
