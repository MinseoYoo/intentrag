"""Paired, fixed-candidate diagnostics. Labels are available only to the scorer."""
import argparse
import csv
import hashlib
import json
import math
import os
import random
from pathlib import Path
from statistics import mean
from urllib.request import Request, urlopen


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def xpqa(path):
    cases = {}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            if row["lang"] != "ko":
                continue
            case = cases.setdefault(row["qid"], {"id": row["qid"], "question": row["question"], "candidates": [], "gold": {}})
            cid = row["qa_id"]
            grade = int(row["label"])
            if cid in case["gold"] or grade not in (0, 1, 2) or row["question"] != case["question"]:
                raise ValueError(f"Inconsistent row {cid}")
            case["gold"][cid] = grade
            case["candidates"].append(dict(id=cid, text=row["candidate"], context=row["context"], source=row["source"]))
    rows = list(cases.values())
    for case in rows:
        random.Random(case["id"]).shuffle(case["candidates"])
    random.Random(233).shuffle(rows)
    return rows


def scope():
    rows = []
    for feature, matches in [("멀티포인트", "A"), ("방수", "B"), ("무선 충전", "AB")]:
        for both in (False, True):
            question = (f"{feature} 지원 모델만 착용감과 연결 안정성을 비교해줘." if both else
                        f"모든 모델의 착용감을 비교하고 연결 안정성은 {feature} 지원 모델만 비교해줘.")
            rows.append(dict(id=f"{feature}-{int(both)}", pair=feature, question=question,
                             candidates=[dict(id=p, feature=feature, supported=p in matches) for p in "ABC"],
                             gold=[p+"/착용감" for p in (matches if both else "ABC")] + [p+"/연결 안정성" for p in matches]))
    return rows


def webshop(path, limit):
    from web_agent_site.engine.engine import load_products
    from web_agent_site.engine.goal import get_goals, get_reward
    import numpy as np
    random.seed(233)
    np.random.seed(233)
    products, catalog, prices, _ = load_products(filepath=str(path), human_goals=True)
    goals = get_goals(products, prices, True)
    random.Random(233).shuffle(goals)
    rows = []
    for i, goal in enumerate(goals[:limit]):
        target = catalog[goal["asin"]]
        peers = [p for p in products if p["asin"] != target["asin"] and p["category"] == target["category"]]
        if not peers:
            continue
        rng = random.Random(i)
        pool = [target] + rng.sample(peers, min(7, len(peers)))
        rng.shuffle(pool)
        cards = [dict(id=p["asin"], name=p["Title"], description=p["Description"], bullets=p["BulletPoints"],
                      options=p["options"], price=prices[p["asin"]]) for p in pool]
        rows.append(dict(id=str(i), question=goal["instruction_text"], candidates=cards, gold=goal))

    def score(case, answer):
        cards = {c["id"]: c for c in case["candidates"]}
        card = cards[answer["id"]]
        options = answer["options"]
        if not isinstance(options, dict) or any(v not in card["options"].get(k, []) for k, v in options.items()):
            raise ValueError("Invalid product option")
        reward = float(get_reward(catalog[card["id"]], case["gold"], price=card["price"], options=options))
        return dict(reward=reward, success=int(reward == 1))
    return rows, score


def ranking_ids(case, answer):
    if not isinstance(answer, dict) or type(answer.get("abstain")) is not bool:
        raise ValueError("abstain must be a JSON boolean")
    ranking = answer.get("ranking")
    if not isinstance(ranking, list) or any(type(i) not in (str, int) for i in ranking):
        raise ValueError("ranking must be an array of candidate IDs")
    ids = [str(i) for i in ranking]
    expected = {card["id"] for card in case["candidates"]}
    if len(ids) != len(expected) or set(ids) != expected:
        raise ValueError("Use each candidate ID once, including when abstaining. Valid IDs: " + encode(sorted(expected)))
    return ids


def evidence_score(case, answer):
    gold = case["gold"]
    ids = ranking_ids(case, answer)
    abstain = answer["abstain"]
    def dcg(grades):
        return sum((2**g-1)/math.log2(i+2) for i, g in enumerate(grades[:3]))
    ideal = dcg(sorted(gold.values(), reverse=True))
    enough = 2 in gold.values()
    return dict(top1_sufficient=int(not abstain and gold[ids[0]] == 2) if enough else None,
                ndcg3=dcg([gold[i] for i in ids])/ideal if ideal else None,
                correct_abstention=int(abstain) if not enough else None)


