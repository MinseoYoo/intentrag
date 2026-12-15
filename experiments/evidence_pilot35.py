"""Prepare/run/resume a bounded exploratory 35-request comparison.

Prepare: python -m experiments.evidence_pilot35 --output runs/pilot35
Run:     python -m experiments.evidence_pilot35 --output runs/pilot35 --run
"""

import argparse
import copy
import hashlib
import json
import math
from collections import Counter
from http.client import HTTPSConnection
from pathlib import Path
from statistics import mean
from time import perf_counter

from intentrag.evidence import Budget, EvidenceDiscovery
from intentrag.evidence.adapters import SnapshotRetrieval
from intentrag.evidence.application import ModelReply
from intentrag.revised import RevisedDiscovery

from .llm import settings
from .pilot35_cases import PRODUCTS, make_cases

ROOT = Path(__file__).resolve().parents[1]
ARMS = ("baseline_revised", "evidence_adaptive")
GROUPS = ("scope", "context", "retrieval_gap", "evidence_state", "simple")
REVIEW_LIMIT, CALL_LIMIT, TOKEN_LIMIT = 18, 12, 60000
PRE_FORMAT_FIX_SHA = "7cbbf5b2ff2fd54c3825b20983e3f143d10447c392f70fd19ad346199e6287a2"
PRE_QUOTE_FIX_SHA = "2788b2a9f4a61d934adf54a03251c1f8803a6923c7019ccdcb40d299a3ecb136"
SHARED_CONTEXT = {
    "products": list(PRODUCTS),
    "official_attributes": ["continuous_communication_hours", "multipoint", "water_resistance"],
    "operating_conditions": ["noise_canceling_on", "noise_canceling_off"],
    "snapshot_convention": (
        "Earbud-unit facts use entity_kind=product. They do not establish case facts. "
        "Missing means unknown, not false. Unless an operating condition is explicit, "
        "compare maximum published continuous communication hours."
    ),
}


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def sha(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


class StopRun(Exception):
    """Transport/global limits stop the run rather than become inference errors."""


class API:
    """Explicit model port; no hidden retry, key logging or cross-arm cache sharing."""

    def __init__(self, folder, max_calls, max_tokens):
        self.folder = folder
        self.base, self.name, self.key = settings()
        self.max_calls, self.max_tokens = max_calls, max_tokens
        self.ledger = folder / "usage.jsonl"
        prior = [json.loads(x) for x in self.ledger.read_text().splitlines()] if self.ledger.exists() else []
        self.total_calls = len(prior)
        self.total_reserved = sum(x["reserved"] for x in prior)
        self.reset("initial")

    def reset(self, identity):
        self.identity = identity
        self.calls = self.input_tokens = self.output_tokens = self.cache_hits = 0
        self.fatal = None

    def wrap(self, prompt):
        return json.dumps({"shared_catalog_contract": SHARED_CONTEXT, "request": json.loads(prompt)}, ensure_ascii=False)

    def count_tokens(self, prompt):
        # Conservative byte-level reservation plus chat overhead, NOT actual usage.
        return len(self.wrap(prompt).encode("utf-8")) + 1024

    def generate(self, prompt, *, max_output_tokens, timeout):
        if self.fatal:
            raise StopRun(self.fatal)
        if timeout <= 0:
            raise ValueError("Model timeout must be positive")
        key = sha({"identity": self.identity, "prompt": self.wrap(prompt), "model": self.name, "cap": max_output_tokens})
        path = self.folder / "calls" / f"{key}.json"
        if path.exists():
            row = read(path)
            self.cache_hits += 1
        else:
            reserve = self.count_tokens(prompt) + max_output_tokens
            if self.total_calls >= self.max_calls or self.total_reserved + reserve > self.max_tokens:
                self.fatal = "Global API call/token reservation cap reached"
                raise StopRun(self.fatal)
            self.total_calls += 1
            self.total_reserved += reserve
            self.folder.mkdir(parents=True, exist_ok=True)
            with self.ledger.open("a", encoding="utf-8") as stream:
                stream.write(json.dumps({"identity": self.identity, "reserved": reserve}) + "\n")
                stream.flush()
            connection = HTTPSConnection(self.base.hostname, self.base.port, timeout=max(0.001, min(60, timeout)))
            try:
                connection.request(
                    "POST", self.base.path.rstrip("/") + "/chat/completions",
                    json.dumps({"model": self.name, "messages": [{"role": "user", "content": self.wrap(prompt)}], "max_completion_tokens": max_output_tokens}),
                    {"Authorization": "Bearer " + self.key, "Content-Type": "application/json"},
                )
                response = connection.getresponse()
                if response.status != 200:
                    raise StopRun(f"API HTTP {response.status}")
                data = json.loads(response.read())
                usage = data.get("usage") or {}
                inp, out = usage.get("prompt_tokens"), usage.get("completion_tokens")
                if type(inp) is not int or type(out) is not int or inp < 0 or out < 0 or inp > self.count_tokens(prompt) or out > max_output_tokens:
                    raise StopRun("Missing or out-of-reservation token usage")
                row = {"response": data["choices"][0]["message"]["content"], "input": inp, "output": out}
                if not isinstance(row["response"], str):
                    raise StopRun("API returned no textual completion")
                # Preserve the raw prompt to make response provenance reproducible.
                row["prompt"] = self.wrap(prompt)
                save(path, row)
            except (OSError, ValueError, KeyError, IndexError, StopRun) as exc:
                self.fatal = f"{type(exc).__name__}: {exc}"
                raise StopRun(self.fatal) from exc
            finally:
                connection.close()
        self.calls += 1
        self.input_tokens += row["input"]
        self.output_tokens += row["output"]
        return ModelReply(row["response"], row["input"], row["output"])

    def complete(self, prompt):
        remaining = TOKEN_LIMIT - self.input_tokens - self.output_tokens - self.count_tokens(prompt)
        if self.calls >= CALL_LIMIT or remaining < 1:
            raise ValueError("Per-arm model budget exhausted")
        return self.generate(prompt, max_output_tokens=min(3000, remaining), timeout=60).text

    def usage(self):
        return {"llm_calls": self.calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens, "cache_hits": self.cache_hits}


class CountIndex:
    def __init__(self, index):
        self.index, self.scans = index, 0

    def rank(self, query):
        self.scans += 1
        return self.index.rank(query)


class CappedPort:
    def __init__(self, source):
        self.source, self.products = source, source.products
        self.review_documents = 0

    def retrieve(self, action, requirement, entity, exclude, timeout):
        if action.source == "review":
            remaining = REVIEW_LIMIT - self.review_documents
            if remaining <= 0:
                return []
            action = action.model_copy(update={"limit": min(action.limit, remaining)})
        rows = self.source.retrieve(action, requirement, entity, exclude, timeout)
        if action.source == "review":
            self.review_documents += len(rows)
            rows = [row.model_copy(update={"text": row.text[:1500]}) for row in rows]
        return rows


def reference_pool(snapshot, case):
    pooled = {}
    for query in case["searches"]:
        ranked = snapshot.reviews.rank(query)
        for product in PRODUCTS:
            for row in [r for r in ranked if r["product"] == product][:6]:
                pooled[row["rid"]] = {"source_id": row["rid"], "product": product, "text": row["text"][:1500]}
    return list(pooled.values())


def normalize_reference(ref):
    """Repair only unambiguous JSON scalar representations; never change a grade."""
    normalized = copy.deepcopy(ref)
    changes = []
    if not isinstance(normalized, dict) or not isinstance(normalized.get("grades"), dict):
        raise TypeError("Reference grades must be a JSON object")
    representations = {"0": 0, "1": 1, "2": 2, "null": None}
    for product, value in normalized["grades"].items():
        if type(value) is str and value in representations:
            normalized["grades"][product] = representations[value]
            changes.append({"product": product, "from": value, "to": representations[value]})
    if changes:
        normalized["representation_normalizations"] = changes
    return normalized


def validate_reference(ref, pool):
    if set(ref["grades"]) != set(PRODUCTS) or set(ref["hard"]) != set(PRODUCTS):
        raise ValueError("Reference must cover the exact catalog")
    for product, value in ref["grades"].items():
        if value is not None and (type(value) is not int or value not in (0, 1, 2)):
            raise ValueError(f"Invalid reference grade for {product}: {value!r} ({type(value).__name__}); expected 0/1/2/null")
    if any(v not in ("pass", "fail", "unknown") for v in ref["hard"].values()):
        raise ValueError("Invalid hard label")
    if type(ref["complete"]) is not bool or (ref["complete"] and None in ref["grades"].values()):
        raise ValueError("Invalid completeness flag")
    sources = {p["source_id"]: p for p in pool}
    cited = set()
    for item in ref["evidence"]:
        source = sources.get(item["source_id"])
        if source is None or source["product"] != item["product"] or not item["quote"] or item["quote"] not in source["text"]:
            raise ValueError("Invalid reference quote or attribution")
        cited.add(item["product"])
    for product, grade in ref["grades"].items():
        if (grade is not None or ref["hard"][product] != "unknown") and product not in cited:
            raise ValueError("Judged product has no citation")
        if grade in (1, 2) and ref["hard"][product] != "pass":
            raise ValueError("Relevant product must satisfy must-haves")
        if grade == 0 and ref["hard"][product] != "fail":
            raise ValueError("Zero relevance needs affirmative mandatory failure")


def quote_choices(pool):
    """Keep every supplied character, with IDs for exact, reconstructable excerpts."""
    passages, lookup = [], {}
    for source in pool:
        choices = []
        for start in range(0, len(source["text"]), 500):
            key = f"q{len(lookup):04d}"
            text = source["text"][start:start + 500]
            lookup[key] = {"source_id": source["source_id"], "product": source["product"], "quote": text}
            choices.append({"quote_id": key, "text": text})
        passages.append({"source_id": source["source_id"], "product": source["product"], "adjacent_excerpts": choices})
    return passages, lookup


def selection_prompt(case, pool, attempt, error):
    passages, lookup = quote_choices(pool)
    schema = {
        "type": "object", "additionalProperties": False,
        "properties": {
            "grades": {"type": "object", "additionalProperties": False,
                       "properties": {p: {"type": ["integer", "null"], "enum": [0, 1, 2, None]} for p in PRODUCTS}, "required": list(PRODUCTS)},
            "hard": {"type": "object", "additionalProperties": False,
                     "properties": {p: {"type": "string", "enum": ["pass", "fail", "unknown"]} for p in PRODUCTS}, "required": list(PRODUCTS)},
            "complete": {"type": "boolean"},
            "evidence": {"type": "array", "items": {
                "type": "object", "additionalProperties": False,
                "properties": {"quote_id": {"type": "string", "enum": list(lookup)}, "reason": {"type": "string"}},
                "required": ["quote_id", "reason"],
            }},
        }, "required": ["grades", "hard", "complete", "evidence"],
    }
    prompt = {
        "task": (
            "Re-annotate this PRE-RUN exploratory reference using ONLY supplied review excerpts. "
            "No system output is available. Return JSON matching the actual JSON Schema. "
            "Select evidence by quote_id; NEVER write or modify a quotation or source/product ID. "
            "Read all adjacent excerpts of each source together; excerpt boundaries do not change context. "
            "Grade 2: direct purpose/must evidence and strong optional preferences; 1: satisfies purpose/must "
            "with weaker OPTIONAL preferences; 0 ONLY affirmative mandatory failure; null if insufficient, "
            "context mismatch, or unresolved conflict. A weaker/missing MANDATORY condition is NOT grade 1. "
            "Missing retrieval and an individual negative report do not prove universal product failure. "
            "A request explicitly seeking an actual positive usage example can use a matching positive report, "
            "preserving caveats. Preserve exact environment, component, call direction and all mandatory "
            "conditions. hard=pass for grades 1/2; hard=fail for grade 0; unknown otherwise. "
            "Every non-null grade and pass/fail needs own-product evidence IDs. complete=true ONLY when "
            "all three grades are known. Do not invent support to make a reference complete. "
            "The prior attempt failed structural/provenance validation; do not force the previous labels."
        ),
        "inputs": {"query": case["query"], "passages": passages},
        "validation_feedback": str(error), "repair_attempt": attempt,
        "output_schema": schema,
    }
    return prompt, lookup


def reconstruct_reference(ref, lookup):
    """Source/product/quote come from the catalog of excerpts, never model text."""
    ref = normalize_reference(ref)
    if not isinstance(ref.get("evidence"), list):
        raise TypeError("Selected evidence must be an array")
    evidence = []
    for item in ref["evidence"]:
        if not isinstance(item, dict) or set(item) != {"quote_id", "reason"}:
            raise ValueError("Evidence selection needs only quote_id and reason")
        key = item["quote_id"]
        if not isinstance(key, str) or key not in lookup:
            raise ValueError("Unknown selected quote ID")
        if not isinstance(item["reason"], str) or not item["reason"].strip():
            raise ValueError("Selected evidence requires a reason")
        evidence.append({**lookup[key], "reason": item["reason"], "quote_id": key})
    ref["evidence"] = evidence
    return ref


def label_reference(api, case, pool):
    api.reset("reference:" + case["id"])
    prompt = {
        "task": (
            "Create PRE-RUN exploratory working labels using ONLY pooled passages. "
            "No system answer is supplied. Grade 2: direct evidence of purpose/must and strong "
            "preferences; 1: meets purpose/must with weaker optional preferences; 0 ONLY "
            "affirmative evidence of mandatory failure. Use null for insufficient or unresolved "
            "conflicting evidence. Missing retrieval is never failure. Individual negatives do "
            "not establish universal failure. Requests explicitly seeking a positive usage example "
            "can be satisfied by a matching positive report, preserving caveats. Preserve exact "
            "environment, call direction, component and scope. hard is pass/fail/unknown. "
            "Every non-null grade and every pass/fail needs exact own-product evidence quotes. "
            "Grade 0 requires hard=fail; grades 1/2 require hard=pass. complete=true ONLY if all "
            "product grades are known. Return a JSON object with grades, hard, complete, evidence."
        ),
        "inputs": {"query": case["query"], "passages": pool},
        "output_schema": {
            "grades": {p: "0|1|2|null" for p in PRODUCTS},
            "hard": {p: "pass|fail|unknown" for p in PRODUCTS},
            "complete": "boolean",
            "evidence": [{"product": "canonical id", "source_id": "supplied id", "quote": "exact nonempty substring", "reason": "why"}],
        },
    }
    attempts = []
    original_prompt = prompt
    failure = "Initial validation"
    for attempt in range(4):
        lookup = None
        if attempt:
            prompt, lookup = selection_prompt(case, pool, attempt, failure)
            print(case["id"], f"reference repair {attempt}/3 (exact excerpt IDs)", flush=True)
        else:
            prompt = original_prompt  # Preserve access to existing successful/failed raw caches.
        try:
            raw = json.loads(api.complete(json.dumps(prompt, ensure_ascii=False)))
            ref = reconstruct_reference(raw, lookup) if lookup is not None else normalize_reference(raw)
            validate_reference(ref, pool)
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            failure = f"{type(exc).__name__}: {exc}"
            attempts.append({"attempt": attempt, "status": "rejected", "error": failure})
            save(api.folder / "reference-attempts" / f"{case['id']}.json", attempts)
            continue
        attempts.append({"attempt": attempt, "status": "accepted", "method": "exact_excerpt_selection" if attempt else "verbatim_quote_validation"})
        save(api.folder / "reference-attempts" / f"{case['id']}.json", attempts)
        break
    else:
        raise ValueError(f"Reference {case['id']} failed initial annotation and 3 bounded repairs: {failure}")
    ref["status"] = "ready" if any(g in (1, 2) for g in ref["grades"].values()) else "no_match" if all(v == "fail" for v in ref["hard"].values()) else "insufficient_evidence"
    ref["provenance"] = "pooled LLM labels; not independent human gold"
    ref["usage"] = api.usage()
    ref["validation_attempts"] = attempts
    return ref


def grade(reference, answers, error=None):
    first = answers[0] if answers and not error else {}
    picks = [p["product"] for p in first.get("recommendations", [])][:2]
    if len(set(picks)) != len(picks) or set(picks) - set(PRODUCTS):
        raise ValueError("Duplicate or unknown recommendation")
    grades = reference["grades"]
    eligible = set(reference.get("eligible", [p for p, g in grades.items() if g in (1, 2)]))
    present = reference["status"] == "ready"
    hits = sum(p in eligible for p in picks)
    judged_picks = all(grades[p] is not None for p in picks)
    # No hit among unjudged recommendations is unknown, NOT established failure.
    hit = float(hits > 0) if present and (hits or judged_picks) else None
    mrr = next((1 / (i + 1) for i, p in enumerate(picks) if p in eligible), 0.0) if present else None
    # An unjudged earlier rank could be the first relevant result.
    if present and not judged_picks:
        mrr = None
    result = {
        "hit@2": hit, "precision@2": hits / 2 if present and judged_picks else None,
        "mrr@2": mrr, "ndcg@2": None, "recall@2": None,
        "known_evidence_recall@2": hits / len(eligible) if present and eligible else None,
        "state_correct": float(not error and first.get("status") == reference["status"]),
        "expected_status": reference["status"],
        "predicted_status": "execution_error" if error else first.get("status", "missing"),
        "recommended": len(picks),
        "hard_violations": sum(reference["hard"][p] == "fail" for p in picks),
        "hard_unknown": sum(reference["hard"][p] == "unknown" for p in picks),
    }
    if present and reference["complete"]:
        dcg = sum((2 ** grades[p] - 1) / math.log2(i + 2) for i, p in enumerate(picks))
        ideal = sum((2 ** g - 1) / math.log2(i + 2) for i, g in enumerate(sorted(grades.values(), reverse=True)[:2]))
        result["ndcg@2"] = dcg / ideal if ideal else None
        result["recall@2"] = hits / len(eligible) if eligible else None
    return result


def execute(api, case, arm):
    api.reset(arm + ":" + case["id"])
    started = perf_counter()
    state, error, scans, documents = {}, None, None, None
    try:
        if arm == ARMS[0]:
            engine = RevisedDiscovery(ROOT, api.complete, review_budget=REVIEW_LIMIT)
            engine.reviews = CountIndex(engine.reviews)
            state = {"query": case["query"], "method": "intentrag"}
            for step in (engine.interpret, engine.retrieve, engine.recommend):
                state.update(step(state))
            scans = engine.reviews.scans
            documents = sum(len(s["reviews"]) for s in state.get("sections", []))
        else:
            snapshot = SnapshotRetrieval.from_root(ROOT)
            snapshot.reviews = CountIndex(snapshot.reviews)
            port = CappedPort(snapshot)
            state = EvidenceDiscovery(port, api).run(case["query"], mode="adaptive", budget=Budget(
                retrieval_calls=18, documents=36, llm_calls=CALL_LIMIT,
                tokens=TOKEN_LIMIT, seconds=600.0, attempts_per_cell=2,
            ))
            scans, documents = snapshot.reviews.scans, port.review_documents
        if api.fatal:
            raise StopRun(api.fatal)
    except StopRun:
        raise
    except (ValueError, RuntimeError, TypeError, KeyError) as exc:
        if api.fatal:
            raise StopRun(api.fatal) from exc
        error = f"{type(exc).__name__}: {exc}"
    try:
        metrics = grade(case["reference"], state.get("answers", []), error)
    except (ValueError, TypeError, KeyError) as exc:
        error = f"Invalid output: {exc}"
        metrics = grade(case["reference"], [], error)
    return {"state": state, "error": error, "usage": api.usage(), "index_scans": scans,
            "review_documents": documents, "seconds": perf_counter() - started, "metrics": metrics}


def summarize(rows):
    result = {}
    for group in ("all",) + GROUPS:
        subset = [r for r in rows if group == "all" or r["group"] == group]
        arms = {}
        for arm in ARMS:
            entries = [r[arm] for r in subset if arm in r]
            metrics = [e["metrics"] for e in entries]
            aggregate = {}
            for key in ("hit@2", "ndcg@2", "precision@2", "recall@2", "mrr@2", "known_evidence_recall@2", "state_correct"):
                values = [m[key] for m in metrics if m[key] is not None]
                aggregate[key] = {"mean": mean(values) if values else None, "n": len(values)}
            picks = sum(m["recommended"] for m in metrics)
            unknown = sum(m["hard_unknown"] for m in metrics)
            judged = picks - unknown
            times = sorted(e["seconds"] for e in entries)
            aggregate.update({
                "completed": len(entries), "errors": sum(bool(e["error"]) for e in entries),
                "hard_violation_rate_among_judged": sum(m["hard_violations"] for m in metrics) / judged if judged else None,
                "unknown_recommendation_rate": unknown / picks if picks else None,
                "llm_calls": sum(e["usage"]["llm_calls"] for e in entries),
                "input_tokens": sum(e["usage"]["input_tokens"] for e in entries),
                "output_tokens": sum(e["usage"]["output_tokens"] for e in entries),
                "index_scans": sum(e["index_scans"] or 0 for e in entries),
                "review_documents": sum(e["review_documents"] or 0 for e in entries),
                "latency_mean": mean(times) if times else None,
                "latency_p95": times[math.ceil(0.95 * len(times)) - 1] if times else None,
                "state_confusion": dict(Counter(m["expected_status"] + " -> " + m["predicted_status"] for m in metrics)),
            })
            arms[arm] = aggregate
        wins = losses = ties = 0
        for row in subset:
            if not all(a in row for a in ARMS):
                continue
            old, new = (row[a]["metrics"]["hit@2"] for a in ARMS)
            if old is None or new is None:
                continue
            wins += new > old
            losses += new < old
            ties += new == old
        n = wins + losses + ties
        arms["paired_hit@2"] = {"candidate_wins": wins, "baseline_wins": losses, "ties": ties,
                                "n": n, "difference_pp": 100 * (wins - losses) / n if n else None}
        result[group] = arms
    return result


def write_report(folder, rows, status, reason=None):
    summary = summarize(rows)
    pairs = sum(all(a in r for a in ARMS) for r in rows)
    save(folder / "results.json", {"status": status, "reason": reason, "planned_pairs": 35,
         "completed_pairs": pairs, "summary": summary, "rows": rows})

    def fmt(metric):
        return "N/A" if metric["mean"] is None else f"{metric['mean']:.3f} (n={metric['n']})"

    lines = ["# IntentRAG 35문항 예비 비교", "", f"상태: {status} / 완료: {pairs}/35쌍", "",
             "기존 RevisedDiscovery와 EvidenceDiscovery(adaptive)를 비교한다.",
             "새 표현을 사용하지만 기존 시나리오 계열을 포함하므로 독립 held-out 평가가 아니다.", ""]
    if reason:
        lines.extend([f"중단 사유: {reason}", ""])
    lines.extend(["| 유형 | Hit@2 baseline → candidate | nDCG@2 baseline → candidate | candidate 승/패/무 |",
                  "|---|---|---|---|"])
    for group, arms in summary.items():
        old, new = (arms[a] for a in ARMS)
        paired = arms["paired_hit@2"]
        lines.append(f"| {group} | {fmt(old['hit@2'])} → {fmt(new['hit@2'])} | {fmt(old['ndcg@2'])} → {fmt(new['ndcg@2'])} | {paired['candidate_wins']}/{paired['baseline_wins']}/{paired['ties']} |")
    lines.extend([
        "", "## 해석 범위", "",
        "- 공식 스냅샷 규칙과 실행 전 pooled LLM 임시 라벨을 사용한다. 독립 인간 gold는 없다.",
        "- 미확인은 0점으로 바꾸지 않는다. 카탈로그 라벨이 불완전하면 nDCG와 전체 Recall은 N/A다.",
        "- Hit/MRR/Precision도 추천 상품의 정답이 미확인이면 N/A일 수 있다. 시스템별 평균 분모가 다를 수 있으므로 paired 결과와 n을 함께 본다.",
        "- known_evidence_recall은 확인된 적격 상품 기준이며 전체 Recall과 다르다.",
        "- Precision@2는 두 슬롯 기준이다. 빈 슬롯은 0, 추천 상품 등급이 미확인이면 N/A다.",
        "- 첫 추천 묶음을 채점한다. 정보 확인 항목의 누락이나 주장 함의까지 이 점수로 검증하지 않는다.",
        "- 같은 모델, 후기 18건 상한, 호출 12회와 토큰 60,000 상한을 적용한다. 출력 cap은 기존 실행 계약대로 해석 3000, 경험 판정은 각 경로의 native cap이다.",
        "- 전역/상품별 검색, 일괄/개별 판정은 구현 차이다. 실제 토큰과 인덱스 조회를 따로 보존한다. candidate의 전체 문서 상한 36에는 공식 문서도 포함된다.",
        "- 지연은 로컬 인덱스 구성 포함 실측이며, 중단 후 캐시로 재개한 구간은 cold-run 지연과 직접 비교할 수 없다.",
        "- UCR, 조건 범위 정확도, 근거 충족률은 자동 측정하지 않았다. outputs 응답·근거의 독립 검토가 필요하다.",
        "- 단일 실행이므로 유의성·독립 일반화·재조회 자체의 인과 효과를 입증하지 않는다.", "",
    ])
    (folder / "report.md").write_text("\n".join(lines), encoding="utf-8")


def check_manifest(folder, manifest):
    """Permit only pinned reference-parser repairs before freeze/system runs."""
    path = folder / "manifest.json"
    if not path.exists() or read(path) == manifest:
        return
    old = read(path)
    old_inputs = old.get("inputs", {})
    current_inputs = manifest["inputs"]
    script = "experiments/evidence_pilot35.py"
    old_other = {k: v for k, v in old_inputs.items() if k != script}
    new_other = {k: v for k, v in current_inputs.items() if k != script}
    old_metadata = {k: v for k, v in old.items() if k != "inputs"}
    new_metadata = {k: v for k, v in manifest.items() if k != "inputs"}
    safe_fix = (
        old_inputs.get(script) in {PRE_FORMAT_FIX_SHA, PRE_QUOTE_FIX_SHA}
        and old_other == new_other
        and old_metadata == new_metadata
        and not (folder / "reference-freeze.json").exists()
        and not any((folder / "outputs").glob("*.json"))
    )
    if not safe_fix:
        raise ValueError("Code/data changed. Use a new --output directory.")
    fix_name = "quote" if old_inputs.get(script) == PRE_QUOTE_FIX_SHA else "format"
    backup = folder / f"manifest-before-reference-{fix_name}-fix.json"
    if backup.exists() and read(backup) != old:
        raise ValueError("Existing manifest backup differs; refusing to overwrite")
    save(backup, old)
    save(folder / f"reference-{fix_name}-fix.json", {
        "reason": "Strict reference validation with bounded exact-excerpt reannotation; original responses and completed labels retained",
        "previous_manifest_sha256": sha(old), "current_manifest_sha256": sha(manifest),
        "previous_script_sha256": old_inputs[script],
        "current_script_sha256": current_inputs[script],
        "system_outputs_at_migration": 0,
    })


def prepare(folder):
    cases = make_cases()
    if len(cases) != 35 or len({c["query"] for c in cases}) != 35:
        raise ValueError("Need exactly 35 distinct requests")
    if Counter(c["group"] for c in cases) != dict.fromkeys(GROUPS, 7):
        raise ValueError("Need 7 requests per group")
    sources = [Path(__file__), ROOT / "experiments/pilot35_cases.py", ROOT / "experiments/llm.py",
               ROOT / "intentrag/discovery.py", ROOT / "intentrag/search.py",
               ROOT / "data/prototype-v1/products.jsonl", ROOT / "data/prototype-v1/official_facts.jsonl",
               ROOT / "runs/full/reviews.jsonl"]
    sources += sorted((ROOT / "intentrag/revised").glob("*.py"))
    sources += sorted((ROOT / "intentrag/evidence").glob("*.py"))
    manifest = {"cases_sha256": sha(cases), "inputs": {str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sources},
                "shared_context": SHARED_CONTEXT, "review_limit": REVIEW_LIMIT, "call_limit": CALL_LIMIT, "token_limit": TOKEN_LIMIT}
    manifest_path = folder / "manifest.json"
    check_manifest(folder, manifest)
    save(manifest_path, manifest)
    save(folder / "cases.json", cases)
    snapshot = SnapshotRetrieval.from_root(ROOT)
    pools = {c["id"]: reference_pool(snapshot, c) for c in cases if c["reference"] is None}
    save(folder / "reference-pools.json", pools)
    return cases, pools


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--max-calls", type=int, default=500)
    parser.add_argument("--max-reserved-tokens", type=int, default=6000000)
    args = parser.parse_args()
    if args.max_calls < 1 or args.max_reserved_tokens < 1:
        parser.error("Limits must be positive")
    folder = args.output.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    cases, pools = prepare(folder)
    if not args.run:
        print(f"Prepared 35 cases (7 per group): {folder}\nNo API calls made.")
        return 0
    rows = []
    try:
        api = API(folder, args.max_calls, args.max_reserved_tokens)
        config = {"model": api.name, "host": api.base.hostname, "path": api.base.path}
        config_path = folder / "model.json"
        if config_path.exists() and read(config_path) != config:
            raise ValueError("Model/endpoint changed. Use a new output directory.")
        save(config_path, config)
        # Freeze every reference BEFORE running or inspecting either arm's outputs.
        for case in cases:
            path = folder / "references" / f"{case['id']}.json"
            if path.exists():
                reference = read(path)
                if case["searches"]:
                    validate_reference(reference, pools[case["id"]])
                elif reference != case["reference"]:
                    raise ValueError("Snapshot reference was edited; use a new output directory")
            else:
                reference = case["reference"]
                if reference is None:
                    reference = label_reference(api, case, pools[case["id"]])
                save(path, reference)
            case["reference"] = reference
            print(case["id"], "reference", reference["status"], flush=True)
        frozen = {c["id"]: c["reference"] for c in cases}
        freeze_path = folder / "reference-freeze.json"
        freeze = {"sha256": sha(frozen), "references": frozen}
        if freeze_path.exists() and read(freeze_path) != freeze:
            raise ValueError("Frozen references changed. Use a new output directory.")
        save(freeze_path, freeze)
        for index, case in enumerate(cases):
            path = folder / "outputs" / f"{case['id']}.json"
            row = read(path) if path.exists() else {"id": case["id"], "group": case["group"], "query": case["query"]}
            rows.append(row)
            for arm in (ARMS if index % 2 == 0 else ARMS[::-1]):
                if arm not in row:
                    row[arm] = execute(api, case, arm)
                    save(path, row)
                print(case["id"], arm, row[arm]["metrics"], flush=True)
                write_report(folder, rows, "running")
        write_report(folder, rows, "complete")
        print(f"Completed. Read {folder / 'report.md'}")
        return 0
    except (StopRun, OSError, ValueError, KeyError, TypeError) as exc:
        reason = f"{type(exc).__name__}: {exc}"
        write_report(folder, rows, "blocked", reason)
        print(f"Stopped; progress saved. {reason}", flush=True)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
