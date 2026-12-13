"""Snapshot of the Claude Code hook's Bash attribution parser.

Writes `tests/hook_bash_snapshot.json` with the tokenizer output and the full
`_bash_analysis` state for a fixed corpus. `tests/test_hook_snapshot.py` compares the
installed asset against it, so a parser refactor (F6) has to keep the behavior identical.

    python bench/hook_snapshot.py          # regenerate the fixture
    python bench/hook_snapshot.py --check  # exit 1 when the fixture is stale
"""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ASSET = ROOT / "src" / "cairn_mem" / "assets" / "stop" / "claude_code.py"
FIXTURE = ROOT / "tests" / "hook_bash_snapshot.json"

# Un comando por caso; los que llevan `\n` van con `\n` literal.
CORPUS = [
    "",
    "echo hi",
    "cairn archive",
    "cairn search x",
    "cairn save",
    "cairn save --topic x --why y --body b",
    "cairn-mem save",
    "cairn.exe save",
    "cairn-mem.exe save",
    "cairn save --personal",
    "cairn save --pers",
    "cairn save --p",
    "cairn save --personal=true",
    '"cairn" save --personal',
    "cairn 'save' --personal",
    'cairn save --why "a;b" --personal',
    "cairn save --why hello\\ world",
    "cairn save --why $X",
    'cairn save --why "$X"',
    'cairn save "$(echo hi)"',
    'cairn save --topic t --why "$(git log -1)"',
    'echo "$(cairn save --personal)"',
    "echo `cairn save`",
    "echo x | xargs cairn save",
    "cairn save; cairn save --personal",
    "cairn save && cairn archive",
    "cairn save || echo x",
    "cairn save | cat",
    "cairn save |& cat",
    "cairn save > out.txt",
    "cairn save >& out.txt",
    "cairn save &> out.txt",
    "cairn save &>> out.txt",
    "cairn save 2>&1",
    "cairn save >>log 2>&1",
    "cairn save 2>/dev/null && echo ok",
    "cairn save # comment",
    "# cairn save\ncairn archive",
    "cairn save \\\n  --personal",
    "cairn save \\",
    "bash -c 'cairn save'",
    "bash -c 'cairn save --personal'",
    'sh -c "cairn save"',
    "bash -o errexit -c 'cairn save'",
    "bash -e -c 'cairn save'",
    "bash -c 'set -e; cairn save'",
    "bash -c 'cairn save' | cat",
    "bash -s <<< 'cairn save'",
    'bash -c "cairn save" --',
    "sh /dev/stdin",
    "eval cairn save",
    "eval -- cairn save --personal",
    'eval "eval cairn save"',
    "builtin export CAIRN_DIR=/tmp/x; cairn save",
    "command -p cairn save",
    "command -- cairn save --personal",
    "CAIRN_DIR=/tmp/x cairn save",
    "CAIRN_DIR= cairn save",
    'CAIRN_DIR="$HOME/.cairn" cairn save',
    "export CAIRN_DIR=/tmp/x; cairn save",
    "export CAIRN_DIR=/tmp/x; cairn save --personal",
    "CAIRN_DIR=/tmp/x export CAIRN_DIR=/tmp/y; cairn save",
    "export CAIRN_DIR=/tmp/x; CAIRN_DIR= cairn save",
    "declare -x CAIRN_DIR=/tmp/x; cairn save",
    "declare -r CAIRN_DIR=/tmp/x; CAIRN_DIR=/tmp/y cairn save",
    "declare -a CAIRN_DIR=(a b); cairn save",
    "declare -i CAIRN_DIR=1; cairn save",
    "declare -i CAIRN_DIR=abc; cairn save",
    "declare -n R=CAIRN_DIR; printf -v R x; cairn save",
    "declare -p CAIRN_DIR; cairn save",
    "readonly CAIRN_DIR=/tmp/x; CAIRN_DIR=/tmp/y cairn save",
    "readonly CAIRN_DIR; cairn save",
    "printf -v CAIRN_DIR %s /tmp/x; cairn save",
    "printf -vR x; cairn save",
    "unset CAIRN_DIR; cairn save",
    "export CAIRN_DIR=/tmp/x; unset CAIRN_DIR; cairn save",
    "set -e; cairn save",
    "set -o pipefail; cairn save | cat",
    "set -e; false; cairn save",
    "set -e; true; cairn save",
    "set -e; npm test; cairn save",
    "set +e; set -e; cairn save",
    "set -q; cairn save",
    "set -o bogus; cairn save",
    "shopt -s lastpipe; cairn save",
    "cd /tmp; cairn save",
    "cd /tmp && cairn save",
    "pushd /tmp; cairn save",
    "pushd /tmp; popd; cairn save",
    "if true; then cairn save; fi",
    "if cairn save; then echo ok; fi",
    "if false; then echo ok; else cairn save; fi",
    "for f in a b; do cairn save; done",
    "while true; do cairn save; break; done",
    "case x in a) cairn save ;; esac",
    "( cairn save )",
    "{ cairn save; }",
    "(cd /tmp && cairn save)",
    "( set -e; false; cairn save )",
    "! cairn save",
    "!! cairn save",
    "{ cairn save; } | cat",
    "(cairn save) | cat",
    "(false; true) || cairn save",
    "(cairn save) && cairn archive",
    "time cairn save",
    "exec cairn save",
    "return 0; cairn save",
    "exit 1; cairn save",
    "cairn save &",
    "cairn save &\ncairn archive",
    "uv run cairn save",
    "uv --directory /tmp/x run cairn save",
    "uv run --directory . cairn save",
    "uv run cairn save --personal",
    "UV_WORKING_DIR=/tmp/x uv run cairn save",
    "uv --directory /tmp/x run --directory . cairn save",
    "uv run --directory",
    "uv run python -c 'cairn save'",
    "pipx run cairn save",
    "pipx run --spec cairn-mem cairn save",
    "sh -c 'uv run cairn save'",
    "bash -c '(cairn save)'",
    'cairn save "unterminated',
    "cairn save $(",
    "((x=1)); cairn save",
    "cairn$ save",
    'cairn" "save',
    "ca\"i\"rn save",
    "\\cairn save",
    "cairn save --why 'a b' --personal",
    "grep 'cairn save' file",
    'git commit -m "cairn save"',
    "cat <<EOF\ncairn save\nEOF",
    "cairn save <> /dev/null",
    "cairn save >| out.txt",
    "cairn save <& 0",
    "set -e; cairn save | cat",
    "set -e; cairn save | false",
    "set -e; ! cairn save | cat",
    "{ export CAIRN_DIR=/tmp/x; }; cairn save",
    "( export CAIRN_DIR=/tmp/x; ); cairn save",
    "( export CAIRN_DIR=/tmp/x; ) || cairn save",
    "{ export CAIRN_DIR=/tmp/x; } | cat; cairn save",
    "export CAIRN_DIR=/tmp/x; { export CAIRN_DIR=; } && true; cairn save",
    "set -e; { set +e; }; false; cairn save",
    "set -e; false; { set +e; }; cairn save",
    "export UV_WORKING_DIR=/tmp/x; {{ export UV_WORKING_DIR=.; }}; uv run cairn save",
    "export UV_WORKING_DIR=/tmp/x; ( export UV_WORKING_DIR=.; ); uv run cairn save",
]


