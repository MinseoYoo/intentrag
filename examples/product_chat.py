"""Run the main purchase workflow with fictional data and fixed completions."""

import json
import tempfile
from pathlib import Path

from intentrag import ProductDiscovery


def main():
    with tempfile.TemporaryDirectory(prefix="intentrag-demo-") as directory:
        root = Path(directory)
        records = {
            "data/prototype-v1/products.jsonl": [
                {"product_id": "demo.a", "model": "Demo A"},
                {"product_id": "demo.b", "model": "Demo B"},
            ],
            "data/prototype-v1/official_facts.jsonl": [
                {"product_id": "demo.a", "source_id": "spec.a", "facts": {"continuous_communication_hours": {"maximum": 6.0}}},
                {"product_id": "demo.b", "source_id": "spec.b", "facts": {"continuous_communication_hours": {"maximum": 3.5}}},
            ],
            "runs/full/reviews.jsonl": [
                {"rid": "review.a", "model": "Demo A", "text": "Comfortable for hours."},
                {"rid": "review.b", "model": "Demo B", "text": "Comfortable for short use."},
            ],
        }
        for name, rows in records.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("".join(json.dumps(row) + "\n" for row in rows))

        def complete(prompt):
            title = json.loads(prompt)["output_schema"]["title"]
            if title == "PurchasePlan":
                result = {"goals": [{"id": "purchase", "purpose": "긴 통화와 편한 착용", "requirements": [
                    {"id": "hours", "span": "5시간 이상", "role": "must", "attribute": "continuous_communication_hours", "operator": "ge", "value": 5.0, "unit": "hour"},
                    {"id": "comfort", "span": "편하면 좋겠어", "role": "prefer", "attribute": "experience", "operator": "eq", "topic": "comfort", "search": "comfortable hours"},
                ]}]}
            else:
                result = {"findings": [{"product": "demo.a", "requirement": "comfort", "verdict": "met", "sources": ["review.a"], "quotes": ["Comfortable for hours."]}]}
            return json.dumps(result)

        result = ProductDiscovery(root, complete).run("공식 최대 통화 5시간 이상이고 편하면 좋겠어.")
        print(json.dumps(result["answers"], ensure_ascii=False, indent=2))
        return result


if __name__ == "__main__":
    main()
