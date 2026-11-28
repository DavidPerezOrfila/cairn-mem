# Bash save-attribution hardening

## Goal

Close the known Claude Code hook limitation where Bash scope attribution could
misclassify personal saves or saves after `cd`.

## Scope

- Normalize quoted tokens before inspecting `cairn save` options.
- Recognize argparse's unambiguous `--personal` prefixes such as `--pers`.
- Return a tri-state result: project save, non-project save, or ambiguous.
- Treat any project save after a prior `cd` as ambiguous and use the existing
  project-event delta instead of guessing a working directory.
- Keep all existing MCP and subprocess integration tests.

## Acceptance criteria

- [x] Quoted `--personal` and `--pers` never satisfy a project session.
- [x] Saves after `cd` do not count as direct project attribution.
- [x] A project event still suppresses the nudge through the fallback.
- [x] Without a project event, an ambiguous save still nudges.
- [x] Malformed shell quoting is ambiguous, not a false negative.
- [x] Full suite, coverage gate, lint and types pass.
- [x] Wheel and sdist include the updated hook byte-for-byte.

## Evidence

- Focused hook and integration tests: 174 passed, 1 existing host skip.
- Full suite: 646 passed, 11 skipped, 4 xfailed; 2,258 statements, 108 missed,
  95.22 %; `fail_under = 80` reached.
- `ruff check src tests bench` and `mypy src` pass.
- Wheel/sdist/source hook SHA-256:
  `dbc25acffe935fe71d05cf88e0c68de1f921cdc725c4a6b9e542b8a6e17eab73`.
- Offline wheel install: `cairn --version` reports 0.18.0 and the installed hook
  hash matches the source.
