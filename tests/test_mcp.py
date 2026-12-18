"""Tests del servidor MCP (M5): JSON-RPC, tools y framing stdio."""

import io
import json
import subprocess
import sys

import pytest

from cairn_mem.mcp import Server, serve


@pytest.fixture(autouse=True)
def in_tmp(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CAIRN_DIR", raising=False)
    monkeypatch.setenv("CAIRN_HOME", str(tmp_path / "home"))
    (tmp_path / ".cairn").mkdir()
    (tmp_path / ".cairn" / "events.jsonl").touch()
    return tmp_path


def call(server, name, **arguments):
    return server.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
    )


def text(response):
    return response["result"]["content"][0]["text"]


def test_initialize_and_list_tools():
    server = Server()
    response = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2025-06-18", "capabilities": {}},
        }
    )
    assert response["result"]["protocolVersion"] == "2025-06-18"
    assert response["result"]["serverInfo"]["name"] == "cairn-mem"

    response = server.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
    names = {tool["name"] for tool in response["result"]["tools"]}
    assert names == {
        "save",
        "search",
        "get",
        "context",
        "save_session",
        "archive",
        "session_list",
        "session_get",
    }


def test_personal_scope_roundtrip(in_tmp):
    server = Server()
    memory_id = text(
        call(
            server,
            "save",
            kind="convention",
            title="Commits en LF",
            body="todos los repos",
            scope="personal",
        )
    )
    assert (in_tmp / "home" / "events.jsonl").exists()
    found = json.loads(text(call(server, "search", query="commits")))
    assert [(row["id"], row["scope"]) for row in found] == [(memory_id, "personal")]
    found = json.loads(text(call(server, "search", query="commits", scope="personal")))
    assert found[0]["id"] == memory_id
    assert (
        json.loads(text(call(server, "get", id=memory_id)))["title"] == "Commits en LF"
    )


def test_search_without_personal_dir_does_not_create_it(in_tmp):
    server = Server()
    call(server, "save", kind="fact", title="t", body="b")
    call(server, "search", query="t")
    assert not (in_tmp / "home").exists()


def test_read_only_search_personal_does_not_create_missing_home(in_tmp):
    server = Server(read_only=True)
    rows = json.loads(text(call(server, "search", query="t", scope="personal")))
    assert rows == []
    assert not (in_tmp / "home").exists()


def test_search_transversal_merges_both_scopes():
    server = Server()
    project_id = text(
        call(server, "save", kind="decision", title="Pipeline de commits", body="CI")
    )
    personal_id = text(
        call(
            server,
            "save",
            kind="convention",
            title="Commits en LF",
            body="todos los repos",
            scope="personal",
        )
    )
    rows = json.loads(text(call(server, "search", query="commits")))
    assert [(row["id"], row["scope"]) for row in rows] == [
        (project_id, "project"),
        (personal_id, "personal"),
    ]
    only_personal = json.loads(
        text(call(server, "search", query="commits", scope="personal"))
    )
    assert [row["id"] for row in only_personal] == [personal_id]
    only_project = json.loads(
        text(call(server, "search", query="commits", scope="project"))
    )
    assert [row["id"] for row in only_project] == [project_id]


def test_session_tool_stores_summary(in_tmp):
    server = Server()
    sid = text(call(server, "save_session", summary="## Goal\nCerrar M6"))
    assert len(sid) == 12
    raw = (in_tmp / ".cairn" / "sessions.jsonl").read_text(encoding="utf-8")
    assert "Cerrar M6" in raw
    assert "Cerrar M6" not in (in_tmp / ".cairn" / "events.jsonl").read_text(
        encoding="utf-8"
    )


def test_session_tool_personal_scope(in_tmp):
    server = Server()
    text(call(server, "save_session", summary="recap global", scope="personal"))
    raw = (in_tmp / "home" / "sessions.jsonl").read_text(encoding="utf-8")
    assert "recap global" in raw


def test_get_personal_without_project_init(in_tmp):
    server = Server()
    memory_id = text(
        call(
            server, "save", kind="fact", title="Compartida", body="x", scope="personal"
        )
    )
    (in_tmp / ".cairn" / "events.jsonl").unlink()
    (in_tmp / ".cairn").rmdir()
    memory = json.loads(text(call(server, "get", id=memory_id)))
    assert memory["title"] == "Compartida"
    found = json.loads(text(call(server, "search", query="compartida")))
    assert [(row["id"], row["scope"]) for row in found] == [(memory_id, "personal")]


