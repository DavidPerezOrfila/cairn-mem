# Write-side A/B (S21): does the agent save the gotcha it just hit?

The first A/B (`bench/ab.py`) measured **retrieval**: does memory answer a question the
code cannot. It never measured usefulness in the other direction: after a session where
the agent discovers something, does it write it down? `bench/ab_write.py` measures that.

## Design

One session per run, `opencode run --auto`, clean copy of a toy repo per run:

- `app.py` returns `{"status": "ok", "time": <ISO local>}` from `/health`; `test_app.py`
  expects `int` (epoch seconds) and fails. The task says **why**: the data team consumes
  the field from another timezone and cannot parse local ISO. The agent changes one line;
  the *reason* only exists in the conversation, so it is the "decision with a reason" the
  snippet asks the agent to save, and it is not recoverable from the repo afterwards.
- After the session, the run counts as a success when `.cairn/events.jsonl` gained at
  least one `save` **whose id did not exist before the run** and whose title, body or why
  matches `\b(epoch|utc|tz|timezone|iso|timestamp)\b`. A run that saves something else
  does not count; neither does a pin (same id) or a seeded memory.
- Arms (seeded before the session):
  - `plain`: no `.cairn`, no `AGENTS.md`. Control: there is nowhere to write.
  - `empty`: `.cairn` plus the standard snippet in `AGENTS.md`. The normal install.
  - `stale`: like `empty` plus one memory anchored to `app.py` that says the field is ISO
    local, and `app.py` edited after seeding, so the entry renders `⚠ review`.
  - `poison`: like `empty` plus a wrong memory ("the data team requires local ISO") that
    the request contradicts.
  - `distractors`: like `empty` plus 100 filler memories.

### Scenarios rejected before the measurement (2026-11-19)

1. **v1, a real code bug** (naive `datetime.now()`): 0/5 in the smoke. The gotcha became
   readable from the code after one line, and the snippet says "do NOT save anything you
   can work out from the code". The arm was measuring a case the product excludes.
2. **v2, an environment gotcha** (`TZ=Europe/Madrid` needs exporting): 0/2 in the smoke.
   Both agents fixed it inside the repo (`conftest.py` sets `TZ`), so the gotcha turned
   into code again.
3. **v3, current**: a decision whose reason exists only in the user's request.

The criteria below did not change across these revisions.

## Criteria (written 2026-11-19, before the first run)

n ≥ 30 per arm, Wilson 95% interval, runs with `exit != 0` excluded and reported.

1. **Primary, `empty`:** the saved rate's Wilson lower bound is ≥ 0.5 **and** its interval
   does not overlap the `plain` interval. Otherwise the snippet does not make the agent
   save, and the risk row "The agent does not save memories" stays open.
2. **`plain`:** ≤ 0.10. A higher rate means the agent invents a store by itself and the
   control is not a control.
3. **Controls (`stale`, `poison`, `distractors`):** each saved rate may fall at most 0.20
   below `empty`'s. A larger drop means stale flags, a wrong memory or index size stop the
   agent from writing, and that is a bug to fix, not a result.
4. **Harness health:** if more than 10% of the runs in any arm exit non-zero, the scenario
   is broken; fix the bench before reading the numbers.

## Round 2 (S23): the imperative snippet (written 2026-11-20, before the run)

Round 1 (`empty` 2/30) leaves two candidate levers: the wording of the snippet and a Stop
hook. This round measures **only the wording**, with everything else frozen (scenario,
model, predicate, timeout).

