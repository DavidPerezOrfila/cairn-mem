"""S32: hooks Stop multisesión (OpenCode por sesión, poda en Claude Code)."""

import importlib.util
import os
import time

from cairn_mem.setup import CC_HOOK_ASSET, HOOK_ASSET


def _hook_module():
    spec = importlib.util.spec_from_file_location("cairn_cc_hook_s32", CC_HOOK_ASSET)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _write(path, age_seconds):
    path.write_text("0\n", encoding="utf-8", newline="\n")
    stamp = time.time() - age_seconds
    os.utime(path, (stamp, stamp))


def test_start_session_prunes_old_session_files(tmp_path):
    hook = _hook_module()
    state = tmp_path / ".cairn-nudge"
    state.mkdir()
    old = hook.PRUNE_AFTER + 60
    for suffix in hook.PRUNE_SUFFIXES:
        _write(state / f"old{suffix}", old)
    _write(state / "fresh.baseline", 60)
    _write(state / "baseline", old)
    _write(state / "notes.txt", old)

    hook._start_session(tmp_path, state, "new", None, "startup")

    assert sorted(path.name for path in state.iterdir()) == [
        "baseline",
        "fresh.baseline",
        "new.baseline",
        "notes.txt",
    ]


def test_start_session_keeps_the_active_session_baseline(tmp_path):
    hook = _hook_module()
    state = tmp_path / ".cairn-nudge"
    state.mkdir()
    active = state / "s.baseline"
    active.write_text("3\n", encoding="utf-8", newline="\n")
    stamp = time.time() - (hook.PRUNE_AFTER + 60)
    os.utime(active, (stamp, stamp))

    hook._start_session(tmp_path, state, "s", None, "resume")

    assert active.read_text(encoding="utf-8") == "3\n"


def test_opencode_hook_keeps_a_baseline_per_session():
    """Guard de fuente: el asset no tiene runner JS en CI, y el código viejo lo falla."""
    source = HOOK_ASSET.read_text(encoding="utf-8")
    assert "new Map<string, number>()" in source
    assert "const before = saves(directory)" not in source
    assert "let lastSeen = saves(directory)" in source
    assert "busy.has(sessionID)" in source
    assert source.index("await own(sessionID)") < source.index("nudged.add(sessionID)")
    assert "MAX_TRACKED" in source
    assert "nudged.delete(sessionID)" in source
    assert "un fallo en un evento no puede cortar la suscripción" in source