def scope_score(case, answer):
    cells = answer["cells"]
    allowed = {c["id"]+"/"+aspect for c in case["candidates"] for aspect in ("착용감", "연결 안정성")}
    if not isinstance(cells, list) or len(set(cells)) != len(cells) or not set(cells) <= allowed:
        raise ValueError("Invalid comparison cells")
    return dict(success=int(set(cells) == set(case["gold"])))


FORMAT = {
    "xpqa": 'Return {"ranking":["id", ...],"abstain":true or false}. Rank every candidate once. Abstain when none fully answers.',
    "scope": 'Return {"cells":["A/착용감", ...]} for all requested product/aspect pairs. Use 착용감 and 연결 안정성.',
    "webshop": 'Return {"id":"one offered product id","options":{"option name":"offered value"}}.',
}


def veloper_settings():
    path = Path(__file__).resolve().parents[3] / "velopers-weekly" / ".env"
    settings = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        key, _, value = line.strip().removeprefix("export ").partition("=")
        if key.strip() in {"LLM_API_KEY", "LLM_MODEL", "LLM_BASE_URL"}:
            settings[key.strip()] = value.strip().strip("\"'")
    if settings.get("LLM_BASE_URL", "").rstrip("/") != "https://api.openai.com/v1":
        raise ValueError("Expected veloper's OpenAI API base URL")
    if not all(settings.get(key) for key in ("LLM_API_KEY", "LLM_MODEL")):
        raise ValueError("Missing veloper key or model")
    return settings


def call(model, prompt):
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "response_format": {"type":"json_object"}}
    req = Request("https://api.openai.com/v1/chat/completions", data=encode(body).encode(),
                  headers={"Content-Type":"application/json","Authorization":"Bearer "+os.environ["OPENAI_API_KEY"]})
    with urlopen(req, timeout=120) as response:
        result = json.load(response)
    return json.loads(result["choices"][0]["message"]["content"]), result.get("usage", {})


def visible(case):
    return {k: case[k] for k in ("id", "question", "candidates")}


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(encode(data), encoding="utf-8")
    tmp.replace(path)


