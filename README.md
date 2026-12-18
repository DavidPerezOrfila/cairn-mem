<div align="center">

<h1>cairn-mem</h1>

<p><strong>Project memory for coding agents, stored as plain files you can review.</strong></p>

[![PyPI](https://img.shields.io/pypi/v/cairn-mem.svg?cacheSeconds=3600)](https://pypi.org/project/cairn-mem/)
[![Python](https://img.shields.io/pypi/pyversions/cairn-mem)](https://pypi.org/project/cairn-mem/)
[![CI](https://github.com/DavidPerezOrfila/cairn-mem/actions/workflows/ci.yml/badge.svg)](https://github.com/DavidPerezOrfila/cairn-mem/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Dependencies: 0](https://img.shields.io/badge/runtime%20dependencies-0-brightgreen.svg)](pyproject.toml)
[![M8ven Score](https://m8ven.ai/badge/mcp/davidperezorfila-cairn-mem-1iv404)](https://m8ven.ai/mcp/davidperezorfila-cairn-mem-1iv404?s=readme)

[Install](#install) · [Quickstart](#quickstart) · [Agents](#use-it-from-your-agent) · [How it works](#how-it-works) · [Benchmarks](#benchmarks) · [Commands](#commands)

</div>

An agent finishes a session, and the next one starts from zero. You explain again why
the auth flow works that way, which migration is risky, and why the team uses that
commit convention.

Cairn keeps that context in `.cairn/events.jsonl`, inside the repository. Each entry is
a short decision, convention, gotcha or fact, with the reason behind it. A new session
loads a compact summary and searches the rest when it needs it.

<div align="center">
  <img src="docs/assets/cairn-quickstart.gif" alt="cairn init, save, search and render in a terminal" width="880">
</div>

```console
$ cairn save --kind decision --topic storage/fts5 \
    --title "Use FTS5, not embeddings" \
    --body "BM25 over SQLite is enough for 10k memories" \
    --why "The internal query stays under 6 ms"
7a5a07d26632

$ cairn search "fts5"
7a5a07d26632  decision  Use FTS5, not embeddings — BM25 over SQLite is enough for 10k memories
```

There is no daemon, no server and no extra binary. Python 3.10 or newer and the standard
library are enough.

## Why cairn

- Memory you can review. It is plain JSONL in the repo, so shared memory changes go
  through a pull request like any other change.
- Explicit, not magic. The agent writes what it learned and why. No model decides what
  to keep, and there are no embeddings or hidden pipeline.
- Portable. A CLI for any harness with a shell, plus an MCP server for clients that speak
  the protocol.
- Fast where it matters. A search through 10k memories takes a few milliseconds over MCP.
- Local by default. Nothing leaves the machine unless you run `cairn init --share`.
- Deterministic. The same store and the same query give the same ranking. Nothing depends
  on a model or a network call.

## Install

```bash
uv tool install cairn-mem     # or: pipx install cairn-mem

# development
pip install -e ".[dev]"
```

Cairn needs Python 3.10+ and no third-party runtime dependencies. The `dev` extra adds
pytest, pytest-cov, ruff and mypy. It also needs SQLite with FTS5, which ships with the usual CPython
builds on Linux, macOS and Windows.

### Upgrade

```bash
uv tool upgrade cairn-mem     # or: pipx upgrade cairn-mem
pip install -U cairn-mem      # a plain pip install
```

Every package manager replaces the installed version in place; there is no uninstall
step. Cairn has no self-update command on purpose: it would need network access and would
have to guess which install to replace. `cairn doctor` reports when two `cairn` binaries
are on `PATH`.

## Quickstart

Create the store for the current repository:

```bash
cairn init                 # .cairn/ here, local-only
cairn init --share         # version events.jsonl so the team shares memory
```

Save something worth keeping:

```bash
cairn save \
  --kind gotcha \
  --topic auth/redirect \
  --title "OAuth callback must match exactly" \
  --body "redirect_uri is compared byte for byte; trailing slashes fail" \
  --why "Spent two hours debugging a 400 from the provider" \
  --anchor src/auth.py
```

`--anchor` stores a hash of an existing file. If the file changes later, the memory is
flagged for review instead of quietly going stale.

Find it again:

```bash
cairn search "oauth redirect"                # id, kind, topic, title, snippet, stale flag
cairn get a1b2c3d4e5f6                       # full memory, including the reason
cairn check                                  # memories whose anchor file changed
cairn session save --summary "## Goal ..."   # long recap, kept out of MEMORY.md
cairn save --kind convention --title "Commits in LF" --body "every repo" --personal
                                             # knowledge shared by every repo
```

`search` covers the project and your personal scope at once and tags each result with
`scope` (`[personal]` in text). Add `--project` or `--personal` to restrict it to one
scope.

Anything you would otherwise repeat in the next session belongs here. Task state, logs
and chat transcripts do not.

## Use it from your agent

### MCP

One process, eight tools (`save`, `search`, `get`, `context`, `save_session`, `archive`,
`session_list`, `session_get`), JSON-RPC over stdio:

```json
{
  "mcpServers": {
    "cairn": { "command": "cairn", "args": ["mcp"] }
  }
}
```

The server keeps the SQLite index open, so a tool call costs a few milliseconds instead
of paying Python startup every time. `save` and `save_session` accept
`"scope": "personal"`. `search` takes `"scope": "project" | "personal" | "all"`
(the default is `all`). `context` returns `MEMORY.md` plus the project's last session
recap, so a new session starts where the previous one stopped. `session_list` and
`session_get` reach older recaps without touching the current context, and `archive`
retires a memory that no longer applies.

### Any other harness

`cairn setup claude-code` writes `.mcp.json`, appends the snippet to `CLAUDE.md`, and
installs the measured `Stop` hook as `.claude/hooks/cairn_stop.py`, registering it in
`.claude/settings.json`; `cairn setup opencode` writes `opencode.json`
(`mcp.servers.cairn`), `AGENTS.md` and the measured `Stop` hook
(`.opencode/plugins/cairn-stop/index.ts`: one prompt per session when a turn ends without a
`save`). Both merge into an existing config, keep their own other keys, and are idempotent.
Use `--dir <path>` to configure another root. If `CLAUDE.md` already imports `@AGENTS.md`,
`setup claude-code` skips the snippet (and removes a block an older setup left there), so
Claude does not read the rules twice. The Claude Code hook pairs `SessionStart` with `Stop`,
and its setup adds `.cairn-nudge/` to the root `.gitignore`. `cairn setup pi` writes
`.pi/mcp.json`, appends the same snippet to `AGENTS.md` and installs the measured hook as
`.pi/extensions/cairn-stop.ts`.

The hook is executable code that runs on session events, so it sits inside the repository's
trust boundary: review the hook file before committing it, and use `--no-hook` to write only
the MCP config and the rules snippet.

For anything else, copy the snippet from
[`docs/AGENT_SNIPPET.md`](docs/AGENT_SNIPPET.md) into your `AGENTS.md` or `CLAUDE.md`. The
agent reads `MEMORY.md` at the start of a task, searches before writing, and saves only
what is worth keeping. If the harness cannot run `cairn`, `cairn export --out MEMORY.md`
writes the same knowledge as plain Markdown.

## How it works

```text
agent ── MCP or shell ──> cairn ──> .cairn/events.jsonl     (truth, append-only)
                                    ├── .cairn/sessions.jsonl (long recaps)
                                    ├── cairn.db            (derived, FTS5)
                                    └── MEMORY.md           (L0, <= 3000 chars)
```

`MEMORY.md` is the compact summary an agent reads at startup. It is built round-robin
across kinds, so a noisy kind cannot push the others out of the budget. Each line shows
the topic key when the entry has one.

| Level | What | Size |
|---|---|---|
| L0 | `.cairn/MEMORY.md`, loaded at startup | ≤ 3000 characters |
| L1 | `cairn search "<terms>"` | about 50 tokens per result |
| L2 | `cairn get <id>` | full entry, body ≤ 500 characters |

Search covers the title, body, reason, topic key and anchor path, so `storage/fts5` or
`src/auth.py` find the entry without remembering the title.

Only `events.jsonl` is the source of truth. `cairn.db` is rebuilt automatically when it
is missing or out of date. `MEMORY.md` is regenerated by `save`, `archive`, `rebuild` or
`cairn render`. `sessions.jsonl` is append-only and local: session recaps are continuity,
not curated memory.

An entry can point to a file with `--anchor`. Cairn stores a hash of that file and flags
the entry with `⚠ review` when the file changes. Stale entries are never deleted or
hidden automatically. `cairn archive <id>` is the explicit way to retire one. Saving with
the same `topic` supersedes the previous entry, so the list stays current.

## What it stores

Four kinds, with a title of at most 200 characters and a body of at most 500:

| Kind | Use it for |
|---|---|
| `decision` | A choice and its reason: storage, architecture, a library |
| `convention` | How this repo does things: naming, commits, structure |
| `gotcha` | A trap that cost time, such as a platform quirk or an API failure |
| `fact` | Stable context that is not obvious from the code |

Cairn refuses text that looks like a secret, such as cloud keys, private keys, JWTs,
`password = ...` or URLs with credentials. It does not redact them silently.

## How it compares

Memory tools usually keep entries in a local database and let a model decide what to
save. That works until you need to review the memory, share it with a teammate, or explain
why the agent believes something.

| | Database-backed memory tools | cairn-mem |
|---|---|---|
| Storage | Local database, outside the repo | `.cairn/events.jsonl`, plain text |
| Review | Open the database | Read the diff in a pull request |
| Sharing | Export and import | `git clone`, or local-only by default |
| Who writes | Often an LLM extracts a summary | The agent writes what it learned, with a reason |
| Output | Varies with the model | Deterministic ranking, no model in the loop |
| Runtime | A server or a separate binary | Python standard library |

## Commands

| Command | Purpose |
|---|---|
| `cairn init [--share]` | Create `.cairn/`; `--share` versions `events.jsonl` |
| `cairn save` | Store a decision, convention, gotcha or fact (`--keywords` adds synonyms for search) |
| `cairn search "terms"` | Ranked active memories from project and personal scope (`--project`/`--personal`, `--kind`, `--topic`, `--stale`) |
| `cairn get <id>` | Full memory |
| `cairn archive <id>` | Stop returning a memory (either scope) |
| `cairn pin <id>` | Render a human-chosen memory first in `MEMORY.md` (max 5, CLI only) |
| `cairn unpin <id>` | Remove a pin |
| `cairn purge <id>` | Delete every event of a memory and leave `events.jsonl.bak` |
| `cairn topics` | List active `topic_key`s with their count |
| `cairn history <topic>` | Every version of a `topic_key`, with its status |
| `cairn check [--personal]` | List memories whose anchor changed |
| `cairn render [--personal]` | Regenerate and print `MEMORY.md` |
| `cairn rebuild [--personal]` | Rebuild the index from `events.jsonl` |
| `cairn session save\|list\|get [--personal]` | Session recaps, separate from curated memory |
| `cairn import legacy --db <path> [--dry-run]` | Migrate observations from another SQLite store |
| `cairn doctor [--personal]` | Check SQLite/FTS5, JSONL lines, DB sync, L0 budget, stale anchors, `.gitignore` and duplicate installs |
| `cairn setup claude-code\|opencode\|pi [--dir <path>] [--no-hook]` | Write the MCP config, the rules snippet and the measured `Stop` hook (Claude Code settings + hook file; OpenCode plugin; pi extension) |
| `cairn export [--personal] [--sessions N] [--out <path>]` | Dump active memory (and recaps) as Markdown for a harness without cairn |
| `cairn mcp [--read-only]` | Serve MCP over stdio; `--read-only` serves only the read tools |

`--json` is available on `save`, `search`, `get`, `check`, `topics`, `history`,
`session`, `doctor` and `import` for agent consumption. `--personal` selects the personal scope on `save`,
`search`, `rebuild`, `render`, `check`, `session`, `doctor` and `export`; `search` also
takes `--project`. `search` spans both scopes by default, and `get` and `archive` check
both stores. `cairn --version` prints the installed version.

The CLI, `doctor` and `setup` speak English. Set `CAIRN_LANG=es` for Spanish. The
agent-facing surface (L0 and MCP) is English only, so a tool error does not change
language with your environment.

## Benchmarks

Windows 11, 10k memories, idle CPU, 2026-11-04. CLI numbers include Python startup. MCP
numbers are in-process tool calls. You can see [all measurements](docs/BENCHMARKS.md):

| Operation | p95 |
|---|---|
| `cairn search` via CLI (project + personal) | 309.3 ms |
| `cairn save` via CLI, summary render included | 329.6 ms |
| `search` via MCP tool call | 6.6 ms |
| `save` via MCP tool call | 17.9 ms |
| `context` via MCP tool call | 12.4 ms |
| Internal FTS5 query | 4.5 ms |

Retrieval precision@3 on the bundled golden set is 30/30. A small paired test, 8 tasks run
twice, went from 0/16 correct answers and 26,826 tokens without memory to 16/16 and 20,982
tokens with it. The sample is too small to prove much, but the direction was consistent
([details](docs/AB_RESULTS.md)).

## Migrating from another memory store

```bash
cairn import legacy --db <path> --dry-run   # counts without writing
cairn import legacy --db <path>             # project rows to .cairn/, global rows to ~/.cairn
```

Running it again is a no-op, because ids are derived from the source observation id.

## Design choices

Saving is explicit. No model decides what to keep, and nothing calls an LLM, so the same
store and query produce the same ranking.

Memory stays local unless you run `cairn init --share`. Internal context does not leave
the machine by default.

The JSONL format and anchor hashes work the same on Linux, macOS and Windows. Anchor
hashes normalize CRLF to LF. CI runs the suite on all three systems and on Python 3.10
and 3.14.

New capabilities need a measurement that justifies them. `hits`, decay, embeddings and
passive capture stay in the backlog until a benchmark or a real user shows a gap
([`PLAN.md`](PLAN.md)).

## Troubleshooting

### Git merge conflicts in `.cairn/events.jsonl`

`events.jsonl` is append-only truth. If two branches append events and Git cannot merge
them cleanly, resolve the conflict manually and keep **one valid JSON event per line**.
Do not leave `<<<<<<<`, `=======` or `>>>>>>>` markers in the file. `cairn doctor` and
`cairn rebuild` fail with an actionable conflict-marker error until the file is repaired.

Avoid `merge=union` as a default driver for `events.jsonl`: it can silently keep both
sides of a conflict and produce duplicate or semantically invalid event order. After
resolving a conflict, run `cairn doctor` (and `cairn rebuild` if needed) before pushing.

## Development

```bash
pip install -e ".[dev]"
pytest -q
ruff check src tests bench
mypy src
python bench/bench_mcp.py --reps 20
```

See [`PLAN.md`](PLAN.md) for milestones, [`CHANGELOG.md`](CHANGELOG.md) for the released
rounds, [`docs/DESIGN.md`](docs/DESIGN.md) for the design and
[`docs/DECISIONS.md`](docs/DECISIONS.md) for the reasoning behind each trade-off.

## Contributing

Issues and pull requests are welcome. Keep changes small, add a test for behavior changes,
and run `pytest -q` plus `ruff check src tests bench` before opening a PR. The PR template
lists the full checklist, and [`AGENTS.md`](AGENTS.md) documents the project conventions.

## License

MIT. See [`LICENSE`](LICENSE).
