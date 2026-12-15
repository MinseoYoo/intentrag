"""Paired diffs, blind evidence packets, and reviewed outcome comparisons."""

import argparse
import csv
import hashlib
import json
import random
from pathlib import Path

from .discovery_comparison import save
from .discovery_pilot import ROOT
from .evaluation_cases import load_cases

ARMS = ("baseline_fresh", "revised")
FIELDS = (
    "purpose_met",
    "claims_supported",
    "attribution_correct",
    "uncertainty_appropriate",
)


def paired_outcomes(rows):
    wins = sum(b and not a for a, b in rows)
    losses = sum(a and not b for a, b in rows)
    n = len(rows)
    return {
        "n": n,
        "baseline_passed": sum(a for a, _ in rows),
        "revised_passed": sum(b for _, b in rows),
        "revised_wins": wins,
        "baseline_wins": losses,
        "ties": n - wins - losses,
        "difference_pp": 100 * (wins - losses) / n if n else None,
    }


def source_context(outcome, source_index):
    state = outcome.get("state", {})
    supplied = {}
    for section in state.get("sections", []):
        for row in section.get("facts", []) + section.get("reviews", []):
            supplied[row["source_id"]] = row
        for judgments in section.get("table", {}).values():
            for judgment in judgments.values():
                for sid in judgment.get("sources", []):
                    if sid in source_index:
                        supplied.setdefault(sid, source_index[sid])
    return supplied


def create_packet(result, output, cases=None):
    # Freeze the result and labels used for this packet. Do not mutate a packet
    # after reviewers have started scoring it.
    output.mkdir(parents=True, exist_ok=False)
    seed = ROOT / "data/prototype-v1"
    index = {
        r["source_id"]: r
        for r in (
            json.loads(line)
            for line in (seed / "official_facts.jsonl").read_text().splitlines()
        )
    }
    paired = [row for row in result["records"] if all(a in row for a in ARMS)]
    rng = random.Random(1729)
    packet, private = [], {}
    diff = []
    for row in paired:
        outcomes = [row[a]["passed"] for a in ARMS]
        diff.append(
            {
                "id": row["id"],
                "group": row.get("group", "unspecified"),
                "family": row.get("family", row["id"]),
                "baseline_pass": outcomes[0],
                "revised_pass": outcomes[1],
                "change": "revised_win"
                if outcomes == [False, True]
                else "baseline_win"
                if outcomes == [True, False]
                else "tie",
                "baseline_error": row[ARMS[0]].get("error", ""),
                "revised_error": row[ARMS[1]].get("error", ""),
                "query": row["query"],
            }
        )
        public_answers = [row[arm].get("state", {}).get("answers", []) for arm in ARMS]
        product_sets = [
            {
                pick["product"]
                for answer in answers
                for pick in answer.get("recommendations", [])
            }
            for answers in public_answers
        ]
        diff[-1].update(
            baseline_products=" ".join(sorted(product_sets[0])),
            revised_products=" ".join(sorted(product_sets[1])),
            added_products=" ".join(sorted(product_sets[1] - product_sets[0])),
            removed_products=" ".join(sorted(product_sets[0] - product_sets[1])),
            baseline_status=" ".join(a["status"] for a in public_answers[0]),
            revised_status=" ".join(a["status"] for a in public_answers[1]),
        )
        order = list(ARMS)
        rng.shuffle(order)
        for arm in order:
            outcome = row[arm]
            token = hashlib.sha256(
                f"{row['id']}:{arm}:{rng.random()}".encode()
            ).hexdigest()[:20]
            answers = outcome.get("state", {}).get("answers", [])
            supplied = source_context(outcome, index)
            packet.append(
                {
                    "review_id": token,
                    "case_id": row["id"],
                    "query": row["query"],
                    "answers": answers,
                    "response_available": bool(answers),
                    "evidence": list(supplied.values()),
                    "gold": cases.get(row["id"], {}).get("gold") if cases else None,
                }
            )
            private[token] = {
                "id": row["id"],
                "arm": arm,
                "recommendation_present": any(
                    a.get("recommendations") for a in answers
                ),
            }
    rng.shuffle(packet)
    (output / "blind.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in packet)
    )
    with (output / "review.csv").open("w", newline="") as target:
        writer = csv.DictWriter(
            target, fieldnames=["review_id", "reviewer", *FIELDS, "notes"]
        )
        writer.writeheader()
        writer.writerows({"review_id": r["review_id"]} for r in packet)
    save(output / "private-map.json", private)
    (output / "private-map.json").chmod(0o600)
    save(output / "frozen-results.json", result)
    with (output / "diff.csv").open("w", newline="") as target:
        if diff:
            writer = csv.DictWriter(target, fieldnames=list(diff[0]))
            writer.writeheader()
            writer.writerows(diff)
    return diff


def reviewed_scores(paths, private):
    ratings = {}
    for path in paths:
        with path.open(newline="") as source:
            for row in csv.DictReader(source):
                token = row["review_id"]
                if token not in private:
                    raise ValueError(f"Unknown review ID: {token}")
                values = [row.get(k, "").strip().lower() for k in FIELDS]
                if not any(values):
                    continue
                if not row["reviewer"].strip() or any(
                    v not in ("pass", "fail", "na") for v in values
                ):
                    raise ValueError(f"Incomplete or invalid rating: {token}")
                if values[0] == "na":
                    raise ValueError("Purpose correctness must be pass or fail")
                if private[token]["recommendation_present"] and any(
                    v == "na" for v in values[1:3]
                ):
                    raise ValueError(
                        "Recommended products require claims and attribution review"
                    )
                key = (token, row["reviewer"].strip())
                if key in ratings:
                    raise ValueError(f"Duplicate reviewer rating: {key}")
                ratings[key] = tuple(values)
    output = {}
    for token in private:
        values = [v for (t, _), v in ratings.items() if t == token]
        if not values:
            output[token] = {"status": "pending"}
        elif len(set(values)) != 1:
            output[token] = {"status": "disagreement", "reviewers": len(values)}
        else:
            output[token] = {
                "status": "scored",
                "passed": values[0][0] == "pass" and "fail" not in values[0],
                "reviewers": len(values),
            }
    return output


