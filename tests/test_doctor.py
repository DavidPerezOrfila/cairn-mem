"""Tests de `cairn doctor`: diagnóstico local, sin red y sin crear el store."""

import json
import os
import sqlite3
import time

import pytest

from cairn_mem.cli import main
from cairn_mem.store import Store


@pytest.fixture(autouse=True)
def in_tmp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CAIRN_DIR", raising=False)
    monkeypatch.setenv("CAIRN_HOME", str(tmp_path / "home"))
    return tmp_path


def run(capsys, *argv):
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_doctor_ok_on_a_healthy_store(capsys):
    run(capsys, "init")
    run(capsys, "save", "--kind", "fact", "--title", "t", "--body", "b")

    code, out, _ = run(capsys, "doctor")

    assert code == 0
    assert "ok    sqlite" in out
    assert "ok    events" in out and "1 events" in out
    assert "ok    anchors" in out


def test_doctor_json_lists_every_check(capsys):
    run(capsys, "init")

    code, out, _ = run(capsys, "doctor", "--json")

    checks = json.loads(out)
    assert code == 0
    names = [item["check"] for item in checks]
    for expected in (
        "sqlite",
        "install",
        "store",
        "hook",
        "gitignore",
        "events",
        "sessions",
        "db",
        "l0",
        "anchors",
    ):
        assert expected in names
    assert all(item["status"] in ("ok", "warn", "fail") for item in checks)


def test_doctor_fails_without_a_store_and_creates_nothing(capsys, in_tmp):
    code, out, _ = run(capsys, "doctor")

    assert code == 1 and "cairn init" in out
    assert not (in_tmp / ".cairn").exists()


def test_doctor_personal_does_not_create_the_home(capsys, in_tmp):
    code, out, _ = run(capsys, "doctor", "--personal")

    assert code == 1 and "--personal" in out
    assert not (in_tmp / "home").exists()


def test_doctor_does_not_create_a_missing_cairn_dir(capsys, in_tmp, monkeypatch):
    """`CAIRN_DIR` no comprueba existencia: doctor no puede inventarse el store."""
    target = in_tmp / "inventado" / ".cairn"
    monkeypatch.setenv("CAIRN_DIR", str(target))

    code, out, _ = run(capsys, "doctor")

    assert code == 1 and "cairn init" in out
    assert not target.exists()


def test_doctor_reports_a_non_object_session_line(capsys, in_tmp):
    run(capsys, "init")
    run(capsys, "session", "save", "--summary", "recap")
    path = in_tmp / ".cairn" / "sessions.jsonl"
    path.write_text(path.read_text(encoding="utf-8") + "[1]\n", encoding="utf-8")

    code, out, _ = run(capsys, "doctor")

    assert code == 1 and "sessions.jsonl line 2" in out


def test_doctor_warns_on_an_outdated_schema(capsys, in_tmp):
    run(capsys, "init")
    conn = sqlite3.connect(str(in_tmp / ".cairn" / "cairn.db"))
    conn.execute("PRAGMA user_version = 2")
    conn.close()

    code, out, _ = run(capsys, "doctor")

    assert code == 0 and "schema 2" in out


def test_doctor_reports_a_corrupt_event_line(capsys, in_tmp):
    run(capsys, "init")
    (in_tmp / ".cairn" / "events.jsonl").write_text('{"op":"save"}\n', encoding="utf-8")

    code, out, _ = run(capsys, "doctor")

    assert code == 1 and "line 1" in out


