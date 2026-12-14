"""Cobertura directa del hook de Claude Code instalado por setup."""

import importlib.util
import io
import json

import pytest

from cairn_mem.setup import CC_HOOK_ASSET


@pytest.fixture
def hook(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("cairn_cc_hook", CC_HOOK_ASSET)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(
        module, "__file__", str(tmp_path / ".claude" / "hooks" / "cairn_stop.py")
    )
    return module


def _write_transcript(path, records):
    path.write_text(
        "".join(json.dumps(record) + "\n" for record in records),
        encoding="utf-8",
        newline="\n",
    )


def _tool_records(name, tool_input, *, identifier="tool-1", is_error=False):
    return [
        {
            "type": "assistant",
            "message": {
                "content": [
                    {
                        "type": "tool_use",
                        "id": identifier,
                        "name": name,
                        "input": tool_input,
                    }
                ]
            },
        },
        {
            "type": "user",
            "message": {
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": identifier,
                        "is_error": is_error,
                    }
                ]
            },
        },
    ]


def _run_main(hook, monkeypatch, capsys, payload):
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps(payload)))
    hook.main()
    return capsys.readouterr().out


def test_saves_counts_only_valid_save_events(hook, tmp_path):
    events = tmp_path / ".cairn" / "events.jsonl"
    events.parent.mkdir()
    events.write_text(
        '\n{"op":"save"}\n[]\nnull\nnot-json\n{"op":"archive"}\n{"op":"save"}\n',
        encoding="utf-8",
    )
    assert hook._saves(tmp_path) == 2
    events.unlink()
    assert hook._saves(tmp_path) == 0
    events.mkdir()
    assert hook._saves(tmp_path) == 0


@pytest.mark.parametrize(
    ("text", "expected"), [("0\n", 0), (" 12 \n", 12), ("bad", None), ("-1", None)]
)
def test_read_count_accepts_only_non_negative_integers(hook, tmp_path, text, expected):
    path = tmp_path / "count"
    path.write_text(text, encoding="utf-8")
    assert hook._read_count(path) == expected
    assert hook._read_count(tmp_path / "missing") is None


