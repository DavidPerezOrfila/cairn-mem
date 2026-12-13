"""Fotografía del parser Bash del hook de Claude Code (F6).

`tests/hook_bash_snapshot.json` la genera `bench/hook_snapshot.py` desde `_bash_tokens`
y `_bash_analysis`. Un refactor del parser tiene que dejar casos, tokens y estado
idénticos: es la garantía de que la tabla de atribución medida no cambia.
"""

import importlib.util
import json
from pathlib import Path

import pytest

from cairn_mem.setup import CC_HOOK_ASSET

FIXTURE = Path(__file__).with_name("hook_bash_snapshot.json")


@pytest.fixture(scope="module")
def hook():
    spec = importlib.util.spec_from_file_location("cairn_cc_hook_snapshot", CC_HOOK_ASSET)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(autouse=True)
def _clean_environment(monkeypatch):
    monkeypatch.delenv("CAIRN_DIR", raising=False)
    monkeypatch.delenv("UV_WORKING_DIR", raising=False)


def _state_signature(state):
    return {
        field: sorted([list(item) for item in value])
        if isinstance(value := getattr(state, field), frozenset)
        else value
        for field in state._fields
    }


def test_snapshot_has_the_full_corpus():
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert snapshot["version"] == 1
    assert len(snapshot["cases"]) >= 149
    assert {case["saved"] for case in snapshot["cases"]} == {True, False, None}


def test_bash_analysis_matches_the_snapshot(hook):
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    failures = []
    for case in snapshot["cases"]:
        command = case["command"]
        analysis = hook._bash_analysis(command)
        actual = {
            "tokens": hook._bash_tokens(command),
            "saved": analysis.saved,
            "state": _state_signature(analysis.state),
        }
        expected = {
            "tokens": case["tokens"],
            "saved": case["saved"],
            "state": case["state"],
        }
        if actual != expected:
            failures.append(f"{command!r}: {actual} != {expected}")
    assert not failures, "\n".join(failures)