def test_get_honors_an_explicit_scope(in_tmp):
    server = Server()
    project = text(call(server, "save", kind="fact", title="Project", body="x"))
    personal = text(
        call(server, "save", kind="fact", title="Personal", body="x", scope="personal")
    )
    assert (
        json.loads(text(call(server, "get", id=project, scope="project")))["title"]
        == "Project"
    )
    assert (
        json.loads(text(call(server, "get", id=personal, scope="personal")))["title"]
        == "Personal"
    )
    assert (
        call(server, "get", id=personal, scope="project")["result"]["isError"] is True
    )
    assert (
        call(server, "get", id=project, scope="personal")["result"]["isError"] is True
    )


def test_notification_has_no_response():
    server = Server()
    assert (
        server.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None
    )


def test_save_search_get_roundtrip():
    server = Server()
    response = call(
        server,
        "save",
        kind="gotcha",
        title="OAuth callback",
        body="redirect_uri debe coincidir",
        why="visto en producción",
    )
    memory_id = text(response) if "result" in response else None
    assert memory_id and len(memory_id) == 12

    results = json.loads(text(call(server, "search", query="oauth")))
    assert results[0]["id"] == memory_id

    memory = json.loads(text(call(server, "get", id=memory_id)))
    assert memory["title"] == "OAuth callback"


def test_save_uses_topic_and_anchor(in_tmp):
    server = Server()
    (in_tmp / "a.py").write_text("x\n", encoding="utf-8")
    first = text(call(server, "save", kind="fact", title="A", body="v1", topic="t"))
    second = text(
        call(
            server, "save", kind="fact", title="A", body="v2", topic="t", anchor="a.py"
        )
    )
    assert first != second
    rows = {row["id"]: row for row in server.store().dump()}
    assert rows[first]["status"] == "superseded"
    assert rows[second]["status"] == "active"
    assert rows[second]["anchor_path"] == "a.py"


def test_save_with_id_updates_in_place():
    """Re-anclar por MCP necesita `id`: con `topic` pasaría, sin topic crearía
    una memoria nueva en vez de reescribir la que quedó stale."""
    server = Server()
    memory_id = text(call(server, "save", kind="fact", title="A", body="v1"))
    same = text(call(server, "save", kind="fact", title="A", body="v2", id=memory_id))
    assert same == memory_id
    assert server.store().get(memory_id)["body"] == "v2"


def test_archive_tool_archives_memory():
    server = Server()
    memory_id = text(
        call(server, "save", kind="fact", title="T", body="B", topic="t/one")
    )
    assert (
        "archived"
        in call(server, "archive", id=memory_id)["result"]["content"][0]["text"]
    )
    rows = {row["id"]: row for row in server.store().dump()}
    assert rows[memory_id]["status"] == "archived"
    found = json.loads(text(call(server, "search", query="t/one")))
    assert found == []


def test_archive_tool_personal_scope(in_tmp):
    server = Server()
    memory_id = text(
        call(
            server,
            "save",
            kind="fact",
            title="T",
            body="B",
            topic="t/two",
            scope="personal",
        )
    )
    text(call(server, "archive", id=memory_id, scope="personal"))
    rows = {row["id"]: row for row in server.personal().dump()}
    assert rows[memory_id]["status"] == "archived"


def test_archive_tool_missing_memory():
    response = call(Server(), "archive", id="000000000000")
    assert response["result"]["isError"] is True
    assert "does not exist" in text(response)


def test_archive_tool_falls_back_to_personal(in_tmp):
    """Auditoría 2026-11-21 #6: el CLI y `get` buscan en ambos scopes; archive
    solo miraba el proyecto."""
    server = Server()
    memory_id = text(
        call(server, "save", kind="fact", title="T", body="B", scope="personal")
    )

    assert text(call(server, "archive", id=memory_id)) == f"archived {memory_id}"
    rows = {row["id"]: row for row in server.personal().dump()}
    assert rows[memory_id]["status"] == "archived"