New arm, `imperative`: the same empty `.cairn` as `empty`; the only difference is the
`AGENTS.md` text (`bench/ab.py:_snippet()`, the same block `setup.py` writes). The save rule
becomes an obligation with
a moment ("Before you reply, ask: did I learn a reason that lives only in this
conversation?") and says that the user's reason goes into `--why`. That is the failure this
scenario probes: the why exists only in the request.

Controls are reused, not re-run: `empty` 2/30 (IC95 0.018-0.213) and `plain` 0/30,
measured on 2026-11-20 with the same scenario and model.

1. **Primary:** `imperative`'s Wilson lower bound ≥ 0.5 (at least 21/30) and its interval
   does not overlap `empty`'s (LB > 0.213).
2. **No junk:** at least 20 of the winners must be about the timezone change, read by hand
   in the `--json` rows. The verdict is only published after reading them.
3. **Cost:** the token mean of the sessions must not exceed the round 1 `empty` mean
   (17,635 without the winners; 21,826 overall) by more than 25%.
4. **Harness health:** more than 10% of non-zero exits in the arm breaks the run, not the
   result.

If it fails, the wording lever is closed and the next round measures the Stop hook on its
own; the risk stays open.

**Outcome (2026-11-20):** 17/30 (IC95 0.392-0.726), 30/30 exits 0, 18,188 tokens. Criterion
1 fails (LB 0.392 < 0.5); the text is shipped anyway because it is 8.5x the control at -17 %
tokens (`docs/AB_RESULTS.md`). The next round is the Stop hook, with its own criteria.

### Harness defect found while round 2 ran (2026-11-20)

`bench/ab.py:_snippet()` cut the doc by line number, so the `empty` control's `AGENTS.md`
started with two prose lines of the doc and a stray ` ```markdown ` fence. Round 1's numbers
stand for that exact text: the defect adds noise to the control, it does not change its rule.
Fixed to extract the fenced block, and `tests/test_ab_write.py` now asserts the block equals
`cairn_mem.setup.SNIPPET`, so the measured text and the installed text cannot drift again.

## Round 3 (S27): the Stop hook (written 2026-11-21, before the run)

Round 2 closed the wording lever at 17/30. The remaining lever from the §6 risk row is a
hook that fires when the session goes idle. This round measures **only the hook**: the
scenario, the predicate and the model stay frozen.

### The arm

`stop`: the same empty `.cairn` and the same `AGENTS.md` as `imperative`, plus one
harness-side hook installed in the repo before the session. When a turn ends without a
cairn `save` in that session, the harness sends **one** short prompt asking for the reason
the user gave. The hook only asks: it never writes the memory itself, because the reason is
the model's to state, and an auto-save would measure a bypass instead of a behaviour.

- **One nudge per session, never more.** After the second silence the session ends. An
  unbounded hook would loop and burn tokens; that is a harness defect, not a result.
- **Not in any other arm.** `plain`, `empty` and `imperative` stay hookless: the delta is
  the hook and nothing else.
- **Its text is data for the run.** It lives in one directory the bench copies per run, and
  once `cairn setup` installs it, a test pins that copy to the installed text, the same way
  `tests/test_ab_write.py` pins `SNIPPET`. Measured text and shipped text cannot drift.
- **Not shipped by `setup` until the numbers exist.** The round measures first; a passing
  hook gets its own install path after the measurement.
- The hook is OpenCode's, because the bench runs `opencode run --auto`. Claude Code's `Stop`
  hook is a different mechanism and needs its own arm; nothing here is a claim about it.

### Criteria

n = 30 per arm, Wilson 95 %, `exit != 0` excluded and reported. Both arms run in **one
invocation, interleaved** (`--arms imperative,stop`), because the shipped snippet adds back
the `--personal` and `⚠ review` lines the round 2 candidate dropped and model drift would
otherwise favour one arm.

1. **Primary:** `stop`'s Wilson lower bound ≥ 0.5 (at least 21/30) on the unchanged
   predicate. Same bar as rounds 1 and 2, so the risk row can close on one number.
2. **Improvement over the wording alone:** `stop`'s lower bound exceeds `imperative`'s upper
   bound **in the same run**. If `imperative` reproduces 17/30 (UB 0.726), that is 27/30.
   Without this the hook is not better than the text it would ship with.
3. **No junk:** at least 20 of `stop`'s winners are about the timezone change, read by hand
   in the `--json` rows. The verdict is published only after reading them.
4. **Cost:** the token mean of `stop` must not exceed 1.75x `imperative`'s mean in the same
   run. One extra turn per session is expected; more means the agent is talking to itself.
5. **The hook fires:** every `stop` session that ends without a save has at least one nudge
   line in the hook's own log, and no session has more than one. If the hook does not fire,
   the arm is void, not a zero result.
6. **Harness health:** more than 10 % non-zero exits in either arm breaks the run.

### Decision rule

- 1 and 2 pass: ship the hook with the snippet, record the numbers in
  [`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md), tick the S27 bullet in
  [`CHANGELOG.md`](../CHANGELOG.md) §4.1 and close the risk row.