def test_doctor_warns_about_missing_gitignore_entries(capsys, in_tmp):
    run(capsys, "init")
    (in_tmp / ".cairn" / ".gitignore").write_text(
        "cairn.db\nMEMORY.md\n", encoding="utf-8"
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 0 and "warn  gitignore" in out and ".MEMORY.md.*" in out


def test_doctor_counts_stale_anchors(capsys, in_tmp):
    run(capsys, "init")
    (in_tmp / "a.py").write_text("v1\n", encoding="utf-8")
    run(
        capsys,
        "save",
        "--kind",
        "gotcha",
        "--title",
        "G",
        "--body",
        "x",
        "--anchor",
        "a.py",
    )
    (in_tmp / "a.py").write_text("v2\n", encoding="utf-8")

    code, out, _ = run(capsys, "doctor")

    assert code == 0 and "1 stale" in out


def test_doctor_warns_about_two_installations(capsys, in_tmp, monkeypatch):
    run(capsys, "init")
    folders = [in_tmp / "bin-a", in_tmp / "bin-b"]
    for folder in folders:
        folder.mkdir()
        for name in ("cairn", "cairn.exe"):
            target = folder / name
            target.write_text("", encoding="utf-8")
            os.chmod(target, 0o755)
    monkeypatch.setenv("PATH", os.pathsep.join(str(folder) for folder in folders))

    code, out, _ = run(capsys, "doctor")

    assert code == 0 and "2 installations" in out


def test_doctor_fails_when_the_l0_exceeds_the_budget(capsys, in_tmp):
    run(capsys, "init")
    (in_tmp / ".cairn" / "MEMORY.md").write_text("x" * 3001, encoding="utf-8")

    code, out, _ = run(capsys, "doctor")

    assert code == 1 and "3001/3000" in out


def test_doctor_scans_secrets_in_sessions(capsys, in_tmp):
    """Auditoría 2026-11-21 #3: el recap va a Git con --share y doctor no lo
    reescaneaba."""
    run(capsys, "init")
    path = in_tmp / ".cairn" / "sessions.jsonl"
    path.write_text(
        json.dumps(
            {
                "op": "session",
                "id": "aaaaaaaaaaaa",
                "summary": "token " + "ghp_" + "a" * 36,
            }
        )
        + "\n",
        encoding="utf-8",
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 1 and "fail  secrets" in out and "sessions.jsonl" in out


def test_doctor_scans_secrets_in_anchor_path(capsys, in_tmp):
    """Auditoría #3: anchor_path también viaja en el JSONL versionado."""
    run(capsys, "init")
    event = {
        "op": "save",
        "id": "aaaaaaaaaaaa",
        "ts": 1,
        "kind": "fact",
        "title": "t",
        "body": "b",
        "anchor_path": "https://user:pass@example.com/x.py",
    }
    (in_tmp / ".cairn" / "events.jsonl").write_text(
        json.dumps(event) + "\n", encoding="utf-8"
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 1 and "fail  secrets" in out


SECRET_FIELDS = (
    "title",
    "body",
    "why",
    "source",
    "topic_key",
    "keywords",
    "anchor_path",
)


@pytest.mark.parametrize("field", SECRET_FIELDS)
def test_doctor_scans_secrets_in_every_field(capsys, in_tmp, field):
    """S58: el prefilter no debe saltarse ninguno de los campos que audita."""
    run(capsys, "init")
    event = {
        "op": "save",
        "id": "aaaaaaaaaaaa",
        "ts": 1,
        "kind": "fact",
        "title": "t",
        "body": "b",
        field: "ghp_" + "a" * 36,
    }
    (in_tmp / ".cairn" / "events.jsonl").write_text(
        json.dumps(event) + "\n", encoding="utf-8"
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 1
    assert "fail  secrets" in out
    assert "events.jsonl line 1" in out


def test_doctor_tolerates_a_torn_multibyte_tail(capsys, in_tmp):
    """Auditoría #4: un crash corta la última línea a mitad de carácter UTF-8."""
    run(capsys, "init")
    run(capsys, "save", "--kind", "fact", "--title", "t", "--body", "b")
    path = in_tmp / ".cairn" / "events.jsonl"
    path.write_bytes(path.read_bytes() + b'{"op":"save","body":"\xc3')

    code, out, _ = run(capsys, "doctor")

    assert code == 0 and "ok    events" in out


def test_doctor_reports_a_corrupt_db(capsys, in_tmp):
    """Auditoría #10: sin prueba, un `cairn.db` corrupto podía tumbar doctor."""
    store = in_tmp / ".cairn"
    store.mkdir()
    (store / "events.jsonl").touch()
    (store / "cairn.db").write_bytes(b"not a sqlite database")

    code, out, _ = run(capsys, "doctor")

    assert code == 1 and "fail  index" in out


def test_doctor_reports_git_conflict_markers(capsys, in_tmp):
    run(capsys, "init")
    (in_tmp / ".cairn" / "events.jsonl").write_text(
        '{"op":"save","id":"aaaaaaaaaaaa","ts":1,"kind":"fact","title":"t","body":"b"}\n'
        "<<<<<<< HEAD\n"
        '{"op":"save","id":"bbbbbbbbbbbb","ts":2,"kind":"fact","title":"a","body":"b"}\n'
        "=======\n"
        ">>>>>>> branch\n",
        encoding="utf-8",
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 1
    assert "unresolved Git merge conflict marker" in out


def test_doctor_warns_when_a_save_comes_from_a_clock_ahead(capsys, in_tmp):
    """El orden es (ts, línea): un save con el reloj adelantado ordena al final y
    bloquea su topic_key hasta que el reloj local lo alcanza."""
    run(capsys, "init")
    store = Store(str(in_tmp / ".cairn"))
    try:
        store.save(kind="fact", title="t", body="b", ts=time.time_ns() + 3_600_000_000_000)
    finally:
        store.close()

    code, out, _ = run(capsys, "doctor")

    assert code == 0
    assert "warn  events" in out
    assert "ahead of this clock" in out


def test_doctor_ok_with_configured_claude_hook_targets(capsys, in_tmp):
    run(capsys, "init")
    assert run(capsys, "setup", "claude-code")[0] == 0

    code, out, _ = run(capsys, "doctor")

    assert code == 0
    assert "ok    hook" in out


def test_doctor_warns_when_the_claude_hook_command_is_missing(capsys, in_tmp):
    run(capsys, "init")
    assert run(capsys, "setup", "claude-code")[0] == 0
    settings_path = in_tmp / ".claude" / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    missing = str(in_tmp / "gone" / "python")
    for event in ("SessionStart", "Stop"):
        for group in settings["hooks"][event]:
            for hook in group["hooks"]:
                hook["command"] = missing
    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")

    code, out, _ = run(capsys, "doctor")

    assert code == 0
    assert "warn  hook" in out
    assert "hook command not found" in out and missing in out
    assert "cairn setup claude-code" in out


def test_doctor_warns_when_the_claude_hook_script_is_missing(capsys, in_tmp):
    run(capsys, "init")
    assert run(capsys, "setup", "claude-code")[0] == 0
    script = in_tmp / ".claude" / "hooks" / "cairn_stop.py"
    script.unlink()

    code, out, _ = run(capsys, "doctor")

    assert code == 0
    assert "warn  hook" in out
    assert "hook script not found" in out and script.as_posix() in out
    assert "cairn setup claude-code" in out


def test_doctor_reports_both_missing_claude_hook_targets(capsys, in_tmp):
    run(capsys, "init")
    assert run(capsys, "setup", "claude-code")[0] == 0
    settings_path = in_tmp / ".claude" / "settings.json"
    settings = json.loads(settings_path.read_text(encoding="utf-8"))
    missing = str(in_tmp / "gone" / "python")
    for event in ("SessionStart", "Stop"):
        for group in settings["hooks"][event]:
            for hook in group["hooks"]:
                hook["command"] = missing
    settings_path.write_text(json.dumps(settings, indent=2) + "\n", encoding="utf-8")
    (in_tmp / ".claude" / "hooks" / "cairn_stop.py").unlink()

    code, out, _ = run(capsys, "doctor")

    assert code == 0
    assert "warn  hook" in out
    assert "hook command not found" in out and "hook script not found" in out


def test_doctor_ignores_unrelated_claude_hooks(capsys, in_tmp):
    run(capsys, "init")
    settings_path = in_tmp / ".claude" / "settings.json"
    settings_path.parent.mkdir()
    settings_path.write_text(
        json.dumps(
            {
                "hooks": {
                    "Stop": [
                        {"hooks": [{"type": "command", "command": "echo done"}]}
                    ]
                }
            }
        ),
        encoding="utf-8",
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 0
    assert "ok    hook" in out


def test_doctor_reports_every_invalid_event_line(capsys, in_tmp):
    run(capsys, "init")
    (in_tmp / ".cairn" / "events.jsonl").write_text(
        '{"op":"save"}\n' * 4, encoding="utf-8"
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 1
    assert "fail  events" in out
    assert "4 invalid lines" in out
    assert "line 1" in out and "line 3" in out
    assert "line 4" not in out and "..." in out


def test_doctor_aggregates_secret_hits_into_one_check(capsys, in_tmp):
    run(capsys, "init")
    secret = "ghp_" + "a" * 36
    event = {
        "op": "save",
        "id": "aaaaaaaaaaaa",
        "ts": 1,
        "kind": "fact",
        "title": "t",
        "body": f"token {secret}",
    }
    (in_tmp / ".cairn" / "events.jsonl").write_text(
        json.dumps(event) + "\n", encoding="utf-8"
    )
    (in_tmp / ".cairn" / "sessions.jsonl").write_text(
        json.dumps({"op": "session", "id": "bbbbbbbbbbbb", "summary": secret}) + "\n",
        encoding="utf-8",
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 1
    assert out.count("fail  secrets") == 1
    assert "2 secret hits" in out
    assert "events.jsonl line 1" in out and "sessions.jsonl bbbbbbbbbbbb" in out


def test_doctor_limits_secret_locations_to_the_first_three(capsys, in_tmp):
    run(capsys, "init")
    secret = "ghp_" + "a" * 36
    events = [
        {
            "op": "save",
            "id": f"{number:012x}",
            "ts": number,
            "kind": "fact",
            "title": "t",
            "body": f"token {secret}",
        }
        for number in range(1, 5)
    ]
    (in_tmp / ".cairn" / "events.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in events), encoding="utf-8"
    )

    code, out, _ = run(capsys, "doctor")

    assert code == 1
    assert "4 secret hits" in out
    assert "events.jsonl line 3" in out
    assert "events.jsonl line 4" not in out and "..." in out


def test_doctor_warns_on_invalid_claude_settings(capsys, in_tmp):
    run(capsys, "init")
    settings_path = in_tmp / ".claude" / "settings.json"
    settings_path.parent.mkdir()
    settings_path.write_text("{not json", encoding="utf-8")

    code, out, _ = run(capsys, "doctor")

    assert code == 0
    assert "warn  hook" in out
    assert ".claude/settings.json" in out and "JSON" in out


def test_doctor_reads_events_in_bounded_chunks(capsys, in_tmp):
    """S58: la lectura del JSONL es por trozos, no una lista de todas las líneas."""
    run(capsys, "init")
    # una línea válida que cruza la frontera de un trozo pequeño
    events = [
        {
            "op": "save",
            "id": f"{number:012x}",
            "ts": number + 1,
            "kind": "fact",
            "title": f"t{number}",
            "body": "x" * 200,
        }
        for number in range(20)
    ]
    (in_tmp / ".cairn" / "events.jsonl").write_text(
        "".join(json.dumps(event) + "\n" for event in events), encoding="utf-8"
    )
    from cairn_mem import doctor

    original = doctor.EVENT_CHUNK_BYTES
    doctor.EVENT_CHUNK_BYTES = 128
    try:
        code, out, _ = run(capsys, "doctor")
    finally:
        doctor.EVENT_CHUNK_BYTES = original
    assert code == 0 and "20 events" in out