@pytest.mark.parametrize(
    ("token", "expected"),
    [
        ("cairn", "cairn"),
        ("CAIRN.EXE", "cairn.exe"),
        ('"C:\\Program Files\\cairn.exe"', "cairn.exe"),
        ("'/usr/local/bin/cairn-mem'", "cairn-mem"),
    ],
)
def test_command_name_normalizes_shell_spellings(hook, token, expected):
    assert hook._command_name(token) == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        # Direct project saves, wrappers and simple separators.
        ("cairn save", True),
        ("cairn save --kind fact --why y", True),
        ("cairn-mem save", True),
        ("cairn.exe save", True),
        ("cairn-mem.exe save", True),
        ('"cairn" save', True),
        ("cairn 'save'", True),
        ("/usr/bin/cairn save", True),
        ("builtin cairn save", True),
        ("command -p cairn save", True),
        ("builtin command -- cairn save", True),
        ("cairn save; cairn search x", True),
        ("echo hi; cairn save", True),
        ("false; cairn save", True),
        ("cairn save --personal; cairn save", True),
        ("cairn save # --personal", True),
        ("cairn save # --personal\ncairn archive", True),
        ("cairn save > out.txt", True),
        ("cairn save 2>&1", True),
        ("cairn save <& 0", True),
        ("cairn save &> out.txt", True),
        ("cairn save >& out.txt", True),
        ("cairn save >>log 2>&1", True),
        ("cairn save <> /dev/null", True),
        ("cairn save >| out.txt", True),
        ("cairn save \\\n --topic x", True),
        ("cairn save --body \\> --topic x", True),
        ('cairn save --why "a;b"', True),
        ('cairn save --body "$(date)"', True),
        ('cairn save --topic t --why "$(git log -1)"', True),
        ("CAIRN_DIR= cairn save", True),
        ("\\cairn save", True),
        # Definite non-cairn commands and definite personal saves.
        ("", False),
        ("# comment", False),
        ("echo hi", False),
        ("echo cairn save", False),
        ("grep 'cairn save' file", False),
        ('git commit -m "cairn save"', False),
        ("cairn", False),
        ("cairn search x", False),
        ("cairn archive", False),
        ("cairn --version", False),
        ("command -v cairn", False),
        ("builtin", False),
        ("cairn save --personal", False),
        ("cairn save --pers", False),
        ("cairn save --p", False),
        ("cairn save --personal=true", False),
        ('cairn save "--personal"', False),
        ("cairn 'save' --personal", False),
        ('cairn save --why "a;b" --personal', False),
        ("cairn save --person\\al --body y", False),
        ("cairn save --body \\> --personal", False),
        ("cairn save \\\n --personal", False),
        ("command -- cairn save --personal", False),
        ('echo "$(cairn save --personal)"', False),
        ("CAIRN_DIR=/tmp/x cairn save", False),
        ("CAIRN_DIR=/tmp/x cairn search", False),
        # Anything outside the grammar is ambiguous: the project delta decides.
        ("cairn save && echo ok", None),
        ("cairn save || echo x", None),
        ("cairn save | cat", None),
        ("cairn save |& cat", None),
        ("cairn save &", None),
        ("cairn save &\ncairn archive", None),
        ("( cairn save )", None),
        ("(cairn save)", None),
        ("{ cairn save; }", None),
        ("{ cairn save; } | cat", None),
        ("cairn save && cairn archive", None),
        ("if true; then cairn save; fi", None),
        ("if cairn save; then echo ok; fi", None),
        ("for f in a b; do cairn save; done", None),
        ("while true; do cairn save; done", None),
        ("case x in a) cairn save ;; esac", None),
        ("! cairn save", None),
        ("!! cairn save", None),
        ("time cairn save", None),
        ("exec cairn save", None),
        ("return 0; cairn save", None),
        ("exit 0; cairn save", None),
        ("set -e; cairn save", None),
        ("shopt -s lastpipe; cairn save", None),
        ("cd /tmp; cairn save", None),
        ("pushd /tmp; cairn save", None),
        ("popd; cairn save", None),
        ("export CAIRN_DIR=/tmp/x; cairn save", None),
        ("unset CAIRN_DIR; cairn save", None),
        ("declare CAIRN_DIR=/tmp/x; cairn save", None),
        ("typeset CAIRN_DIR=/tmp/x; cairn save", None),
        ("local CAIRN_DIR=/tmp/x; cairn save", None),
        ("readonly CAIRN_DIR=/tmp/x; cairn save", None),
        ("printf -v CAIRN_DIR %s /tmp; cairn save", None),
        ("trap 'exit' EXIT; cairn save", None),
        ("eval cairn save", None),
        ("eval -- cairn save --personal", None),
        ("bash -c 'cairn save'", None),
        ('sh -c "cairn save"', None),
        ("bash -s 'cairn save --body y'", None),
        ("builtin export CAIRN_DIR=/tmp/x; cairn save", None),
        ("builtin exit 0; cairn save", None),
        ("uv run cairn save", None),
        ("pipx run cairn save", None),
        ("env FOO=1 cairn save", None),
        ("xargs cairn save", None),
        ("CAIRN_DIR=/tmp/x; cairn save", None),
        ("CAIRN_DIR=/tmp/x builtin", None),
        ('CAIRN_DIR="$HOME/.cairn" cairn save', None),
        ("CAIRN_DIR+=/tmp cairn save", None),
        ("cairn $ACTION", None),
        ("$CAIRN save", None),
        ("cairn save --why $X", None),
        ('cairn save "$(echo hi)"', None),
        ("echo $(cairn save)", None),
        ("echo `cairn save`", None),
        ('cairn save --body "$(cairn save)"', None),
        ("cairn save --why {a,b}", None),
        ('cairn save "unterminated', None),
        ("cairn save $(", None),
        ('ca"i"rn save', None),
        ('cairn" "save', None),
        ("cat <<EOF\ncairn save\nEOF", None),
        ("((x=1)); cairn save", None),
    ],
)
def test_bash_save_classifies_the_safe_grammar(hook, command, expected):
    assert hook._bash_save(command) is expected