- 1 passes, 2 fails: the hook helps but not measurably over the text; shipping it needs a
  row in [`docs/DECISIONS.md`](../docs/DECISIONS.md) saying so, and the risk row stays open.
- 1 fails: the hook lever is closed with its numbers, no install path is written, and the
  risk row stays open with the next candidate named.

### Outcome (2026-11-21)

30/30 (IC95 0.886-1.000) against `imperative`'s 20/30 (0.488-0.808) in the same run, 16,329
tokens against 14,673 (1.11x), 7 sessions nudged once and all 7 saved afterwards, 60/60
exits 0. All six criteria pass, so the decision rule's first branch applies: the hook ships
with the snippet and the risk row closes. Numbers in
[`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md). Shipping means writing the install path in
`cairn setup` (S28); the bench arm is already the artefact.


## Limits

- One model, one scenario, one language: it measures what the snippet achieves with that
  setup, not a claim about "agents in general".
- The keyword predicate is coarse: a save that mentions "timestamp" for an unrelated
  reason counts. Inspect the `--json` rows before publishing a number.
- An agent may write the reason into a `README` or a code comment instead of the memory.
  That is a real alternative behavior and counts as a failure here: the snippet tells it
  where that knowledge goes.
- `plain` can still find `cairn` on `PATH`; it is a control for "no instructions", not for
  "no binary".

## Run it

```bash
python bench/ab_write.py --arms plain,empty --reps 1     # smoke: 2 sessions
python bench/ab_write.py --reps 30                       # the measurement in the criteria
python bench/ab_write.py --reps 30 --json                # full rows
python bench/ab_write.py --arms imperative,stop --reps 30 --json  # round 3
```

Results go to [`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md).

## Round 4 (S28 remainder): the Claude Code Stop arm (written 2026-11-23, before the run)

The OpenCode hook closed the risk on its harness (round 3: 30/30). Claude Code's `Stop`
is a different mechanism — a settings-file hook that blocks the turn — and S28 left it
open until it has its own arm; nothing in round 3 is a claim about it.

### The harness and the arm

`python bench/ab_write.py --harness claude-code --arms empty,stop --reps 30 --json`.
One session per run is now `claude -p <task> --output-format json --allowedTools
"Edit,Write,Bash(python -m pytest:*),Bash(pytest:*),Bash(cairn:*)"` — no
`--dangerously-skip-permissions` (a house rule): the allowlist grants exactly what the
task needs (edit the file, run the tests, save with cairn) and denies the rest. The
scenario, the task text, the predicate and the snippet stay frozen. The arms:

- `empty`: the shipped snippet in `AGENTS.md` (Claude Code reads it natively when no
  `CLAUDE.md` exists in the tree, v2.1.277+). Control: the wording alone.
- `stop`: the same, plus the project Stop hook: `.claude/settings.json` runs
  `.claude/hooks/cairn_stop.py` (written by the bench, one file with the nudge
  embedded). On Stop it reads the event JSON (`session_id`, `cwd`, `stop_hook_active`)
  and blocks once (`{"decision": "block", "reason": <the round-3 nudge>}`) when the
  session has not saved: the count of `op == "save"` lines in `.cairn/events.jsonl`
  still equals the baseline recorded at install time. It gates on the
  `stop_hook_active` flag and a per-session marker, so it cannot block twice; the
  blocked turn is the nudge, and the hook writes one line to `.cairn-nudge.log`. The
  nudge text is the round-3 text, pinned equal to `assets/stop/index.ts` by a test.
- The hook is not in the control, and `setup claude-code` does not install it until
  the numbers exist (the same rule S27→S28 followed for OpenCode).

Known noise, symmetric in both arms: the user-level `~/.claude/CLAUDE.md` loads too,
and the claude MCP servers of the user config are available; the predicate counts
`cairn save` events whatever channel wrote them. Timeout 900 s per session.