def test_save_session_ignores_sessions_in_gitignore(in_tmp):
    """Auditoría #9: el MCP nunca llamaba a `_ignore_sessions` y el scope
    personal no tiene `.gitignore`."""
    server = Server()
    call(server, "save_session", summary="recap")
    call(server, "save_session", summary="recap global", scope="personal")

    for root in (in_tmp / ".cairn", in_tmp / "home"):
        assert "sessions.jsonl" in (root / ".gitignore").read_text(encoding="utf-8")


def test_session_list_and_get_roundtrip():
    server = Server()
    call(server, "save_session", summary="## Goal\nS1 primera")
    call(server, "save_session", summary="## Goal\nS2 segunda")
    call(server, "save_session", summary="## Goal\nS3 tercera")
    listed = json.loads(text(call(server, "session_list", limit=1)))
    assert [row["preview"] for row in listed] == ["## Goal S3 tercera"]
    listed = json.loads(text(call(server, "session_list", limit=2)))
    assert [row["preview"][-len("S2 segunda") :] for row in listed] == [
        "S3 tercera",
        "S2 segunda",
    ]
    all_ids = [row["id"] for row in json.loads(text(call(server, "session_list")))]
    assert len(all_ids) == 3
    got = json.loads(text(call(server, "session_get", id=all_ids[0])))
    assert got["summary"] == "## Goal\nS3 tercera"


def test_session_list_validates_limit():
    server = Server()
    response = call(server, "session_list", limit=True)
    assert response["result"]["isError"] is True
    response = call(server, "session_list", limit="3")
    assert response["result"]["isError"] is True


def test_session_get_missing():
    response = call(Server(), "session_get", id="000000000000")
    assert response["result"]["isError"] is True
    assert "does not exist" in text(response)


def test_session_tools_respect_scope(in_tmp):
    server = Server()
    project_id = text(call(server, "save_session", summary="sesión del proyecto"))
    text(call(server, "save_session", summary="sesión personal", scope="personal"))
    listed = json.loads(text(call(server, "session_list", scope="personal")))
    assert all(row["id"] != project_id for row in listed)
    assert "sesión personal" in listed[0]["preview"]
    got = json.loads(text(call(server, "session_get", id=project_id)))
    assert got["summary"] == "sesión del proyecto"


def test_context_returns_l0():
    server = Server()
    call(server, "save", kind="decision", title="Usar FTS5", body="bm25")
    body = text(call(server, "context"))
    assert body.startswith("# Project memory")
    assert "Usar FTS5" in body


def test_context_includes_last_session_without_touching_l0(in_tmp):
    server = Server()
    call(server, "save", kind="decision", title="Usar FTS5", body="bm25")
    call(server, "save_session", summary="## Goal\nCerrar M9")
    body = text(call(server, "context"))
    assert "Usar FTS5" in body and "Cerrar M9" in body
    memory = (in_tmp / ".cairn" / "MEMORY.md").read_text(encoding="utf-8")
    assert "Cerrar M9" not in memory


def test_context_ignores_personal_session():
    server = Server()
    call(server, "save", kind="decision", title="Usar FTS5", body="bm25")
    call(server, "save_session", summary="recap global", scope="personal")
    assert "recap global" not in text(call(server, "context"))


def test_context_truncates_long_session_summary():
    server = Server()
    call(server, "save_session", summary="x" * 9000)
    body = text(call(server, "context"))
    assert "… (truncated)" in body and len(body) < 9000


def test_context_keeps_the_tail_of_a_long_session_summary():
    server = Server()
    summary = "inicio del recap\n" + "x" * 8000 + "\nla última línea FIN"
    call(server, "save_session", summary=summary)
    body = text(call(server, "context"))
    assert "inicio del recap" in body and "la última línea FIN" in body


def test_tool_errors_are_structured():
    server = Server()
    response = call(server, "save", kind="fact", title="t", body="password = hunter2")
    assert response["result"]["isError"] is True
    assert "secret" in text(response)

    response = call(server, "get", id="000000000000")
    assert response["result"]["isError"] is True


def test_unknown_method_and_bad_request():
    server = Server()
    response = server.handle({"jsonrpc": "2.0", "id": 1, "method": "nope"})
    assert response["error"]["code"] == -32601
    response = server.handle({"jsonrpc": "2.0", "id": 2})
    assert response["error"]["code"] == -32600
    response = call(server, "nope")
    assert response["error"]["code"] == -32602


