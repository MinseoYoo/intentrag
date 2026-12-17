"""Offline paired evaluation of independent first-response discovery runs."""
import argparse
import hashlib
import json
from pathlib import Path
from statistics import mean


def load(path):
    rows = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        key = row["id"]
        if not key or key in rows:
            raise ValueError(f"Missing or repeated ID in {path}: {key}")
        rows[key] = row
    if not rows:
        raise ValueError(f"Empty file: {path}")
    return rows


def unique(items):
    if not isinstance(items, list) or not all(isinstance(i, str) and i for i in items):
        raise ValueError("Expected a list of nonempty string IDs")
    if len(set(items)) != len(items):
        raise ValueError("Repeated ID")
    return set(items)


def score(case, answer):
    eligible = unique(case["eligible"])
    allowed = unique(case["allowed"])
    status = case["status"]
    if status not in ("ready", "no_match", "insufficient_evidence") or (
        bool(eligible) != (status == "ready") or not eligible <= allowed
    ):
        raise ValueError(f"Inconsistent labels for {case['id']}")
    first = unique(answer["first"])
    alternatives = unique(answer["alternatives"])
    if first & alternatives:
        raise ValueError("Recommendation and alternative groups overlap")
    hit = bool(first & eligible) if eligible else not first
    violation = bool((first | alternatives) - allowed)
    evidence = answer["evidence"]
    supported = set()
    for product in first & eligible:
        required = case["required"][product]
        if not required:
            raise ValueError("Missing evidence requirements")
        cited = unique(evidence.get(product, []))
        if all(cited & unique(options) for options in required):
            supported.add(product)
    decision = answer["status"] == status and hit
    return dict(success=int(decision and not violation and (not eligible or bool(supported))),
                purpose_hit=int(hit) if eligible else None,
                evidence_hit=int(bool(supported)) if eligible else None,
                violation=int(violation), status_correct=int(answer["status"] == status),
                calls=answer["calls"], tokens=answer["tokens"])


def evaluate(gold, runs, budget):
    scores = {}
    for name, run in runs.items():
        if run.keys() != gold.keys():
            raise ValueError(f"Unpaired cases in {name}")
        scores[name] = {}
        for key, case in gold.items():
            row = run[key]
            if any(type(row[k]) is not int or row[k] < 0 or row[k] > budget[k]
                   for k in ("calls", "tokens")):
                raise ValueError(f"Invalid usage or budget exceeded: {name}/{key}")
            scores[name][key] = score(case, row)
    groups = {"all": list(gold)}
    for field in ("status", "complexity", "variant"):
        for key, case in gold.items():
            groups.setdefault(f"{field}/{case[field]}", []).append(key)
    summary = {}
    base = next(iter(scores.values()))
    for group, ids in groups.items():
        summary[group] = {}
        for name, arm in scores.items():
            metrics = {}
            for metric in arm[ids[0]]:
                values = [arm[i][metric] for i in ids if arm[i][metric] is not None]
                metrics[metric] = dict(n=len(values), mean=mean(values) if values else None)
            delta = [arm[i]["success"] - base[i]["success"] for i in ids]
            metrics.update(wins=delta.count(1), losses=delta.count(-1),
                           ties=delta.count(0), diff_pp=100*mean(delta))
            summary[group][name] = metrics
    return dict(scores=scores, summary=summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("gold", type=Path)
    parser.add_argument("dev", type=Path)
    parser.add_argument("runs", nargs="+", type=Path)
    parser.add_argument("--calls", type=int, required=True)
    parser.add_argument("--tokens", type=int, required=True)
    args = parser.parse_args()
    gold, dev = load(args.gold), load(args.dev)
    if gold.keys() & dev.keys() or {r["family"] for r in gold.values()} & {
        r["family"] for r in dev.values()
    }:
        parser.error("Development and evaluation IDs and families must be disjoint")
    runs = {p.stem: load(p) for p in args.runs}
    if len(runs) != len(args.runs) or len(runs) < 2:
        parser.error("Provide at least two runs with distinct names, baseline first")
    budget = dict(calls=args.calls, tokens=args.tokens)
    report = evaluate(gold, runs, budget)
    hashes = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in [args.gold, args.dev, *args.runs]}
    print(json.dumps(dict(report, baseline=args.runs[0].stem, budget=budget, sha256=hashes),
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
