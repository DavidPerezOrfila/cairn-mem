"""Cobertura directa del hook de Claude Code instalado por setup."""

import importlib.util
import io
import json
import shlex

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
    ("tokens", "expected"),
    [
        ([], None),
        (["cairn", "save"], True),
        (["cairn-mem.exe", "save", "--kind", "fact"], True),
        (["uv", "run", "--quiet", "cairn", "save"], True),
        (["pipx", "run", "cairn-mem.exe", "save"], True),
        (["uv", "run", "--quiet"], None),
        (["uv"], None),
        (["echo", "cairn", "save"], None),
        (["cairn", "search"], None),
        (["cairn", "save", "--personal"], False),
        (["cairn", "save", "--pers"], False),
        (["cairn", "save", '"--personal"'], False),
    ],
)
def test_save_segment_recognizes_only_project_saves(hook, tokens, expected):
    assert hook._save_segment(tokens) is expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("cairn save --kind fact", True),
        ("echo ready && cairn save", None),
        ("false && cairn save --kind fact --title x --body y; true", None),
        ("true || cairn save --kind fact --title x --body y; true", None),
        ("false && echo ready |& cairn save --kind fact --title x --body y; true", None),
        (
            (
                "echo ready && cairn save --personal; "
                "cairn save --kind fact --title x --body y"
            ),
            True,
        ),
        ("cairn search; cairn save", True),
        ("uv run --quiet cairn save", True),
        ("echo cairn save", False),
        ("cairn save --personal", False),
        ("cairn save --pers", False),
        ("cairn save --p", False),
        ('cairn save "--personal"', False),
        ("cairn save '--personal'", False),
        ("cairn save --title=--personal --body x", True),
        ("cairn save && cd /tmp", True),
        ("cd /tmp && cairn save", None),
        ("cd /tmp; cairn save --personal", False),
        ("cd /tmp && cairn save --personal && cairn save", None),
        ("cd /tmp && cairn save --title=--personal --body x", None),
        ("cairn save --kind fact --title x --body y # --personal", True),
        ("cairn save --kind fact --title x --body y 2>&1 --personal", False),
        ("cairn save --kind fact --title x --body y >&2 --personal", False),
        ("cairn save --kind fact --title x --body y &>out --personal", False),
        ("P=--personal; cairn save --kind fact --title x --body y $P", None),
        ("P=--personal; cairn save --kind fact --title x --body y ${P}", None),
        ("bash -c 'cairn save --kind fact --title x --body y'", True),
        ("bash -c 'cairn save --kind fact --title x --body y --personal'", False),
        ("bash -c 'cairn save --kind fact --title x --body y $P'", None),
        ("cd /tmp && bash -c 'cairn save --kind fact --title x --body y'", None),
        ("(cairn save --kind fact --title x --body y)", True),
        ("(cairn save --kind fact --title x --body y --personal)", False),
        ("(cairn save --kind fact --title x --body y) 2>&1", True),
        ("(cairn save --kind fact --title x --body y --personal) 2>&1", False),
        ("(cd /tmp && cairn save --kind fact --title x --body y)", None),
        (
            "echo # comment\ncairn save --kind fact --title x --body y",
            True,
        ),
        (
            (
                "cairn save --personal # comment\n"
                "cairn save --kind fact --title x --body y"
            ),
            True,
        ),
        (
            "echo hi & >/dev/null cairn save --kind fact --title x --body y",
            True,
        ),
        ("cairn save --kind fact --title x --body y >& --personal", True),
        ("cairn save --kind fact --title x --body y > --personal", True),
        ("ACTION=save; cairn $ACTION --kind fact --title x --body y", None),
        ("ACTION=save; cairn ${ACTION} --kind fact --title x --body y", None),
        ("cairn save --kind fact --title x --body 'literal'$P", None),
        ("cairn save --kind fact --title x --body \\$P", True),
        ("cairn save --kind fact --title x --body \\> --personal", False),
        ("cairn save --kind fact --title x --body $(printf x) --personal", False),
        (
            (
                "echo $(echo cairn); "
                "cairn save --kind fact --title x --body y --personal"
            ),
            False,
        ),
        (
            (
                'cairn save --body "$(cairn save --kind fact --title x --body y)" '
                "--personal"
            ),
            None,
        ),
        ("set -e; cairn save --kind fact --title x --body y --personal", False),
        ("set -e; set +e; false; cairn save --kind fact --title x --body y", True),
        ("false && set -e; false; cairn save --kind fact --title x --body y", None),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; export CAIRN_DIR=; "
                "cairn save --kind fact --title x --body y"
            ),
            True,
        ),
        (
            "bash -e -c 'set +e; false; cairn save --kind fact --title x --body y'",
            True,
        ),
        ('cairn save --body "$(date)" --personal', False),
        ('cairn save --body "$(date)"', True),
        ("bash -s 'cairn save --kind fact --title x --body y'", False),
        ("bash -s 'cairn save --kind fact --title x --body y' </dev/null", False),
        ("echo x | bash -s", None),
        ("bash --rcfile /dev/null -c 'cairn save --kind fact --title x --body y'", True),
        ("bash.exe -c 'cairn save --kind fact --title x --body y'", True),
        ("cairn save --person\\al --kind fact --title x --body y", False),
        ('cairn save --body x "--per\\\nsonal"', False),
        (
            (
                "false && \\"
                "\ncairn save --kind fact --title x --body y; true"
            ),
            None,
        ),
        (
            (
                "echo hi\\"
                "\n#comment; cairn save --kind fact --title x --body y"
            ),
            True,
        ),
        ("builtin exit 0; cairn save --kind fact --title x --body y", False),
        ("builtin cd /tmp; cairn save --kind fact --title x --body y", None),
        ("command cairn save --kind fact --title x --body y", True),
        ("eval 'cairn save --kind fact --title x --body y'", True),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --kind fact --title x --body y"
            ),
            False,
        ),
        (
            (
                "CAIRN_DIR=/tmp/cairn-review-other "
                "cairn save --kind fact --title x --body y"
            ),
            False,
        ),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; CAIRN_DIR= echo ready; "
                "cairn save --kind fact --title x --body y"
            ),
            False,
        ),
        (
            (
                "BODY=y; CAIRN_DIR=/tmp/cairn-review-other "
                "cairn save --kind fact --title x --body $BODY"
            ),
            False,
        ),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; BODY=y; "
                "cairn save --kind fact --title x --body $BODY"
            ),
            False,
        ),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; CAIRN_DIR= "
                "cairn save --kind fact --title x --body y"
            ),
            True,
        ),
        (
            (
                "CAIRN_DIR=/tmp/cairn-review-other echo ready; "
                "cairn save --kind fact --title x --body y"
            ),
            True,
        ),
        (
            (
                'export "CAIRN_DIR=/tmp/cairn-review-other"; '
                "cairn save --kind fact --title x --body y"
            ),
            False,
        ),
        (
            (
                "declare -x CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --kind fact --title x --body y"
            ),
            False,
        ),
        (
            (
                "trap 'exit 0' EXIT; X=1 set -e; false; "
                "cairn save --kind fact --title x --body y"
            ),
            False,
        ),
        ("echo $(date); cairn save --kind fact --title x --body y --personal", False),
        (
            (
                "echo $(cairn save --kind fact --title x --body y); "
                "cairn save --kind fact --title x --body y --personal"
            ),
            None,
        ),
        ("cairn save --kind fact --title 'x'#note --body y --personal", None),
        (
            "bash -c 'cairn save --kind fact --title x --body y'\" --personal\"",
            None,
        ),
        ("cairn save --kind fact --title pre\"fix\" --body y", None),
        ("cairn save --kind fact --title x --body {y,--personal}", None),
        ("cairn save --kind fact --title x --body \"{y,--personal}\"", True),
        ("cairn save --kind fact --title x --body '{y,--personal}'", True),
        ("echo $(cairn save --kind fact --title x --body y)", None),
        ("echo `cairn save --kind fact --title x --body y`", None),
        ("((cairn save --kind fact --title x --body y))", None),
        ("if true; then cairn save --kind fact --title x --body y; fi", None),
        (
            "if false; then\ncairn save --kind fact --title x --body y\nfi",
            None,
        ),
        ("while false; do cairn save --kind fact --title x --body y; done", None),
        (
            "false &&\ncairn save --kind fact --title x --body y; true",
            None,
        ),
        ("exit 0; cairn save --kind fact --title x --body y", False),
        ("set -e; false; cairn save --kind fact --title x --body y", False),
        ("bash -ec 'cairn save --kind fact --title x --body y'", True),
        ("bash -x -c 'cairn save --kind fact --title x --body y'", True),
        ("bash --norc -c 'cairn save --kind fact --title x --body y'", True),
        ("bash -o pipefail -c 'cairn save --kind fact --title x --body y'", True),
        ("bash -O extglob -c 'cairn save --kind fact --title x --body y'", True),
        ("bash +O extglob -c 'cairn save --kind fact --title x --body y'", True),
        (
            "bash -e -c 'false; cairn save --kind fact --title x --body y'; true",
            False,
        ),
        ("bash -e -c 'cairn save --kind fact --title x --body y'", True),
        (
            "bash -e -c 'test 1 -eq 2; cairn save --body x' || true",
            None,
        ),
        ("bash -ec 'cairn save --kind fact --title x --body y --personal'", False),
        ("pushd /tmp; cairn save --body x", None),
        ("popd; cairn save --body x", None),
        ("pushd /tmp; cairn save --personal", False),
        (
            "false && (true; cairn save --kind fact --title x --body y; true); true",
            None,
        ),
        (
            "false && { true; cairn save --kind fact --title x --body y; true; }; true",
            None,
        ),
        ("{ true; cairn save --kind fact --title x --body y; }", True),
        ("( (cairn save --kind fact --title x --body y) )", True),
        ("(cairn save --kind fact --title x --body y", None),
        ('cairn save "unterminated', None),
    ],
)
def test_bash_save_classifies_project_personal_and_ambiguous_commands(
    hook, command, expected
):
    assert hook._bash_save(command) is expected