@pytest.mark.parametrize(
    ("tokens", "expected"),
    [
        ([], False),
        (["--body", "$X"], None),
        (["--body=$X"], None),
        (['--body="$X"'], False),
        (["--personal"], True),
        (["--pers"], True),
        ([f"--p{'x' * 20}"], False),
        (["--person\\al"], True),
        (["$OPTION"], None),
        (['"$OPTION"'], None),
    ],
)
def test_personal_option_marks_unquoted_expansions_ambiguous(hook, tokens, expected):
    assert hook._personal_option(tokens) is expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("CAIRN_DIR=/tmp/x cairn save", False),
        ("CAIRN_DIR= cairn save", True),
        ("CAIRN_DIR=. cairn save", None),
        ("CAIRN_DIR=.. cairn save", None),
        ("CAIRN_DIR+=/tmp cairn save", None),
        ("CAIRN_DIR=$HOME/.cairn cairn save", None),
        ("CAIRN_DIR=/tmp/a CAIRN_DIR= cairn save", True),
        ("CAIRN_DIR= CAIRN_DIR=/tmp/a cairn save", False),
        ("OTHER=/tmp/x cairn save", True),
    ],
)
def test_bash_save_compares_cairn_dir_with_project_data_dir(
    hook, command, expected
):
    assert hook._bash_save(command) is expected


def test_bash_save_accepts_cairn_dir_pointing_at_project_data_dir(
    hook, tmp_path
):
    target = (tmp_path / ".cairn").as_posix()
    assert hook._bash_save(f"CAIRN_DIR={target} cairn save") is True
    assert hook._bash_save(f"CAIRN_DIR={tmp_path.as_posix()} cairn save") is False


def test_bash_save_bounds_substitution_recursion(hook):
    assert hook._bash_save("cairn save", depth=hook.MAX_PARSE_DEPTH) is None
    assert (
        hook._bash_save("echo $(cairn save)", depth=hook.MAX_PARSE_DEPTH - 1) is None
    )


def test_segment_save_handles_prefixes_and_assignment_only_segments(hook):
    assert hook._segment_save(["builtin", "command", "-p", "cairn", "save"], 0) is True
    assert hook._segment_save(["CAIRN_DIR=/tmp"], 0) is None
    assert hook._segment_save(["OTHER=1"], 0) is False
    assert hook._split_commands(["cairn", "save", "&&", "x"]) is None
    assert hook._split_commands(["cairn", "save", ";", "\n"]) == [["cairn", "save"]]


@pytest.mark.parametrize(
    ("name", "tool_input", "expected"),
    [
        ("mcp__cairn__save", {}, True),
        ("mcp__cairn__save", {"scope": "personal"}, False),
        ("mcp__cairn__save", [], None),
        ("Bash", {"command": "cairn save"}, True),
        ("Bash", {"command": "cairn save --personal"}, False),
        ("Bash", {"command": 7}, None),
        ("Bash", [], None),
        ("Read", {}, False),
    ],
)
def test_project_tool_save_classifies_mcp_and_bash(hook, name, tool_input, expected):
    assert hook._project_tool_save(name, tool_input) is expected


@pytest.mark.parametrize(
    ("name", "tool_input", "is_error", "expected"),
    [
        ("mcp__cairn__save", {}, False, True),
        ("Bash", {"command": "cairn save"}, False, True),
        ("mcp__cairn__save", {}, True, False),
        ("mcp__cairn__save", {"scope": "personal"}, False, False),
        ("Bash", {"command": "cairn save --personal"}, False, False),
        ("Read", {}, False, False),
        ("mcp__cairn__save", [], False, None),
        ("Bash", {"command": 7}, False, None),
    ],
)
def test_transcript_save_requires_a_successful_project_result(
    hook, tmp_path, name, tool_input, is_error, expected
):
    transcript = tmp_path / "transcript.jsonl"
    _write_transcript(transcript, _tool_records(name, tool_input, is_error=is_error))
    assert hook._transcript_save(str(transcript)) is expected