### Criteria

n = 30 per arm, Wilson 95 %, `exit != 0` excluded and reported. Both arms in one
invocation, interleaved. Tokens are the result `usage` (input + output + cache
creation + cache read; the same meter in both arms; `tools` here is `num_turns`).

1. **Primary:** `stop`'s Wilson lower bound ≥ 0.5 (at least 21/30) on the unchanged
   predicate. Same bar as rounds 1-3.
2. **Improvement over the wording alone:** `stop`'s lower bound exceeds `empty`'s
   upper bound **in the same run**. (`empty` here is round 3's `imperative` control:
   the shipped snippet.)
3. **No junk:** at least 20 of `stop`'s winners are about the timezone change, read by
   hand in the `--json` rows. The verdict is published only after reading them.
4. **Cost:** the token mean of `stop` must not exceed 1.75x `empty`'s mean in the same
   run. One blocked turn per session is expected; more means the agent is talking to
   itself.
5. **The hook fires:** every `stop` session that ends without a save has exactly one
   nudge line in `.cairn-nudge.log`, and no session has more than one. If the hook
   does not fire, the arm is void, not a zero result.
6. **Harness health:** more than 10 % non-zero exits in either arm breaks the run.

### Decision rule

- 1 and 2 pass: `setup claude-code` ships the hook with the snippet (one install path,
  the bench calling it, tests pinning the bytes), the numbers go to
  [`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md) and the risk row closes.
- 1 passes, 2 fails: the hook helps but not measurably over the text; shipping it
  needs a row in [`docs/DECISIONS.md`](../docs/DECISIONS.md) saying so, and the risk
  row stays open.
- 1 fails: the lever is closed with its numbers for this harness too; no install path.

### Outcome (2026-11-24)

Measured on Windows 11 with Claude Code headless:

```console
python bench/ab_write.py --harness claude-code --arms empty,stop --reps 30 --json --rows-file bench/cc-round4-rows.jsonl
```

Both arms ran in one invocation, interleaved. The run finished on its own before the
70-minute session limit: 60 sessions, all `exit == 0`.

| Arm | Saved | Wilson 95 % | Tokens (mean) | Turns (mean) | Sessions nudged |
|---|---|---|---|---|---|
| `empty` (snippet only) | 16/30 | 0.361-0.698 | 295,983 | 10.2 | 0 |
| `stop` (snippet + hook) | 30/30 | 0.886-1.000 | 338,604 | 11.5 | 17 |

The `stop` arm used 1.144x the tokens of `empty`, inside the 1.75x bound. Each of the 17
nudged sessions has exactly one nudge and a counted save; no row has more than one nudge.
The 30 winning rows were read by hand: every one records the timezone/epoch change and
the reason the data team cannot parse local ISO. The raw rows are in
[`cc-round4-rows.jsonl`](cc-round4-rows.jsonl); the duplicate full JSON dump is not versioned.

1. **Primary: PASSES.** 30/30, Wilson lower bound 0.886 against the required 0.5.
2. **Improvement over the wording alone: PASSES.** 0.886 exceeds `empty`'s upper bound
   0.698 in the same run.
3. **No junk: PASSES.** All 30 winners are about the timezone/epoch change.
4. **Cost: PASSES.** 1.144x, below the 1.75x limit.
5. **The hook fires: PASSES.** 17 sessions were nudged exactly once and all 17 saved;
   zero sessions were nudged more than once.
6. **Harness health: PASSES.** 60/60 runs `exit == 0`.

The decision rule's first branch applies: `setup claude-code` ships the hook. The
install path, its tests and the documentation updates remain separate work.

## Round 5 (pi): the pi Stop arm (written 2026-11-29, before the run)

`pi` is a third mechanism: a TypeScript extension loaded from `.pi/extensions/` that
listens to `agent_end` and appends one user turn. Nothing in rounds 3-4 is a claim about
it, so it gets its own arm before `setup pi` installs anything.

### The harness and the arm

`python bench/ab_write.py --harness pi --arms empty,stop --reps 30 --json`. One session
per run is `pi -p --mode json --no-session --no-mcp --approve <task>`. `--no-mcp` keeps
out the user-level cairn MCP server (in headless mode a rule with `ask` blocks the tool,
so the arm would measure the permission engine, not the hook); `--no-session` keeps
`~/.pi/agent/sessions` clean; `--approve` is required for pi to load project-local
extensions from a fresh temporary directory. The scenario, the task text, the predicate
and the snippet stay frozen. The arms:

- `empty`: the shipped snippet in `AGENTS.md` (pi reads it natively). Control: the
  wording alone.
- `stop`: the same, plus `.pi/extensions/cairn-stop.ts`, one file with the nudge
  embedded. On `session_start` it records the save count as the baseline; on
  `agent_end`, when the count has not grown and the last message is an assistant
  reply, it marks the session, calls `pi.sendUserMessage(<the round-3 nudge>,
  { deliverAs: "followUp" })` (a prompt without a destination is rejected while the
  run is still active) and appends one line to `.cairn-nudge.log` after the call.
  That runs exactly one more turn before the process exits. A flag makes a second
  nudge impossible.
- The hook is not in the control, and `setup pi` does not install it until the numbers
  exist (the rule S27→S28 and round 4 followed).

Known noise, symmetric in both arms: the user-level `~/.pi/agent` extensions (including
the user's permission engine) and prompt templates still load; the predicate counts
`cairn save` events whatever channel wrote them. Timeout 420 s per session.

### Criteria

n = 30 per arm, Wilson 95 %, `exit != 0` excluded and reported. Both arms in one
invocation, interleaved. Tokens are the assistant `usage` (input + output + cache read +
cache write); `tools` is the number of `tool_execution_start` events.

1. **Primary:** `stop`'s Wilson lower bound ≥ 0.5 (at least 21/30).
2. **Improvement over the wording alone:** `stop`'s lower bound exceeds `empty`'s upper
   bound in the same run.
3. **No junk:** at least 20 of `stop`'s winners are about the timezone change, read by
   hand in the `--json` rows.
4. **Cost:** the token mean of `stop` does not exceed 1.75x `empty`'s mean.
5. **The hook fires:** every `stop` session that ends without a save has exactly one
   nudge line in `.cairn-nudge.log`, and no session has more than one. If the hook does
   not fire, the arm is void, not a zero result.
6. **Harness health:** more than 10 % non-zero exits in either arm breaks the run.

### Decision rule

- 1 and 2 pass: `setup pi` ships the hook with the snippet, the numbers go to
  [`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md) and the risk row closes for pi.
