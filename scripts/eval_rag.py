"""Scores the handbook assistant on corpus/questions.json: retrieval hit@4 (the right document is
among the sources) and answer correctness (the answer contains the expected fact). The facts are
made up, so a right answer can only come from retrieval. Usage: uv run python scripts/eval_rag.py"""

import json
import statistics
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
RAG = "http://127.0.0.1:8041"
questions = json.loads((ROOT / "corpus/questions.json").read_text(encoding="utf-8"))


def norm(s: str) -> str:
    return " ".join(s.lower().replace(",", "").split())


t0 = time.time()
print("ingest", httpx.post(f"{RAG}/ingest", timeout=600).json(), flush=True)
rows = []
for q in questions:
    r = httpx.post(f"{RAG}/ask", json={"question": q["question"]}, timeout=300).json()
    hit = q["doc"] in r["sources"]
    correct = norm(q["expect"]) in norm(r["answer"] or "")
    rows.append(
        {
            **q,
            "answer": r["answer"],
            "sources": r["sources"],
            "hit": hit,
            "correct": correct,
            "seconds": r["seconds"],
            "usage": r["usage"],
        }
    )
    print(
        f"{'ok ' if correct else 'BAD'} {'hit ' if hit else 'miss'} {q['question'][:60]} -> {(r['answer'] or '')[:80]!r}",
        flush=True,
    )

summary = {
    "questions": len(rows),
    "retrieval_hit_at_4": round(sum(r["hit"] for r in rows) / len(rows), 3),
    "answer_correct": round(sum(r["correct"] for r in rows) / len(rows), 3),
    "correct_when_retrieved": round(
        sum(r["correct"] for r in rows if r["hit"]) / max(1, sum(r["hit"] for r in rows)), 3
    ),
    "seconds_p50": statistics.median(r["seconds"] for r in rows),
    "tokens_per_question": round(
        statistics.mean(r["usage"]["prompt"] + r["usage"]["completion"] for r in rows if r["usage"])
    ),
    "wall_seconds": round(time.time() - t0),
}
(ROOT / "artifacts").mkdir(exist_ok=True)
(ROOT / "artifacts/eval_rag.json").write_text(
    json.dumps({"summary": summary, "rows": rows}, indent=1, ensure_ascii=True)
)
print(json.dumps(summary, indent=1))
