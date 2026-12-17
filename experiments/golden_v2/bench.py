"""Capture dev results and compare saved, paired runs under frozen labels."""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

D = Path(__file__).resolve().parent
ROOT = D.parents[1]
sys.path.insert(0, str(D.parent / "golden_v1"))
from evaluate import records, judge
from live import complete


def capture(request):
    from intentrag import ProductDiscovery

    try:
        response = ProductDiscovery(ROOT, complete).run(request["question"])["answers"]
        return {"id": request["id"], "response": response}
    except Exception as error:
        return {"id": request["id"], "response": [], "error": str(error)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["capture", "compare"])
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--split", choices=["dev", "final"], default="dev")
    args = parser.parse_args()
    for name, digest in json.loads((D / "lock.json").read_text()).items():
        if hashlib.sha256((D / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Evaluation snapshot changed: {name}")
    cases = records(D / f"{args.split}-requests.jsonl")
    # Include the five original regression cases in both captures.
    cases.update(records(D.parent / "golden_v1/requests.jsonl"))
    if args.operation == "capture":
        (output,) = args.paths
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x") as f, ThreadPoolExecutor(max_workers=5) as pool:
            for row in pool.map(capture, cases.values()):
                print(json.dumps(row, ensure_ascii=False), file=f, flush=True)
        return
    labels = records(D / f"{args.split}-labels.jsonl")
    old, new = map(records, args.paths)
    if old.keys() != cases.keys() or new.keys() != cases.keys():
        raise ValueError("Incomplete or mismatched runs")
    for subset in [labels, records(D.parent / "golden_v1/labels.jsonl")]:
        a = b = 0
        for key, label in subset.items():
            before, after = [judge(label, r[key]["response"]) for r in [old, new]]
            print(key, before, "->", after)
            a += not before
            b += not after
        print(a, b, "/", len(subset))


if __name__ == "__main__":
    main()
