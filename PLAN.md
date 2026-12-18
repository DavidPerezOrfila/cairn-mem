# PLAN: cairn-mem

> Persistent memory for coding agents: effective, with no latency or cost penalty, and
> portable to any harness with a shell.
>
> Active plan: SLOs (§2), milestones (§3), backlog with reopening conditions (§5) and
> risks (§6). Pending work that is already decided lives in §8. Release history lives in
> [`CHANGELOG.md`](CHANGELOG.md).

## 1. Review: weak points and what changed

| #   | Weak point in plan v1                                                                                | Change                                                                                                                       |
| --- | ---------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| 1   | The SLO "p95 < 10 ms" ignored **Python startup**, which is what the agent actually feels             | End-to-end SLO with startup included (M4 revised it to `search` < 350 ms and `save` < 500 ms after measuring the real floor) |
| 2   | `stale` persisted through a `verify` event: it depends on the checkout and diverges between branches | **Calculated when reading**, only for returned results. No event, no state                                                   |
| 3   | Anchor hash differed between Windows and Linux (CRLF), causing false stale flags                     | Hash with **CRLF→LF**. Anchor path is POSIX and relative                                                                     |
| 4   | `hits` through an event on every `get`: reading becomes writing (latency, Git noise)                 | **Out of v0.1** (backlog). L0 uses `kind` priority plus recency                                                              |
| 5   | Raw FTS5 queries **fail** with `-`, `:` and `"` (tested: `oauth-callback` raises an error)           | Required sanitizing: `"t"*` per term, **AND and OR if empty**                                                                |
| 6   | Database out of date after `git pull` (nobody rebuilt it)                                            | JSONL fingerprint `(size, mtime_ns)` → automatic `rebuild`. `user_version` also triggers a rebuild                           |
| 7   | Secret scrubbing in M5 was late: the JSONL may go to Git                                             | **M1**, and by **rejection** (no silent redaction)                                                                           |
| 8   | `MEMORY.md` versioned and regenerated → conflicts and noise                                          | Derived and gitignored. Regenerated on `save/archive`/rebuild, without hooks                                                 |
| 9   | Memory in Git by default in a corporate environment                                                  | **Local-only by default**. `cairn init --share` versions it                                                                  |
| 10  | File lock (`msvcrt`/`fcntl`): complex and not very portable                                          | `O_APPEND` plus **one** `os.write` per event                                                                                 |
| 11  | Own ULID, 6 event types, `scope`/`last_verified`/`hits` columns                                      | 12-hex id plus `ts`. **2 events** (`save`, `archive`). Minimal schema                                                        |
| 12  | BM25 × boosts, lexical dedupe, decay, promotion, LLM `--propose`                                     | Only `bm25()` with column weights. The rest goes to the **backlog**                                                          |
| 13  | Passive capture through a git hook: noise that lowers precision                                      | Out. An explicit rule for **what to save and what not** in `docs/AGENT_SNIPPET.md`                                           |
| 14  | Hand-written MCP with a global scope: cost and risk without proven need                              | **Backlog**. The CLI covers any harness with a shell                                                                         |
| 15  | Windows: `export.sh` needs bash, cp1252 encoding, no `init` and no project root                      | Cross-platform export (standard library). Forced UTF-8 plus a test. `cairn init`. Search `.cairn/` upward                    |
| 16  | A/B of 10-20 tasks: noisy and expensive                                                              | **Golden set** for retrieval (no LLM, in CI) plus a small **paired** A/B                                                     |
| 17  | `get` by long ID (ULID) is error prone for an agent                                                  | Short 12-hex ID                                                                                                              |

## 2. Measurable goals (SLOs)

| Metric                                                   | Target                                                |
| -------------------------------------------------------- | ----------------------------------------------------- |
| `cairn search` end-to-end (Python startup included), p95 | **< 350 ms** idle, 10k (previously 150 ms; see below) |
| `cairn save` end-to-end (L0 render included), p95        | **< 500 ms** idle, 10k (previously 200 ms)            |
| Internal `search` query (10k records)                    | **< 10 ms**                                           |
| In-process MCP tool call (10k records)                   | **< 50 ms**                                           |
| L0 (`MEMORY.md`)                                         | **≤ 3000 characters** (about 900 tokens)              |
| Precision@3 on the golden set                            | **≥ 0.8**                                             |
| Rebuild with 10k events                                  | measure (measured: 1.3 s idle)                        |
| Dependencies / LLM calls                                 | **0 / 0**                                             |

> Revised on 2026-11-02 after measuring the startup floor: `python -c pass` is about 72 ms,
> and importing only `sqlite3, json, re` is about 138 ms. The original 150/200 ms were out
> of reach without a daemon or a native binary. See `docs/BENCHMARKS.md`.

## 3. Milestones

### M0: Bootstrap ✅

- [x] Structure, `pyproject.toml`, `AGENTS.md`, design, schema, `AGENT_SNIPPET.md`
- [x] Red tests for M1 plus the M2 tests (they stay skipped until the module exists)