@pytest.mark.parametrize(
    ("target", "expected"),
    [("", False), (".cairn", True), (".cairn/../.cairn", True)],
)
def test_bash_save_compares_cairn_dir_with_project_data_dir(
    hook, tmp_path, target, expected
):
    command = (
        f"CAIRN_DIR={shlex.quote((tmp_path / target).as_posix())} "
        "cairn save --body y"
    )
    assert hook._bash_save(command) is expected


@pytest.mark.parametrize(
    "command",
    [
        "false && export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
        "true || export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
        (
            "export CAIRN_DIR=/tmp/cairn-review-other; "
            "false && export CAIRN_DIR=; cairn save --body y"
        ),
        (
            "export CAIRN_DIR=/tmp/cairn-review-other; "
            "false && unset CAIRN_DIR; cairn save --body y"
        ),
    ],
)
def test_bash_save_does_not_leak_conditional_scope_assignments(hook, command):
    assert hook._bash_save(command) is None


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("! export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y", False),
        ("! CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y", True),
        ("! ! export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y", False),
        ("! ! CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y", True),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; "
                "! export CAIRN_DIR=; cairn save --body y"
            ),
            True,
        ),
        ("true && ! export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y", None),
    ],
)
def test_bash_save_applies_negated_scope_assignments(hook, command, expected):
    assert hook._bash_save(command) is expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("(export CAIRN_DIR=/tmp/cairn-review-other); cairn save --body y", True),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; "
                "(export CAIRN_DIR=); cairn save --body y"
            ),
            False,
        ),
        ("export CAIRN_DIR=/tmp/cairn-review-other | cat; cairn save --body y", True),
        ("export CAIRN_DIR=/tmp/cairn-review-other & cairn save --body y", True),
        (
            (
                "(export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y); "
                "cairn save --body y"
            ),
            True,
        ),
        ("{ export CAIRN_DIR=/tmp/cairn-review-other; }; cairn save --body y", False),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; "
                "{ export CAIRN_DIR=; } & cairn save --body y"
            ),
            False,
        ),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; "
                "{ export CAIRN_DIR=; } | cat; cairn save --body y"
            ),
            False,
        ),
        ("{ export CAIRN_DIR=/tmp/cairn-review-other; } & cairn save --body y", True),
        ("{ export CAIRN_DIR=/tmp/cairn-review-other; } | cat; cairn save --body y", True),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; "
                "{ export CAIRN_DIR=; { export CAIRN_DIR=; }; } | cat; "
                "cairn save --body y"
            ),
            False,
        ),
        (
            (
                "shopt -s lastpipe; printf x | export CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --body y"
            ),
            None,
        ),
        (
            (
                "shopt -s lastpipe; export CAIRN_DIR=; "
                "printf x | export CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --body y"
            ),
            None,
        ),
        (
            (
                "OPTION=lastpipe; shopt -s $OPTION; "
                "printf x | export CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --body y"
            ),
            None,
        ),
        (
            (
                "bash -O lastpipe -c 'printf x | "
                "export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y'"
            ),
            None,
        ),
        (
            (
                "shopt -s lastpipe; export BASHOPTS; "
                "bash -c 'printf x | export CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --body y'"
            ),
            None,
        ),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; "
                "printf x | { (true); export CAIRN_DIR=; }; cairn save --body y"
            ),
            False,
        ),
        ("printf x | (export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y)", False),
        (
            (
                "export CAIRN_DIR=/tmp/cairn-review-other; "
                "{ export CAIRN_DIR=; } && true & cairn save --body y"
            ),
            None,
        ),
    ],
)
def test_bash_save_isolates_subshell_and_pipeline_scope_assignments(
    hook, command, expected
):
    assert hook._bash_save(command) is expected


