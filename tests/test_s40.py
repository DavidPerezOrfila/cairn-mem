"""F9: varios procesos abren un root sin `cairn.db` a la vez.

El audit 2026-12-03 (F9/H4) señaló que `rebuild` no tiene lock propio: la
serialización depende de SQLite y del `busy_timeout`. El caso real es un clon
recién hecho (`events.jsonl` en Git, sin `cairn.db`) con varios agentes
arrancando a la vez; cada uno reconstruye y escribe el L0.
"""

import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

from cairn_mem.store import SCHEMA_VERSION, Store

WORKERS = 10
PRELOAD = 200

CHILD = """
import sys

from cairn_mem.store import Store

root, worker = sys.argv[1], int(sys.argv[2])
store = Store(root)
try:
    store.save(kind="fact", title=f"worker {worker}", body="b")
    assert store.search("filler", limit=5), "el rebuild no aplicó los eventos previos"
    assert store.search(f"worker {worker}", limit=1)
finally:
    store.close()
"""


def _env() -> dict:
    source = str(Path(__file__).resolve().parents[1] / "src")
    base = os.environ.get("PYTHONPATH", "")
    return {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([source, base]).strip(os.pathsep),
    }


def test_many_processes_open_a_root_without_a_db(tmp_path):
    root = tmp_path / ".cairn"
    root.mkdir()
    lines = [
        json.dumps(
            {
                "op": "save",
                "id": f"{index:012x}",
                "ts": 1000 + index,
                "kind": "fact",
                "title": f"filler {index}",
                "body": "b",
            }
        )
        for index in range(PRELOAD)
    ]
    (root / "events.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )
    processes = [
        subprocess.Popen(
            [sys.executable, "-c", CHILD, str(root), str(worker)],
            env=_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        for worker in range(WORKERS)
    ]
    try:
        for process in processes:
            _, err = process.communicate(timeout=120)
            assert process.returncode == 0, err.decode(errors="replace")
            assert b"could not update MEMORY.md" not in err
    finally:
        for process in processes:
            if process.poll() is None:  # timeout o fallo: no dejar huérfanos
                process.kill()
                process.wait()

    store = Store(str(root))
    try:
        rows = store.dump()
    finally:
        store.close()
    with sqlite3.connect(str(root / "cairn.db")) as conn:
        version = conn.execute("PRAGMA user_version").fetchone()[0]

    assert len(rows) == PRELOAD + WORKERS
    assert len({row["id"] for row in rows}) == PRELOAD + WORKERS
    assert version == SCHEMA_VERSION
    titles = {row["title"] for row in rows}
    assert {f"worker {worker}" for worker in range(WORKERS)} <= titles