**Acceptance:** `pip install -e ".[dev]" && pytest -q` → M1 red, M2 *skipped*.

### M1: Core (1-2 days) ✅

- [x] `Store`: `save/get/search/archive/rebuild/dump` as described in `docs/DESIGN.md`
- [x] Append-only JSONL (`O_APPEND` plus 1 `os.write`), UTF-8 without BOM,
  `ensure_ascii=False`
- [x] Event application: `topic_key` marks the previous memory `superseded` **before**
  the insert. Order is `(ts, line number)`
- [x] JSONL fingerprint and `user_version` → automatic rebuild
- [x] Reject secrets and `body > 500`
- [x] Sanitized search AND→OR, `bm25(mem_fts,5.0,1.0,0.5)`, snippet
- [x] CLI: `init [--share]`, `save`, `search`, `get`, `archive`, `rebuild` (text and
  `--json`). Root `.cairn/` upward or `CAIRN_DIR`
- [x] Fast startup: minimal imports, no heavy imports at the beginning

**Acceptance:** `tests/test_store.py` passes. `rebuild` is idempotent. Internal `search`
< 10 ms with 10k synthetic records (measured 2026-11-01: rebuild 507 ms, `search` p95
3.87 ms).
**Dogfooding:** from here on, save the project decisions with `cairn`.

### M2: L0 and anchors (1 day) ✅

- [x] `anchor.py`: `file_hash` (CRLF→LF), `is_stale`
- [x] `render.py`: deterministic `render_l0(store, max_chars=3000)`, order
  `convention > decision > gotcha > fact` and newest `ts` first, `⚠ revisar` on stale
- [x] `search` returns `stale` per result. `cairn render` and `cairn check`
- [x] Automatic `MEMORY.md` regeneration after `save/archive/rebuild`

**Acceptance:** `test_anchor.py` and `test_render.py` pass. L0 output is byte-identical
when nothing changes (prompt cache). `check` over 1k records < 1 s.
(measured 2026-11-02: 53 tests passed, L0 2,944 characters with 1k records and stable
when reopened, `check` end-to-end 181 ms, `render` 135 ms)

### M3: Integration (0.5-1 day) ✅

- [x] `docs/AGENT_SNIPPET.md` tested in **at least 2 harnesses** (for example Claude Code
  and OpenCode): save in one, recover in the other
- [x] Install: `pipx install .` (Windows included), and check that `cairn` ends up on PATH
- [x] Optional: a Claude Code `Stop` hook that reminds the agent to save (only if we
  measure that the agent does not save) — measured 2026-11-10: 70 memories and 29 recaps in
  this repo, so the agent does save. No hook

**Acceptance:** save → new session → recover works in 2 harnesses.

**Measured 2026-11-02:**

- `pipx install .` → `cairn-mem 0.0.1`. Shim `~/.local/bin/cairn.exe` with `render` and
  `check`.
- OpenCode saved `6146ba141640` (`decision`, topic `vcs/lf`), and GitHub Copilot CLI
  recovered it with `cairn search`.
- Copilot CLI saved `bd4076114207` (`convention`, topic `git/commits`), and a new OpenCode
  session recovered it.
- `Stop` hook: not installed. There is no evidence that the agent does not save (it is
  measured in the M4 A/B).

### M4: Measurement and release (1 day) ✅

- [x] `bench/bench_cli.py`: p50/p95 end-to-end for `search` and `save` with 1k and 10k
  records (on real Windows)
- [x] `bench/golden.jsonl` (about 30 queries) plus a precision@3 test in CI
- [x] **Small paired A/B:** 8 tasks × 2 arms (without and with memory), same model,
  2 repetitions. Metrics: total tokens, tool calls, success, human interventions. With
  such a small n it is **indicative**, not conclusive
- [x] Reserve or publish `cairn-mem` on PyPI (free on 2026-10-31; check again before) and
  verify that the `cairn` command does not clash on PATH
- [x] Final README, version 0.1.0, Git tag

**Acceptance:** the §2 SLOs are written in `docs/BENCHMARKS.md`, with an explicit decision:
do we need to change the L0, ranking or save rules?

**Measured 2026-11-02:**

- 1k/10k benchmark in [`docs/BENCHMARKS.md`](docs/BENCHMARKS.md). Precision@3: 30/30 = 1.00.
- End-to-end SLO revised to `search` < 350 ms and `save` < 500 ms after measuring the
  startup floor (`python -c pass` 72 ms, imports 138 ms). Idle: search p95 304 ms, save
  p95 451 ms, internal query 5.9 ms → **passes**.
- Decision: **do not** touch the L0, ranking or save rules. Optimizing startup stays in
  the backlog, only with evidence of use.
- A/B: without memory 0/16 correct and 26,826 tokens. With memory 16/16 and 20,982 tokens
  ([`docs/AB_RESULTS.md`](docs/AB_RESULTS.md)).