def test_bash_save_keeps_lastpipe_uncertainty_with_local_cairn_dir(hook, tmp_path):
    project_data = (tmp_path / ".cairn").as_posix()
    nested_save = (
        "printf x | export CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y"
    )
    nested_command = (
        f"CAIRN_DIR={project_data} export BASHOPTS; "
        f'CAIRN_DIR={project_data} bash -c "{nested_save}"'
    )
    command = f"bash -O lastpipe -c '{nested_command}'"
    assert hook._bash_save(command) is None


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("CAIRN_DIR+=/tmp/cairn-review-other; cairn save --body y", True),
        (
            "declare CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
            True,
        ),
        (
            "typeset CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
            True,
        ),
        (
            "declare -r CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
            True,
        ),
        (
            "declare -i CAIRN_DIR=; cairn save --body y",
            True,
        ),
        (
            "declare -A CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
            True,
        ),
        (
            ("declare CAIRN_DIR=/tmp/cairn-review-other; export CAIRN_DIR; "
             "cairn save --body y"),
            False,
        ),
        (
            ("declare -A CAIRN_DIR=/tmp/cairn-review-other; export CAIRN_DIR; "
             "cairn save --body y"),
            True,
        ),
        (
            ("declare CAIRN_DIR=/tmp/cairn-review-other; declare -a CAIRN_DIR; "
             "export CAIRN_DIR; cairn save --body y"),
            True,
        ),
        (
            ("declare CAIRN_DIR=/tmp/cairn-review-other; typeset -A CAIRN_DIR; "
             "export CAIRN_DIR; cairn save --body y"),
            True,
        ),
        (
            "CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y",
            True,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; declare CAIRN_DIR=; "
            "cairn save --body y"),
            True,
        ),
        (
            "printf -v CAIRN_DIR /tmp/cairn-review-other; cairn save --body y",
            True,
        ),
        (
            "printf -v CAIRN_DIR '%s' /tmp/cairn-review-other; cairn save --body y",
            True,
        ),
        (
            "printf -vCAIRN_DIR /tmp/cairn-review-other; cairn save --body y",
            True,
        ),
        (
            ("export CAIRN_DIR=; printf -vCAIRN_DIR /tmp/cairn-review-other; "
            "cairn save --body y"),
            None,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; declare +x CAIRN_DIR; "
            "cairn save --body y"),
            True,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; typeset +x CAIRN_DIR; "
            "cairn save --body y"),
            True,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; export -n CAIRN_DIR; "
            "cairn save --body y"),
            True,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; readonly CAIRN_DIR; "
            "declare CAIRN_DIR=; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; readonly CAIRN_DIR; "
            "typeset CAIRN_DIR=; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; "
            "CAIRN_DIR=/tmp/cairn-review-project declare CAIRN_DIR=; "
            "cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=; declare -n ref=CAIRN_DIR; "
            "printf -v ref '%s' /tmp/cairn-review-other; cairn save --body y"),
            None,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; export -n CAIRN_DIR; "
            "export CAIRN_DIR; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; declare +x CAIRN_DIR; "
            "export CAIRN_DIR; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; declare -r CAIRN_DIR; "
            "declare CAIRN_DIR=; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; typeset -r CAIRN_DIR; "
            "typeset CAIRN_DIR=; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; declare -rx CAIRN_DIR; "
            "declare CAIRN_DIR=; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; "
            "eval 'declare -r CAIRN_DIR'; declare CAIRN_DIR=; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; declare -i CAIRN_DIR=; "
            "cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; declare -n CAIRN_DIR=.cairn; "
            "cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; declare -n ref=CAIRN_DIR; "
            "declare -n alias=ref; printf -v alias '%s' /tmp/cairn-review-other; "
            "cairn save --body y"),
            None,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; "
            "declare -nx ref=CAIRN_DIR; "
            "printf -v ref '%s' /tmp/cairn-review-other; cairn save --body y"),
            None,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; export -- -n CAIRN_DIR; "
            "cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=; "
            "CAIRN_DIR=/tmp/cairn-review-other printf -v CAIRN_DIR '%s' "
            "/tmp/cairn-review-other; cairn save --body y"),
            None,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; readonly +x CAIRN_DIR=; "
            "cairn save --body y"),
            True,
        ),
        (
            ("readonly -x CAIRN_DIR; "
             "CAIRN_DIR=/tmp/cairn-review-other cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; "
             "CAIRN_DIR= export -n CAIRN_DIR; cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; "
             "CAIRN_DIR= readonly FOO; cairn save --body y"),
            False,
        ),
        (
            "CAIRN_DIR=/tmp/cairn-review-other readonly FOO; cairn save --body y",
            True,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; readonly CAIRN_DIR; "
            "CAIRN_DIR=.cairn cairn save --body y"),
            False,
        ),
        (
            ("printf x | printf -v CAIRN_DIR /tmp/cairn-review-other; "
            "cairn save --body y"),
            True,
        ),
        (
            ("false && printf -v CAIRN_DIR /tmp/cairn-review-other; "
            "cairn save --body y"),
            None,
        ),
    ],
)
def test_bash_save_tracks_additional_scope_mutations(hook, command, expected):
    assert hook._bash_save(command) is expected


