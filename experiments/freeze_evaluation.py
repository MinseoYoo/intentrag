"""Create a new private run directory. Existing run paths are never replaced."""

import argparse
import shutil
from pathlib import Path

from .evaluation_packets import seal


def freeze(root):
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    for folder in ("p0", "p1", "p2", "inputs"):
        (root / folder).mkdir()
    copies = {
        "runs/retrieval/blind": "p0/frozen",
        "runs/aspects-final/blind": "inputs/previous",
        "runs/full/reviews.jsonl": "inputs/reviews.jsonl",
        "runs/retrieval/comparison.json": "inputs/comparison.json",
        "runs/retrieval/binding-v2.json": "inputs/binding-v2.json",
        "experiments/results/p0-records.json": "inputs/p0-records.json",
        "experiments/results/p0-grounding.json": "inputs/p0-grounding.json",
        "runs/p1-study": "inputs/answers",
    }
    for name, target in copies.items():
        source = Path(name)
        if source.is_dir():
            shutil.copytree(source, root / target)
        else:
            shutil.copyfile(source, root / target)
    shutil.copytree(root / "p0/frozen", root / "p0/ratings")
    seal(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    freeze(parser.parse_args().root)