def test_transcript_save_ignores_malformed_and_unrelated_records(hook, tmp_path):
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text(
        "not-json\n[]\nnull\n"
        '{"type":"system","message":{"content":[]}}\n'
        '{"type":"assistant","message":null}\n'
        '{"type":"assistant","message":{"content":"text"}}\n'
        '{"type":"assistant","message":{"content":[1,{"type":"text"}]}}\n',
        encoding="utf-8",
    )
    assert hook._transcript_save(str(transcript)) is False


@pytest.mark.parametrize(
    "records",
    [
        [{"type": "assistant", "message": {"content": [{"type": "tool_use"}]}}],
        [
            {
                "type": "user",
                "message": {"content": [{"type": "tool_result"}]},
            }
        ],
        [
            {
                "type": "user",
                "message": {
                    "content": [{"type": "tool_result", "tool_use_id": "unknown"}]
                },
            }
        ],
    ],
)
def test_transcript_save_marks_malformed_tool_results_uncertain(
    hook, tmp_path, records
):
    transcript = tmp_path / "transcript.jsonl"
    _write_transcript(transcript, records)
    assert hook._transcript_save(str(transcript)) is None


def test_transcript_save_honors_offsets_and_unreadable_paths(hook, tmp_path):
    transcript = tmp_path / "transcript.jsonl"
    _write_transcript(transcript, _tool_records("mcp__cairn__save", {}))
    offset = transcript.stat().st_size
    assert hook._transcript_save(str(transcript), offset) is False
    assert hook._transcript_save(str(transcript), offset + 1) is None
    assert hook._transcript_save(str(transcript), -1) is None
    assert hook._transcript_save(str(tmp_path / "missing")) is None
    assert hook._transcript_save("") is None
    assert hook._transcript_save(None) is None

    with transcript.open("a", encoding="utf-8", newline="\n") as handle:
        handle.write(
            json.dumps(
                {
                    "type": "assistant",
                    "message": {
                        "content": [
                            {
                                "type": "tool_use",
                                "id": "new",
                                "name": "mcp__cairn__save",
                                "input": {},
                            }
                        ]
                    },
                }
            )
            + "\n"
        )
        handle.write(
            json.dumps(
                {
                    "type": "user",
                    "message": {
                        "content": [{"type": "tool_result", "tool_use_id": "new"}]
                    },
                }
            )
            + "\n"
        )
    assert hook._transcript_save(str(transcript), offset) is True


def test_session_transcript_save_rejects_missing_or_invalid_offsets(hook, tmp_path):
    state = tmp_path / ".cairn-nudge"
    state.mkdir()
    transcript = tmp_path / "transcript.jsonl"
    _write_transcript(transcript, _tool_records("mcp__cairn__save", {}))
    assert hook._session_transcript_save(state, "s", str(transcript)) is None
    (state / "s.offset").write_text("bad\n", encoding="utf-8")
    assert hook._session_transcript_save(state, "s", str(transcript)) is None
    (state / "s.offset").write_text("-1\n", encoding="utf-8")
    assert hook._session_transcript_save(state, "s", str(transcript)) is None
    (state / "s.offset").write_text("0\n", encoding="utf-8")
    assert hook._session_transcript_save(state, "s", str(transcript)) is True


def test_session_transcript_save_rejects_a_symlink_offset(hook, tmp_path, monkeypatch):
    state = tmp_path / ".cairn-nudge"
    state.mkdir()
    offset = state / "s.offset"
    monkeypatch.setattr(hook.Path, "is_symlink", lambda path: path == offset)
    assert hook._session_transcript_save(state, "s", "unused") is None
    assert not offset.exists()