def test_tools_carry_annotations():
    response = Server().handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    tools = {t["name"]: t["annotations"] for t in response["result"]["tools"]}
    expected_keys = {
        "readOnlyHint",
        "destructiveHint",
        "idempotentHint",
        "openWorldHint",
    }
    for name, annotations in tools.items():
        assert set(annotations) == expected_keys, name
        assert all(type(value) is bool for value in annotations.values()), name
    for name in ("search", "get", "context", "session_list", "session_get"):
        assert tools[name] == {
            "readOnlyHint": True,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        }, name
    for name in ("save", "archive"):
        assert tools[name] == {
            "readOnlyHint": False,
            "destructiveHint": True,
            "idempotentHint": False,
            "openWorldHint": False,
        }, name
    assert tools["save_session"] == {
        "readOnlyHint": False,
        "destructiveHint": False,
        "idempotentHint": False,
        "openWorldHint": False,
    }


def test_read_only_server_exposes_and_allows_only_read_tools(in_tmp):
    server = Server(read_only=True)
    response = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    names = {tool["name"] for tool in response["result"]["tools"]}
    assert names == {"search", "get", "context", "session_list", "session_get"}
    response = call(server, "save", kind="fact", title="T", body="B")
    assert response["error"]["code"] == -32602
    assert "read-only" in response["error"]["message"]
    # la denegación no escribe nada en events.jsonl
    assert (in_tmp / ".cairn" / "events.jsonl").read_text(encoding="utf-8") == ""


def test_mcp_read_only_flag_subprocess(in_tmp):
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {
                "name": "save",
                "arguments": {"kind": "fact", "title": "T", "body": "B"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "archive",
                "arguments": {"id": "000000000000"},
            },
        },
    ]
    payload = "\n".join(json.dumps(m) for m in messages) + "\n"
    process = subprocess.run(
        [sys.executable, "-m", "cairn_mem.cli", "mcp", "--read-only"],
        input=payload.encode("utf-8"),
        capture_output=True,
        cwd=in_tmp,
        check=False,
    )
    assert process.returncode == 0, process.stderr
    responses = [
        json.loads(line) for line in process.stdout.decode("utf-8").splitlines()
    ]
    assert {tool["name"] for tool in responses[0]["result"]["tools"]} == {
        "search",
        "get",
        "context",
        "session_list",
        "session_get",
    }
    assert responses[1]["error"]["code"] == -32602  # save
    assert responses[2]["error"]["code"] == -32602  # archive


def test_save_accepts_source():
    server = Server()
    memory_id = text(
        call(
            server,
            "save",
            kind="fact",
            title="T",
            body="B",
            source="claude/review",
        )
    )
    memory = json.loads(text(call(server, "get", id=memory_id)))
    assert memory["source"] == "claude/review"


def test_save_source_is_validated():
    response = call(
        Server(),
        "save",
        kind="fact",
        title="T",
        body="B",
        source="s" * 101,
    )
    assert response["result"]["isError"] is True


def test_save_rejects_non_string_why():
    """Un `why` no-string llegaba a reject_secrets y fallaba con TypeError crudo."""
    response = call(
        Server(),
        "save",
        kind="fact",
        title="T",
        body="B",
        why=5,
    )
    assert response["result"]["isError"] is True
    assert "why" in text(response)


@pytest.mark.parametrize(
    "field,value",
    [
        ("title", "ti\u200btle"),
        ("body", "bo\u202edy"),
        ("why", "wh\ufeffy"),
        ("topic", "to\u2066pic"),
    ],
)
def test_save_rejects_cf_format_controls(field, value):
    kwargs = {"kind": "fact", "title": "T", "body": "B"}
    kwargs[field] = value
    response = call(Server(), "save", **kwargs)
    assert response["result"]["isError"] is True
    assert "control" in text(response).lower()


def test_initialize_falls_back_to_supported_version():
    server = Server()
    response = server.handle(
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "1999-01-01"},
        }
    )
    assert response["result"]["protocolVersion"] == "2025-06-18"


def test_save_rejects_anchor_outside_project(in_tmp):
    outside = in_tmp.parent / "outside.py"
    outside.write_text("x\n", encoding="utf-8")
    response = call(
        Server(),
        "save",
        kind="fact",
        title="t",
        body="b",
        anchor="../outside.py",
    )
    assert response["result"]["isError"] is True
    assert "inside the project" in text(response)