- `uv build` plus installing the 0.1.0 wheel in a clean venv: `init`, `save`, `search` and
  `render` work.
- PyPI: **published 2026-11-02** (`cairn_mem-0.1.0` wheel and sdist,
  [PyPI](https://pypi.org/project/cairn-mem/0.1.0/)). `pip index versions cairn-mem` → 0.1.0.
  Installing from PyPI in a clean venv verified. `cairn` on PATH with no clash (pipx shim
  plus editable).

### M5: MCP stdio and cross-platform CI ✅

- [x] `mcp.py`: JSON-RPC 2.0 over NDJSON on stdio, no SDK and no dependencies
- [x] 4 tools (`save`, `search`, `get`, `context`). The rest stays in the CLI
- [x] Cached `Store`: one process, one writer, no Python startup per call
- [x] `cairn mcp` as a subcommand. Nothing is written to stdout outside the protocol
- [x] CI: ubuntu/macos/windows × Python 3.10 and 3.14 (tests and ruff)
- [x] `bench/bench_mcp.py` for tool-call latency with 10k
- [x] Fix: `_known_size` was not updated after `save`/`archive`, so every write in a long
  process triggered a full rebuild
- [x] L0 limited in SQL (`active_ordered`) instead of sorting every row in Python

**Acceptance:** tool call p95 < 50 ms (measured 2026-11-02: search 4.0 ms, save 37.4 ms,
context 18.4 ms with 10k). 66 tests pass. `ruff` is clean. All 6 CI cells pass.

### M6: Sessions (0.5 day) ✅

- [x] `sessions.jsonl` append-only in `.cairn/`, separate from curated memory
- [x] `Sessions`: `save/list/get`. Reopen the process and recover the recap
- [x] CLI `cairn session save|list|get` and MCP tool `session`
- [x] Long recap (no 500-character limit) without touching the L0

**Acceptance:** a recap of about 2k characters is saved and recovered. `MEMORY.md` does
not change. The JSONL tolerates a torn last line like `events.jsonl`.
(measured 2026-11-03: 5k recap saved and recovered, 84 tests passed)

### M7: Personal scope (0.5 day) ✅

- [x] `paths.personal_dir()`: `CAIRN_HOME` or `~/.cairn`
- [x] `save/search --personal`. `get` looks in the project and the personal scope
- [x] MCP: `scope` (`project|personal`) in `save` and `search`

**Acceptance:** a personal memory is recovered from another repo and does not appear in
the project L0. The project keeps working without `CAIRN_HOME`.
(measured 2026-11-03: `--personal` with a temporary `CAIRN_HOME`. The project L0 does not
include it)

### M8: Legacy importer (1 day) ✅

- [x] `cairn import legacy --db PATH [--dry-run]`
- [x] Mapping: `What`→`body`, `Why/Where/Learned`→`why`. Type→`kind`.
  `session_summary`→session
- [x] `project` → the repo `.cairn/` (by provenance). `global/personal` → `~/.cairn`
- [x] Idempotent: id derived from the source id with a fixed salt. Deleted and superseded
  rows are skipped

**Acceptance:** imports the 64 real observations with no duplicates when re-run. Secrets
are rejected per row and reported, without aborting the batch.
(measured 2026-11-03: 23 memories plus 10 sessions. Second pass 0 + 0 with 33 skipped)

**0.2.0 release:** 2026-11-03 on PyPI (wheel and sdist) and tag `v0.2.0`. A clean install
from PyPI was verified with `init`, `save`, `session`, `search` and `import --dry-run`.

### M9: Closing parity gaps ✅

- [x] `Sessions.save` rejects secrets (before, `sessions.jsonl` accepted them)
- [x] MCP `context` returns the L0 plus the last session recap (≤ 4000 chars), without
  touching `MEMORY.md`
- [x] `Store` reapplies the JSONL on reads when the fingerprint changed (long-lived MCP
  after `git pull` or the CLI)
- [x] Global binary reinstalled: `pipx install . --force` serves the 5 tools
- [x] Importer renamed to `legacy` (module, subcommand and docs). The remote repo does not
  name the tool it replaces

**Acceptance:** 94 tests pass. `ruff` is clean. `tools/list` from `cairn mcp` shows
`save, search, get, context, session`, with `context` describing the session recap.
(measured 2026-11-03: 94 passed. A read with no changes does not trigger a rebuild)

**0.2.1 release:** 2026-11-03 on PyPI (wheel and sdist, `uv build` plus `uv publish`).

**0.2.2:** the session MCP tool becomes `save_session` (OpenCode filtered `session`
because of a name collision, and the agent could not save the recap).

## 4. Release history

Moved to [`CHANGELOG.md`](CHANGELOG.md): the round table, the release notes and the
round details (S21-S39).

## 5. Backlog (closed with evidence, 2026-11-16)

Every item was measured on 2026-11-10 and 2026-11-16 (numbers in
[`docs/BENCHMARKS.md`](docs/BENCHMARKS.md), rationale in
[`docs/features/backlog-triggers.md`](docs/features/backlog-triggers.md)). Nothing is
pending a measurement any more: each item is closed and carries the condition that
reopens it.

- `hits` in a local, non-versioned table plus a ranking boost. **Closed:** golden
  Precision@3 30/30, honest retrieval Hit@3 0.97, A/B 16/16. Reopen if a real corpus puts
  the right memory outside the top 3 while the query terms match it. **Evaluated
  2026-12-11:** the condition fired (3 of 303 queries on the dogfooded project store,
  all version queries) and the measurement rendered it as the tokenizer fix S39
  (`CHANGELOG.md` §4.5);
  `hits` stays closed. Reopen if a miss appears that a usage boost would fix: the target
  is stable across runs and no better tokenization explains it.
- `compact`/decay. **Closed:** 52 → 10,052 memories without relation keeps Hit@3 0.97 and
  Recall@5 1.00 (MRR 0.96 → 0.94), and the L0 already truncates at 3000 characters.
  Reopen only with real near-duplicate memories that drop Precision@3 below 0.8; synthetic
  duplicates would measure the fixture.
- `sqlite-vec`. **Closed:** paraphrase Hit@3 0.90 ≥ 0.8 at 52 and 10,052 memories.
  Reopen if paraphrase Hit@3 falls below 0.8 on the dataset or a real corpus.
- Passive capture through a git hook. **Closed:** the retrieval A/B had the agent read the
  memory without a hook (16/16). Reopen if sessions show the agent not saving and the
  snippet rule is not enough. **Trigger met, measured (2026-11-20):** the write-side A/B
  scored `empty` 2/30, so the agent does not save after learning. S23 measured the wording
  lever (17/30, criterion LB 0.392 < 0.5) and shipped it; the `Stop` hook closed the gap on
  2026-11-21 (30/30 against `imperative` 20/30, same run).
- `anchor_cache` table in `cairn.db`. **Closed after its trigger fired:** 200 anchors of
  256 KiB (50 MB) added 81 ms to the p50 of `save`. The safe part is applied instead
  (`render_l0` hashes the candidate anchors in 8 threads: 81 → 58 ms), because reusing a
  hash across commands by `(size, mtime_ns)` is exactly what the stale guarantee forbids
  (NTFS updates `mtime` late) and a content-verified identity means reading the file again.
  Reopen only with a stdlib file identity that changes with the content without reading
  it, or if a real repo exceeds `save` p95 500 ms at 10k.

## 6. Risks (the ones left)

| Risk                                                              | Mitigation                                                                                                   |
| ----------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| The agent does not save memories                                  | Clear rules in the snippet plus the `Stop` hook. **Closed by measurement 2026-11-21:** with the hook 30/30 (IC95 0.886-1.000) against 20/30 (0.488-0.808) for the text alone, same run, 1.11x tokens; shipped in S28: `setup opencode` and `setup claude-code` install it from package assets |
| The agent saves junk                                              | A "do NOT save..." rule, a 500-character limit and `topic_key` to replace old entries                        |
| Stale due to a whole-file anchor (false positives on large files) | It only warns (`⚠ revisar`), it does not hide. Measure the rate in the A/B. Anchor to the most specific file |
| Windows startup latency (antivirus, pipx shim)                    | Measure end-to-end in M4. Minimal imports                                                                    |
| Out-of-date memory after `git pull`                               | JSONL fingerprint plus automatic rebuild                                                                     |
| Coarse `(size, mtime_ns)` fingerprint misses a same-size external edit | Documented in `docs/DESIGN.md` §"Structural limits". Reopen if a real corpus on a coarse-mtime filesystem (FAT/exFAT, network share) loses updates; fix with content or file identity on every open, not a cache |
| Full-prefix sha1 on every save grows O(events.jsonl size)         | Documented in `docs/DESIGN.md` §"Structural limits". Reopen if `save` p95 at 10k or a real log approaches the 500 ms SLO; then persist an incremental hash chain under the re-stat guard |
| Secrets                                                           | Rejection on write plus local-only by default                                                                |
| FTS5 missing in some Python build                                 | Check at startup and fail with a clear message                                                               |

## 7. Startup prompt for the agent

```text
Read AGENTS.md, PLAN.md and docs/DESIGN.md. Implement one round at a time with
TDD: red test, minimal change, gate, measure, and update PLAN.md and AGENTS.md in
the same commit.
```

## 8. Pending work

The audit [`docs/audit-2026-12-03.md`](docs/audit-2026-12-03.md) closed F1, F2, F3, F4, F5,
F6, F7, F8, F9 and F10. `0.20.0` shipped F5, F6, F7, F8 and F10 on 2026-12-13, and
`0.20.1` shipped F2 (clock skew documented, `doctor` warns on a save more than 5 minutes
ahead) and F9 (the multi-process missing-DB rebuild stress test,
[`docs/features/f9-missing-db-rebuild.md`](docs/features/f9-missing-db-rebuild.md)) on
2026-12-14. `0.21.0` shipped S41-S48 on 2026-12-17 and `0.22.0` shipped S50-S52 and
S54-S59 on 2026-12-18. Nothing from that audit or the closed backlog is pending.

S41/H10 closed on 2026-12-14: the Claude Code hook's Bash shell-semantics parser (2124 lines,
64 functions) was replaced by a small safe command grammar (783 lines, 30 functions) with
explicit `None` for ambiguous constructs, backed by the version 2 snapshot (149 commands)
and characterization tests. Round 7 of [`bench/ab_write_protocol.md`](bench/ab_write_protocol.md)
passed all six criteria at n = 60 per arm: `stop` 60/60 (Wilson 0.940-1.000) against
`empty` 27/60 (0.331-0.575), 1.18x tokens, 28 sessions nudged exactly once, 120/120
`exit == 0`; numbers in [`docs/AB_RESULTS.md`](docs/AB_RESULTS.md#write-side-ab-round-7-s41-safe-grammar-hook-parity-2026-12-14).
Not pending: the 4 `xfail` gaps in the secrets corpus and the ambiguity list in
[`docs/features/bash-save-attribution.md`](docs/features/bash-save-attribution.md) are
documented limits that carry their own reopen condition.

S40 (2026-12-14) corrected the two acceptance boxes in
[`docs/features/bash-save-attribution.md`](docs/features/bash-save-attribution.md) that were
still unchecked: quoted/abbreviated `--personal` and conservative attribution of expansions,
nested shells, subshells and conditional saves were already implemented and covered by
`tests/test_claude_hook.py` (173 focused tests green). No behavior changed.

### Pending slices (2026-12-16)

From the 2026-12-16 weak-point review. Slice S42 (local slice S1) already merged as
PR #146: MCP schema limit defaults now match the handlers (`search` 5, `session_list` 20),
with a behavior test against drift. The remaining slices are pending and each keeps the
repo gate (`pytest -q`, coverage, ruff, mypy, `git diff --check`), TDD first, review
before commit and the protected `main` PR flow.

- [x] **S43 (plan S2) — Injection detector articles and singular.** Closed 2026-12-16.
  `INJECTION_PATTERNS` in `src/cairn_mem/store.py` rejects English formulations with
  articles (`ignore the previous instructions`) and Spanish singular/plural forms
  (`ignora la instrucción previa`), without widening accepted prose. Tests in
  `tests/test_s20.py`; security review required. Acceptance: the new red cases fail
  before and pass after; existing accepted corpus stays green. Evidence in
  [`docs/features/s43-injection-articles.md`](docs/features/s43-injection-articles.md).
- [x] **S44 (plan S3) — `doctor` diagnoses missing Claude Code hook targets.** Closed
  2026-12-16. `doctor.py` checks the configured `.claude/settings.json` hook command and
  script path and reports a warning with remediation when either is missing; tests in
  `tests/test_doctor.py`; security review required. The `setup.py` interpreter pin
  (`sys.executable`) stays unchanged until a separate decision. Evidence in
  [`docs/features/s44-doctor-hook-targets.md`](docs/features/s44-doctor-hook-targets.md).
- [x] **S45 (plan S4) — Measure `search --stale`, optimize only if needed.** Closed
  2026-12-16. `bench/bench_cli.py --stale` measures the stale variant; the parallel anchor
  prewarm moved from `render.py` to `anchor.prewarm` and `Store.search(stale=True)` reuses
  it, with parity tests in `tests/test_anchor.py`. Numbers in `docs/BENCHMARKS.md` and
  [`docs/features/s45-search-stale-bench.md`](docs/features/s45-search-stale-bench.md).
- [x] **S46 (plan S5) — `doctor` reports every failure, not only the first.** Closed
  2026-12-16. `_events` accumulates every invalid line and every secret hit; `_sessions`
  accumulates session secret hits; `run` emits one `fail`/`secrets` across both files with
  the total count and the first 3 locations (`...` when more). Exit code stays 1 on `fail`.
  Covered in `tests/test_doctor.py`; security review required. Evidence in
  [`docs/features/s46-doctor-all-failures.md`](docs/features/s46-doctor-all-failures.md).
- [x] **S47 (plan S6, docs-only, optional) — Document structural limits.** Closed
  2026-12-17. `docs/DESIGN.md` §"Structural limits" and `PLAN.md` §6 record the
  coarse-filesystem `(size, mtime_ns)` fingerprint gap and the O(events.jsonl size)
  full-prefix sha1 on every save, each with its reopen condition; no runtime change.
  Evidence in [`docs/features/s47-structural-limits.md`](docs/features/s47-structural-limits.md).
- [x] **S48 — Portable Claude Code hook interpreter.** Closed 2026-12-17. `setup.py`
  writes a bare `python` (Windows) / `python3` (POSIX) hook command instead of the
  absolute `sys.executable`, and replaces an older absolute-interpreter `cairn_stop.py`
  entry in place; decision in `docs/DECISIONS.md`, evidence in
  [`docs/features/s48-claude-hook-python.md`](docs/features/s48-claude-hook-python.md).

## 9. Audit plan (slices, 2026-12-17)

**What this repo does:** `cairn-mem` saves agent decisions and context as JSONL files in
each repository. It offers a CLI, an MCP server, file anchors, sessions and hooks for
OpenCode, Claude Code and Pi.

**Assumed load:** one developer or a small team; several agents and processes per
repository; up to 10,000 memories. No server, payments or own authentication. The hooks do
run code, so they need a security review.

**Classification:** Critical. It touches data writes, secrets, hook execution and shared
state between processes.

**Work rule:** read-only audit. Do not change product code, tests, config or repo docs.
Use temporary directories for reproductions and benchmarks. Every finding needs a concrete
case and exact lines. Do not reopen closed backlog work without a measurement that meets
its condition.

### S49 — Map and baseline

- [ ] Read `README.md`, `PLAN.md`, `docs/DESIGN.md`, `pyproject.toml`,
  `.github/workflows/ci.yml` and `.github/workflows/publish.yml`.
- [ ] Map inputs (`cli.py`, `mcp.py`, `setup.py`) and outputs (`store.py`, `render.py`,
  `export.py`).
- [ ] Run `pytest -q`, `ruff check src tests bench` and `mypy src`.
- [ ] Record pre-existing failures and the audited version.

**Output:** inventory of inputs, flows, modules, tests, commands and check status.
**Time:** 10 minutes.

### S50 — Truth, writes and concurrency

- [x] Read `store.py`, `jsonl.py`, `anchor.py`, `render.py`, `paths.py` and `sessions.py`
  fully.
- [x] Trace `save`, `archive`, `purge`, `pin`, `rebuild`, incremental sync, tail repair and
  project/personal scopes.
- [x] Look for lost events, races, wrong order, repeated rebuilds, O(n²) work, structural
  limits and backups with secrets.
- [x] Cross-check with tests for concurrent writes, JSONL repair, purge and rebuild.

**Output:** reproducible findings on correctness, data loss and shared state.
**Time:** 20 minutes.

### S51 — Inputs, security and configuration

- [x] Read `cli.py`, `mcp.py`, `setup.py`, `doctor.py`, `legacy.py` and the three packaged
  hooks fully.
- [x] Trace user input → validation → write → response; JSON/JSONC config → repo files;
  events → hook execution.
- [x] Look for injection, accidental execution of transcript commands, credentials, path
  traversal, partial config changes and CLI/MCP differences.
- [x] Review the secrets corpus and the command parsers.

**Output:** security findings with a concrete input, effect and smallest possible fix.
**Time:** 20 minutes.

### S52 — Scale, tests and code weight

- [x] Run relevant benches on temporary data: CLI, MCP, sync, retrieval, anchors and
  hooks.
- [x] Look for work repeated by each process, memory that only grows, a query per item and
  limits not tested under the assumed load.
- [x] Cross-check risky logic with tests that fail when it breaks.
- [x] Look for dead code, duplicates, avoidable dependencies and single-implementation
  abstractions. Before calling code dead, search the whole tree, including tests, fixtures
  and dynamic references.
- [x] Treat `shortcut:` and `ponytail:` comments as documented decisions.

**Output:** evidence of scale, untested risks and real reduction opportunities.
**Time:** 20 minutes.


### S53 — Final report

- [x] Order findings: bugs → security and data loss → scale → missing tests → speed → lean
  code.
- [x] Deliver at most 20 findings, numbered continuously and grouped as **Must fix /
  Should fix / Nice to have**.
- [x] Use four parts per finding: **What this is / Problem / Fix / If we skip it**.
- [x] Include `file:lines`, a concrete case and the smallest fix; prefer deleting code.
- [x] Compute saved lines only from real findings.
- [x] Close with `Verdict:`, `Lean: -N lines, -M dependencies possible.` when applicable
  and `Not checked:`.

**Output:** audit report with no code changes (`docs/audit-2026-12-18.local.md`).
**Time:** 10 minutes.

### Completion criteria

- [x] Every finding has evidence and a concrete case.
- [x] No proposed fix adds needless layers.
- [x] Parts not read or run are declared.
- [x] The repository is left unchanged.

## 10. Local audit plan (slices, 2026-12-18)

From the local 2026-12-03 audit (previously L1-L6). Every slice keeps the repo gate
(`pytest -q`, coverage, ruff, mypy, `git diff --check`), TDD first, review before commit
and the protected `main` PR flow. Check what the remote already fixed before editing.

### S54 — Close the AWS/base64 secret gap

**Closed 2026-12-18.** `secret_access_key` (with or without `AWS`/`aws-`) joined
`_KEY_EXPLICIT`; a new pattern rejects unpadded 40-char base64 values that mix upper,
lower and a digit or `+`/`/` (hex hashes still pass). Two new `MUST_REJECT` cases; no new
`xfail`. Evidence in [`docs/features/s54-aws-base64-secrets.md`](docs/features/s54-aws-base64-secrets.md).

- **Scope:** reject `AWS_SECRET_ACCESS_KEY` assignments and unpadded 40-char base64 values.
- **Tests first:** add the AWS secret key and unpadded base64 cases to `MUST_REJECT` in
  `tests/test_secrets_corpus.py`; keep `MUST_ACCEPT` and `KNOWN_GAPS` unchanged.
- **Gate:** `pytest tests/test_secrets_corpus.py -q`, full suite, ruff and mypy.
- **Estimate:** 45 min.
- **Files:** `src/cairn_mem/store.py`, `tests/test_secrets_corpus.py`.
- **Measurement:** every new `MUST_REJECT` case fails before and passes after; no new
  `xfail`.

### S55 — Unify the stale marker

**Closed 2026-12-18.** `render.STALE_MARK` is `" ⚠ review"` and `cli.py` imports it
(Spanish keeps `" ⚠ revisar"` via i18n); README, AGENT_SNIPPET, DESIGN and setup already
used `⚠ review`. A test compares a stale L0 line and a stale search line against the same
constant. Evidence in [`docs/features/s55-stale-marker.md`](docs/features/s55-stale-marker.md).

- **Scope:** use one stale marker constant shared by `render.py` and `cli.py`; align
  `README.md`, `docs/AGENT_SNIPPET.md` and the tests to it. Preferred marker: `⚠ review`,
  which the CLI and docs already use.
- **Tests first:** a stale L0 line and a stale CLI search line contain the same marker.
- **Gate:** full suite, ruff and mypy; search the product docs for the canonical marker.
- **Estimate:** 20-30 min.
- **Files:** `src/cairn_mem/render.py`, `src/cairn_mem/cli.py`, `README.md`,
  `docs/AGENT_SNIPPET.md`, `tests/test_render.py`.
- **Measurement:** one marker in L0, search output and agent docs.

### S56 — Keep pins monotonic

**Closed 2026-12-18.** `_set_pin` stamps its event with
`min(max(now, memory.ts + 1), MAX_TS)`, matching `archive`; a pin on a future-ts memory
survives `rebuild()`. No future-`ts` rejection added (clock skew stays a `doctor`
warning). Evidence in [`docs/features/s56-monotonic-pins.md`](docs/features/s56-monotonic-pins.md).

- **Scope:** make `_set_pin` use `max(now, memory.ts + 1)` so a pin on a future-ts memory
  survives `rebuild()`. Future-timestamp rejection stays rejected: the remote documented
  clock skew and added a `doctor` warning.
- **Tests first:** pin a future-ts memory, run `rebuild()`, assert `pinned` is still 1.
- **Gate:** full suite, ruff and mypy.
- **Estimate:** 30 min.
- **Files:** `src/cairn_mem/store.py`, `tests/test_store.py`.
- **Measurement:** the R3 pin repro stays pinned after rebuild.

### S57 — Low batch: MCP personal read, L0 replace, README extras

**Closed 2026-12-18.** `mcp._search` opens the personal store only when
`personal_dir().exists()`, so `scope="personal"` on a missing home returns `[]` without
creating it (also read-only). `Store.write_l0` retries a transient `os.replace` up to 5
times (20 ms) and warns only after the last failure; the 10-process first-run test asserts
no L0 warning. README dev extras list pytest-cov and mypy and Development runs `mypy src`.
Evidence in [`docs/features/s57-low-batch.md`](docs/features/s57-low-batch.md).

- **Scope:** guard `mcp._search` with `personal_dir().exists()` so `scope="personal"` on a
  missing home does not create `~/.cairn`; serialize or retry `write_l0`'s `os.replace`
  so the concurrent-first-run warning only prints on a real failure; fix the README dev
  extras to include `pytest-cov` and `mypy`, and any remaining command-table drift.
- **Tests first:** read-only MCP `search scope="personal"` leaves a missing home absent;
  concurrent first saves do not print the replace warning. Check the README diff by hand.
- **Gate:** `tests/test_mcp.py`, `tests/test_store.py`, full suite, ruff and mypy.
- **Estimate:** 1-2 h.
- **Files:** `src/cairn_mem/mcp.py`, `src/cairn_mem/store.py`, `README.md`,
  `tests/test_mcp.py`, `tests/test_store.py`.
- **Measurement:** R4 leaves the absent home absent; the 8-process first-run test has no
  L0 warning.

### S58 — Bound `doctor` with a prefilter and bench

**Closed 2026-12-18.** `doctor` streams `events.jsonl` in 1 MiB chunks, caps
reported samples while counting every hit, applies `_might_have_secret` before
`reject_secrets`, and reads anchors via `Store.anchor_rows()` instead of
`store.dump()`; `_control_char` skips `unicodedata.category` on ASCII. At 10k
events 4,769.8 ms / 12.64 MiB → 1,188.6 ms / 4.25 MiB; at 300k 274,986.8 ms /
369.11 MiB → 39,317.2 ms / 4.25 MiB. `bench/bench_doctor.py --events 10000`
passes its 2000 ms budget. Evidence in
[`docs/features/s58-doctor-prefilter-bench.md`](docs/features/s58-doctor-prefilter-bench.md).

- **Scope:** add a cheap prefilter before `reject_secrets`, or scan in bounded chunks, and
  add `bench/bench_doctor.py --events 10000` with a budget. Measure 0.21.0 first.
- **Tests first:** `doctor` still detects a secret in title, body, why, source, topic,
  keywords and anchor_path; the prefilter never skips a field the corpus marks.
- **Gate:** `tests/test_doctor.py`, full suite, ruff and mypy;
  `bench/bench_doctor.py --events 10000` under the budget.
- **Estimate:** 2 h.
- **Files:** `src/cairn_mem/doctor.py`, `tests/test_doctor.py`, `bench/bench_doctor.py`,
  `docs/BENCHMARKS.md`.
- **Measurement:** before/after `doctor` at 10k and 300k events, with time and peak memory
  written to `docs/BENCHMARKS.md`.

### S59 — Rebuild scale handling (split into independent slices)

**Closed 2026-12-18 (S59a-S59d).** `bench/bench_rebuild.py` baseline: 2,604.5 ms /
25.19 MiB at 10k and 86,566.9 ms / 749.00 MiB at 300k. S59b chose the SQLite temp
table `ORDER BY (ts, line)` above 16 MiB with no cap; S59c implemented it; after:
2,534.1 ms / 25.19 MiB at 10k and 103,611.3 ms / 1.06 MiB at 300k. Evidence in
[`docs/features/s59-rebuild-scale.md`](docs/features/s59-rebuild-scale.md).

The original 4 h slice is split so each part fits one small session. Run them in order:
S59a produces the baseline, S59b records the decision, S59c implements it, and S59d
verifies and closes the work.

#### S59a — Rebuild benchmark and baseline (docs/bench only)

- **Scope:** add a rebuild bench at 10k and 300k synthetic events that reports wall time and
  tracemalloc peak, and record the current baseline without changing product code.
- **Tests first:** none (bench only); keep the existing rebuild tests green.
- **Gate:** `ruff check src tests bench`, `mypy src`, `git diff --check`; the bench exits
  non-zero on its own failure.
- **Estimate:** 45 min.
- **Files:** `bench/bench_rebuild.py`, `docs/BENCHMARKS.md`.
- **Measurement:** baseline wall time and tracemalloc peak at 10k and 300k events on the
  current `main` (post-0.21.0 state), written to `docs/BENCHMARKS.md`.

#### S59b — Decide rebuild scale handling (docs only)

- **Scope:** from the S59a baseline pick one: stream the JSONL into a SQLite temp table and
  `ORDER BY ts`, or enforce a documented event/file cap with a clear error. Record the
  decision, reason and reopening condition in `docs/DECISIONS.md`.
- **Tests first:** none (decision only).
- **Gate:** `git diff --check`; decision cites the S59a numbers.
- **Estimate:** 20 min.
- **Files:** `docs/DECISIONS.md`.
- **Measurement:** one concrete choice and threshold backed by the baseline numbers.

#### S59c — Implement the chosen rebuild behavior

- **Scope:** implement the S59b decision in `Store.rebuild()`: either the temp-table
  `ORDER BY ts` path or the documented cap error. Existing rebuild behavior stays
  unchanged.
- **Tests first:** add the failing test for the chosen scale case or the documented cap
  error; all existing rebuild tests stay green.
- **Gate:** `pytest tests/test_store.py -q`, full suite, ruff and mypy.
- **Estimate:** 1-2 h.
- **Files:** `src/cairn_mem/store.py`, `tests/test_store.py`.
- **Measurement:** new test fails before and passes after; rebuild result unchanged for the
  existing cases.

#### S59d — Verify, measure after and close the slice

- **Scope:** rerun the S59a bench at 10k and 300k after S59c, record before/after wall time
  and tracemalloc peak in `docs/BENCHMARKS.md`, add the evidence note in
  `docs/features/s59-rebuild-scale.md`, and close S59a-S59d in `PLAN.md` and `AGENTS.md`.
- **Tests first:** none (verification/doc slice); full suite must stay green.
- **Gate:** full suite with coverage, `ruff check src tests bench`, `mypy src`,
  `git diff --check`.
- **Estimate:** 30 min.
- **Files:** `docs/BENCHMARKS.md`, `docs/features/s59-rebuild-scale.md`, `PLAN.md`,
  `AGENTS.md`.
- **Measurement:** before/after at 10k and 300k (wall time and tracemalloc peak) and the
  final test count recorded.