def test_transcript_size_handles_missing_and_non_string_paths(hook, tmp_path):
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text("", encoding="utf-8")
    assert hook._transcript_size(str(transcript)) == 0
    assert hook._transcript_size(str(tmp_path / "missing")) is None
    assert hook._transcript_size(None) is None


def test_start_session_preserves_baseline_and_updates_offset(hook, tmp_path):
    events = tmp_path / ".cairn" / "events.jsonl"
    events.parent.mkdir()
    events.write_text('{"op":"save"}\n', encoding="utf-8")
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text("", encoding="utf-8")
    state = tmp_path / ".cairn-nudge"

    hook._start_session(tmp_path, state, "s", str(transcript), "startup")
    assert (state / "s.baseline").read_text(encoding="utf-8") == "1\n"
    assert (state / "s.offset").read_text(encoding="utf-8") == "0\n"

    transcript.write_text("new history\n", encoding="utf-8")
    hook._start_session(tmp_path, state, "s", str(transcript), "resume")
    assert (state / "s.baseline").read_text(encoding="utf-8") == "1\n"
    assert (state / "s.offset").read_text(
        encoding="utf-8"
    ) == f"{transcript.stat().st_size}\n"

    hook._start_session(tmp_path, state, "s", str(transcript), "compact")
    assert (state / "s.offset").read_text(
        encoding="utf-8"
    ) == f"{transcript.stat().st_size}\n"
    hook._start_session(tmp_path, state, "s", None, "resume")
    assert not (state / "s.offset").exists()


@pytest.mark.parametrize("target", ["state", "baseline", "offset"])
def test_start_session_refuses_symlink_state(hook, tmp_path, monkeypatch, target):
    state = tmp_path / ".cairn-nudge"
    if target != "state":
        state.mkdir()
    link = state if target == "state" else state / f"s.{target}"
    monkeypatch.setattr(hook.Path, "is_symlink", lambda path: path == link)
    hook._start_session(tmp_path, state, "s", None, "startup")
    assert not link.exists()


def test_append_log_appends_and_ignores_write_failures(hook, tmp_path):
    log = tmp_path / ".cairn-nudge.log"
    hook._append_log(log, "one")
    hook._append_log(log, "two")
    assert log.read_text(encoding="utf-8") == "one\ntwo\n"
    log.unlink()
    log.mkdir()
    hook._append_log(log, "ignored")
    assert log.is_dir()


def test_append_log_refuses_symlinks(hook, tmp_path, monkeypatch):
    log = tmp_path / ".cairn-nudge.log"
    log.write_text("outside\n", encoding="utf-8")
    monkeypatch.setattr(hook.Path, "is_symlink", lambda path: path == log)
    hook._append_log(log, "ignored")
    assert log.read_text(encoding="utf-8") == "outside\n"


def test_main_ignores_invalid_json_payloads(hook, monkeypatch, capsys, tmp_path):
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO("{"))
    hook.main()
    assert capsys.readouterr().out == ""
    assert not (tmp_path / ".cairn-nudge").exists()


@pytest.mark.parametrize("payload", [[], None, "text", 7, True])
def test_main_ignores_non_object_payloads(hook, monkeypatch, capsys, tmp_path, payload):
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
    assert not (tmp_path / ".cairn-nudge").exists()


@pytest.mark.parametrize("session", ["", "../escape", "x" * 201, None, 7])
def test_main_rejects_invalid_session_ids(hook, monkeypatch, capsys, tmp_path, session):
    payload = {"session_id": session, "hook_event_name": "Stop"}
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
    assert not (tmp_path / ".cairn-nudge").exists()


def test_main_session_start_records_baseline_and_offset(
    hook, monkeypatch, capsys, tmp_path
):
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text("", encoding="utf-8")
    payload = {
        "session_id": "s",
        "hook_event_name": "SessionStart",
        "transcript_path": str(transcript),
    }
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
    state = tmp_path / ".cairn-nudge"
    assert (state / "s.baseline").read_text(encoding="utf-8") == "0\n"
    assert (state / "s.offset").read_text(encoding="utf-8") == "0\n"