def summarize(scores):
    summary = {}
    arms = list(scores)
    for metric in next(iter(scores[arms[0]].values())):
        ids = [i for i, m in scores[arms[0]].items() if m[metric] is not None]
        result = {"n":len(ids)}
        for arm in arms:
            result[arm] = mean(scores[arm][i][metric] for i in ids) if ids else None
        if len(arms) == 2:
            diffs = [scores[arms[1]][i][metric]-scores[arms[0]][i][metric] for i in ids]
            result.update(planned_wins=sum(v>0 for v in diffs), direct_wins=sum(v<0 for v in diffs), ties=diffs.count(0))
        summary[metric] = result
    return summary


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=FORMAT)
    p.add_argument("--data", type=Path)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--model", default=os.getenv("OPENAI_MODEL"))
    p.add_argument("--export", type=Path)
    p.add_argument("--veloper", action="store_true", help="Use the sibling velopers-weekly/.env key and model")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--run-api", action="store_true")
    mode.add_argument("--predictions", type=Path)
    args = p.parse_args()
    if args.limit < 1 or (args.task != "scope" and not (args.data and args.data.is_file())):
        p.error("Positive --limit and existing --data file required (scope is built in)")
    if args.task == "webshop":
        cases, score = webshop(args.data, args.limit)
    elif args.task == "xpqa":
        cases, score = xpqa(args.data), evidence_score
    else:
        cases, score = scope(), scope_score
    cases = cases[:args.limit]
    if not cases:
        p.error("No eligible cases")
    print(f"{len(cases)} cases. Before cache: {3*len(cases)} calls, plus up to one format retry per xPQA answer.", flush=True)
    if args.export:
        args.export.parent.mkdir(parents=True, exist_ok=True)
        args.export.write_text("".join(encode(visible(c))+"\n" for c in cases),encoding="utf-8")
    if not args.run_api and not args.predictions:
        return
    args.output.mkdir(parents=True, exist_ok=True)
    scores = {}
    failures = {"direct": [], "planned": []}
    if args.predictions:
        rows = [json.loads(line) for line in args.predictions.read_text().splitlines() if line.strip()]
        answers = {r["id"]:r["answer"] for r in rows}
        if len(rows) != len(answers) or set(answers) != {c["id"] for c in cases}:
            p.error("Expected exactly one prediction per evaluation ID")
        scores["external"] = {c["id"]: score(c, answers[c["id"]]) for c in cases}
    else:
        if args.veloper:
            config = veloper_settings()
            os.environ["OPENAI_API_KEY"] = config["LLM_API_KEY"]
            args.model = config["LLM_MODEL"]
        if not args.model or not os.getenv("OPENAI_API_KEY"):
            p.error("Set OPENAI_MODEL and OPENAI_API_KEY")
        code_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        for arm in ("direct", "planned"):
            scores[arm] = {}
            for case in cases:
                key = hashlib.sha256(encode([code_hash, args.task, args.model, case, arm]).encode()).hexdigest()
                path = args.output/(key+".json")
                for version in ("b0d23456434b91c680420954410151036c8b7601435dae526818e55cd30b294b",
                                "616d500ceb063c5fd4c7dcd08da58bcd897eab9b087baef0a5a878a6cd4a51a1"):
                    if path.exists():
                        break
                    old_key = hashlib.sha256(encode([version, args.task, args.model, case, arm]).encode()).hexdigest()
                    old = args.output/(old_key+".json")
                    if old.exists():
                        path = old
                    elif args.task == "xpqa" and old.with_suffix(".invalid.json").exists():
                        path = old.with_suffix(".invalid.json")
                if path.exists():
                    record = json.loads(path.read_text())
                else:
                    prompt = encode(visible(case))+"\n"+FORMAT[args.task]+" Return only JSON."
                    plan, usage = None, []
                    if arm == "planned":
                        plan, tokens = call(args.model, "Extract goals, scope, hard constraints and evidence needs as JSON.\n"+case["question"])
                        usage.append(tokens)
                        prompt += "\nPlan: "+encode(plan)
                    answer, tokens = call(args.model, prompt)
                    if args.task == "xpqa":
                        try:
                            ranking_ids(case, answer)
                        except ValueError as error:
                            usage.append(tokens)
                            answer, tokens = call(args.model, prompt+"\nPrevious response: "+encode(answer)+"\nCorrection: "+str(error))
                            try:
                                ranking_ids(case, answer)
                            except ValueError:
                                diagnostic = path.with_suffix(".invalid.json")
                                write_json(diagnostic, dict(id=case["id"], arm=arm, answer=answer, usage=usage+[tokens]))
                                print(f"{case['id']} {arm}: invalid prediction recorded", flush=True)
                    if args.task != "xpqa":
                        score(case, answer)
                    record = dict(id=case["id"], arm=arm, plan=plan, answer=answer, usage=usage+[tokens])
                    write_json(path, record)
                if args.task == "xpqa":
                    try:
                        ranking_ids(case, record["answer"])
                    except ValueError:
                        grades = case["gold"].values()
                        scores[arm][case["id"]] = dict(top1_sufficient=0 if 2 in grades else None,
                                                       ndcg3=0 if any(grades) else None,
                                                       correct_abstention=None if 2 in grades else 0)
                        failures[arm].append(case["id"])
                        continue
                scores[arm][case["id"]] = score(case, record["answer"])
    summary = summarize(scores)
    if args.task == "scope":
        for arm, values in scores.items():
            groups = {}
            for c in cases:
                groups.setdefault(c["pair"], []).append(values[c["id"]]["success"])
            pairs = [all(v) for v in groups.values() if len(v)==2]
            summary[arm+"_pair_success"] = mean(pairs) if pairs else None
    report = args.output/("external.json" if args.predictions else "report.json")
    write_json(report, dict(task=args.task, model=args.model, scores=scores, summary=summary, format_failures=failures))
    print(encode(summary))


if __name__ == "__main__":
    main()
