# Bash attribution S3 and 0.19.0 release plan

Plan Summary:
- Goal: Integrate current `main`, finish Bash save-attribution S3, merge the reviewed branch with green CI, and publish `cairn-mem 0.19.0` through Trusted Publishing.
- Assumptions: The user authorized commit, push, PR, merge, CI monitoring, tagging, and PyPI publication. `commit_mode=auto`. The next release is `0.19.0` because `main` already contains the new Pi harness. S32 and Pi are already merged on `main`; the pre-existing masked-save-exit-status HIGH is outside this goal.
- Risks: Integrating `main` conflicts in `AGENTS.md`, `PLAN.md`, `docs/DECISIONS.md`, and `src/cairn_mem/assets/stop/claude_code.py`. A false project attribution can suppress another session's nudge. PyPI publication depends on the existing OIDC pending publisher; no repository secrets or PyPI tokens are available.

Prerequisite P0 (inside S1, not a standalone behavior slice):
1. Fetch `origin/main` (`f27f3b8`) and rebase the clean local branch onto it. The branch has no remote, so this rewrites only local S1/S2 hashes and needs no force push.
2. Resolve the four known conflicts by preserving both `main`'s S32 session attribution/Pi behavior and the reviewed Bash parser changes.
3. Re-run the focused hook suite, full suite, ruff, mypy, and diff checks before adding S3 behavior. Stop if integration changes behavior or any gate fails twice.

Slice S1:
- Behavior: On current `main`, Bash attribution handles `uv run --directory` and nested `errexit` reachability conservatively, without executing transcript commands or losing S32/Pi behavior.
- Includes:
  - RED tests for `uv --directory DIR run ...`, `uv run --directory DIR ...`, `uv run --directory=DIR ...`, `--`, `UV_WORKING_DIR`, expanded/unknown targets, nested `bash -c`/`sh -c`, and proof that a child directory change does not leak after `;`, `&&`, `||`, pipelines, or background commands.
  - RED tests for nested `set -e`/`set +e` in subshells and brace groups, AND/OR suppression, pipelines with and without `pipefail`, invalid `set`, literal `eval`, and unreachable saves. Unknown reachability remains `None`.
  - Minimal parser/state changes in `src/cairn_mem/assets/stop/claude_code.py`; no shell execution and no new dependency.
  - GREEN evidence from `python -m pytest tests/test_claude_hook.py -q`, then `python -m pytest -q`, `python -m pytest --cov=src --cov-report=term-missing -q`, `ruff check src tests bench`, `mypy src`, and `git diff --check`. If RTK filters pytest output, retain JUnit XML and `python -m coverage report -m` as evidence.
  - Update `AGENTS.md`, `PLAN.md`, `docs/DECISIONS.md`, and `docs/features/bash-save-attribution.md` with actual counts, evidence, remaining limits, and the integrated `main` state.
  - Self-review plus independent read-only Python/correctness and security reviews. No open in-scope HIGH/CRITICAL finding is allowed.
  - One local commit: `fix(hook): [S3] handle uv directory and nested errexit semantics`.
- Out-of-scope/Cleanup:
  - S32/Pi implementation, the masked-save-exit-status HIGH, speculative shell emulation, and benchmark tuning unrelated to the hook.
  - Stop after two failed gate/review attempts; do not relax tests or thresholds.

Slice S2:
- Behavior: Users can install `cairn-mem 0.19.0` from PyPI with the Pi harness, S32, and Bash attribution fixes, and the repository records the published release accurately.
- Includes:
  - Branch `release/0.19.0` from updated `main`; bump version in all authoritative package files and update changelog/release notes, `AGENTS.md`, and `PLAN.md`.
  - Full tests/coverage/ruff/mypy/diff gates; fresh wheel/sdist build in a new temporary output directory; source/wheel/sdist/installed-hook hash parity; isolated wheel install and CLI smoke.
  - Independent release/code review before commit. Commit: `docs(release): [S4] prepare 0.19.0`.
  - Push, PR, watch all six CI jobs for the PR head, merge only after green, then watch CI on `main`.
  - Create annotated tag `v0.19.0` with message `Release 0.19.0`, push it, and watch the `publish` workflow to completion.
  - Verify PyPI by installing `cairn-mem==0.19.0` into a fresh isolated environment and checking `cairn --version` plus a minimal CLI smoke. Record the publish run ID and artifact hashes.
  - Merge a small post-publication docs PR that marks 0.19.0 published and records real evidence; watch its CI.
- Out-of-scope/Cleanup:
  - No direct push to `main`, no force push, no `--no-verify`, no PyPI token, no tag deletion/reuse, and no unrelated release features.
  - If CI, review, build, hash parity, publish, or PyPI verification fails, stop before the next outward step. Do not merge or retag to bypass a failure.

Recommended Next Slice:
- Slice ID: S1
- Why now: It is the remaining user-visible correctness fix and the merge blocker; S2 depends on its reviewed, green merge.
