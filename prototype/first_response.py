"""Build a first screen for the frozen Sony pilot catalog."""

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path

if __package__:
    from .call_evidence import CALL_PERFORMANCE, VOICE, assess_calls
else:
    from call_evidence import CALL_PERFORMANCE, VOICE, assess_calls

DATA = Path(__file__).resolve().parents[1] / "data" / "prototype-v1"
COMMUNICATION = "continuous_communication_hours"
WATER = "water_resistance"
MULTIPOINT = "multipoint"
CALL_NOISE = "headphone_noise_canceling_applies_to_call_receiver_background_noise"
REVIEW_TOPICS = {"착용감": "comfort", "고정력": "retention", "연결 안정성": "connection"}
MODELS = {
    "sony.wf-1000xm4": r"wf-?1000xm4",
    "sony.wf-c500": r"wf-?c500",
    "sony.wf-ls900n": r"wf-?ls900n|linkbuds\s*s|링크버즈\s*s",
}


@dataclass(frozen=True)
class Request:
    scope: tuple
    sections: tuple
    conditions: dict
    topics: tuple
    purpose: str
    environment: str
    issue: str = ""
    usage_conditions: tuple[str, ...] = ()


def understand(message):
    """Parse the supported Korean pilot expressions into a single request."""
    query = message.casefold().strip()
    scope = []
    remaining = query
    for product_id, aliases in MODELS.items():
        remaining, count = re.subn(rf"(?<![a-z0-9-])(?:{aliases})(?![a-z0-9-])", " ", remaining)
        if count:
            scope.append(product_id)
    conditions = {}
    topics = []
    if re.search(r"멀티포인트|(?:두|2)\s*(?:기기|대)|동시[에 ]*연결", query):
        topics.append(MULTIPOINT)
    if re.search(r"ipx\d|방수", query):
        topics.append(WATER)
    if re.search(r"통화\s*(?:시간|지속)|연속\s*통화|통화.*\d\s*시간", query):
        topics.append(COMMUNICATION)
    topics.extend(topic for label, topic in REVIEW_TOPICS.items() if label in query)
    wind = "바람" in query
    voice = bool(re.search(r"통화.*(?:잘|좋|목소리|마이크)|송화|상대방.*목소리", query))
    environment = "바람이 부는 환경" if wind else (
        "야외 또는 보행 중" if re.search(r"야외|걷|걸으|밖에서", query) else ""
    )
    if wind and "노이즈 캔슬링" in query and "상대" in query:
        topics.append(CALL_NOISE)
    elif voice:
        topics.append(VOICE)
    purpose = (
        "receive" if voice and re.search(r"내가.*(?:잘|선명).*듣|상대(?:방)?(?:의)?\s*목소리", query)
        else "send" if voice else "longest_call" if COMMUNICATION in topics and "가장" in query
        else ""
    )

    sections = []
    if "추천" in query:
        sections.append("recommendations")
    if re.search(r"전부|전체|모두|목록", query):
        sections.append("matching_products")
    if "추천" not in query and not sections and scope:
        sections.append("product_answers")
    if "추천" in query and MULTIPOINT in topics:
        conditions[MULTIPOINT] = True
    if "matching_products" in sections and MULTIPOINT in topics:
        conditions[MULTIPOINT] = True
    ipx = re.search(r"ipx\d+", query)
    if ipx and set(sections) & {"matching_products", "recommendations"}:
        conditions[WATER] = ipx.group().upper()
    bound = re.search(r"(\d+(?:\.\d+)?)\s*시간\s*(이상|이하|초과|미만)", query)
    if bound and COMMUNICATION in topics:
        conditions[COMMUNICATION] = (float(bound[1]), bound[2])
    if conditions and "recommendations" in sections and ("중" in query or "이고" in query):
        if "matching_products" not in sections:
            sections.append("matching_products")
    if "추천" in query and COMMUNICATION in topics and "알려" in query:
        sections.append("product_answers")
    if not sections and re.search(r"이어폰|이어버드", query) and not topics:
        sections.append("matching_products")

    issue = ""
    if re.search(r"(?<![a-z0-9])(?:wf[- ]?[a-z0-9-]*|linkbuds|링크버즈)", remaining):
        issue = "지원하는 모델명을 넣어 새로 검색해 주세요. 예: LinkBuds S는 생활방수 돼?"
    elif re.search(r"반품|환불|배송|재고|가격|할인|원\s*(?:이하|미만|이상|초과)|검정|흰색|색상|제외|빼고|아닌|안\s*되|추천하지", query):
        issue = "이 조건은 파일럿에서 확인할 수 없습니다. 모델과 공식 통화 시간, IPX 등급 또는 멀티포인트로 검색해 주세요."
    elif re.search(r"ipx\d\s*(?:이상|이하|초과|미만)|블루투스\s*\d|배터리|재생 시간|무게|코덱", query) or (
        re.search(r"노이즈\s*캔슬링|ANC|노캔", query, re.IGNORECASE) and CALL_NOISE not in topics
    ):
        issue = "이 사양이나 비교 방식은 파일럿에서 지원하지 않습니다."
    elif not sections or ("product_answers" in sections and not topics):
        issue = "지원하는 모델과 확인할 항목을 넣어 새로 검색해 주세요. 예: WF-C500은 생활방수 돼?"
    return Request(tuple(scope), tuple(sections), conditions, tuple(topics), purpose, environment, issue)


