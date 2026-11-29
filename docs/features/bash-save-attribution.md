# Bash save-attribution hardening

## Goal

Close the known Claude Code hook limitation where Bash scope attribution could
misclassify personal saves, saves after `cd`, or commands whose real shell
semantics differ from the transcript tokenization.

## Scope

- Normalize comments, `>&`/`&>` redirections, `|&`, line continuations, escaped option
  text, and simple subshell/brace groups.
- Recognize `bash -c`/`sh -c` option forms, including `.exe`, `--rcfile`, and `-s`,
  without executing transcript commands.
- Keep a tri-state result: project save, non-project save, or ambiguous.
- Model `builtin`, `command`, literal `eval`, persistent versus command-local
  `CAIRN_DIR`, `+=`, `declare`/`typeset`, `printf -v` (attached targets and namerefs),
  export removal, `readonly`, save-bearing substitutions, unconditional `exit`,
  `pushd`/`popd`, and `errexit` state without executing transcript commands.
- Propagate literal `eval` state through AND/OR lists and command-local overrides,
  accept `eval --` and `command -p eval`, and bound recursive evaluation.
- Treat adjacent quote fragments, unquoted brace/glob expansion, plausible save
  substitutions, arithmetic, shell control structures, and conditional `&&`/`||` saves
  as ambiguous.
- Treat any project save after a prior `cd` as ambiguous and use the existing
  project-event delta instead of guessing a working directory.

## Acceptance criteria

- [ ] Quoted `--personal` and `--pers` never satisfy a project session.
- [x] Comments and redirections do not flip the detected save scope.
- [x] `CAIRN_DIR` targets `<repo>/.cairn`; conditional, subshell, pipeline, and
  background assignments do not leak persistent scope.
- [ ] Expansions, nested shells, subshells, and conditional saves are attributed
  conservatively instead of producing a false project save.
- [x] Saves after `cd` do not count as direct project attribution.
- [x] A project event still suppresses the nudge through the fallback.
- [x] Without a project event, an ambiguous save still nudges.
- [x] Malformed shell quoting is ambiguous, not a false negative.
- [x] Runnable suite, coverage gate, lint, and types pass.
- [x] Final independent review has no HIGH findings.
- [x] Security verification has no open false project-attribution findings.
- [x] Wheel/sdist byte parity is reverified for the final source.

## Evidence

- RED: the focused Bash parser test had 10 intended failures before the first fix,
  5 before the control-flow fix, 12 before the tokenizer/group fix, 6 before the
  arithmetic/control/substitution fix, 11 review regressions before the quote,
  expansion, control-flow, and nested-`errexit` fix, 14 before the shell-semantics
  fix, 4 before the final state-reset correction, 11 before the `CAIRN_DIR`
  data-directory and scope-isolation fix, 12 before the compound/negated/`lastpipe`
  fix, 8 before the nested-pipeline/asynchronous-list fix, and 1 before the final
  command-local/`lastpipe` uncertainty merge.
- Step 2 review regressions: 12 intended RED failures before the first corrections;
  the expanded security set had 17 intended RED failures (296 passed), followed by
  6 temporary-attribute failures, 1 eval-scope-restoration failure, and a final set of
  14 failures (316 passed). Bash probes confirmed that `readonly +x CAIRN_DIR=` fails
  but still applies the empty assignment, and that clean-shell declarations and
  `printf -v` create unexported variables; three incorrect `printf -v` expectations
  were corrected. The initial exported-environment test also encoded a wrong empty
  assignment expectation, so it is not counted as valid RED evidence. Bare array
  conversion then produced 2 intended RED failures (41 passed).
- Focused Claude Code hook suite: 333 passed.
- Full suite: 890 passed, 11 skipped, 4 xfailed, 0 failed; 2,930 statements, 154 missed,
  95 %; the hook is 95 % (872 statements, 47 missed). `fail_under = 80` reached.
- `ruff check src tests bench`, `mypy src`, and `git diff --check` pass.
- The coverage run completed without test failures; existing store tests emit
  `ResourceWarning`s for unclosed SQLite connections.
- Step 3 RED/GREEN: tests for `uv --directory`/`uv run --directory`/`UV_WORKING_DIR`
  directory scoping and for nested `errexit`/`pipefail`/invalid `set` reachability were
  written first and failed before each fix (parametrized cases in
  `tests/test_claude_hook.py`); GREEN at the first full run and on every re-run.
- Step 1 and step 2 final independent code and security reviews: **APPROVE**, no
  in-scope HIGH/CRITICAL finding. Step 3 is implemented and green; the tri-state
  contract is preserved and no transcript command is executed. Its review travels with
  the PR.
- Focused Claude Code hook suite: 407 passed.
- Full suite: 972 passed, 11 skipped, 4 xfailed, 0 failed (987 total); TOTAL
  3,214 statements, 198 missed, 94 % coverage; the hook is 92 % (1,150 statements,
  91 missed). `fail_under = 80` reached.
- `ruff check src tests bench`, `mypy src`, and `git diff --check` pass.
- `python bench/bench_cli.py --reps 20 --json` exits 1 on both `HEAD` and step 2.
  `HEAD` search/save p95 is 373.9/459.8 ms at 1k and 341.6/412.6 ms at 10k; step 2 is
  305.6/558.7 ms and 291.2/271.5 ms. The step-2 1k save exceeds the 500 ms SLO. This
  benchmark does not exercise the changed hook asset, so the difference is not
  attributed to this slice and no unrelated tuning is included.
- Fresh wheel and sdist builds in a temporary output directory match the source hook
  byte-for-byte: `sha256 8c7c9cf8b5053403859ca6dc749a618b29d03166803e28fbf202bd1d3bc3ed3e` for
  the source hook, the wheel (`cairn_mem/assets/stop/claude_code.py`) and the sdist
  (`cairn_mem-0.18.0/src/cairn_mem/assets/stop/claude_code.py`); the source has 0 CR bytes.