def test_bash_save_honors_initial_exported_scope(hook, monkeypatch):
    monkeypatch.setenv("CAIRN_DIR", "/tmp/cairn-review-other")
    assert (
        hook._bash_save("declare CAIRN_DIR=/tmp/cairn-review-other; cairn save --body y")
        is False
    )
    assert hook._bash_save("declare CAIRN_DIR=; cairn save --body y") is True
    assert hook._bash_save("declare +x CAIRN_DIR; cairn save --body y") is True


@pytest.mark.parametrize(
    "mutation",
    [
        "CAIRN_DIR=.cairn readonly CAIRN_DIR",
        "CAIRN_DIR=.cairn declare -r CAIRN_DIR",
        "CAIRN_DIR=.cairn declare -x CAIRN_DIR",
        "CAIRN_DIR=.cairn export CAIRN_DIR",
        "CAIRN_DIR=.cairn declare -r CAIRN_DIR=",
        "readonly +x CAIRN_DIR=.cairn",
    ],
)
def test_bash_save_persists_temporary_attribute_assignments(
    hook, tmp_path, monkeypatch, mutation
):
    monkeypatch.chdir(tmp_path)
    command = (
        "export CAIRN_DIR=/tmp/cairn-review-other; "
        f"{mutation}; cairn save --body y"
    )
    assert hook._bash_save(command) is True


