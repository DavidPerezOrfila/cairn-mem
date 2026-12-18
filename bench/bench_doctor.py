"""Coste de `cairn doctor` en proceso: tiempo y pico de memoria con N eventos.

Uso: python bench/bench_doctor.py [--events 10000] [--reps 1] [--json]

El sembrado escribe el JSONL con todos los campos que escanea `doctor` (title, body,
why, source, topic_key, keywords) y reconstruye el índice fuera de la medida.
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

from cairn_mem.doctor import run
from cairn_mem.store import Store

KINDS = ("decision", "convention", "gotcha", "fact")
EVENTS = 10000
BUDGET_MS = 2000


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
            "topic_key": f"area/tema-{index % 500}",
            "keywords": "redis oauth cache sesion",
        }
        lines.append(json.dumps(event, ensure_ascii=False))
    (root / "events.jsonl").write_text(
        "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
    )


def measure(count: int, reps: int) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"cairn-doctor-{count}-") as tmp:
        root = Path(tmp) / ".cairn"
        root.mkdir()
        _seed(root, count)
        with closing(Store(str(root))):
            pass  # paga el rebuild fuera de la medida
        times = []
        peaks = []
        for _ in range(reps):
            gc.collect()
            tracemalloc.start()
            start = time.perf_counter()
            checks = run(root)
            elapsed = (time.perf_counter() - start) * 1000
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
            times.append(elapsed)
            peaks.append(peak)
            failed = [item["check"] for item in checks if item["status"] == "fail"]
            if failed:
                raise RuntimeError(f"doctor reported failures: {failed}")
        return {
            "events": count,
            "ms": round(statistics.median(times), 1),
            "min_ms": round(min(times), 1),
            "peak_mib": round(max(peaks) / (1024 * 1024), 2),
        }


def budget_ms(events: int) -> float:
    """El presupuesto escala con los eventos: 2000 ms por cada 10k."""
    return BUDGET_MS * events / EVENTS


def budget_ok(result: dict) -> bool:
    return result["ms"] < budget_ms(result["events"])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--events", type=int, default=EVENTS)
    parser.add_argument("--reps", type=int, default=1)
    parser.add_argument("--json", action="store_true")
    ns = parser.parse_args(argv)
    result = measure(ns.events, ns.reps)
    ok = budget_ok(result)
    if ns.json:
        print(json.dumps(result, indent=2))
        return 0 if ok else 1
    print(
        f"doctor {result['events']} eventos: {result['ms']:.1f} ms "
        f"(min {result['min_ms']:.1f} ms), pico {result['peak_mib']:.2f} MiB"
    )
    print(
        f"  presupuesto (< {budget_ms(result['events']):.0f} ms): "
        f"{'OK' if ok else 'FALLA'}"
    )
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
