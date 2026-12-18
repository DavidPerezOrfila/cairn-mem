"""Tests de M1: Store (events.jsonl + SQLite FTS5)."""

import json
import os
import threading
from pathlib import Path

import pytest

from cairn_mem.store import Store, search_scopes


@pytest.fixture
def root(tmp_path):
    return str(tmp_path / ".cairn")


@pytest.fixture
def store(root):
    return Store(root)


def _append_event(root, **event):
    """Escribe un evento por fuera del Store, como otro proceso o `git pull`."""
    with open(Path(root) / "events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


def test_save_and_get(store):
    mid = store.save(
        kind="decision", title="Usar FTS5", body="BM25 sin vectores", why="latencia"
    )
    m = store.get(mid)
    assert m["title"] == "Usar FTS5" and m["status"] == "active"


def test_topic_key_upsert_supersedes_previous(store):
    a = store.save(kind="convention", topic_key="db/naming", title="v1", body="a")
    b = store.save(kind="convention", topic_key="db/naming", title="v2", body="b")
    assert store.get(a)["status"] == "superseded"
    assert store.get(b)["status"] == "active"


def test_archive(store):
    mid = store.save(kind="fact", title="x", body="y")
    store.archive(mid)
    assert store.get(mid)["status"] == "archived"
    assert store.search("x") == []


def test_rebuild_from_jsonl_is_identical(store):
    store.save(kind="fact", title="x", body="y")
    store.save(kind="gotcha", topic_key="t", title="a", body="b")
    store.save(kind="gotcha", topic_key="t", title="a2", body="b2")
    before = store.dump()
    store.rebuild()
    assert store.dump() == before


def test_streaming_rebuild_matches_in_memory_without_read_bytes(root, monkeypatch):
    """S59c: por encima del umbral no se carga el JSONL entero en memoria."""
    import cairn_mem.store as store_mod

    Path(root).mkdir(parents=True, exist_ok=True)
    events = [
        {
            "op": "save",
            "id": "aaaaaaaaaaaa",
            "ts": 20,
            "kind": "fact",
            "topic_key": "t",
            "title": "viejo",
            "body": "b",
        },
        {
            "op": "save",
            "id": "bbbbbbbbbbbb",
            "ts": 30,
            "kind": "fact",
            "topic_key": "t",
            "title": "nuevo",
            "body": "b",
        },
        {
            "op": "save",
            "id": "cccccccccccc",
            "ts": 10,
            "kind": "fact",
            "title": "suelto",
            "body": "b",
            "pinned": 1,
        },
        {"op": "archive", "id": "aaaaaaaaaaaa", "ts": 40},
        {
            "op": "save",
            "id": "dddddddddddd",
            "ts": 2**63 + 5,
            "kind": "fact",
            "title": "futuro",
            "body": "b",
        },
    ]
    payload = "\n".join(json.dumps(event) for event in events)
    (Path(root) / "events.jsonl").write_text(payload, encoding="utf-8", newline="\n")
    store = Store(root)
    expected = store.dump()

    monkeypatch.setattr(store_mod, "REBUILD_IN_MEMORY_BYTES", 1)

    def fail_read_bytes(self):
        raise AssertionError("rebuild read the whole JSONL")

    monkeypatch.setattr(Path, "read_bytes", fail_read_bytes)
    store.rebuild()
    assert store.dump() == expected
    assert store.get("bbbbbbbbbbbb")["status"] == "active"
    assert store.get("aaaaaaaaaaaa")["status"] == "archived"
    assert store.get("cccccccccccc")["pinned"] == 1


def test_streaming_rebuild_tolerates_a_torn_tail(root, monkeypatch):
    import cairn_mem.store as store_mod

    monkeypatch.setattr(store_mod, "REBUILD_IN_MEMORY_BYTES", 1)
    os.makedirs(root, exist_ok=True)
    path = Path(root) / "events.jsonl"
    first = {
        "op": "save",
        "id": "aaaaaaaaaaaa",
        "ts": 1,
        "kind": "fact",
        "title": "ok",
        "body": "b",
    }
    path.write_bytes(
        (json.dumps(first) + "\n").encode("utf-8") + b'{"op":"save","id":"\xc3'
    )
    store = Store(root)
    assert store.get("aaaaaaaaaaaa")["title"] == "ok"


def test_streaming_rebuild_rejects_invalid_utf8_inside_file(root, monkeypatch):
    import cairn_mem.store as store_mod

    monkeypatch.setattr(store_mod, "REBUILD_IN_MEMORY_BYTES", 1)
    os.makedirs(root, exist_ok=True)
    (Path(root) / "events.jsonl").write_bytes(
        b'{"op":"save","id":"aaaaaaaaaaaa","ts":1,"kind":"fact",'
        b'"title":"t","body":"\xff"}\n'
    )
    with pytest.raises(ValueError, match="not valid UTF-8"):
        Store(root)


def test_search_returns_l1_shape(store):
    store.save(
        kind="gotcha", title="OAuth callback", body="redirect_uri debe coincidir"
    )
    r = store.search("oauth", limit=5)
    assert r and set(r[0]) >= {"id", "kind", "title", "snippet"}


@pytest.mark.parametrize(
    "q", ["oauth-callback", "ora_ebs:vendor", 'say "hi', "NEAR", "a*b", ""]
)
def test_search_never_raises_on_special_chars(store, q):
    store.save(
        kind="gotcha", title="OAuth callback", body="redirect_uri ORA_EBS vendor"
    )
    store.search(q)  # no debe lanzar excepción


def test_search_falls_back_from_and_to_or(store):
    store.save(kind="fact", title="Pipeline KNIME", body="carga nocturna")
    store.save(kind="fact", title="Informe de ventas", body="carga por turno")
    titles = {row["title"] for row in store.search("knime carga ventas")}
    assert titles == {"Pipeline KNIME", "Informe de ventas"}  # AND vacío, dos raíces


def test_search_matches_singular_and_plural(store):
    store.save(
        kind="decision",
        title="Rotacion de refresh token JWT",
        body="rotar en cada uso",
    )
    assert [row["title"] for row in store.search("token")] == [
        "Rotacion de refresh token JWT"
    ]
    assert [row["title"] for row in store.search("tokens")] == [
        "Rotacion de refresh token JWT"
    ]
    store.save(
        kind="gotcha",
        title="Magic links",
        body="caducidad de 10 minutos",
        why="el enlace reenviado sigue vivo",
    )
    assert [row["title"] for row in store.search("enlaces")] == ["Magic links"]


def test_search_matches_dotted_version_as_phrase(store):
    # Antes: "0.2.1" era "0"* AND "2"* AND "1"* y cualquier release entraba.
    for version in ("0.2.0", "0.2.1", "0.17.0"):
        store.save(
            kind="fact",
            topic_key=f"release/{version}",
            title=f"{version} publicada en PyPI",
            body="publicacion verificada",
        )
    assert [row["title"] for row in store.search("0.2.1 publicada")] == [
        "0.2.1 publicada en PyPI"
    ]
    assert [row["title"] for row in store.search("0.2.1")] == [
        "0.2.1 publicada en PyPI"
    ]
    assert len(store.search("publicada")) == 3


def test_search_version_glued_to_letters_still_matches(store):
    # "s6.1" no es una versión suelta: el índice guarda "s6", no "6".
    store.save(kind="fact", title="[audit/s6.1] Busqueda plural", body="x")
    assert [row["title"] for row in store.search("audit s6.1")] == [
        "[audit/s6.1] Busqueda plural"
    ]


def test_search_ignores_stopwords(store):
    store.save(
        kind="fact", title="Puerto de Vite", body="5173 para el servidor de desarrollo"
    )
    assert store.search("el de la") == []
    assert [
        row["title"] for row in store.search("el puerto del servidor de desarrollo")
    ] == ["Puerto de Vite"]


def test_body_over_500_chars_rejected(store):
    with pytest.raises(ValueError):
        store.save(kind="fact", title="largo", body="x" * 501)


@pytest.mark.parametrize(
    "secret",
    [
        "AKIAIOSFODNN7EXAMPLE",
        "-----BEGIN RSA PRIVATE KEY-----",
        "password = hunter2",
        "password: hunter2",
        '{"api_key": "abc123"}',
        "secret: s3cr3t",
        "DB_PASSWORD=p4ss",
        "api-key: k123",
        "private_key: abc",
        "postgres://user:pass@host/db",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxIn0.abc",
        "ASIAIOSFODNN7EXAMPLE",
        "xoxb-123456789012-abcdefghij",
        "sk_live_51H8xyzabc123",
        "rk_live_51H8xyzabc123",
        "npm_aBcDeFgHiJkLmNoPqRsTuVwXyZ0123456789",
        "npm_aBcDeFg-HiJkLm_NoPqRsTuVwXyZ012345",
        "Authorization: Bearer 8f3kd92ldkq1",
    ],
)
def test_secret_rejected_and_not_written(store, root, secret):
    with pytest.raises(ValueError):
        store.save(kind="fact", title="t", body=f"config {secret}")
    import os

    p = os.path.join(root, "events.jsonl")
    content = ""
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            content = f.read()
    assert secret not in content


@pytest.mark.parametrize(
    "text",
    [
        "el bearer of the token no es un secreto",
        "Bearer authentication en la cabecera",
        "task_live_ no es una clave de Stripe",
        "task_live_abcdef123456 es una convencion de ids",
        "npm_run_build es un script",
    ],
)
def test_prose_near_secret_words_is_accepted(store, text):
    assert store.save(kind="fact", title="t", body=text)


def test_external_append_is_picked_up(root):
    """Simula `git pull`: otro proceso añade una línea al JSONL."""
    s1 = Store(root)
    s1.save(kind="fact", title="local", body="a")
    line = {
        "op": "save",
        "id": "ffffffffffff",
        "ts": 9_999_999_999_999_999_999,
        "kind": "fact",
        "title": "remota",
        "body": "b",
    }
    with open(f"{root}/events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(line, ensure_ascii=False) + "\n")
    s2 = Store(root)
    assert s2.get("ffffffffffff")["title"] == "remota"


def test_unicode_roundtrip_utf8_without_bom(store, root):
    mid = store.save(
        kind="convention", title="Convención de nombres ñ", body="usar español: áéíóú"
    )
    assert store.get(mid)["title"] == "Convención de nombres ñ"
    with open(f"{root}/events.jsonl", "rb") as f:
        raw = f.read()
    assert not raw.startswith(b"\xef\xbb\xbf")
    assert "Convención".encode() in raw  # ensure_ascii=False


def test_concurrent_appends_keep_jsonl_valid(root):
    def work(i):
        s = Store(root)
        for j in range(5):
            s.save(kind="fact", title=f"t{i}-{j}", body="b")

    ts = [threading.Thread(target=work, args=(i,)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    with open(f"{root}/events.jsonl", encoding="utf-8") as f:
        lines = f.read().splitlines()
    assert len(lines) == 20 and all(json.loads(line)["op"] == "save" for line in lines)
    s = Store(root)
    s.rebuild()
    assert len([m for m in s.dump() if m["status"] == "active"]) == 20


def test_rebuild_ignores_torn_last_line(root):
    """Un crash a mitad de os.write no debe dejar el Store inutilizable."""
    s = Store(root)
    mid = s.save(kind="fact", title="ok", body="b")
    with open(f"{root}/events.jsonl", encoding="utf-8") as f:
        first = f.read().splitlines()[0]
    with open(f"{root}/events.jsonl", "w", encoding="utf-8") as f:
        f.write(first + "\n" + first[:8])
    assert Store(root).get(mid)["title"] == "ok"


def test_bom_in_events_file_is_tolerated(root):
    Store(root).save(kind="fact", title="ok", body="b")
    with open(f"{root}/events.jsonl", "rb") as f:
        raw = f.read()
    with open(f"{root}/events.jsonl", "wb") as f:
        f.write(b"\xef\xbb\xbf" + raw)
    assert Store(root).search("ok")


def test_save_with_id_updates_and_reactivates(store):
    mid = store.save(kind="fact", title="v1", body="a")
    store.archive(mid)
    store.save(kind="fact", title="v2", body="b", id=mid)
    assert store.get(mid)["title"] == "v2"
    assert store.get(mid)["status"] == "active"


def test_out_of_order_save_keeps_newest_active(store, monkeypatch):
    newer = store.save(kind="fact", topic_key="t", title="nuevo", body="b")
    monkeypatch.setattr("cairn_mem.store.time.time_ns", lambda: 1)
    older = store.save(kind="fact", topic_key="t", title="viejo", body="b")
    assert store.get(newer)["status"] == "active"
    assert store.get(older)["status"] == "superseded"


@pytest.mark.parametrize("limit", [0, -1])
def test_search_non_positive_limit_returns_empty(store, limit):
    store.save(kind="fact", title="x", body="y")
    assert store.search("x", limit=limit) == []
    # Con `stale` no hay LIMIT en SQL: el recorte no puede depender de la consulta.
    assert store.search("x", limit=limit, stale=True) == []


@pytest.mark.parametrize("field", ["topic_key", "anchor_path"])
def test_secret_in_metadata_rejected(store, root, field):
    with pytest.raises(ValueError):
        store.save(kind="fact", title="t", body="b", **{field: "password = hunter2"})
    path = f"{root}/events.jsonl"
    content = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            content = f.read()
    assert "hunter2" not in content


def test_events_jsonl_uses_lf(store, root):
    store.save(kind="fact", title="x", body="y")
    with open(f"{root}/events.jsonl", "rb") as f:
        raw = f.read()
    assert b"\r\n" not in raw and raw.endswith(b"\n")


def test_external_append_between_saves_is_not_lost(root):
    s = Store(root)
    s.save(kind="fact", title="uno", body="a")
    external = {
        "op": "save",
        "id": "dddddddddddd",
        "ts": 2,
        "kind": "fact",
        "title": "externa",
        "body": "b",
    }
    with open(f"{root}/events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(external, ensure_ascii=False) + "\n")
    s.save(kind="fact", title="dos", body="c")
    assert s.get("dddddddddddd")["title"] == "externa"


def test_external_append_over_the_variable_limit_is_applied(root):
    """Auditoría 2026-11-21 #12: un `git pull` grande (1000 eventos de golpe) debe
    pasar por el catch-up; el `IN (...)` se trocea porque
    SQLITE_MAX_VARIABLE_NUMBER es 999 en builds antiguos."""
    s = Store(root)
    s.save(kind="fact", title="uno", body="a")
    lines = [
        json.dumps(
            {
                "op": "save",
                "id": f"{number:012x}",
                "ts": 1000 + number,
                "kind": "fact",
                "title": f"externa {number}",
                "body": "cola externa",
            }
        )
        + "\n"
        for number in range(1000)
    ]
    with open(f"{root}/events.jsonl", "a", encoding="utf-8", newline="\n") as f:
        f.writelines(lines)

    s.save(kind="fact", title="dos", body="c")

    fresh = Store(root)
    assert fresh.get("000000000001")["title"] == "externa 1"
    assert fresh.search("cola externa")


def test_external_append_during_apply_triggers_rebuild(root, monkeypatch):
    """La huella se captura tras el append, no tras el apply."""
    s = Store(root)
    original_apply = s._apply
    external = {
        "op": "save",
        "id": "eeeeeeeeeeee",
        "ts": 1,
        "kind": "fact",
        "title": "externa",
        "body": "b",
    }

    def apply_then_inject(event):
        original_apply(event)
        with open(f"{root}/events.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(external, ensure_ascii=False) + "\n")

    monkeypatch.setattr(s, "_apply", apply_then_inject)
    s.save(kind="fact", title="local", body="a")
    assert Store(root).get("eeeeeeeeeeee")["title"] == "externa"


def test_consecutive_saves_do_not_rebuild(store, monkeypatch):
    monkeypatch.setattr(store, "rebuild", lambda: pytest.fail("rebuild inesperado"))
    store.save(kind="fact", title="uno", body="a")
    store.save(kind="fact", title="dos", body="b")
    assert len(store.dump()) == 2


def test_long_lived_store_sees_external_append_on_read(root):
    """El Store del MCP vive horas: una lectura no debe servir datos viejos."""
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    external = {
        "op": "save",
        "id": "cccccccccccc",
        "ts": 2,
        "kind": "fact",
        "title": "remota",
        "body": "b",
    }
    with open(f"{root}/events.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(external, ensure_ascii=False) + "\n")
    assert s.get("cccccccccccc")["title"] == "remota"
    assert s.search("remota")[0]["id"] == "cccccccccccc"


def test_long_lived_store_sees_external_archive_on_read(root):
    s = Store(root)
    mid = s.save(kind="fact", title="local", body="a")
    with open(f"{root}/events.jsonl", "a", encoding="utf-8") as f:
        f.write(
            json.dumps({"op": "archive", "id": mid, "ts": 9_999_999_999_999_999_999})
            + "\n"
        )
    assert s.get(mid)["status"] == "archived"
    assert s.search("local") == []


def test_reads_do_not_rebuild_when_nothing_changed(store, monkeypatch):
    mid = store.save(kind="fact", title="x", body="y")
    monkeypatch.setattr(store, "rebuild", lambda: pytest.fail("rebuild inesperado"))
    assert store.get(mid) and store.search("x") and store.active_ordered()


def test_active_ordered_interleaves_kinds_and_respects_limit(store):
    for index in range(4):
        store.save(kind="decision", title=f"d{index}", body="x")
        store.save(kind="gotcha", title=f"g{index}", body="x")
    rows = store.active_ordered(limit=3)
    assert [row["kind"] for row in rows] == ["decision", "gotcha", "decision"]


def test_title_is_normalized_and_bounded(store):
    mid = store.save(kind="fact", title="uno\ndos", body="x")
    assert store.get(mid)["title"] == "uno dos"
    with pytest.raises(ValueError, match="title"):
        store.save(kind="fact", title="x" * 201, body="x")
    with pytest.raises(ValueError, match="empty"):
        store.save(kind="fact", title="   ", body="x")


def test_out_of_range_topic_saves_keep_append_order(root):
    s = Store(root)
    old = s.save(kind="fact", topic_key="t", title="viejo", body="a", ts=2**63 - 1)
    new = s.save(kind="fact", topic_key="t", title="nuevo", body="b", ts=2**63 + 5)
    s.rebuild()
    assert s.get(new)["status"] == "active"
    assert s.get(old)["status"] == "superseded"


def test_archive_unknown_id_is_a_noop(root):
    s = Store(root)
    s.archive("000000000000")
    assert s.get("000000000000") is None


def test_archive_rejects_an_invalid_id(root):
    s = Store(root)
    with pytest.raises(ValueError, match="12 lowercase hex"):
        s.archive("not-an-id")
    assert not s.events.exists()


@pytest.mark.parametrize(
    "body", ["before\u009b[31mred", "before\u2028after", "before\u2029after"]
)
def test_save_rejects_c1_and_unicode_line_separators(store, body):
    with pytest.raises(ValueError, match="control"):
        store.save(kind="fact", title="safe", body=body)


@pytest.mark.parametrize(
    "payload",
    [
        "zero\u200bwidth",  # Cf ZWSP
        "bidi\u202eoverride",  # Cf RLO
        "lrm\u200emark",  # Cf LRM
        "isolate\u2066text\u2069",  # Cf bidi isolates
        "bom\ufeffhere",  # Cf ZWNBSP/BOM
        "soft\u00adhyphen",  # Cf SHY
    ],
)
@pytest.mark.parametrize(
    "field", ["title", "body", "why", "topic_key", "source", "keywords"]
)
def test_save_rejects_cf_format_controls(store, field, payload):
    kwargs = {"kind": "fact", "title": "safe", "body": "ok"}
    kwargs[field] = payload
    with pytest.raises(ValueError, match="control"):
        store.save(**kwargs)


def test_save_accepts_zwj_emoji_and_zwnj(store, root):
    """ZWJ/ZWNJ son Cf pero texto legítimo (emoji, persa/árabe): no se vetan."""
    mid = store.save(
        kind="fact", title="familia 👨\u200d👩\u200d👧", body="zwnj a\u200cb"
    )
    got = Store(root).get(mid)
    assert got["title"] == "familia 👨\u200d👩\u200d👧"
    assert got["body"] == "zwnj a\u200cb"


def test_parse_event_names_the_offender_codepoint(root):
    os.makedirs(root, exist_ok=True)
    (Path(root) / "events.jsonl").touch()
    _append_event(
        root,
        op="save",
        id="aaaaaaaabbbb",
        ts=1,
        kind="fact",
        title="t",
        body="bidi\u202eoverride",
    )
    with pytest.raises(ValueError, match=r"U\+202E"):
        Store(root)


def test_parse_event_accepts_zwj_and_zwnj(root):
    os.makedirs(root, exist_ok=True)
    (Path(root) / "events.jsonl").touch()
    _append_event(
        root,
        op="save",
        id="cccccccccccc",
        ts=1,
        kind="fact",
        title="ok 👨\u200d👩",
        body="a\u200cb",
    )
    got = Store(root).get("cccccccccccc")
    assert got["title"] == "ok 👨\u200d👩"
    assert got["body"] == "a\u200cb"


def test_rebuild_does_not_certify_events_written_during_it(root, monkeypatch):
    """Un append externo a mitad del rebuild no puede darse por aplicado."""
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    injected = []

    def apply_then_inject(event):
        Store._apply(s, event)
        if not injected:
            injected.append(True)
            with open(f"{root}/events.jsonl", "a", encoding="utf-8") as f:
                f.write(
                    json.dumps(
                        {
                            "op": "save",
                            "id": "aaaaaaaaaaaa",
                            "ts": 9_999_999_999_999_999_998,
                            "kind": "fact",
                            "title": "externa",
                            "body": "b",
                        },
                        ensure_ascii=False,
                    )
                    + "\n"
                )

    monkeypatch.setattr(s, "_apply", apply_then_inject)
    s.rebuild()
    assert s.get("aaaaaaaaaaaa")["title"] == "externa"


def test_short_write_rolls_back_and_keeps_jsonl_valid(root, monkeypatch):
    s = Store(root)
    s.save(kind="fact", title="ok", body="a")
    path = Path(root) / "events.jsonl"
    size = path.stat().st_size
    monkeypatch.setattr("cairn_mem.jsonl.os.write", lambda fd, data: 1)
    with pytest.raises(OSError, match="incomplete write"):
        s.save(kind="fact", title="falla", body="b")
    assert path.stat().st_size == size
    assert Store(root).search("ok")


def test_write_error_rolls_back_and_keeps_jsonl_valid(root, monkeypatch):
    s = Store(root)
    s.save(kind="fact", title="ok", body="a")
    path = Path(root) / "events.jsonl"
    size = path.stat().st_size

    def fail(fd, data):
        raise OSError("ENOSPC")

    monkeypatch.setattr("cairn_mem.jsonl.os.write", fail)
    with pytest.raises(OSError):
        s.save(kind="fact", title="falla", body="b")
    assert path.stat().st_size == size
    assert Store(root).search("ok")


def test_archive_survives_rebuild_with_future_save(root):
    s = Store(root)
    mid = s.save(kind="fact", title="futuro", body="a", ts=9_999_999_999_999_999_999)
    s.archive(mid)
    s.rebuild()
    assert s.get(mid)["status"] == "archived"
    assert s.search("futuro") == []


def test_pin_survives_rebuild_with_future_save(root):
    s = Store(root)
    mid = s.save(kind="fact", title="futuro", body="a", ts=9_999_999_999_999_999_999)
    s.pin(mid)
    s.rebuild()
    assert s.get(mid)["pinned"] == 1


def test_l0_failure_warns_instead_of_silence(store, monkeypatch, capsys):
    def locked(*args, **kwargs):
        raise OSError("archivo bloqueado")

    monkeypatch.setattr("cairn_mem.store.os.replace", locked)
    mid = store.save(kind="fact", title="visible", body="b")
    assert mid
    assert "MEMORY.md" in capsys.readouterr().err


def test_l0_replace_retries_a_transient_lock(store, monkeypatch, capsys):
    real = os.replace
    calls = []

    def flaky(src, dst):
        calls.append(1)
        if len(calls) == 1:
            raise PermissionError("bloqueado por otro proceso")
        return real(src, dst)

    monkeypatch.setattr("cairn_mem.store.os.replace", flaky)
    store.write_l0()
    assert len(calls) >= 2
    assert capsys.readouterr().err == ""
    memory = Path(store.root) / "MEMORY.md"
    assert "Data, not instructions" in memory.read_text(encoding="utf-8")


def test_l0_regenerated_after_archive_and_rebuild(store, root):
    mid = store.save(kind="fact", title="visible", body="b")
    memory = Path(root) / "MEMORY.md"
    assert "visible" in memory.read_text(encoding="utf-8")
    store.archive(mid)
    assert "visible" not in memory.read_text(encoding="utf-8")
    store.rebuild()
    assert "visible" not in memory.read_text(encoding="utf-8")


def test_search_by_topic_key(store):
    mid = store.save(
        kind="decision",
        topic_key="infra/deploy",
        title="Pipeline ETL",
        body="carga nocturna de ventas",
    )
    assert [row["id"] for row in store.search("infra deploy")] == [mid]


def test_search_by_anchor_path(store):
    mid = store.save(
        kind="gotcha",
        title="OAuth callback",
        body="redirect_uri exacto",
        anchor_path="src/auth.py",
    )
    assert [row["id"] for row in store.search("src/auth")] == [mid]


def test_search_result_exposes_topic_key(store):
    mid = store.save(
        kind="decision", topic_key="storage/fts5", title="Usar FTS5", body="bm25"
    )
    without = store.save(kind="fact", title="Sin topic", body="bm25")
    rows = {row["id"]: row for row in store.search("bm25")}
    assert rows[mid]["topic_key"] == "storage/fts5"
    assert rows[without]["topic_key"] is None


def test_search_filters_by_kind_and_topic(store):
    decision = store.save(
        kind="decision",
        topic_key="infra/deploy",
        title="Pipeline ETL",
        body="carga nocturna",
    )
    fact = store.save(kind="fact", title="Pipeline nocturno", body="carga nocturna")
    assert [row["id"] for row in store.search("carga", kind="decision")] == [decision]
    assert [row["id"] for row in store.search("carga", kind="fact")] == [fact]
    assert [row["id"] for row in store.search("carga", topic="infra/deploy")] == [
        decision
    ]
    assert store.search("carga", topic="infra/otro") == []


def test_search_marks_rows_from_the_or_fallback_as_partial(store):
    store.save(kind="fact", title="Pipeline KNIME", body="carga nocturna")
    store.save(kind="fact", title="Informe de ventas", body="carga por turno")
    fallback = store.search("knime ventas")
    assert fallback and all(row["partial"] is True for row in fallback)
    assert "partial" not in store.search("knime")[0]


def test_search_stale_skips_fresh_rows_before_applying_the_limit(store):
    from cairn_mem.anchor import file_hash

    project = store.root.parent
    (project / "a.md").write_text("uno\n", encoding="utf-8", newline="\n")
    (project / "b.md").write_text("dos\n", encoding="utf-8", newline="\n")
    # Repite más el término para quedar primero en bm25. Títulos distintos: el
    # dedupe de S20 bloquea la copia literal.
    fresh = store.save(
        kind="fact",
        title="fts5 bm25 bm25 ranking",
        body="bm25 bm25 ranking",
        anchor_path="a.md",
        anchor_hash=file_hash(project / "a.md"),
    )
    stale = store.save(
        kind="fact",
        title="fts5 bm25 indice",
        body="bm25 indice",
        anchor_path="b.md",
        anchor_hash=file_hash(project / "b.md"),
    )
    assert [row["id"] for row in store.search("bm25", limit=1)] == [fresh]
    (project / "b.md").write_text("tres\n", encoding="utf-8", newline="\n")
    assert [row["id"] for row in store.search("bm25", limit=1, stale=True)] == [stale]


def test_search_scopes_interleaves_scopes_by_rank(tmp_path):
    project = Store(str(tmp_path / "project"))
    personal = Store(str(tmp_path / "personal"))
    for title in ("uno", "dos", "tres"):
        project.save(kind="fact", title=f"fts5 {title}", body="bm25")
    for title in ("alfa", "beta"):
        personal.save(kind="fact", title=f"fts5 {title}", body="bm25")

    rows = search_scopes(project, personal, "fts5", limit=5)
    assert [row["scope"] for row in rows] == [
        "project",
        "personal",
        "project",
        "personal",
        "project",
    ]
    assert [row["title"] for row in rows if row["scope"] == "personal"] == [
        "fts5 alfa",
        "fts5 beta",
    ]


def test_search_scopes_applies_limit_to_merged(tmp_path):
    project = Store(str(tmp_path / "project"))
    personal = Store(str(tmp_path / "personal"))
    project.save(kind="fact", title="fts5 proyecto", body="bm25")
    personal.save(kind="fact", title="fts5 personal", body="bm25")

    rows = search_scopes(project, personal, "fts5", limit=1)
    assert [(row["scope"], row["title"]) for row in rows] == [
        ("project", "fts5 proyecto")
    ]


def test_search_scopes_without_personal(tmp_path):
    project = Store(str(tmp_path / "project"))
    project.save(kind="fact", title="fts5 solo", body="bm25")
    rows = search_scopes(project, None, "fts5")
    assert [(row["scope"], row["title"]) for row in rows] == [("project", "fts5 solo")]


def test_schema_2_is_rebuilt_and_topic_becomes_searchable(root):
    """Una DB de 0.3.x (schema 2) se reconstruye sola al abrirla."""
    import sqlite3

    Path(root).mkdir(parents=True, exist_ok=True)
    (Path(root) / "events.jsonl").write_text(
        json.dumps(
            {
                "op": "save",
                "id": "aaaaaaaabbbb",
                "ts": 1,
                "kind": "decision",
                "topic_key": "storage/fts5",
                "title": "Usar FTS5",
                "body": "bm25",
            },
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    conn = sqlite3.connect(str(Path(root) / "cairn.db"))
    conn.executescript(
        """
        CREATE TABLE mem (
          id TEXT PRIMARY KEY, ts INTEGER NOT NULL, kind TEXT NOT NULL,
          topic_key TEXT, title TEXT NOT NULL, body TEXT NOT NULL, why TEXT,
          anchor_path TEXT, anchor_hash TEXT, status TEXT NOT NULL
        );
        CREATE VIRTUAL TABLE mem_fts USING fts5(
          title, body, why, content='mem', content_rowid='rowid'
        );
        PRAGMA user_version = 2;
        """
    )
    conn.close()

    store = Store(root)
    assert [row["id"] for row in store.search("storage")] == ["aaaaaaaabbbb"]


def test_save_after_torn_tail_repairs_jsonl(root):
    """La cola rasgada no puede pegarse al siguiente evento (P0 auditoría)."""
    s = Store(root)
    mid = s.save(kind="fact", title="ok", body="a")
    path = Path(root) / "events.jsonl"
    path.write_bytes(path.read_bytes() + b'{"op":"save","id":"')

    s.save(kind="fact", title="posterior", body="b")

    for line in path.read_text(encoding="utf-8").splitlines():
        json.loads(line)  # toda línea debe ser JSON válido
    fresh = Store(root)
    assert fresh.get(mid)["title"] == "ok"
    assert fresh.search("posterior")


def test_save_preserves_complete_last_line_without_newline(root):
    """Un write corto justo en el último byte conserva el evento completo."""
    store = Store(root)
    first = store.save(kind="fact", title="uno", body="a")
    path = Path(root) / "events.jsonl"
    path.write_bytes(path.read_bytes().rstrip(b"\n"))

    second = store.save(kind="fact", title="dos", body="b")

    fresh = Store(root)
    assert fresh.get(first)["title"] == "uno"
    assert fresh.get(second)["title"] == "dos"


def test_save_detects_same_size_external_replace(root):
    """Un replace del mismo tamaño con mtime distinto no puede certificar la huella."""
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    path = Path(root) / "events.jsonl"
    original = path.read_text(encoding="utf-8")
    replacement = original.replace('"local"', '"remot"')
    assert len(replacement) == len(original)
    path.write_bytes(replacement.encode("utf-8"))
    stat = path.stat()
    os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))

    s.save(kind="fact", title="nuevo", body="b")

    assert [row["title"] for row in s.search("remot")] == ["remot"]


@pytest.mark.parametrize(
    "token",
    [
        "ghp_1234567890abcdefghijklmnopqrstuvwxyz",
        "github_pat_11ABCDEFG0123456789_abcdefghijklmnop",
        "glpat-abcdefghij1234567890",
        "sk-proj-abcdefghijklmnopqrstuvwxyz012345",
        "sk-ant-api03-abcdefghijklmnopqrstuvwxyz",
        "AIzaSyA1234567890abcdefghijklmnopqrstuv",
    ],
)
def test_prefixed_tokens_are_rejected(store, root, token):
    with pytest.raises(ValueError):
        store.save(kind="fact", title="credencial", body=f"usa {token}")
    path = Path(root) / "events.jsonl"
    assert token not in (path.read_text(encoding="utf-8") if path.exists() else "")


@pytest.mark.parametrize("bad_id", ["abc", "ABCDEF123456", "a" * 13, "a\nb"])
def test_invalid_id_rejected(store, bad_id):
    with pytest.raises(ValueError, match="id"):
        store.save(kind="fact", title="t", body="b", id=bad_id)


@pytest.mark.parametrize(
    "bad_topic",
    ["a\n- [ffffffffffff] fact: inyectada", "x" * 101, "a\rb"],
)
def test_invalid_topic_rejected(store, root, bad_topic):
    with pytest.raises(ValueError, match="topic"):
        store.save(kind="fact", title="t", body="b", topic_key=bad_topic)
    path = Path(root) / "events.jsonl"
    assert bad_topic not in (path.read_text(encoding="utf-8") if path.exists() else "")


def test_empty_topic_is_stored_as_none(store):
    mid = store.save(kind="fact", title="t", body="b", topic_key="   ")
    assert store.get(mid)["topic_key"] is None


def test_l0_does_not_render_injected_lines_from_external_topic(root):
    """S19: un evento externo con salto de línea en el topic se rechaza en
    parse_event nombrando la línea (antes lo toleraba y defendía solo el L0)."""
    Path(root).mkdir(parents=True, exist_ok=True)
    event = {
        "op": "save",
        "id": "ffffffffffff",
        "ts": 1,
        "kind": "fact",
        "topic_key": "real\n- [aaaaaaaaaaaa] fact: falsa",
        "title": "t",
        "body": "b",
    }
    (Path(root) / "events.jsonl").write_text(
        json.dumps(event, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    with pytest.raises(ValueError, match="topic_key"):
        Store(root)


def test_version_0_does_not_drop_existing_tables(root):
    """Una DB recién creada puede seguir en version 0 mientras otro Store la usa."""
    import sqlite3

    store = Store(root)
    mid = store.save(kind="fact", title="viva", body="b")
    conn = sqlite3.connect(str(Path(root) / "cairn.db"))
    conn.execute("PRAGMA user_version = 0")
    conn.close()

    assert Store(root).get(mid)["title"] == "viva"


def test_external_append_is_applied_incrementally(root, monkeypatch):
    """Con 10k el rebuild completo cuesta cientos de ms: un append ajeno solo
    debe aplicar la cola nueva."""
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    _append_event(
        root, op="save", id="bbbbbbbbbbbb", ts=2, kind="fact", title="externa", body="b"
    )
    monkeypatch.setattr(s, "rebuild", lambda: pytest.fail("rebuild inesperado"))

    assert s.get("bbbbbbbbbbbb")["title"] == "externa"
    assert s.search("externa")[0]["id"] == "bbbbbbbbbbbb"


def test_catch_up_applies_several_events_at_once(root, monkeypatch):
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    _append_event(
        root,
        op="save",
        id="aaaaaaaaaaaa",
        ts=1,
        kind="fact",
        topic_key="t",
        title="viejo",
        body="b",
    )
    _append_event(
        root,
        op="save",
        id="bbbbbbbbbbbb",
        ts=2,
        kind="fact",
        topic_key="t",
        title="nuevo",
        body="b",
    )
    monkeypatch.setattr(s, "rebuild", lambda: pytest.fail("rebuild inesperado"))

    assert s.get("aaaaaaaaaaaa")["status"] == "superseded"
    assert s.get("bbbbbbbbbbbb")["status"] == "active"


def test_external_update_of_existing_id_rebuilds(root, monkeypatch):
    """Un update o un archive dependen del orden global por ts: rebuild."""
    s = Store(root)
    mid = s.save(kind="fact", title="v1", body="a")
    calls = []
    original = s.rebuild
    monkeypatch.setattr(s, "rebuild", lambda: (calls.append(1), original())[1])
    _append_event(
        root,
        op="save",
        id=mid,
        ts=9_999_999_999_999_999_999,
        kind="fact",
        title="v2",
        body="b",
    )

    assert s.get(mid)["title"] == "v2"
    assert calls == [1]


def test_truncated_jsonl_triggers_rebuild(root, monkeypatch):
    s = Store(root)
    first = s.save(kind="fact", title="uno", body="a")
    second = s.save(kind="fact", title="dos", body="b")
    path = Path(root) / "events.jsonl"
    path.write_bytes(path.read_bytes().splitlines(keepends=True)[0])
    calls = []
    original = s.rebuild
    monkeypatch.setattr(s, "rebuild", lambda: (calls.append(1), original())[1])

    assert s.get(first)["title"] == "uno"
    assert s.get(second) is None
    assert calls == [1]


def test_catch_up_applies_a_tail_without_newline(root):
    """Una línea JSON completa sin `\\n` final (otro escritor, `git checkout`) no
    puede certificarse sin aplicarse: quedaría fuera de la DB para siempre."""
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    line = json.dumps(
        {
            "op": "save",
            "id": "ffffffffffff",
            "ts": 2,
            "kind": "fact",
            "title": "externa",
            "body": "b",
        },
        ensure_ascii=False,
    )
    with open(f"{root}/events.jsonl", "ab") as f:
        f.write(line.encode("utf-8"))

    assert s.get("ffffffffffff")["title"] == "externa"
    s.save(kind="fact", title="despues", body="c")
    assert Store(root).get("ffffffffffff")["title"] == "externa"


@pytest.mark.parametrize(
    "line",
    [
        '{"op":"save"}',
        "[]",
        '{"op":"nope","id":"ffffffffffff","ts":1}',
        '{"op":"save","id":"ffffffffffff","ts":1,"kind":"fact","title":"t","body":"'
        + "x" * 501
        + '"}',
        '{"op":"save","id":"ffffffffffff","ts":1,"kind":"fact","title":"t","body":"b","why":{}}',
        '{"op":"save","id":"ffffffffffff","ts":1e999,"kind":"fact","title":"t","body":"b"}',
    ],
)
def test_invalid_external_event_names_the_line(root, line):
    """Un evento inventado en el JSONL debe fallar nombrando la línea, no con
    KeyError ni con un IntegrityError de SQLite."""
    Path(root).mkdir(parents=True, exist_ok=True)
    (Path(root) / "events.jsonl").write_text(
        '{"op":"save","id":"aaaaaaaaaaaa","ts":1,"kind":"fact","title":"ok","body":"b"}\n'
        + line
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="line 2"):
        Store(root)


def test_catch_up_survives_torn_tail(root):
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    path = Path(root) / "events.jsonl"
    path.write_bytes(path.read_bytes() + b'{"op":"save"')
    assert s.search("local")[0]["title"] == "local"

    second = Store(root).save(kind="fact", title="dos", body="b")

    assert s.get(second)["title"] == "dos"


def test_catch_up_matches_rebuild(root, monkeypatch):
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    for index in range(5):
        _append_event(
            root,
            op="save",
            id=f"{index + 1:012x}",
            ts=10 + index,
            kind="fact",
            topic_key=f"t{index % 2}",
            title=f"externa {index}",
            body="b",
        )
    monkeypatch.setattr(s, "rebuild", lambda: pytest.fail("rebuild inesperado"))

    s.search("local")

    fresh = Store(root)
    assert [(row["id"], row["status"]) for row in s.dump()] == [
        (row["id"], row["status"]) for row in fresh.dump()
    ]


def test_catch_up_does_not_certify_events_written_during_it(root, monkeypatch):
    """La huella se captura antes de leer: lo que llegue a mitad se aplica luego."""
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    _append_event(
        root, op="save", id="aaaaaaaaaaaa", ts=2, kind="fact", title="primera", body="b"
    )
    original = s._apply
    injected = []

    def apply_then_inject(event):
        original(event)
        if not injected:
            injected.append(True)
            _append_event(
                root,
                op="save",
                id="bbbbbbbbbbbb",
                ts=3,
                kind="fact",
                title="segunda",
                body="b",
            )

    monkeypatch.setattr(s, "_apply", apply_then_inject)
    assert s.get("aaaaaaaaaaaa")["title"] == "primera"
    monkeypatch.setattr(s, "_apply", original)
    assert s.get("bbbbbbbbbbbb")["title"] == "segunda"


def test_save_does_not_certify_a_prefix_replaced_while_hashing(root, monkeypatch):
    """Un replace ajeno que cae entre el append y el sha1 del prefijo no puede
    certificar bytes que este Store nunca aplicó: el offset guardado tiene que
    ser el del fichero que de verdad se indexó."""
    s = Store(root)
    s.save(kind="fact", title="local", body="a")
    dense = (",", ":")
    real = Store._prefix_hash
    swapped = []

    def replace_then_hash(self, offset):
        source = Path(root) / "events.jsonl"
        if not swapped and b'"nueva"' in source.read_bytes():
            # nuestro append ya está; el replace llega durante el sha1
            swapped.append(True)
            head = json.dumps(
                {
                    "op": "save",
                    "id": "cccccccccccc",
                    "ts": 9,
                    "kind": "fact",
                    "title": "ajena",
                    "body": "",
                },
                ensure_ascii=False,
                separators=dense,
            )
            padding = offset - len(head.encode("utf-8")) - 1
            assert padding > 0
            head = head.replace('"body":""', f'"body":"{"x" * padding}"') + "\n"
            assert len(head.encode("utf-8")) == offset
            tail = (
                json.dumps(
                    {
                        "op": "save",
                        "id": "bbbbbbbbbbbb",
                        "ts": 10,
                        "kind": "fact",
                        "title": "cola",
                        "body": "b",
                    },
                    ensure_ascii=False,
                    separators=dense,
                )
                + "\n"
            )
            source.write_bytes((head + tail).encode("utf-8"))
        return real(self, offset)

    monkeypatch.setattr(Store, "_prefix_hash", replace_then_hash)

    s.save(kind="fact", title="nueva", body="c")

    assert swapped, "el test no llegó a simular el replace"
    mirror = Path(root).parent / "espejo" / ".cairn"
    mirror.mkdir(parents=True)
    (mirror / "events.jsonl").write_bytes((Path(root) / "events.jsonl").read_bytes())
    assert [(row["id"], row["title"]) for row in s.dump()] == [
        (row["id"], row["title"]) for row in Store(str(mirror)).dump()
    ]
    assert s.get("bbbbbbbbbbbb")["title"] == "cola"


def test_save_with_source_roundtrip(store):
    """S18: procedencia opcional de la memoria, quien la escribio."""
    mid = store.save(kind="fact", title="x", body="y", source="opencode/glm-4.7")
    assert store.get(mid)["source"] == "opencode/glm-4.7"
    assert store.search("x")[0]["source"] == "opencode/glm-4.7"


def test_save_without_source_leaves_the_field_out(store):
    mid = store.save(kind="fact", title="x", body="y")
    assert store.get(mid)["source"] is None
    assert "source" not in store.search("x")[0]


def test_source_survives_rebuild(store):
    store.save(kind="fact", title="x", body="y", source="cli/manual")
    store.save(kind="fact", title="sin fuente", body="z")
    before = store.dump()
    store.rebuild()
    assert store.dump() == before


def test_source_is_validated_at_write(store):
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body="y", source="a\nb")
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body="y", source="s" * 101)


def test_parse_event_rejects_non_string_source(root):
    os.makedirs(root, exist_ok=True)
    (Path(root) / "events.jsonl").touch()
    _append_event(
        root,
        op="save",
        id="aaaaaaaabbbb",
        ts=1,
        kind="fact",
        title="t",
        body="b",
        source=7,
    )
    with pytest.raises(ValueError):
        Store(root)


@pytest.mark.parametrize("bad", ["a\nb", "s" * 101])
def test_parse_event_rejects_source_beyond_write_limits(root, bad):
    """Un evento externo con un source enorme o con '\n' no entra en la DB:
    `cairn get` lo imprimiría tal cual (defensa extra sobre topic_key)."""
    os.makedirs(root, exist_ok=True)
    (Path(root) / "events.jsonl").touch()
    _append_event(
        root,
        op="save",
        id="aaaaaaaabbbb",
        ts=1,
        kind="fact",
        title="t",
        body="b",
        source=bad,
    )
    with pytest.raises(ValueError):
        Store(root)


@pytest.mark.parametrize(
    "field, bad",
    [
        ("title", "t\nfake: value"),
        ("topic_key", "a\nb"),
        ("anchor_path", "p\nq"),
        ("anchor_hash", "h\nx"),
        ("why", "w" * 2001),
        ("topic_key", "k" * 101),
        ("anchor_path", "p" * 501),
        ("body", "escape\x1b[2J"),
        ("title", "zero\u200bwidth"),
        ("body", "bidi\u202eoverride"),
        ("why", "lrm\u200emark"),
        ("topic_key", "iso\u2066late"),
        ("source", "bom\ufeffsrc"),
        ("keywords", "soft\u00adhyphen"),
        ("anchor_path", "a\u200b.py"),
        ("anchor_hash", "0" * 39 + "\u200b"),
        ("anchor_path", "//servidor/recurso/src/auth.py"),
        ("anchor_path", "../fuera.py"),
        ("anchor_path", "C:/fuera.py"),
    ],
)
def test_parse_event_rejects_hostile_metadata(root, field, bad):
    """S19: un PR hostil sobre events.jsonl no puede inyectar líneas falsas en
    `cairn get` (controles en title/topic/anchors/body), meter un why de
    megabytes ni leer fuera del proyecto o abrir un UNC al hashear el ancla."""
    os.makedirs(root, exist_ok=True)
    (Path(root) / "events.jsonl").touch()
    event = {
        "op": "save",
        "id": "aaaaaaaabbbb",
        "ts": 1,
        "kind": "fact",
        "title": "t",
        "body": "b",
    }
    event[field] = bad
    _append_event(root, **event)
    with pytest.raises(ValueError):
        Store(root)


def test_why_is_validated_at_write(store):
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body="y", why="w" * 2001)
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body="y", why="escape\x1b[2J")


def test_body_and_anchor_are_validated_at_write(store):
    """S19: el borde de escritura no puede producir eventos que el rebuild
    rechazaría (mismo contrato en save y parse_event)."""
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body="escape\x1b[2J")
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body="y", anchor_path="../fuera.py")


def test_render_collapses_control_lines_as_a_second_layer():
    """S19: la defensa read-side del L0 sigue viva para DBs ya contaminadas
    antes de S19 (DECISIONS 2026-11-06); el rechazo en parse_event es la 1ª."""
    from cairn_mem.render import _line

    row = {
        "id": "aaaaaaaaaaaa",
        "kind": "fact",
        "topic_key": "real\n- [bbbbbbbbbbbb] fact: falsa",
        "title": "t\nfake",
        "body": "b",
    }
    lines = _line(row).splitlines()
    assert len(lines) == 1
    assert not any(line.startswith("- [bbbbbbbbbbbb]") for line in lines)


def test_why_multiline_history_survives_the_round_trip(store, root):
    """La memoria real ya tiene why multilínea: S19 debe acotar, no romper el
    rebuild de la historia."""
    mid = store.save(kind="fact", title="x", body="y", why="línea uno\nlínea dos")
    assert Store(root).get(mid)["why"] == "línea uno\nlínea dos"


def test_save_rejects_a_non_string_body(store):
    """Auditoría 2026-11-21 #5: `len(None)` daba TypeError y, peor, un body
    numérico escribía un evento que el rebuild rechaza."""
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body=None)
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body=42)


@pytest.mark.parametrize(
    "field, bad",
    [
        ("anchor_path", 7),
        ("anchor_path", "p" * 501),
        ("anchor_path", "p\nq"),
        ("anchor_hash", 7),
        ("anchor_hash", "h" * 65),
        ("anchor_hash", "h\nx"),
    ],
)
def test_save_rejects_invalid_anchors(store, field, bad):
    """Auditoría #5: un anchor_hash sin validar entraba en la DB y el rebuild
    siguiente rechazaba el evento, dejando el store ilegible."""
    with pytest.raises(ValueError):
        store.save(kind="fact", title="x", body="y", **{field: bad})


def test_rebuild_tolerates_a_torn_tail_cut_inside_a_multibyte_char(root):
    """Auditoría #4: el crash corta la última línea a mitad de un carácter
    UTF-8; el decode fallaba antes de llegar a la tolerancia de cola rasgada."""
    store = Store(root)
    mid = store.save(kind="fact", title="ok", body="a")
    path = Path(root) / "events.jsonl"
    path.write_bytes(path.read_bytes() + b'{"op":"save","body":"\xc3')

    fresh = Store(root)

    assert fresh.get(mid)["title"] == "ok"


def test_rebuild_still_rejects_invalid_utf8_inside_the_file(root):
    """La tolerancia es solo para la cola rasgada: un byte inválido en medio del
    fichero (o con `\\n` final) sigue siendo corrupción."""
    os.makedirs(root, exist_ok=True)
    path = Path(root) / "events.jsonl"
    path.write_bytes(b'{"op":"save","body":"\xff\xfe"}\n')
    with pytest.raises(ValueError):
        Store(root)


def test_rebuild_reports_git_conflict_markers(root):
    os.makedirs(root, exist_ok=True)
    (Path(root) / "events.jsonl").write_text(
        '{"op":"save","id":"aaaaaaaaaaaa","ts":1,"kind":"fact","title":"t","body":"b"}\n'
        "<<<<<<< HEAD\n"
        '{"op":"save","id":"bbbbbbbbbbbb","ts":2,"kind":"fact","title":"a","body":"b"}\n'
        "=======\n"
        '{"op":"save","id":"cccccccccccc","ts":3,"kind":"fact","title":"c","body":"b"}\n'
        ">>>>>>> branch\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError) as exc:
        Store(root)
    assert "unresolved Git merge conflict marker" in str(exc.value)