def test_bash_save_restores_scope_attributes_after_temporary_eval(
    hook, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    command = (
        "export CAIRN_DIR=/tmp/cairn-review-other; "
        "CAIRN_DIR=.cairn eval 'readonly CAIRN_DIR'; "
        "export CAIRN_DIR=.cairn; cairn save --body y"
    )
    assert hook._bash_save(command) is True


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        (
            "eval 'export CAIRN_DIR=/tmp/cairn-review-other'; cairn save --body y",
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; eval 'unset CAIRN_DIR'; "
            "cairn save --body y"),
            None,
        ),
        (
            ("eval 'export CAIRN_DIR=/tmp/cairn-review-other'; "
            "eval 'cairn save --body y'"),
            False,
        ),
        ("eval 'cd /tmp'; cairn save --body y", None),
        ("set -e; eval 'false'; cairn save --body y", False),
        ("eval 'set -e'; false; cairn save --body y", False),
        ("eval 'exit 0'; cairn save --body y", False),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; eval 'export CAIRN_DIR='; "
            "cairn save --body y"),
            True,
        ),
        (
            ("printf x | eval 'export CAIRN_DIR=/tmp/cairn-review-other'; "
            "cairn save --body y"),
            True,
        ),
        (
            ("false && eval 'export CAIRN_DIR=/tmp/cairn-review-other'; "
            "cairn save --body y"),
            None,
        ),
        (
            ("eval 'export CAIRN_DIR=/tmp/cairn-review-other; ('; "
            "cairn save --body y"),
            None,
        ),
        (
            ("eval 'export CAIRN_DIR=/tmp/cairn-review-other' && true; "
            "cairn save --body y"),
            False,
        ),
        (
            ("eval 'export CAIRN_DIR=/tmp/cairn-review-other' || true; "
            "cairn save --body y"),
            False,
        ),
        ("eval 'set -e' || false; false; cairn save --body y", False),
        (
            ("eval -- 'export CAIRN_DIR=/tmp/cairn-review-other'; "
            "cairn save --body y"),
            False,
        ),
        ("eval -- 'cairn save --body y'", True),
        (
            ("command -p eval 'export CAIRN_DIR=/tmp/cairn-review-other'; "
            "cairn save --body y"),
            False,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; "
            "CAIRN_DIR=/tmp/cairn-review-project eval 'export CAIRN_DIR='; "
            "cairn save --body y"),
            False,
        ),
        ("set -e; eval '! false'; cairn save --body y", True),
        (
            "shopt -s lastpipe; printf x | eval 'exit 0'; cairn save --body y",
            None,
        ),
        (
            ("shopt -s lastpipe; printf x | eval 'set -e'; false; "
            "cairn save --body y"),
            None,
        ),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; "
            "eval 'CAIRN_DIR= cairn save --body y'"),
            True,
        ),
        ("CAIRN_DIR= eval 'exit 0'; cairn save --body y", False),
        ("CAIRN_DIR=/tmp/cairn-review-other eval 'exit 0'; cairn save --body y", False),
        ("CAIRN_DIR=/tmp/cairn-review-other eval 'cd /tmp'; cairn save --body y", None),
        ("CAIRN_DIR= eval 'set -e'; false; cairn save --body y", False),
        (
            ("export CAIRN_DIR=/tmp/cairn-review-other; readonly CAIRN_DIR; "
            "CAIRN_DIR=.cairn eval 'cairn save --body y'"),
            False,
        ),
        (
            ("false && CAIRN_DIR= eval 'exit 0'; cairn save --body y"),
            None,
        ),
        ("eval '$CMD'; cairn save --body y", None),
    ],
)
def test_bash_save_propagates_literal_eval_state(hook, command, expected):
    assert hook._bash_save(command) is expected


