"""Generate reproducible synthetic catalogue-constraint regression requests."""

import argparse
import json
from itertools import product
from pathlib import Path

from .discovery_pilot import ROOT


def generate(paraphrases=2):
    seed = ROOT / "data/prototype-v1"
    products = [
        json.loads(line)["product_id"]
        for line in (seed / "products.jsonl").read_text().splitlines()
    ]
    facts = [
        json.loads(line)
        for line in (seed / "official_facts.jsonl").read_text().splitlines()
    ]
    values = {pid: {} for pid in products}
    evidence = {pid: {} for pid in products}
    for fact in facts:
        for key, value in fact.get("facts", {}).items():
            values[fact["product_id"]][key] = value
            evidence[fact["product_id"]][key] = fact["source_id"]
    cases = []
    combinations = product(
        [2, 3.5, 4, 5, 5.5, 6, 7, 12], ["ge", "le"], [False, True], [False, True]
    )
    for number, (hours, operator, multipoint, waterproof) in enumerate(combinations, 1):
        allowed, sources = [], {}
        for pid in products:
            duration = max(values[pid]["continuous_communication_hours"].values())
            meets = duration >= hours if operator == "ge" else duration <= hours
            meets = meets and (not multipoint or values[pid].get("multipoint") is True)
            meets = meets and (
                not waterproof or values[pid].get("water_resistance") == "IPX4"
            )
            if meets:
                allowed.append(pid)
                keys = ["continuous_communication_hours"]
                if multipoint:
                    keys.append("multipoint")
                if waterproof:
                    keys.append("water_resistance")
                sources[pid] = sorted({evidence[pid][key] for key in keys})
        bound = "이상" if operator == "ge" else "이하"
        optional = " 두 기기 동시 연결도 필수야." if multipoint else ""
        optional += " IPX4도 반드시 확인돼야 해." if waterproof else ""
        messages = [
            f"공식 최대 연속 통화 시간이 {hours:g}시간 {bound}인 이어폰을 추천해 줘."
            + optional,
            f"통화로만 한 번 충전해 {hours:g}시간 {bound}인 제품을 골라줘. 제조사 최대 공시값으로 비교해 줘."
            + optional,
        ]
        for variant, message in enumerate(messages[:paraphrases], 1):
            cases.append(
                {
                    "id": f"S{number:03}_{variant}",
                    "message": message,
                    "group": "combined_constraints"
                    if multipoint or waterproof
                    else "duration",
                    "family": f"threshold-{number:03}",
                    "provenance": "synthetic_catalogue_enumeration_v1; paired paraphrases; development regression",
                    "gold": {
                        "status": "ready" if allowed else "no_match",
                        "allowed": sorted(allowed),
                        "forbidden": sorted(set(products) - set(allowed)),
                        "sources": sources,
                    },
                }
            )
    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--paraphrases", type=int, choices=[1, 2], default=2)
    args = parser.parse_args()
    cases = generate(args.paraphrases)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as target:
        for case in cases:
            target.write(json.dumps(case, ensure_ascii=False) + "\n")
    print(
        json.dumps(
            {
                "requests": len(cases),
                "families": len({c["family"] for c in cases}),
                "provenance": "synthetic regression; not independent users",
            }
        )
    )


if __name__ == "__main__":
    main()
