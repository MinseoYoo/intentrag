"""Extract purchase-verified reviews for a curator's frozen parent ASIN list."""

import argparse
import gzip
import json
from pathlib import Path


def records(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as source:
        for line in source:
            yield json.loads(line)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("selection", type=Path, help="JSON mapping product category to parent ASINs")
    parser.add_argument("raw", type=Path, help="Directory containing the source category JSONL files")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    selection = json.loads(args.selection.read_text())
    source_groups = {
        "earbuds": "Electronics",
        "monitors": "Electronics",
        "robot_vacuums": "Home_and_Kitchen",
        "backpacks": "Clothing_Shoes_and_Jewelry",
    }
    if selection.keys() != source_groups.keys() or any(not ids for ids in selection.values()):
        parser.error("Provide at least one parent ASIN for each of the four categories")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        for source in sorted(set(source_groups.values())):
            category_by_asin = {
                asin: category for category, group in source_groups.items()
                if group == source for asin in selection[category]
            }
            for n, row in enumerate(records(args.raw / f"{source}.jsonl.gz"), 1):
                asin = row["parent_asin"]
                text = row.get("text") or ""
                if asin not in category_by_asin or row.get("verified_purchase") is not True or not text.strip():
                    continue
                doc = {
                    "source_id": f"amazon2023:{source}:{n}",
                    "source_type": "verified_review",
                    "category": category_by_asin[asin],
                    "product_id": asin,
                    "asin": row.get("asin"),
                    "text": text,
                }
                print(json.dumps(doc, ensure_ascii=False), file=out)


if __name__ == "__main__":
    main()
