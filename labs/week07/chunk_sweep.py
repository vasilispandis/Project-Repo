"""Measure the Week 7 retrieval trade-off at several chunk sizes.

Run from the repository root with the Week 6–7 environment active:

    python labs/week07/chunk_sweep.py

The overlap stays fixed so the chunk size is the only changed variable.
This evaluates retrieval only; it does not call a generation model.
"""

from __future__ import annotations

import argparse
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent / "starter"))

from chunking import load_chunks  # noqa: E402
from goldset import GOLD  # noqa: E402
from metrics import score  # noqa: E402
from retrieval import EMBED_MODEL, DenseIndex, keyword_search  # noqa: E402
from project.trace import write_json  # noqa: E402


def measure(size: int, overlap: int) -> dict:
    started = time.perf_counter()
    chunks = load_chunks(size=size, overlap=overlap)
    index = DenseIndex(chunks, name=f"sweep_{size}")
    index_seconds = time.perf_counter() - started

    rows = []
    for question in GOLD:
        dense = index.search(question.question, k=len(chunks))
        keyword = keyword_search(chunks, question.question, k=len(chunks))
        d = score(dense, question, k=5)
        kw = score(keyword, question, k=5)
        rows.append({
            "qid": question.qid,
            "answerable": question.answerable,
            "tags": list(question.tags),
            "dense_rank": d.rank,
            "dense_recall_at_5": d.recall_at_k,
            "keyword_rank": kw.rank,
            "keyword_recall_at_5": kw.recall_at_k,
        })

    answerable = [row for row in rows if row["answerable"]]
    return {
        "chunk_size": size,
        "overlap": overlap,
        "chunk_count": len(chunks),
        "index_and_query_seconds": round(time.perf_counter() - started, 3),
        "index_seconds": round(index_seconds, 3),
        "answerable_questions": len(answerable),
        "dense_recall_at_5_questions": sum(
            row["dense_recall_at_5"] > 0 for row in answerable),
        "rows": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int,
                        default=[300, 600, 1200])
    parser.add_argument("--overlap", type=int, default=80)
    args = parser.parse_args()
    if not args.sizes or any(size <= args.overlap for size in args.sizes):
        parser.error("every chunk size must be greater than the overlap")

    started = time.perf_counter()
    configs = [measure(size, args.overlap) for size in args.sizes]
    qids = [question.qid for question in GOLD]

    print(f"embedding model: {EMBED_MODEL}; overlap: {args.overlap}")
    print(f"{'qid':<6}" + "".join(f"{size:>12}" for size in args.sizes))
    print("-" * (6 + 12 * len(args.sizes)))
    by_size = {config["chunk_size"]: {row["qid"]: row
                                     for row in config["rows"]}
               for config in configs}
    for qid in qids:
        cells = []
        for size in args.sizes:
            row = by_size[size][qid]
            if not row["answerable"]:
                cells.append("n/a")
            else:
                cells.append(str(row["dense_rank"] or "miss"))
        print(f"{qid:<6}" + "".join(f"{cell:>12}" for cell in cells))

    report = {
        "source": "local embedding run",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "embedding_model": EMBED_MODEL,
        "changed_variable": "chunk_size",
        "fixed_overlap": args.overlap,
        "k": 5,
        "configs": configs,
        "total_seconds": round(time.perf_counter() - started, 3),
    }
    out = ROOT / "artifacts" / "week07_chunk_sweep_live.json"
    write_json(str(out.relative_to(ROOT)), report)
    print(f"\nsaved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