def test_bash_save_bounds_literal_eval_recursion(hook):
    assert hook._bash_save("eval " * 100 + "false") is None


@pytest.mark.parametrize(
    "command",
    [
        "cd src && cairn save",
        "cd .. && cairn save",
        "cd /tmp || cairn save",
        "cd /tmp & cairn save",
        "cd /tmp | cairn save",
        "cd /tmp; cairn save",
        'cd "$TARGET" && cairn save',
    ],
)
def test_bash_save_treats_any_prior_cd_as_ambiguous(hook, command):
    assert hook._bash_save(command) is None


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("uv --directory . run cairn save --body y", True),
        ("uv run --directory . cairn save --body y", True),
        ("uv run --directory=. cairn save --body y", True),
        ("uv run --directory . -- cairn save --body y", True),
        ("uv run --directory sub cairn save --body y", True),
        ("uv run --directory {project} cairn save --body y", True),
        ("UV_WORKING_DIR=. uv run cairn save --body y", True),
        ("UV_WORKING_DIR=sub uv run cairn save --body y", True),
        ("uv --directory {outside} run cairn save --body y", False),
        ("uv run --directory {outside} cairn save --body y", False),
        ("uv run --directory={outside} cairn save --body y", False),
        ("UV_WORKING_DIR={outside} uv run cairn save --body y", False),
        ("uv run --directory . cairn save --personal", False),
        ("uv run --directory {outside} cairn save --personal", False),
        ('uv run --directory "$TARGET" cairn save --body y', None),
        ('uv --directory "$TARGET" run cairn save --body y', None),
        ('UV_WORKING_DIR="$TARGET" uv run cairn save --body y', None),
        ("uv run --directory", None),
    ],
)
def test_bash_save_handles_uv_working_directory(
    hook, tmp_path, monkeypatch, template, expected
):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "sub").mkdir()
    command = template.format(
        project=shlex.quote(tmp_path.as_posix()),
        outside=shlex.quote((tmp_path.parent / f"{tmp_path.name}-outside").as_posix()),
    )
    assert hook._bash_save(command) is expected