@pytest.mark.parametrize(
    "payload",
    [
        {"session_id": "s", "hook_event_name": "Other"},
        {"session_id": "s", "hook_event_name": "Stop", "stop_hook_active": True},
    ],
)
def test_main_ignores_other_events_and_hook_continuations(
    hook, monkeypatch, capsys, tmp_path, payload
):
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
    assert not (tmp_path / ".cairn-nudge").exists()


def test_main_nudges_once_and_logs_the_session(hook, monkeypatch, capsys, tmp_path):
    payload = {"session_id": "s", "hook_event_name": "Stop"}
    first = _run_main(hook, monkeypatch, capsys, payload)
    assert json.loads(first) == {"decision": "block", "reason": hook.NUDGE}
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
    assert (tmp_path / ".cairn-nudge.log").read_text(encoding="utf-8") == "s\n"


def test_main_does_not_nudge_after_a_new_project_save(
    hook, monkeypatch, capsys, tmp_path
):
    events = tmp_path / ".cairn" / "events.jsonl"
    events.parent.mkdir()
    events.write_text('{"op":"save"}\n', encoding="utf-8")
    payload = {"session_id": "s", "hook_event_name": "Stop"}
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
    assert not (tmp_path / ".cairn-nudge.log").exists()


@pytest.mark.parametrize(
    ("name", "tool_input", "is_error"),
    [
        ("mcp__cairn__save", {"scope": "personal"}, False),
        ("Bash", {"command": "cairn save --personal"}, False),
        ("Bash", {"command": "cairn save --body \\> --personal"}, False),
        (
            "Bash",
            {"command": "echo $(echo cairn); cairn save --body y --personal"},
            False,
        ),
        (
            "Bash",
            {"command": 'cairn save --body x "--per\\\nsonal"'},
            False,
        ),
        ("Bash", {"command": 'cairn save --body "$(date)" --personal'}, False),
        ("Bash", {"command": "cairn save --person\\al --body y"}, False),
        (
            "Bash",
            {"command": "echo $(date); cairn save --body y --personal"},
            False,
        ),
        ("mcp__cairn__save", {}, True),
    ],
)
def test_main_nudges_when_project_save_is_personal_or_failed(
    hook, monkeypatch, capsys, tmp_path, name, tool_input, is_error
):
    events = tmp_path / ".cairn" / "events.jsonl"
    events.parent.mkdir()
    events.write_text('{"op":"save"}\n', encoding="utf-8")
    transcript = tmp_path / "transcript.jsonl"
    _write_transcript(transcript, _tool_records(name, tool_input, is_error=is_error))
    state = tmp_path / ".cairn-nudge"
    state.mkdir()
    (state / "s.baseline").write_text("0\n", encoding="utf-8")
    (state / "s.offset").write_text("0\n", encoding="utf-8")
    payload = {
        "session_id": "s",
        "hook_event_name": "Stop",
        "transcript_path": str(transcript),
    }
    assert (
        json.loads(_run_main(hook, monkeypatch, capsys, payload))["decision"] == "block"
    )


@pytest.mark.parametrize(
    "command",
    [
        "cairn save --body $(printf x) --personal",
        "set -e; cairn save --body y --personal",
        "bash -s 'cairn save --body y'",
        "builtin exit 0; cairn save --body y",
        "export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
        "declare -x CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
        "trap 'exit 0' EXIT; X=1 set -e; false; cairn save --body y",
        "cairn save && echo ok",
        "cd /tmp; cairn save --body y",
    ],
)
def test_main_uses_project_delta_for_ambiguous_bash_commands(
    hook, monkeypatch, capsys, tmp_path, command
):
    events = tmp_path / ".cairn" / "events.jsonl"
    events.parent.mkdir()
    transcript = tmp_path / "transcript.jsonl"
    _write_transcript(transcript, _tool_records("Bash", {"command": command}))
    state = tmp_path / ".cairn-nudge"
    state.mkdir()
    (state / "s.baseline").write_text("0\n", encoding="utf-8")
    (state / "s.offset").write_text("0\n", encoding="utf-8")
    payload = {
        "session_id": "s",
        "hook_event_name": "Stop",
        "transcript_path": str(transcript),
    }
    events.write_text('{"op":"save"}\n', encoding="utf-8")
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
    events.write_text("", encoding="utf-8")
    assert json.loads(_run_main(hook, monkeypatch, capsys, payload))["decision"] == "block"


