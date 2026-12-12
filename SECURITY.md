# Security

## Reporting a vulnerability

Please use GitHub private vulnerability reporting:
https://github.com/DavidPerezOrfila/cairn-mem/security/advisories/new

Do not open a public issue with a working exploit or with real memory contents. You can
expect an initial reply within 7 days.

## Supported versions

Only the latest release on PyPI receives fixes.

## What this project guarantees

- Secrets are rejected, never redacted. Before writing an event, `save` refuses cloud
  keys, `BEGIN ... PRIVATE KEY`, JWTs (`eyJ...`), provider tokens (`ghp_`, `gho_`, `ghu_`,
  `ghs_`, `ghr_`, `github_pat_`, `glpat-`, `sk-proj-`, `sk-ant-`, `AIza`),
  `password|secret|token|api_key` assignments and URLs with `user:pass@`. A rejected save
  writes nothing.
- Memory is local by default. `.cairn/MEMORY.md` and `.cairn/cairn.db` are derived and
  gitignored. `.cairn/events.jsonl` shows up in diffs when you commit it, so treat every
  entry as public to the repository.
- No network, no LLM. The CLI and the MCP server read and write files only.
- MCP writes go through a single store per scope. Concurrent processes appending to
  `.cairn/events.jsonl` are serialized by a cross-process lock on `<file>.lock`
  (`msvcrt.locking` on Windows, `fcntl.flock` elsewhere) around tail repair and one
  `os.write` per event.

## Operational notes

- `cairn purge <id>` rewrites the current `events.jsonl` and leaves `events.jsonl.bak`.
  If the purged content was a secret, rotate the credential. If `events.jsonl` was
  committed/shared, the secret may remain in Git history; purge does not rewrite history.
- Git merge conflicts in `events.jsonl` must be resolved manually. Keep one valid JSON
  event per line and remove conflict markers before running cairn. `merge=union` is not a
  safe default because it can preserve duplicates or invalid semantic ordering.
- `cairn setup` writes an executable hook into the repo when the harness has a measured one
  (Claude Code's `.claude/hooks/cairn_stop.py` plus its `settings.json` entry, OpenCode's
  `.opencode/plugins/cairn-stop/index.ts`, pi's `.pi/extensions/cairn-stop.ts`). The hook
  runs a command on session events and belongs to the repository's trust boundary: review
  it before committing, and use `cairn setup <harness> --no-hook` to write only the MCP
  config and the rules snippet.

Out of scope: the contents of memories you chose to commit, and secrets pasted into an
agent session that never reached `cairn save`.