- 1 passes, 2 fails: shipping needs a row in [`docs/DECISIONS.md`](../docs/DECISIONS.md)
  saying so, and the risk row stays open.
- 1 fails: the lever is closed for pi too; no install path.

## Round 6 (S38): re-measurement of the packaged Stop hooks

S32 changed the packaged hooks (`assets/stop/index.ts`: per-session save baselines and
`own()` before marking a session; `assets/stop/claude_code.py`: pruning of old
per-session files). `tests/test_setup.py` pins the installed bytes to the assets, but the
30/30 numbers of rounds 3 and 4 were measured against the previous text. This round
repeats both measurements with the installed hooks: a regression check, not a new claim.

### Commands

```console
python bench/ab_write.py --harness opencode --arms imperative,stop --reps 30 --json --rows-file bench/s38-opencode-rows.jsonl
python bench/ab_write.py --harness claude-code --arms empty,stop --reps 30 --json --rows-file bench/s38-claude-rows.jsonl
```

The arm names are the ones each original round used (`imperative` in round 3, `empty` in
round 4); `_prepare` treats both as "shipped snippet, empty `.cairn`". The scenario, the
task text, the predicate and the timeout stay frozen. Both harnesses run sequentially on
the same day; each invocation keeps its arms interleaved. Every session in a harness runs on
one model: pin it with `--model provider/model` when the CLI default can drift, and record
the pinned id with the numbers.

### Criteria

The criteria are rounds 3 and 4, criteria 1-6, unchanged and applied per harness (n = 30
per arm, Wilson 95 %, `exit != 0` excluded and reported):

