"""Measures retrieval and answers on evals/golden_set.json.

Run from the service directory: python -m evals.run_evals
"""
import json
import sys
from pathlib import Path
from typing import Dict

from src.core import qa
from src.core.ingestion import ingest_directory

ROOT = Path(__file__).parents[1]
# Regression floor for CI (extractive mode, hashing embedder), slightly below today's results.
THRESHOLDS = {"hit_at_1": 0.8, "hit_at_3": 0.9, "answer_accuracy": 0.7, "refusal_accuracy": 0.7}


def run(verbose: bool = False) -> Dict[str, float]:
    ingest_directory(str(ROOT / "samples" / "insurance"), category="insurance")
    cases = json.loads((ROOT / "evals" / "golden_set.json").read_text(encoding="utf-8"))
    hits_1, hits_3, answers, refusals = [], [], [], []

    for case in cases:
        result = qa.ask(case["question"], top_k=3, category="insurance")
        if case["source"] is None:
            ok = not result.answer.answered
            refusals.append(ok)
        else:
            relevant = [
                m["title"] == case["source"]
                and m["metadata"]["page"] == case.get("page")
                and case["expected"] in m["snippet"]
                for m in result.matches
            ]
            hits_1.append(relevant[0])
            hits_3.append(any(relevant))
            ok = result.answer.answered and case["expected"] in result.answer.text
            answers.append(ok)
        if verbose and not ok:
            print(f"MISS  {case['question']}\n      -> {result.answer.text[:140]}")

    return {
        name: round(sum(values) / len(values), 3)
        for name, values in [
            ("hit_at_1", hits_1),
            ("hit_at_3", hits_3),
            ("answer_accuracy", answers),
            ("refusal_accuracy", refusals),
        ]
    }


if __name__ == "__main__":
    scores = run(verbose=True)
    print(json.dumps(scores, indent=2))
    sys.exit(any(scores[name] < floor for name, floor in THRESHOLDS.items()))
