"""§5 `hits` reopen condition: does a real corpus put the right memory outside
the top 3 while the query terms match it?

Every query is built from the target memory's own title, so the terms match
the target by construction: the full title, its first two content words, and
its two words that are rarest in the corpus (which isolates a ranking failure
from an ambiguous query). Read-only over existing stores; exits 1 on failure.

Usage: python bench/bench_hits.py [--store PATH ...] [--json]
       (default: the project store of the cwd and the personal scope)
"""

import argparse
import json
import re
from collections import Counter
from contextlib import closing

from cairn_mem.paths import data_dir, personal_dir
from cairn_mem.store import Store

STOP = frozenset(
    {"para", "como", "pero", "este", "esta", "esto", "desde", "entre", "sobre",
     "nunca", "siempre", "solo", "todo", "that", "this", "with", "from", "when",
     "what", "into", "over", "then", "there", "their", "they", "which", "while"}
)
WORD = re.compile(r"[A-Za-z0-9µ][A-Za-z0-9_.\-]*")


def words(text: str) -> list[str]:
    return [w.lower() for w in WORD.findall(text or "") if len(w) >= 4]


def doc_freq(rows: list[dict]) -> Counter:
    df: Counter = Counter()
    for row in rows:
        text = " ".join(
            str(row.get(key) or "")
            for key in ("title", "body", "why", "topic_key", "keywords")
        )
        df.update(set(words(text)))
    return df


def queries(mem: dict, df: Counter) -> list[tuple[str, str]]:
    stripped = [w for w in words(mem.get("title") or "") if w not in STOP]
    if len(stripped) < 2:
        return []
    rare = sorted(stripped, key=lambda w: (df[w], -len(w)))[:2]
    return [
        ("title", (mem["title"] or "").strip().lower()),
        ("first2", " ".join(stripped[:2])),
        ("rare2", " ".join(rare)),
    ]


def measure(root: str) -> list[dict]:
    with closing(Store(root)) as store:
        rows = [r for r in store.dump() if r["status"] == "active"]
        df = doc_freq(rows)
        failures = []
        total = 0
        for mem in rows:
            for kind, query in queries(mem, df):
                total += 1
                hits = store.search(query, limit=100)
                ids = [hit["id"] for hit in hits]
                rank = ids.index(mem["id"]) + 1 if mem["id"] in ids else None
                if rank is None or rank > 3:
                    failures.append(
                        {
                            "store": root,
                            "kind": kind,
                            "query": query,
                            "rank": rank,
                            "topic_key": mem.get("topic_key"),
                            "title": mem["title"],
                            "top3": [hit["title"] for hit in hits[:3]],
                        }
                    )
        return [
            {
                "store": root,
                "memories": len(rows),
                "queries": total,
                "failures": failures,
            }
        ]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", action="append", help="data dir to measure")
    parser.add_argument("--json", action="store_true")
    ns = parser.parse_args(argv)

    roots = ns.store or [str(data_dir())]
    if not ns.store and personal_dir().is_dir():
        roots.append(str(personal_dir()))
    results = [row for root in roots for row in measure(root)]
    failures = [f for row in results for f in row["failures"]]

    if ns.json:
        print(json.dumps({"results": results}, ensure_ascii=False, indent=2))
        return 1 if failures else 0
    for row in results:
        print(
            f"{row['store']}: {row['memories']} active memories, "
            f"{len(row['failures'])} fail / {row['queries']} queries"
        )
        for fail in row["failures"]:
            print(
                f"  FAIL [{fail['kind']}] rank={fail['rank']} "
                f"topic={fail['topic_key']!r} query={fail['query']!r}\n"
                f"    target={fail['title']!r}\n"
                f"    top3={', '.join(repr(t) for t in fail['top3']) or 'NONE'}"
            )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