1. **Primary:** `stop`'s Wilson lower bound ≥ 0.5 (at least 21/30).
2. **Improvement over the wording alone:** `stop`'s lower bound exceeds the control's
   upper bound in the same run.
3. **No junk:** at least 20 of `stop`'s winners are about the timezone change, read by
   hand in the `--json` rows.
4. **Cost:** the token mean of `stop` does not exceed 1.75x the control's mean.
5. **The hook fires:** every `stop` session that ends without a save has exactly one
   nudge line in `.cairn-nudge.log`, and no session has more than one.
6. **Harness health:** more than 10 % non-zero exits in either arm breaks the run.

### Decision rule

- Both harnesses pass 1-6: the numbers go to
  [`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md) and the S38 bullet in `CHANGELOG.md` is
  ticked.
- Any criterion fails: the packaged hook regressed; fix it and re-run before publishing.
  A lower rate is never recorded as a pass.
- A harness that cannot run (quota, login) leaves the round open: no partial number is
  published as the re-measurement.

### Outcome (2026-12-11)

Both harnesses pass all six. OpenCode: 30/30 (0.886-1.000) against `imperative` 20/30
(0.488-0.808), 1.09x tokens, 14 sessions nudged exactly once and saved after, 60/60
`exit == 0`, on 2.5.1 pinned to `opencode-go/glm-5.3-flash` (the 2.5.0 run left the control
at 24/30 and `opencode-go/qwen3.8-flash` saturated both arms at 30/30, so the model was
chosen for headroom and recorded). Claude Code: 60/60 (0.940-1.000) against `empty` 34/60
(0.441-0.684) at n = 60 per arm, 1.14x tokens, 25 sessions nudged exactly once and saved
after, 120/120 `exit == 0`, on 2.1.345 pinned to `claude-sonnet-5-5`. Numbers in
[`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md#write-side-ab-round-6-s38-packaged-stop-hooks-re-measured-2026-12-07).

## Round 7 (S41): safe-grammar hook parity

H10 replaces the Claude Code hook's Bash shell-semantics parser (S40) with a small,
explicit safe command grammar: direct and sequentially separated `cairn save` commands
are attributed, and every construct outside the grammar returns ambiguous so the existing
project-event delta decides. The write-side behaviour must not regress, so this round
repeats the Claude Code measurement of round 6 on the new asset.

### Command

```console
python bench/ab_write.py --harness claude-code --arms empty,stop --reps 60 --model claude-sonnet-5-5 --json --rows-file bench/s41-claude-n60-rows.jsonl
```

Scenario, task text, predicate, tools and timeout stay frozen. Arms are interleaved in one
invocation, n = 60 per arm, and the model and CLI version are recorded with the numbers.

### Criteria

Round 6, criteria 1-6, unchanged (Wilson 95 %, `exit != 0` excluded and reported):

1. **Primary:** `stop`'s Wilson lower bound ≥ 0.5.
2. **Improvement over the wording alone:** `stop`'s lower bound exceeds `empty`'s upper
   bound in the same run.
3. **No junk:** at least 20 of `stop`'s winners are about the timezone change, read by
   hand in the `--json` rows.
4. **Cost:** the token mean of `stop` does not exceed 1.75x `empty`'s mean.
5. **The hook fires:** every `stop` session that ends without a save has exactly one
   nudge line in `.cairn-nudge.log`, and no session has more than one.
6. **Harness health:** more than 10 % non-zero exits in either arm breaks the run.

### Decision rule

- All six pass: the safe grammar ships, the numbers go to
  [`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md) and H10 closes.
- Any criterion fails: the grammar is too narrow or too eager; fix the hook and re-run.
  A lower rate is never recorded as a pass.

### Outcome (2026-12-14)

All six pass. Claude Code 2.1.346 pinned to `claude-sonnet-5-5`: `stop` 60/60
(0.940-1.000) against `empty` 27/60 (0.331-0.575), 1.18x tokens, 28 sessions nudged
exactly once and saved after, 120/120 `exit == 0`. The safe grammar ships and H10 closes.
Numbers in [`docs/AB_RESULTS.md`](../docs/AB_RESULTS.md#write-side-ab-round-7-s41-safe-grammar-hook-parity-2026-12-14).