def test_serve_ndjson_and_parse_error():
    payload = b'{"jsonrpc":"2.0","id":1,"method":"ping"}\nnot json\n\n'
    out = io.BytesIO()
    assert serve(stdin=io.BytesIO(payload), stdout=out) == 0
    lines = out.getvalue().splitlines()
    assert json.loads(lines[0])["result"] == {}
    assert json.loads(lines[1])["error"]["code"] == -32700
    assert b"\r\n" not in out.getvalue()


def test_serve_internal_error_is_english(monkeypatch):
    """Auditoría 2026-11-21 #7: el borde MCP es solo inglés; el error interno
    era la única cadena en español."""

    def boom(self, request):
        raise RuntimeError("boom")

    monkeypatch.setattr(Server, "handle", boom)
    out = io.BytesIO()
    payload = b'{"jsonrpc":"2.0","id":1,"method":"ping"}\n'

    assert serve(stdin=io.BytesIO(payload), stdout=out) == 0

    assert json.loads(out.getvalue())["error"]["message"] == "internal error"


def test_stdio_subprocess_roundtrip(in_tmp):
    messages = [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {
                "name": "save",
                "arguments": {"kind": "fact", "title": "T", "body": "B"},
            },
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "tools/call",
            "params": {"name": "search", "arguments": {"query": "T"}},
        },
    ]
    payload = "\n".join(json.dumps(m) for m in messages) + "\n"
    process = subprocess.run(
        [sys.executable, "-m", "cairn_mem.cli", "mcp"],
        input=payload.encode("utf-8"),
        capture_output=True,
        cwd=in_tmp,
        check=False,
    )
    assert process.returncode == 0, process.stderr
    assert b"\r\n" not in process.stdout
    responses = [
        json.loads(line) for line in process.stdout.decode("utf-8").splitlines()
    ]
    assert [r["id"] for r in responses] == [1, 2, 3, 4]
    assert responses[1]["result"]["tools"]
    assert "T" in responses[3]["result"]["content"][0]["text"]


def test_mcp_without_init_returns_tool_error(in_tmp):
    (in_tmp / ".cairn" / "events.jsonl").unlink()
    (in_tmp / ".cairn").rmdir()
    server = Server()
    response = call(server, "search", query="x")
    assert response["result"]["isError"] is True
    assert "cairn init" in text(response)
    response = call(server, "session_list")
    assert response["result"]["isError"] is True
    assert "cairn init" in text(response)


def test_tool_limit_defaults_match_descriptions():
    server = Server()
    listed = server.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    descriptions = {
        tool["name"]: tool["inputSchema"]["properties"]["limit"]["description"]
        for tool in listed["result"]["tools"]
        if "limit" in tool["inputSchema"]["properties"]
    }
    for i in range(7):
        call(
            server,
            "save",
            kind="fact",
            topic=f"test/{i}",
            title=f"shared fact {i}",
            body="term",
        )
    for i in range(21):
        call(server, "save_session", summary=f"session {i}")
    cases = (("search", {"query": "shared"}), ("session_list", {}))
    for name, arguments in cases:
        default = int(descriptions[name].split("default ", 1)[1].rstrip("."))
        rows = json.loads(text(call(server, name, **arguments)))
        assert len(rows) == default


def test_search_filters_by_kind_and_marks_partial_rows():
    server = Server()
    decision = text(
        call(
            server, "save", kind="decision", title="Pipeline ETL", body="carga nocturna"
        )
    )
    text(call(server, "save", kind="fact", title="Informe de ventas", body="turno"))
    rows = json.loads(text(call(server, "search", query="carga", kind="decision")))
    assert [row["id"] for row in rows] == [decision]
    fallback = json.loads(text(call(server, "search", query="carga ventas")))
    assert fallback and all(row["partial"] is True for row in fallback)


def test_search_by_topic_returns_topic_key():
    server = Server()
    memory_id = text(
        call(
            server,
            "save",
            kind="decision",
            topic="storage/fts5",
            title="Usar FTS5",
            body="bm25",
        )
    )
    rows = json.loads(text(call(server, "search", query="storage/fts5")))
    assert rows[0]["id"] == memory_id
    assert rows[0]["topic_key"] == "storage/fts5"
