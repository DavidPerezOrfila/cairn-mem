# S44: doctor diagnoses missing Claude Code hook targets

## Goal

Warn before a Claude Code session silently loses the installed `Stop`/`SessionStart`
hook because `.claude/settings.json` points to a missing interpreter command or a missing
`.claude/hooks/cairn_stop.py` script, and name the remediation.

## Scope

- `src/cairn_mem/doctor.py`: new `hook` check. When the repo has
  `.claude/settings.json`, walk its configured hook entries that reference
  `cairn_stop.py` and verify the `command` target (absolute/relative path or `PATH`
  lookup, never executed) and the script path exist. Emit `warn` with unique missing
  targets and `cairn setup claude-code` as remediation; keep exit 0. Missing settings or
  unrelated hooks are `ok`; invalid settings JSON or a symlinked/escaping path warn
  without crashing. Non-printable characters in configured paths are escaped and
  long paths truncated before printing. Personal scope skips the repo check.
- `src/cairn_mem/cli.py`: pass `personal=ns.personal` to `doctor.run`.
- `tests/test_doctor.py`: present targets ok, missing command, missing script, both
  missing, unrelated hooks ignored, invalid settings JSON warn, JSON check list includes
  `hook`.
- No changes to `setup.py` or the `sys.executable` interpreter pin, and no execution of
  configured commands.

## Acceptance criteria

1. Missing command and/or script produce `warn  hook` with the missing path and
   `cairn setup claude-code`; exit code stays 0.
2. Present targets, no settings file and unrelated user hooks stay `ok`.
3. Invalid JSON in `.claude/settings.json` warns with remediation instead of crashing.
4. Repo gate green: `pytest -q`, coverage ≥ 80 %, `ruff`, `mypy`, `git diff --check`.
5. Security review (`advisor`) approves the change.

## Slices

Single slice: doctor check, tests, docs.

## Evidence

- Red before fix: `pytest tests/test_doctor.py -q` → 7 failed, 17 passed.
- Green after fix: `pytest tests/test_doctor.py -q` → 24 passed.
- Full gate: `pytest --cov=src --cov-report=term-missing -q` → 898 passed,
  11 skipped, 4 xfailed; coverage 94.83 %; `ruff check src tests bench` clean;
  `mypy src` no issues; `git diff --check` clean.
- Security review (`advisor`): APPROVE. No execution, no file reads from configured paths
  beyond the `safe_path`-guarded `.claude/settings.json`, no path traversal (symlinks and
  `..` rejected), malformed JSON and adversarial hook shapes warn without crashing,
  non-printable path characters escaped and long paths truncated, missing targets keep
  exit 0. Residual accepted risk: existence oracle for arbitrary configured paths in
  the local output.