def _load():
    spec = importlib.util.spec_from_file_location("cairn_cc_hook_snapshot", ASSET)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _state_dict(state) -> dict:
    data = {}
    for field in state._fields:
        value = getattr(state, field)
        if isinstance(value, frozenset):
            value = sorted([list(item) for item in value])
        data[field] = value
    return data


def build() -> dict:
    module = _load()
    cases = []
    for command in CORPUS:
        tokens = module._bash_tokens(command)
        analysis = module._bash_analysis(command)
        cases.append(
            {
                "command": command,
                "tokens": tokens,
                "saved": analysis.saved,
                "state": _state_dict(analysis.state),
            }
        )
    return {"version": 1, "cases": cases}


def render(snapshot: dict) -> str:
    return json.dumps(snapshot, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main(argv: list[str]) -> int:
    text = render(build())
    if "--check" in argv:
        current = FIXTURE.read_text(encoding="utf-8") if FIXTURE.exists() else ""
        if current != text:
            print("hook snapshot is stale; run python bench/hook_snapshot.py")
            return 1
        print(f"hook snapshot ok ({len(CORPUS)} cases)")
        return 0
    FIXTURE.write_text(text, encoding="utf-8", newline="\n")
    print(f"wrote {FIXTURE.relative_to(ROOT)} ({len(CORPUS)} cases)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
