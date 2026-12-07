"""Tests de sesiones (M6): append-only, lectura y tolerancia a línea rasgada."""

import json

import pytest

from cairn_mem.sessions import Sessions


def test_save_and_get_long_summary(tmp_path):
    sessions = Sessions(str(tmp_path))
    summary = "## Goal\nCerrar M6\n\n" + "detalle " * 1000
    sid = sessions.save(summary)
    assert len(sid) == 12
    assert sessions.get(sid)["summary"].startswith("## Goal")


def test_read_does_not_create_the_session_root(tmp_path):
    missing = tmp_path / "missing"
    assert Sessions(str(missing)).all(limit=1) == []
    assert not missing.exists()


def test_negative_limit_returns_no_records(tmp_path):
    sessions = Sessions(str(tmp_path))
    sessions.save("recap")
    assert sessions.all(limit=-1) == []


def test_list_latest_first_and_limit(tmp_path):
    sessions = Sessions(str(tmp_path))
    first = sessions.save("uno", ts=1)
    second = sessions.save("dos", ts=2)
    assert [record["id"] for record in sessions.all()] == [second, first]
    assert [record["id"] for record in sessions.all(limit=1)] == [second]


def test_list_orders_equal_timestamps_by_append_order(tmp_path):
    sessions = Sessions(str(tmp_path))
    first = sessions.save("primera", id="ffffffffffff", ts=1)
    second = sessions.save("segunda", id="000000000000", ts=1)
    assert [record["id"] for record in sessions.all()] == [second, first]


