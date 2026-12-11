"""Guardas del bench §5 `hits`: las consultas salen del título del objetivo."""

import importlib.util
from contextlib import closing
from pathlib import Path

from cairn_mem.store import Store

BENCH = Path(__file__).resolve().parents[1] / "bench" / "bench_hits.py"


def _module():
    spec = importlib.util.spec_from_file_location("bench_hits", BENCH)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_queries_are_built_from_the_target_title():
    module = _module()
    mem = {"title": "0.2.1 publicada en PyPI"}
    kinds = dict(module.queries(mem, module.doc_freq([mem])))
    assert kinds["title"] == "0.2.1 publicada en pypi"
    assert kinds["first2"] == "0.2.1 publicada"
    assert kinds["rare2"]


def test_main_exits_zero_when_the_target_is_in_the_top3(tmp_path):
    module = _module()
    with closing(Store(str(tmp_path / ".cairn"))) as store:
        store.save(kind="fact", title="Puerto de Vite", body="5173 desarrollo")
        store.save(kind="fact", title="OAuth redirect", body="callback uri")
    assert module.main(["--store", str(tmp_path / ".cairn")]) == 0


def test_main_exits_one_when_a_tie_pushes_the_target_out(tmp_path):
    module = _module()
    with closing(Store(str(tmp_path / ".cairn"))) as store:
        for index in range(4):
            store.save(
                kind="fact",
                topic_key=f"tie/{index}",
                title=f"prueba alpha {index}",
                body="mismo texto",
            )
    assert module.main(["--store", str(tmp_path / ".cairn")]) == 1
