"""Development contrasts on observed reviews, with no human success claims."""

import json
import sys
from pathlib import Path

from pilot.sony.audit import rows
from .compare import render
from .tag import expand, tag


def diagnose(root):
    reviews = [{**r, **tag(r)} for r in rows(root / "reviews.jsonl")]
    result = []
    for q in rows(Path(__file__).with_name("scenarios.jsonl")):
        group = [r for r in reviews if r["model"] in q["models"]]
        matches = [
            r
            for r in expand(group)
            if r["send"] and r["reaction"] and all(r[k] for k in q["conditions"])
        ]
        item = {
            "id": q["id"],
            "model": q["models"][0],
            "conditions": q["conditions"],
            "n": len(group),
            "rule_hits": len({r["rid"] for r in matches}),
        }
        for name in ["base", "env"]:
            response = render(q, group, name == "env")
            item[name] = response["state"]
            item[name + "_evidence"] = [
                rid
                for c in response.get("reasons", response["cards"])
                for rid, _ in c["evidence"]
            ]
        result.append(item)
    return result


if __name__ == "__main__":
    print(json.dumps(diagnose(Path(sys.argv[1])), indent=2))