def test_bash_save_uv_command_line_directory_overrides_environment(
    hook, tmp_path, monkeypatch
):
    monkeypatch.chdir(tmp_path)
    outside = shlex.quote((tmp_path.parent / f"{tmp_path.name}-outside").as_posix())
    monkeypatch.setenv("UV_WORKING_DIR", outside)
    assert hook._bash_save("uv run --directory . cairn save --body y") is True
    assert hook._bash_save("uv run cairn save --body y") is False
    monkeypatch.setenv("UV_WORKING_DIR", ".")
    assert (
        hook._bash_save(f"uv run --directory {outside} cairn save --body y") is False
    )


@pytest.mark.parametrize(
    ("template", "expected"),
    [
        ("export UV_WORKING_DIR={outside}; uv run cairn save --body y", False),
        (
            "UV_WORKING_DIR={outside}; export UV_WORKING_DIR; uv run cairn save",
            False,
        ),
        ("declare -x UV_WORKING_DIR={outside}; uv run cairn save --body y", False),
        ("export UV_WORKING_DIR={outside}; bash -c 'uv run cairn save'", False),
        ("UV_WORKING_DIR={outside}; uv run cairn save --body y", True),
        (
            (
                "export UV_WORKING_DIR={outside}; (export UV_WORKING_DIR=.); "
                "uv run cairn save"
            ),
            False,
        ),
        (
            (
                "export UV_WORKING_DIR={outside}; {{ export UV_WORKING_DIR=.; }}; "
                "uv run cairn save"
            ),
            True,
        ),
        (
            (
                "export UV_WORKING_DIR={outside}; export -n UV_WORKING_DIR; "
                "uv run cairn save"
            ),
            True,
        ),
        ("UV_WORKING_DIR={outside} eval 'uv run cairn save'", False),
        (
            (
                "UV_WORKING_DIR={outside} eval 'uv run cairn save'; "
                "uv run cairn save"
            ),
            True,
        ),
        ("eval 'export UV_WORKING_DIR={outside}'; uv run cairn save", False),
        (
            (
                "false || eval 'export UV_WORKING_DIR={outside}'; "
                "uv run cairn save"
            ),
            None,
        ),
        (
            (
                "shopt -s lastpipe; printf x | export UV_WORKING_DIR={outside}; "
                "uv run cairn save"
            ),
            None,
        ),
    ],
)
def test_bash_save_tracks_persistent_uv_working_directory(
    hook, tmp_path, monkeypatch, template, expected
):
    monkeypatch.chdir(tmp_path)
    command = template.format(
        outside=shlex.quote((tmp_path.parent / f"{tmp_path.name}-outside").as_posix())
    )
    assert hook._bash_save(command) is expected


