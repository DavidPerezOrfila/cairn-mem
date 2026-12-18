# S54: close the AWS/base64 secret gap

## Goal

Reject `AWS_SECRET_ACCESS_KEY` assignments (in any case and with `_` or `-` separators)
and unpadded 40-char base64 values such as an AWS secret access key, without rejecting
hex commit hashes or ordinary prose.

## Scope

- `src/cairn_mem/store.py`: `_KEY_EXPLICIT` accepts `(?:aws[-_]?)?secret[-_]?access[-_]?key`
  as a named key (any non-excluded value). `SECRET_PATTERNS` gains an unpadded 40-char
  base64 pattern that requires upper+lower and a digit or `+`/`/` between token
  boundaries.
- `tests/test_secrets_corpus.py`: two new `MUST_REJECT` cases (the canonical AWS example
  key assignment and a standalone 40-char mixed base64 value); `MUST_ACCEPT` and
  `KNOWN_GAPS` unchanged.

## Acceptance criteria

1. `AWS_SECRET_ACCESS_KEY=wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY` is rejected.
2. A standalone unpadded 40-char base64 value is rejected.
3. A 40-char hex hash stays in `KNOWN_GAPS` (no new rejection, no new `xfail`).
4. Repo gate green: `pytest -q`, `ruff`, `mypy`, `git diff --check`.

## Slices

Single slice: secret patterns, corpus, docs.

## Evidence

- Red before fix: `pytest tests/test_secrets_corpus.py -q` → 2 failed (both new cases),
  39 passed, 4 xfailed.
- Green after fix: `pytest tests/test_secrets_corpus.py -q` → 41 passed, 4 xfailed;
  `tests/test_s20.py` and `tests/test_s40.py` stay green.
- Full gate: `pytest -q` → 908 passed, 11 skipped, 4 xfailed; `ruff check src tests bench`
  clean; `mypy src` no issues; `git diff --check` clean.
