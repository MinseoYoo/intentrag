"""Offline xPQA rank/abstention diagnosis for an isolated completed pilot run."""
import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from bench import xpqa, ranking_ids, evidence_score


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--data", type=Path, required=True)
    args = parser.parse_args()
    report = json.loads((args.run / "report.json").read_text())
    cases = {c["id"]: c for c in xpqa(args.data)}
    predictions = {}
    for path in args.run.glob("*.json"):
        rec = json.loads(path.read_text())
        if "answer" not in rec:
            continue
        key = (rec["arm"], rec["id"])
        if key in predictions and predictions[key] != rec["answer"]:
            raise ValueError(f"Conflicting cache records for {key}; use an isolated run")
        predictions[key] = rec["answer"]
    rows = []
    for qid, direct in report["scores"]["direct"].items():
        case = cases[qid]
        for arm in ("direct", "planned"):
            answer = predictions[arm, qid]
            try:
                metrics = evidence_score(case, answer)
            except ValueError:
                if qid not in report["format_failures"][arm]:
                    raise
                rows.append(dict(qid=qid, question=case["question"], arm=arm,
                                 common_failure=False, kind="invalid_format", top_id=None,
                                 top_grade=None, abstain=None, first_sufficient_rank=None))
                continue
            if metrics != report["scores"][arm][qid]:
                raise ValueError(f"Cached prediction disagrees with report for {arm}/{qid}")
            ids = ranking_ids(case, answer)
            grade = case["gold"][ids[0]]
            rank = next((i for i,k in enumerate(ids,1) if case["gold"][k] == 2), None)
            abstain = answer["abstain"]
            if rank is None:
                kind = "correct_abstention" if abstain else "unsupported_answer"
            elif rank == 1:
                kind = "abstention_only" if abstain else "success"
            else:
                kind = "ranking_and_abstention" if abstain else "ranking_only"
            rows.append(dict(qid=qid, question=case["question"], arm=arm,
                             common_failure=direct["top1_sufficient"] == report["scores"]["planned"][qid]["top1_sufficient"] == 0,
                             kind=kind, top_id=ids[0], top_grade=grade, abstain=abstain,
                             first_sufficient_rank=rank))
    with (args.run/"diagnosis.csv").open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for arm in ("direct", "planned"):
        failed = [r for r in rows if r["arm"] == arm and r["common_failure"]]
        print(arm, Counter((r["kind"], r["top_grade"]) for r in failed))
        print([(r["qid"], r["first_sufficient_rank"]) for r in failed])


if __name__ == "__main__":
    main()