def read_rows(directory, filename):
    with (directory / filename).open(encoding="utf-8") as rows:
        return [json.loads(row) for row in rows if row.strip()]


def lookup(request, directory):
    products = read_rows(directory, "products.jsonl")
    official = read_rows(directory, "official_facts.jsonl")
    reviews = read_rows(directory, "review_evidence_refs.jsonl")
    results = []
    for product in products:
        product_id = product["product_id"]
        if request.scope and product_id not in request.scope:
            continue
        sources = [row for row in official if row["product_id"] == product_id]
        facts = {}
        evidence = []
        for row in sources:
            for key, value in (row.get("facts", {}) | row.get("claims", {})).items():
                facts[key] = value
                if key in request.topics or (
                    key == CALL_PERFORMANCE and request.purpose in {"send", "receive"}
                ):
                    evidence.append({
                        "topic": key, "value": value, "source_id": row["source_id"],
                        "source_type": row["source_type"], "url": row["url"],
                    })
        if CALL_NOISE in request.topics:
            evidence.extend({
                "topic": CALL_NOISE, "value": row["facts"][CALL_NOISE],
                "source_id": row["source_id"], "source_type": row["source_type"],
                "url": row["url"], "scope": "general_anc_explanation",
            } for row in official if CALL_NOISE in row.get("facts", {}) and row not in sources)
        for row in reviews:
            if row["product_id"] == product_id and row["aspect_candidate"] in request.topics:
                evidence.append({
                    "topic": row["aspect_candidate"], "source_type": "buyer_review_candidate",
                    "source_id": row["evidence_ref_id"], "summary": row["legacy_note"],
                    "polarity": row["polarity_candidate"], "verification": "pending_human_review",
                    "review_record_id": row["review_record_id"],
                    "source_revision": row["source_revision"], "source_line": row["source_line"],
                })
        fields = ("product_id", "model", "price", "image_url")
        results.append(({key: product[key] for key in fields} | {"evidence": evidence}, facts))
    return results


def condition_matches(topic, value, expected):
    if topic != COMMUNICATION:
        return value == expected
    maximum = max(value.values())
    limit, operator = expected
    return {"이상": maximum >= limit, "이하": maximum <= limit,
            "초과": maximum > limit, "미만": maximum < limit}[operator]


def check(request, candidates):
    matches, alternatives = [], []
    for card, facts in candidates:
        if any(topic in facts and not condition_matches(topic, facts[topic], expected)
               for topic, expected in request.conditions.items()):
            continue
        missing = [topic for topic in request.conditions if topic not in facts]
        if missing:
            alternatives.append(card | {"uncertainty": missing})
        else:
            matches.append((card, facts))
    return matches, alternatives