def test_corrupt_tail_is_ignored(tmp_path):
    sessions = Sessions(str(tmp_path))
    sid = sessions.save("ok")
    with open(sessions.path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write('{"op":"session"')
    assert [record["id"] for record in sessions.all()] == [sid]


def test_save_after_torn_tail_keeps_both_sessions(tmp_path):
    """Un crash a mitad de write no puede hacer que el siguiente save rompa el replay."""
    sessions = Sessions(str(tmp_path))
    first = sessions.save("primera")
    with open(sessions.path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write('{"op":"session","id":"')
    second = sessions.save("segunda")

    fresh = Sessions(str(tmp_path))
    assert fresh.get(first)["summary"] == "primera"
    assert fresh.get(second)["summary"] == "segunda"


def test_non_object_line_is_reported_with_its_line(tmp_path):
    """`[1]` es JSON válido pero no un evento: debe fallar con la línea, no con
    AttributeError (lo encontró la revisión de S10)."""
    sessions = Sessions(str(tmp_path))
    sessions.path.write_text(
        '{"op":"session","id":"aaaaaaaaaaaa","ts":1,"summary":"ok"}\n[1]\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="sessions.jsonl line 2"):
        sessions.all()


def test_non_object_torn_tail_is_ignored(tmp_path):
    sessions = Sessions(str(tmp_path))
    sessions.path.write_text(
        '{"op":"session","id":"aaaaaaaaaaaa","ts":1,"summary":"ok"}\n[1]',
        encoding="utf-8",
    )
    assert [record["id"] for record in sessions.all()] == ["aaaaaaaaaaaa"]


def test_torn_tail_inside_a_multibyte_char_is_ignored(tmp_path):
    """Auditoría 2026-11-21 #4: el decode del fichero entero fallaba con
    UnicodeDecodeError antes de llegar a la tolerancia de cola rasgada."""
    sessions = Sessions(str(tmp_path))
    sessions.path.write_text(
        '{"op":"session","id":"aaaaaaaaaaaa","ts":1,"summary":"ok"}\n',
        encoding="utf-8",
    )
    sessions.path.write_bytes(
        sessions.path.read_bytes() + b'{"op":"session","body":"\xc3'
    )

    assert [record["id"] for record in sessions.all()] == ["aaaaaaaaaaaa"]
    assert sessions.last()["id"] == "aaaaaaaaaaaa"


def test_empty_summary_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="empty"):
        Sessions(str(tmp_path)).save("   ")


def test_last_returns_the_newest_and_skips_a_torn_line(tmp_path):
    sessions = Sessions(str(tmp_path))
    assert sessions.last() is None
    sessions.save("primera", ts=1)
    second = sessions.save("segunda", ts=2)
    with open(sessions.path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write('{"op":"session"')
    assert sessions.last()["id"] == second


def test_last_reads_a_long_file_without_loading_it(tmp_path):
    """El último recap se busca en la cola: 5k recaps no se parsean enteros."""
    sessions = Sessions(str(tmp_path))
    for number in range(500):
        sessions.save("linea " * 100, ts=number)
    last = sessions.save("última", ts=10_000)
    assert sessions.last()["id"] == last


def test_last_finds_a_recap_longer_than_the_read_window(tmp_path):
    """MAX_SUMMARY (20k) en UTF-8 de 4 bytes supera los 64 KB: el último recap no
    puede perderse por tamaño de ventana."""
    sessions = Sessions(str(tmp_path))
    sessions.save("primera", ts=1)
    big = sessions.save("\U00010000" * 19_999, ts=2)
    assert sessions.last()["id"] == big


def test_save_repairs_a_long_unterminated_tail(tmp_path):
    """La reparación de cola no puede truncar un recap válido de más de 64 KB."""
    sessions = Sessions(str(tmp_path))
    raw = json.dumps(
        {
            "op": "session",
            "id": "ffffffffffff",
            "ts": 1,
            "summary": "\U00010000" * 19_999,
        }
    ).encode("utf-8")
    assert len(raw) > 64 * 1024
    sessions.path.parent.mkdir(parents=True, exist_ok=True)
    sessions.path.write_bytes(raw)  # sin '\n' final

    second = sessions.save("segunda")

    assert sessions.get("ffffffffffff")["summary"].startswith("\U00010000")
    assert sessions.get(second)["summary"] == "segunda"


def test_unknown_session_returns_none(tmp_path):
    assert Sessions(str(tmp_path)).get("000000000000") is None


def test_all_uses_append_order_not_timestamps(tmp_path):
    sessions = Sessions(str(tmp_path))
    first = sessions.save("primera", ts=2)
    second = sessions.save("segunda", ts=1)
    assert [record["id"] for record in sessions.all()] == [second, first]


def test_last_and_all_agree_when_the_appended_ts_is_older(tmp_path):
    sessions = Sessions(str(tmp_path))
    sessions.save("primera", ts=2)
    second = sessions.save("segunda", ts=1)
    assert sessions.last()["id"] == sessions.all()[0]["id"] == second


@pytest.mark.parametrize(
    "sid", ["", "nope", "FFFFFFFFFFFF", "fffffffffff", "fffffffffffff"]
)
def test_save_rejects_a_malformed_id(tmp_path, sid):
    with pytest.raises(ValueError, match="id"):
        Sessions(str(tmp_path)).save("uno", id=sid)


def test_get_rejects_a_malformed_id(tmp_path):
    with pytest.raises(ValueError, match="id"):
        Sessions(str(tmp_path)).get("NO-ES-UN-ID")


@pytest.mark.parametrize("secret", ["password = hunter2", "AKIAIOSFODNN7EXAMPLE"])
def test_secret_in_summary_is_rejected(tmp_path, secret):
    sessions = Sessions(str(tmp_path))
    with pytest.raises(ValueError, match="secret"):
        sessions.save(f"## Goal\nconfig {secret}")
    assert not sessions.path.exists()


def test_truncated_but_parseable_tail_is_skipped(tmp_path):
    """S19: un corte que deja JSON válido (id no hex o summary ausente) no se
    sirve: ni last ni all ni get devuelven el recap truncado."""
    sessions = Sessions(str(tmp_path))
    real = sessions.save("bueno")
    with open(sessions.path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(json.dumps({"op": "session", "id": "no-hex", "summary": "x"}))
    assert sessions.last()["id"] == real
    assert [record["id"] for record in sessions.all()] == [real]


def test_invalid_session_mid_file_fails_naming_the_line(tmp_path):
    sessions = Sessions(str(tmp_path))
    sessions.save("bueno")
    with open(sessions.path, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(
            json.dumps({"op": "session", "id": "bbbbbbbbbbbb", "ts": 8}) + "\n"
        )
        handle.write(
            json.dumps({"op": "session", "id": "cccccccccccc", "summary": "ok"}) + "\n"
        )
    with pytest.raises(ValueError, match="sessions.jsonl line 2"):
        sessions.all()


@pytest.mark.parametrize(
    "payload",
    [
        "zero\u200bwidth",
        "bidi\u202eoverride",
        "lrm\u200emark",
        "isolate\u2066text\u2069",
        "bom\ufeffhere",
        "soft\u00adhyphen",
    ],
)
def test_save_rejects_cf_format_controls(tmp_path, payload):
    sessions = Sessions(str(tmp_path))
    with pytest.raises(ValueError, match="control"):
        sessions.save(f"resumen {payload}")
    assert not sessions.path.exists()


def test_parse_rejects_cf_format_controls(tmp_path):
    sessions = Sessions(str(tmp_path))
    sessions.path.parent.mkdir(parents=True, exist_ok=True)
    sessions.path.write_text(
        '{"op":"session","id":"aaaaaaaaaaaa","ts":1,"summary":"ok\\u200b"}\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="control"):
        sessions.all()
    assert sessions.last() is None
