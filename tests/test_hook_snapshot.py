"""Fotografía del parser Bash del hook de Claude Code (S41).

`tests/hook_bash_snapshot.json` la genera `bench/hook_snapshot.py` desde `_bash_tokens`
y `_bash_save`. Desde S41 la gramática es pequeña y deliberada: los comandos fuera de
ella quedan ambiguos (`None`) y decide el delta de eventos del proyecto.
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


def test_snapshot_has_the_full_corpus():
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    assert snapshot["version"] == 2
    assert len(snapshot["cases"]) >= 149
    assert {case["saved"] for case in snapshot["cases"]} == {True, False, None}


def test_bash_save_matches_the_snapshot(hook):
    snapshot = json.loads(FIXTURE.read_text(encoding="utf-8"))
    failures = []
    for case in snapshot["cases"]:
        command = case["command"]
        actual = {
            "tokens": hook._bash_tokens(command),
            "saved": hook._bash_save(command),
        }
        expected = {"tokens": case["tokens"], "saved": case["saved"]}
        if actual != expected:
            failures.append(f"{command!r}: {actual} != {expected}")
    assert not failures, "\n".join(failures)
