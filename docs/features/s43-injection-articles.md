# S43: injection detector articles and singular

## Goal

Reject the common prompt-injection phrasings that slipped past `INJECTION_PATTERNS`:
English commands with an article (`ignore the previous instructions`) and Spanish
singular forms (`ignora la instrucción previa`), keeping legitimate prose accepted.

## Scope

- `src/cairn_mem/store.py`: allow the optional article `the` in the English
  `ignore ... previous|prior|above` pattern; match singular and plural Spanish
  nouns (`instrucción/indicación/regla`) with agreeing articles and adjectives.
- `tests/test_s20.py`: red cases for the new variants plus prose that must stay
  accepted.
- No changes to `reject_secrets` flow, error messages, L0 header or schema.

## Acceptance criteria

1. New variants fail before the change and pass after.
2. Existing `tests/test_secrets_corpus.py` stays green (39 passed, 4 xfailed).
3. Repo gate green: `pytest -q`, coverage ≥ 80 %, `ruff`, `mypy`, `git diff --check`.
4. Security review (`advisor`) approves the regex change.

## Slices

Single slice: pattern fix, tests, docs.

## Evidence

- Red before fix: `pytest tests/test_s20.py -q -k injection` → 8 passed, 6 failed.
- Green after fix: `pytest tests/test_s20.py -q -k injection` → 14 passed.
- `pytest tests/test_secrets_corpus.py -q` → 39 passed, 4 xfailed.
- Full gate: `pytest -q` → 892 passed, 11 skipped, 4 xfailed; coverage 95 %;
  `ruff check src tests bench` clean; `mypy src` no issues; `git diff --check` clean.
