"""Capture current ProductDiscovery outputs with a caller-supplied completion adapter."""

import argparse
import importlib
import json
from pathlib import Path

from intentrag import ProductDiscovery

from evaluate import HERE, records


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "adapter",
        help="Python module:function accepting prompt and returning JSON text",
    )
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    module, function = args.adapter.split(":")
    root = HERE.parents[1]
    import hashlib

    snapshot = json.loads((HERE / "snapshot.json").read_text())
    for name, digest in snapshot.items():
        if hashlib.sha256((root / name).read_bytes()).hexdigest() != digest:
            parser.error(f"Corpus changed: {name}")
    engine = ProductDiscovery(root, getattr(importlib.import_module(module), function))
    rows = []
    for key, request in records(HERE / "requests.jsonl").items():
        rows.append({"id": key, "response": engine.run(request["question"])["answers"]})
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x") as out:
        for row in rows:
            print(json.dumps(row, ensure_ascii=False), file=out)


if __name__ == "__main__":
    main()
