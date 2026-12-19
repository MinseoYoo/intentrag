"""Read Electronics once, keeping verified reviews only for popular candidates."""

import hashlib
import json
import re
from collections import defaultdict
from pathlib import Path

from .support import category_for, write

RAW = Path("runs/local-archive/intentrag_legacy/runs/raw")
ROOT = Path("runs/review-query/pilot")


def scan(file, h):
    with file.open("rb") as f:
        for i, line in enumerate(f, 1):
            h.update(line)
            yield i, line


def main():
    ROOT.mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list)
    h = hashlib.sha256()
    for _, line in scan(RAW / "meta.jsonl", h):
        r = json.loads(line)
        if r.get("rating_number", 0) < 300:
            continue
        title = r.get("title") or ""
        cat = category_for(title)
        if (
            not cat
            or cat == "robot_vacuums"
            or re.search(
                r"(?i)protective|sleeve|hard case|skin for|bag for|pouch for|compatible with .{0,20}speaker",
                title,
            )
        ):
            continue
        groups[cat].append(
            {
                "product_id": r["parent_asin"],
                "category": cat,
                "title": title,
                "brand": (r.get("details") or {}).get("Brand") or r.get("store") or "",
                "features": r.get("features"),
                "description": r.get("description"),
                "pop": r["rating_number"],
            }
        )
    products = {}
    for cat, items in groups.items():
        for p in sorted(items, key=lambda x: -x["pop"])[:80]:
            products[p["product_id"]] = p
        print(cat, len(items), flush=True)
    write(ROOT / "pool.jsonl", products.values())
    hashes = {"meta": h.hexdigest()}
    h = hashlib.sha256()
    ids = {k.encode() for k in products}
    pat = re.compile(rb'"parent_asin"\s*:\s*"([^"]+)"')
    with (ROOT / "verified.tmp").open("w") as f:
        for i, line in scan(RAW / "reviews.jsonl", h):
            match = pat.search(line)
            if not match or match[1] not in ids:
                continue
            r = json.loads(line)
            if r["verified_purchase"] and r.get("text") and r.get("timestamp"):
                d = {
                    k: r[k]
                    for k in (
                        "text",
                        "rating",
                        "asin",
                        "timestamp",
                        "verified_purchase",
                    )
                }
                print(
                    json.dumps(
                        dict(d, product_id=r["parent_asin"], source_id=f"review:{i}")
                    ),
                    file=f,
                )
    hashes["reviews"] = h.hexdigest()
    (ROOT / "verified.tmp").replace(ROOT / "verified.jsonl")
    (ROOT / "raw.json").write_text(json.dumps(hashes))


if __name__ == "__main__":
    main()
