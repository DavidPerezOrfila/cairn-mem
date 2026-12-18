"""Coste de `Store.rebuild()` en proceso: tiempo y pico de memoria con N eventos.

Uso: python bench/bench_rebuild.py [--reps 1] [--json]

Siembra `events.jsonl` con saves sintéticos (title, body, why, source, topic_key
y keywords) y mide solo `rebuild()`: la creación del `Store` y el sembrado quedan
fuera de la medida. El bench falla (exit 1) si las filas reconstruidas no son
tantas como eventos.
"""

import argparse
import gc
import json
import statistics
import tempfile
import time
import tracemalloc
from contextlib import closing
from pathlib import Path

from cairn_mem.store import Store

KINDS = ("decision", "convention", "gotcha", "fact")
SIZES = (10_000, 300_000)


def _seed(root: Path, count: int) -> None:
    lines = []
    for index in range(count):
        event = {
            "op": "save",
            "id": f"{index:012x}",
            "ts": 1_700_000_000_000_000_000 + index,
            "kind": KINDS[index % len(KINDS)],
            "title": f"memoria {index} sobre redis y oauth",
            "body": f"detalle sintetico {index} con ruta src/modulo_{index % 97}.py",
            "why": f"se decidio por latencia y mantenimiento del modulo {index % 89}",
            "source": f"agent-{index % 13}",
            "topic_key": f"area/tema-{index}",
            "keywords": "redis oauth cache sesion",
        }
        lines.append(json.dumps(event, ensure_ascii=False))
    (root / "events.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )


def measure(count: int, reps: int) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"cairn-rebuild-{count}-") as tmp:
        root = Path(tmp) / ".cairn"
        root.mkdir()
        with closing(Store(str(root))) as store:
            _seed(root, count)
            times = []
            peaks = []
            for _ in range(reps):
                gc.collect()
                tracemalloc.start()
                try:
                    start = time.perf_counter()
                    store.rebuild()
                    elapsed = (time.perf_counter() - start) * 1000
                    _, peak = tracemalloc.get_traced_memory()
                finally:
                    tracemalloc.stop()
                times.append(elapsed)
                peaks.append(peak)
            rows = store._conn.execute("SELECT COUNT(*) FROM mem").fetchone()[0]
        return {
            "events": count,
            "rows": rows,
            "ms": round(statistics.median(times), 1),
            "min_ms": round(min(times), 1),
            "peak_mib": round(max(peaks) / (1024 * 1024), 2),
        }


def rebuild_ok(result: dict) -> bool:
    return result["rows"] == result["events"]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    ns = parser.parse_args(argv)
    results = [measure(count, ns.reps) for count in SIZES]
    ok = all(rebuild_ok(result) for result in results)
    if ns.json:
        print(json.dumps(results, indent=2))
        return 0 if ok else 1
    for result in results:
        print(
            f"rebuild {result['events']} eventos: {result['ms']:.1f} ms "
            f"(min {result['min_ms']:.1f} ms), pico {result['peak_mib']:.2f} MiB"
        )
        print(
            f"  filas {result['rows']} / {result['events']}: "
            f"{'OK' if rebuild_ok(result) else 'FALLA'}"
        )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
