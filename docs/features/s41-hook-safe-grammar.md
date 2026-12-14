# S41 / H10: safe Bash grammar for the Claude Code hook

## Goal

Replace the Claude Code hook's Bash shell-semantics parser with a small safe command
grammar that attributes direct `cairn save` commands and returns ambiguous (`None`) for
everything else, so the existing project-event delta decides. Validate parity with the
installed hook in `bench/ab_write.py` (round 7).

## Scope

- Keep the tokenizer, `_personal_option`, `_cairn_dir_override`, `_saving_substitution`,
  transcript handling, session state and `main()` unchanged in behaviour.
- Remove the `_BashState` / `_Loop` / `_Command` state machine, scope mutation, shell
  control-flow, nested-shell, `uv`/`pipx`, `eval`, errexit and group machinery.
- Safe grammar: split on `;` and newline; reject pipelines, `&&`, `||`, `&`, subshells
  and groups as ambiguous; strip `builtin`/`command` prefixes; treat shell builtins,
  control words, expansions, nested shells and quoted-value ambiguity as ambiguous;
  classify direct cairn commands with the existing personal/CAIRN_DIR rules.
- Update the snapshot fixture (version 2: tokens + saved, no state), structure tests and
  the Bash-attribution docs. Record the measurement in `docs/AB_RESULTS.md`.

## Acceptance criteria

- [x] `_bash_save` still returns `True` for direct project saves, `False` for definite
      personal saves and non-cairn commands, and `None` for ambiguous shell constructs.
- [x] No parser unit exceeds the structure ceiling (60 branches / 160 lines).
- [x] `pytest -q`, `ruff check src tests bench`, `mypy src`, coverage ≥ 80 %,
      `git diff --check` and `python bench/hook_snapshot.py --check` pass.
- [x] `bench/ab_write.py` round 7 passes criteria 1-6 at n = 60 per arm.
- [x] Read-only Opus review of the safe-grammar core (post-merge, 2026-12-15):
      APPROVE, HIGH: NONE, MEDIUM: NONE.

## Slices

1. Feature doc, protocol round 7, new grammar + unit tests and snapshot update.
2. Gates and round 7 measurement.
3. Docs (`AGENTS.md`, `DECISIONS.md`, `CHANGELOG.md`, `PLAN.md` §8) and commit.

## Evidence

- Focused hook suite: 224 passed. Full suite: 878 passed, 11 skipped, 4 xfailed.
- Read-only Opus review of `_saving_substitution`, `_split_commands`,
  `_strip_command_prefixes`, `_cairn_save_segment`, `_segment_save`, `_bash_save` and
  `_project_tool_save` on the final code: APPROVE, HIGH: NONE, MEDIUM: NONE (2026-12-15).
- Coverage: 2699 statements, 129 missed, 95.22 %; hook 575 statements, 19 missed,
  97 %. `ruff check src tests bench`, `mypy src`, `git diff --check`,
  `python bench/hook_snapshot.py --check` (149 cases) pass.
- Round 7 (Claude Code 2.1.346, `--model claude-sonnet-5-5`, n = 60 per arm):
  `empty` 27/60 (Wilson 0.331-0.575), 276,130 tokens, 10.3 turns, 0 nudged;
  `stop` 60/60 (0.940-1.000), 325,587 tokens, 11.8 turns, 28 nudged. All six criteria
  pass: 1.18x tokens, 60/60 stop winners about the timezone change, 28 sessions nudged
  exactly once and saved after, 120/120 `exit == 0`. Numbers in `docs/AB_RESULTS.md`.
- Wheel and sdist asset byte parity for the final asset at 24078 bytes, sha256
  `255fb040a01a9f31e9a40ffb2fe4b32667af0209e20d6687b80d6d51911a417f` (LF, 0 CR).
