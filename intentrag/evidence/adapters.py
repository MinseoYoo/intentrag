"""Local snapshot adapter. Reuse BM25; no external data collection or API calls."""

import json
from pathlib import Path

from intentrag.search import BM25

from .domain import Passage


def _rows(path):
    return [
        json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()
    ]


class SnapshotRetrieval:
    def __init__(self, products, facts, reviews):
        self.products = list(products)
        self.facts = facts
        self.reviews = BM25(reviews)

    @classmethod
    def from_root(cls, root):
        root = Path(root)
        seed = root / "data/prototype-v1"
        products = _rows(seed / "products.jsonl")
        aliases = {
            name: p["product_id"]
            for p in products
            for name in (p["model"], p.get("model_code"))
            if name
        }
        reviews = [
            {**r, "product": aliases[r["model"]]}
            for r in _rows(root / "runs/full/reviews.jsonl")
        ]
        return cls(
            [p["product_id"] for p in products],
            _rows(seed / "official_facts.jsonl"),
            reviews,
        )

    def retrieve(self, action, requirement, entity, exclude, timeout):
        if timeout <= 0:
            raise TimeoutError("Request deadline expired")
        if action.source == "review":
            # Existing records are product-scoped. Do not invent case attribution.
            if entity.kind != "product":
                return []
            ranked = self.reviews.rank(action.query)
            return [
                Passage(
                    source_id=r["rid"],
                    product=r["product"],
                    source_type="review",
                    text=r["text"],
                    provenance={
                        "model": r.get("model"),
                        "line": r.get("line"),
                        "corpus": "runs/full/reviews.jsonl",
                    },
                )
                for r in ranked
                if r["product"] == action.product and r["rid"] not in exclude
            ][: action.limit]
        found = []
        for row in self.facts:
            if (
                row["product_id"] != action.product
                or row.get("entity_kind", "product") != entity.kind
                or row["source_id"] in exclude
                or requirement.attribute not in row.get("facts", {})
            ):
                continue
            value = row["facts"][requirement.attribute]
            if isinstance(value, dict):
                value = (
                    value.get(requirement.operating_condition)
                    if requirement.selection == "specific_mode"
                    else max(value.values(), default=None)
                )
            if value is None or type(value) not in {int, float, bool, str}:
                continue
            text = json.dumps(
                {
                    "attribute": requirement.attribute,
                    "value": value,
                    "selection": requirement.selection,
                    "operating_condition": requirement.operating_condition,
                },
                sort_keys=True,
            )
            found.append(
                Passage(
                    source_id=row["source_id"],
                    product=action.product,
                    entity_kind=entity.kind,
                    source_type="official",
                    text=text,
                    value=value,
                    provenance={
                        k: row[k]
                        for k in ("url", "retrieved_on", "verification")
                        if k in row
                    },
                )
            )
        # All official assertions must be inspected together to detect conflicts.
        # Raise instead of hiding a contradictory source behind top-K truncation.
        if len(found) > action.limit:
            raise ValueError(
                "Official assertions exceed action limit; increase documents_per_action"
            )
        return found