def test_main_attributes_overlapping_saves_to_their_session(
    hook, monkeypatch, capsys, tmp_path
):
    transcript = tmp_path / "transcript.jsonl"
    transcript.write_text("", encoding="utf-8")
    for session in ("a", "b"):
        payload = {
            "session_id": session,
            "hook_event_name": "SessionStart",
            "transcript_path": str(transcript),
        }
        assert _run_main(hook, monkeypatch, capsys, payload) == ""

    events = tmp_path / ".cairn" / "events.jsonl"
    events.parent.mkdir()
    events.write_text('{"op":"save"}\n', encoding="utf-8")
    _write_transcript(transcript, _tool_records("mcp__cairn__save", {}))
    saved = {
        "session_id": "a",
        "hook_event_name": "Stop",
        "transcript_path": str(transcript),
    }
    assert _run_main(hook, monkeypatch, capsys, saved) == ""

    other = tmp_path / "other.jsonl"
    _write_transcript(other, _tool_records("Read", {}))
    nudged = {
        "session_id": "b",
        "hook_event_name": "Stop",
        "transcript_path": str(other),
    }
    assert (
        json.loads(_run_main(hook, monkeypatch, capsys, nudged))["decision"] == "block"
    )
    assert (tmp_path / ".cairn-nudge.log").read_text(encoding="utf-8") == "b\n"


def test_main_uses_global_baseline_for_an_underway_session(
    hook, monkeypatch, capsys, tmp_path
):
    state = tmp_path / ".cairn-nudge"
    state.mkdir()
    (state / "baseline").write_text("1\n", encoding="utf-8")
    events = tmp_path / ".cairn" / "events.jsonl"
    events.parent.mkdir()
    events.write_text('{"op":"save"}\n{"op":"save"}\n', encoding="utf-8")
    payload = {"session_id": "s", "hook_event_name": "Stop"}
    assert _run_main(hook, monkeypatch, capsys, payload) == ""

    events.write_text('{"op":"archive"}\n', encoding="utf-8")
    (state / "baseline").write_text("bad\n", encoding="utf-8")
    payload["session_id"] = "other"
    assert (
        json.loads(_run_main(hook, monkeypatch, capsys, payload))["decision"] == "block"
    )


@pytest.mark.parametrize("target", ["state", "marker", "baseline", "global"])
def test_main_refuses_symlink_state(hook, monkeypatch, capsys, tmp_path, target):
    state = tmp_path / ".cairn-nudge"
    if target != "state":
        state.mkdir()
    link = {
        "state": state,
        "marker": state / "s.seen",
        "baseline": state / "s.baseline",
        "global": state / "baseline",
    }[target]
    monkeypatch.setattr(hook.Path, "is_symlink", lambda path: path == link)
    payload = {"session_id": "s", "hook_event_name": "Stop"}
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
    assert not link.exists()
    assert not (tmp_path / ".cairn-nudge.log").exists()


def test_main_returns_without_nudging_when_state_cannot_be_created(
    hook, monkeypatch, capsys, tmp_path
):
    (tmp_path / ".cairn-nudge").write_text("not a directory\n", encoding="utf-8")
    payload = {"session_id": "s", "hook_event_name": "Stop"}
    assert _run_main(hook, monkeypatch, capsys, payload) == ""