def report(packet, review_paths):
    result = json.loads((packet / "frozen-results.json").read_text())
    private = json.loads((packet / "private-map.json").read_text())
    paired = [r for r in result["records"] if all(a in r for a in ARMS)]
    automatic = paired_outcomes(
        [(r[ARMS[0]]["passed"], r[ARMS[1]]["passed"]) for r in paired]
    )
    by_group = {}
    for group in sorted({r.get("group", "unspecified") for r in paired}):
        group_rows = [r for r in paired if r.get("group", "unspecified") == group]
        by_group[group] = paired_outcomes(
            [(r[ARMS[0]]["passed"], r[ARMS[1]]["passed"]) for r in group_rows]
        )
    reviewed = reviewed_scores(review_paths, private)
    lookup = {(v["id"], v["arm"]): reviewed[k] for k, v in private.items()}
    human_pairs = []
    for row in paired:
        a, b = (lookup[row["id"], arm] for arm in ARMS)
        if a["status"] == b["status"] == "scored":
            human_pairs.append((a["passed"], b["passed"]))
    families = {}
    for row in paired:
        families.setdefault(row.get("family", row["id"]), []).append(row)
    robustness = paired_outcomes(
        [
            (
                all(r[ARMS[0]]["passed"] for r in rows),
                all(r[ARMS[1]]["passed"] for r in rows),
            )
            for rows in families.values()
            if len(rows) > 1
        ]
    )
    output = {
        "automatic_paired": automatic,
        "by_group": by_group,
        "family_joint_success": robustness,
        "family_metric_scope": "All requests in each multi-request family must pass; not semantic equivalence verification",
        "human_paired": paired_outcomes(human_pairs),
        "human_status": {
            status: sum(v["status"] == status for v in reviewed.values())
            for status in ("pending", "disagreement", "scored")
        },
        "completed_cases": len(paired),
        "planned": result.get("planned"),
        "reviewer_blinding": "System names withheld; answer style may still reveal the method",
    }
    save(packet / "comparison.json", output)
    lines = [
        "# 개편 전·후 비교 결과",
        "",
        "| 평가 | 완료 쌍 | 기존 통과 | 개편 통과 | 개편 승 / 패 | 차이(%p) |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for label, key in [
        ("자동 점수", "automatic_paired"),
        ("사람 근거 판정 포함", "human_paired"),
        ("복수 문항 family 공동 성공", "family_joint_success"),
    ]:
        v = output[key]
        lines.append(
            f"| {label} | {v['n']} | {v['baseline_passed']} | {v['revised_passed']} | {v['revised_wins']} / {v['baseline_wins']} | {v['difference_pp']} |"
        )
    lines += [
        "",
        "미입력 판정과 평가자 불일치는 사람 평가의 분모에서 보류한다.",
        "자동 점수는 기존 채점 함수의 결과다. family 공동 성공은 묶인 요청을 모두 통과했는지 나타내며, 의미 변화의 올바른 해석은 별도의 사람 판정이 필요하다.",
        "같은 family의 표현 변형을 독립 표본으로 간주할 수 없다. 새 데이터의 독립성은 작성·수집 경위로 확인해야 한다.",
    ]
    (packet / "comparison.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(output, ensure_ascii=False, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    prepare = sub.add_parser("prepare")
    prepare.add_argument("--results", type=Path, required=True)
    prepare.add_argument("--output", type=Path, required=True)
    prepare.add_argument("--cases", type=Path)
    summarize = sub.add_parser("summarize")
    summarize.add_argument("--packet", type=Path, required=True)
    summarize.add_argument("--review", type=Path, action="append", default=[])
    args = parser.parse_args()
    if args.action == "prepare":
        cases = {r["id"]: r for r in load_cases(args.cases)} if args.cases else None
        data = json.loads(args.results.read_text())
        if cases:
            for row in data["records"]:
                if (
                    row["id"] not in cases
                    or row["query"] != cases[row["id"]]["message"]
                ):
                    raise ValueError("Case file does not match evaluated requests")
        if args.cases:
            manifest_path = args.results.parent / "manifest.json"
            if not manifest_path.exists():
                raise ValueError("Run manifest required to verify pre-frozen labels")
            manifest = json.loads(manifest_path.read_text())
            labels_hash = hashlib.sha256(args.cases.read_bytes()).hexdigest()
            if labels_hash not in manifest.get("inputs", {}).values():
                raise ValueError("Case labels differ from the evaluated snapshot")
        create_packet(data, args.output, cases)
        save(
            args.output / "packet-manifest.json",
            {
                "results_sha256": hashlib.sha256(args.results.read_bytes()).hexdigest(),
                "cases_sha256": hashlib.sha256(args.cases.read_bytes()).hexdigest()
                if args.cases
                else None,
            },
        )
        report(args.output, [])
    else:
        report(args.packet, args.review)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