@pytest.mark.parametrize(
    "template",
    [
        "uv run --directory {outside} true; cairn save --body y",
        "uv run --directory {outside} true | cat; cairn save --body y",
        "uv run --directory {outside} true & cairn save --body y",
        "(uv run --directory {outside} true); cairn save --body y",
        "uv run --directory {outside} cairn save; cairn save --body y",
        "uv run --directory . cairn save; uv run --directory {outside} cairn save",
        "uv run --directory {outside} true || cairn save --personal; cairn save",
    ],
)
def test_bash_save_uv_directory_does_not_leak_to_parent(
    hook, tmp_path, monkeypatch, template
):
    monkeypatch.chdir(tmp_path)
    command = template.format(outside=shlex.quote((tmp_path.parent / f"{tmp_path.name}-outside").as_posix()))
    assert hook._bash_save(command) is True


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("bash -c 'uv run --directory . cairn save --body y'", True),
        ("bash -c 'uv run --directory {outside} cairn save --body y'", False),
        ("UV_WORKING_DIR={outside} bash -c 'uv run cairn save --body y'", False),
        ("UV_WORKING_DIR=. bash -c 'uv run cairn save --body y'", True),
        (
            "sh -c 'UV_WORKING_DIR={outside} uv run cairn save; cairn save'",
            True,
        ),
    ],
)
def test_bash_save_uv_directory_inside_nested_shell(
    hook, tmp_path, monkeypatch, command, expected
):
    monkeypatch.chdir(tmp_path)
    command = command.format(outside=shlex.quote((tmp_path.parent / f"{tmp_path.name}-outside").as_posix()))
    assert hook._bash_save(command) is expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("(set -e); false; cairn save --body y", True),
        ("{ set -e; }; false; cairn save --body y", False),
        ("set -e; (set +e); false; cairn save --body y", False),
        ("set -e; { set +e; }; false; cairn save --body y", True),
        ("set -e; (set -o pipefail); false | true; cairn save --body y", True),
        ("set -e; { set -o pipefail; }; false | true; cairn save --body y", False),
        ("set -e -o pipefail; (set +o pipefail); false | true; cairn save", False),
        ("set -e -o pipefail; { set +o pipefail; }; false | true; cairn save", True),
        ("set -e; (set +e; false); cairn save --body y", False),
        ("set -e; (set +e; true); cairn save --body y", True),
        ("set -e; { set +e; false; }; cairn save --body y", True),
    ],
)
def test_bash_save_isolates_nested_errexit_and_pipefail_options(
    hook, command, expected
):
    assert hook._bash_save(command) is expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("set -e; false | true; cairn save --body y", True),
        ("set -e; true | false; cairn save --body y", False),
        ("set -e -o pipefail; false | true; cairn save --body y", False),
        ("set -e -o pipefail; true | false; cairn save --body y", False),
        ("set -e +o pipefail; false | true; cairn save --body y", True),
        ("set -e; ! false | true; cairn save --body y", True),
        ("set -e; false | true && cairn save --body y", None),
        ("set -e; false | unknown; cairn save --body y", None),
        ("set -e; (false); cairn save --body y", False),
        (
            "set -e -o pipefail; (set +e; false) | true; cairn save --body y",
            False,
        ),
        (
            "set -e -o pipefail; (set +e; true) | true; cairn save --body y",
            None,
        ),
        ("bash -e -o pipefail -c 'false | true; cairn save --body y'", False),
        ("bash -e +o pipefail -c 'false | true; cairn save --body y'", True),
    ],
)
def test_bash_save_tracks_errexit_pipeline_reachability(hook, command, expected):
    assert hook._bash_save(command) is expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("set -e; set +e -z; false; cairn save --body y", False),
        ("set +e; set -z -e; false; cairn save --body y", True),
        ("set -e; set -o invalid; false; cairn save --body y", False),
        ("set +e; set -o invalid; false; cairn save --body y", True),
        ('set -e; set -"$OPTION"; false; cairn save --body y', None),
        ("set -e; false && set +e -z; false; cairn save --body y", False),
    ],
)
def test_bash_save_treats_invalid_set_options_conservatively(hook, command, expected):
    assert hook._bash_save(command) is expected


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
        ("Bash", {"command": "cairn save --body $(printf x) --personal"}, False),
        (
            "Bash",
            {"command": "echo $(echo cairn); cairn save --body y --personal"},
            False,
        ),
        (
            "Bash",
            {
                "command": 'cairn save --body x "--per\\\nsonal"'
            },
            False,
        ),
        ("Bash", {"command": "set -e; cairn save --body y --personal"}, False),
        ("Bash", {"command": 'cairn save --body "$(date)" --personal'}, False),
        ("Bash", {"command": "bash -s 'cairn save --body y'"}, False),
        ("Bash", {"command": "bash -s 'cairn save --body y' </dev/null"}, False),
        ("Bash", {"command": "cairn save --person\\al --body y"}, False),
        ("Bash", {"command": "builtin exit 0; cairn save --body y"}, False),
        (
            "Bash",
            {
                "command": "export CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": "export CAIRN_DIR=/tmp/cairn-review-other; "
                "CAIRN_DIR= echo ready; cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": "export CAIRN_DIR=/tmp/cairn-review-other; "
                "{ export CAIRN_DIR=; } & cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": "export CAIRN_DIR=/tmp/cairn-review-other; "
                "{ export CAIRN_DIR=; } | cat; cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": "! export CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": "export CAIRN_DIR=/tmp/cairn-review-other; "
                "printf x | { (true); export CAIRN_DIR=; }; cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": "BODY=y; CAIRN_DIR=/tmp/cairn-review-other "
                "cairn save --body $BODY"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": 'export "CAIRN_DIR=/tmp/cairn-review-other"; '
                "cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": "declare -x CAIRN_DIR=/tmp/cairn-review-other; "
                "cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {
                "command": "trap 'exit 0' EXIT; X=1 set -e; false; "
                "cairn save --body y"
            },
            False,
        ),
        (
            "Bash",
            {"command": "echo $(date); cairn save --body y --personal"},
            False,
        ),
        ("mcp__cairn__save", {}, True),
    ],
)
def test_main_nudges_when_project_save_is_personal_failed_or_unattributed(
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
