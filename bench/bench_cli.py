"""Medición end-to-end de la CLI: p50/p95 de search y save con 1k y 10k registros.

Uso: python bench/bench_cli.py [--reps 20] [--stale] [--json]
El sembrado escribe el JSONL directamente y deja que Store lo reconstruya;
así se mide la CLI real sin pagar O(n²) durante el montaje.
"""

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from contextlib import closing
from pathlib import Path

from cairn_mem.anchor import file_hash
from cairn_mem.store import Store

KINDS = ("decision", "convention", "gotcha", "fact")
SEARCH_SLO_MS = 350
SAVE_SLO_MS = 500
SIZES = (1000, 10000)
ANCHOR_BYTES = 10 * 1024
ANCHOR_FILES = 8


def _seed(root: Path, count: int, with_anchors: bool = False) -> None:
    lines = []
    for i in range(count):
        title = f"memoria {i} oauth" if i % 10 == 0 else f"memoria {i}"
        event = {
            "op": "save",
            "id": f"{i:012x}",
            "ts": 1_700_000_000_000_000_000 + i,
            "kind": KINDS[i % 4],
            "title": title,
            "body": f"detalle sintetico {i}",
        }
        if with_anchors and i % 10 == 0:
            # Anclas frescas compartidas (muchas memorias apuntan al mismo
            # fichero): --stale recorre todo el ranking sin cortar en limit y,
            # sin prewarm, relee el mismo ancla una vez por memoria.
            name = f"ancla_{(i // 10) % ANCHOR_FILES}.txt"
            path = root.parent / name
            if not path.exists():
                data = (f"linea {i}\n" * (ANCHOR_BYTES // 9 + 1))[:ANCHOR_BYTES]
                path.write_text(data, encoding="utf-8", newline="\n")
            event["anchor_path"] = name
            event["anchor_hash"] = file_hash(path)
        lines.append(json.dumps(event, ensure_ascii=False))
    (root / "events.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )


def _stats(values: list[float]) -> dict:
    ordered = sorted(values)
    return {
        "p50_ms": round(statistics.median(ordered), 1),
        "p95_ms": round(ordered[max(0, int(len(ordered) * 0.95) - 1)], 1),
        "min_ms": round(ordered[0], 1),
        "max_ms": round(ordered[-1], 1),
    }


def _cli_ms(root: Path, args: list[str], reps: int) -> list[float]:
    env = dict(os.environ, CAIRN_DIR=str(root))
    times = []
    for _ in range(reps):
        start = time.perf_counter()
        subprocess.run(
            [sys.executable, "-m", "cairn_mem.cli", *args],
            env=env,
            capture_output=True,
            check=True,
        )
        times.append((time.perf_counter() - start) * 1000)
    return times


def bench_size(count: int, reps: int, stale: bool = False) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"cairn-bench-{count}-") as tmp:
        root = Path(tmp) / ".cairn"
        root.mkdir()

        start = time.perf_counter()
        _seed(root, count, with_anchors=stale)
        with closing(Store(str(root))) as store:
            rebuild_ms = (time.perf_counter() - start) * 1000

        searches = _cli_ms(root, ["search", "oauth", "--limit", "5"], reps)
        stale_searches = (
            _cli_ms(root, ["search", "oauth", "--limit", "5", "--stale"], reps)
            if stale
            else None
        )
        saves = _cli_ms(
            root,
            [
                "save",
                "--kind",
                "fact",
                "--topic",
                "bench/save",
                "--title",
                "bench",
                "--body",
                "bench",
            ],
            reps,
        )

        with closing(Store(str(root))) as store:
            internal = []
            for _ in range(20):
                start = time.perf_counter()
                store.search("oauth")
                internal.append((time.perf_counter() - start) * 1000)
            internal_stale = []
            if stale:
                for _ in range(20):
                    start = time.perf_counter()
                    store.search("oauth", stale=True)
                    internal_stale.append((time.perf_counter() - start) * 1000)

        result = {
            "records": count,
            "rebuild_ms": round(rebuild_ms, 1),
            "search": _stats(searches),
            "save": _stats(saves),
            "internal_search": _stats(internal),
        }
        if stale_searches is not None:
            result["search_stale"] = _stats(stale_searches)
            result["internal_search_stale"] = _stats(internal_stale)
        return result


def slo_ok(result: dict) -> bool:
    stale_ok = (
        "search_stale" not in result
        or result["search_stale"]["p95_ms"] < SEARCH_SLO_MS
    )
    return (
        result["search"]["p95_ms"] < SEARCH_SLO_MS
        and result["save"]["p95_ms"] < SAVE_SLO_MS
        and stale_ok
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reps", type=int, default=20)
    parser.add_argument(
        "--stale", action="store_true", help="mide también search --stale con anclas"
    )
    parser.add_argument("--json", action="store_true")
    ns = parser.parse_args(argv)
    results = [bench_size(count, ns.reps, stale=ns.stale) for count in SIZES]
    ok = all(slo_ok(result) for result in results)
    if ns.json:
        print(json.dumps(results, indent=2))
        return 0 if ok else 1
    for result in results:
        print(f"{result['records']} registros")
        print(f"  rebuild:        {result['rebuild_ms']:>8.1f} ms")
        for key, label in (
            ("search", "search e2e"),
            ("search_stale", "stale e2e"),
            ("save", "save e2e"),
            ("internal_search", "search interno"),
            ("internal_search_stale", "stale interno"),
        ):
            if key not in result:
                continue
            stats = result[key]
            print(
                f"  {label:<15} p50 {stats['p50_ms']:>7.1f} ms"
                f"  p95 {stats['p95_ms']:>7.1f} ms"
            )
        print(
            f"  SLO (search<{SEARCH_SLO_MS}, save<{SAVE_SLO_MS}): "
            f"{'OK' if slo_ok(result) else 'FALLA'}"
        )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