def describe(evidence):
    topic = evidence["topic"]
    value = evidence.get("value")
    if topic == COMMUNICATION:
        labels = {"maximum": "최대", "noise_canceling_on": "노이즈 캔슬링 켬",
                  "noise_canceling_off": "노이즈 캔슬링 끔"}
        message = "공식 연속 통화 시간은 " + ", ".join(
            f"{labels[condition]} {hours:g}시간" for condition, hours in value.items()
        ) + "입니다."
    elif topic == MULTIPOINT:
        message = "Sony 공식 자료에서 두 기기 동시 연결을 지원한다고 안내합니다."
    elif topic == WATER:
        message = f"Sony 공식 자료의 생활방수 등급은 {value}입니다."
    elif topic == CALL_NOISE:
        message = ("Sony는 착용자용 노이즈 캔슬링이 상대방에게 전달되는 배경 소음을 줄이는 "
                   "기능과 구분된다고 설명합니다. 이 자료로 바람 속 통화 성능은 확인할 수 없습니다.")
    elif topic == VOICE:
        message = ("Sony는 빔포밍 마이크와 골전도 센서의 음성 검출 기능을 설명합니다. "
                   "요청하신 환경에서의 성능은 이 자료로 확인할 수 없습니다.")
    elif evidence["source_type"] == "buyer_review_candidate":
        message = "구매 후기 후보(검토 대기) — " + evidence["summary"]
    else:
        return None
    return {"text": message, "source_id": evidence["source_id"]}


def render(request, matches, alternatives, *, match_call_context=True):
    cards = [card for card, _ in matches]
    sections = {}
    missing_recommendation_evidence = False
    interpretation = None
    if "recommendations" in request.sections:
        if request.purpose in {"send", "receive"}:
            direction = "상대방이 듣는 내 목소리" if request.purpose == "send" else "내가 듣는 상대방 목소리"
            interpretation = f"{direction}의 선명도를 기준으로 봤습니다."
            if request.environment:
                interpretation += f" 사용 환경은 {request.environment}입니다."
            decision = assess_calls(request, matches, match_context=match_call_context)
            confirmed = decision.recommendations
            alternatives.extend(decision.alternatives)
            missing_recommendation_evidence = not confirmed
        elif request.purpose == "longest_call" and matches:
            interpretation = "공식 연속 통화 시간의 최댓값을 기준으로 비교했습니다."
            known = [(card, max(facts[COMMUNICATION].values()))
                     for card, facts in matches if COMMUNICATION in facts]
            best = max((hours for _, hours in known), default=None)
            confirmed = [card | {"reason": f"Sony가 명시한 최대 연속 통화 시간은 {hours:g}시간입니다."}
                         for card, hours in known if hours == best]
            missing_recommendation_evidence = not confirmed
        elif request.conditions and set(request.topics) <= {MULTIPOINT, WATER, COMMUNICATION}:
            interpretation = "공식 자료로 요청하신 조건을 확인했습니다."
            confirmed = [card | {"reason": "Sony 공식 자료에서 요청한 조건을 충족합니다."} for card in cards]
        else:
            interpretation = "요청하신 용도에 해당하는 근거를 확인했습니다."
            confirmed = []
            missing_recommendation_evidence = True
            alternatives.extend(card | {"uncertainty": ["사용 목적에 대한 후기 후보 검토 필요"]}
                                for card in cards if card["evidence"])
        sections["recommendations"] = confirmed
    if "matching_products" in request.sections:
        sections["matching_products"] = cards
    if "product_answers" in request.sections:
        sections["product_answers"] = [
            card | {"answers": [answer for e in card["evidence"] if (answer := describe(e))]}
            for card in cards
        ]
    if alternatives:
        sections["alternatives"] = alternatives

    if not matches and not alternatives:
        status, headline = "no_match", "이 파일럿 카탈로그에 조건과 일치하는 상품이 없습니다."
    elif not matches or missing_recommendation_evidence or (
        "product_answers" in sections and any(
            not any(e["topic"] == topic and e["source_type"] != "buyer_review_candidate"
                    for e in card["evidence"])
            for card in cards for topic in request.topics
        )
    ):
        status, headline = "insufficient_evidence", "현재 자료로 확인하기 어려운 항목이 있습니다."
    else:
        status, headline = "matched", "요청하신 조건에 맞춰 확인했습니다."
    if "recommendations" in sections and not sections["recommendations"] and status == "insufficient_evidence":
        headline = "현재 근거로 확인된 추천 상품이 없습니다."
    return {"status": status, "headline": headline, "interpretation": interpretation, "sections": sections}


def respond(request, directory=DATA, *, match_call_context=True):
    if request.issue:
        return {"status": "needs_new_request", "headline": request.issue, "sections": {}}
    matches, alternatives = check(request, lookup(request, directory))
    return render(request, matches, alternatives, match_call_context=match_call_context)


def first_response(message, directory=DATA, *, parser=understand):
    return respond(parser(message), directory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("message", help="독립적인 상품 탐색 요청")
    args = parser.parse_args()
    print(json.dumps(first_response(args.message), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
