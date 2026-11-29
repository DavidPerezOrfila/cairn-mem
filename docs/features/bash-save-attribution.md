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
  `CAIRN_DIR`, save-bearing substitutions, unconditional `exit`, `pushd`/`popd`, and
  `errexit` state without executing transcript commands.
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
- [ ] Final independent review has no HIGH findings.
- [ ] Security verification has no open false project-attribution findings.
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
- Focused Claude Code hook suite: 252 passed.
- Full suite: 809 passed, 11 skipped, 4 xfailed, 0 failed; 2,781 statements, 148 missed,
  94.68 %; the hook is 94 % (723 statements, 40 missed). `fail_under = 80` reached.
- `ruff check src tests bench`, `mypy src`, and `git diff --check` pass.
- The coverage run emitted 495 `ResourceWarning`s for unclosed SQLite connections in
  existing store tests; no test failed.
- Final independent code review: **APPROVE**, no in-scope HIGH/CRITICAL finding.
- Final independent security review: **APPROVE**, no in-scope false project-attribution
  finding remains. Three deferred HIGH cases remain (`+=`, plain `declare`, and
  `printf -v` mutations; literal `eval`; and `uv run --directory`), plus one MEDIUM in
  nested `-e` reachability for subshell option isolation, `pipefail`, and invalid `set`.
  A separate masked-save-exit-status HIGH is pre-existing in `HEAD` and outside this slice.
- `python bench/bench_cli.py --reps 20` failed the existing search/save SLOs at 1k and
  10k rows. No before/after baseline was collected, so the cause is not attributed.
- Fresh wheel and sdist builds match the source hook byte-for-byte:
  `sha256 c5006859c4ad43ad0393e2b74b1b4d022052df91505c87199efde9f34734a78e`;
  the source has 0 CR bytes. An isolated wheel install reports `cairn 0.18.0`.
  No push was made.
