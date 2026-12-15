"""Decide whether a source supports a call recommendation for this request."""

from dataclasses import dataclass

CALL_PERFORMANCE = "call_performance"
VOICE = "voice_pickup"
VERIFIED_SOURCE_TYPES = {"independent_call_test", "official_call_test"}


@dataclass(frozen=True)
class CallDecision:
    recommendations: list
    alternatives: list


def assess_calls(request, matches, *, match_context=True):
    recommendations, alternatives = [], []
    for card, facts in matches:
        evidence = card["evidence"]
        generic = request.purpose == "send" and VOICE in facts
        generic_reason = "Sony가 빔포밍 마이크와 골전도 센서의 음성 검출 기능을 설명합니다."
        if not match_context:
            if generic and not request.environment:
                recommendations.append(card | {"reason": generic_reason})
            elif generic:
                alternatives.append(card | {"reason": generic_reason,
                                            "uncertainty": ["요청한 사용 환경에서의 송화 성능"]})
            continue

        same_direction = [
            item for item in evidence
            if item["topic"] == CALL_PERFORMANCE and item["value"]["direction"] == request.purpose
        ]
        # A specific environment must be represented by conditions before it can be confirmed.
        has_context = bool(request.usage_conditions) or not request.environment
        relevant = [
            item for item in same_direction
            if has_context and item["source_type"] in VERIFIED_SOURCE_TYPES
            and (not request.usage_conditions
                 or set(request.usage_conditions) == set(item["value"]["conditions"]))
        ]
        supporting = [item for item in relevant if item["value"]["outcome"] == "supports"]
        contrary = [item for item in relevant if item["value"]["outcome"] == "contradicts"]
        scoped_card = card | {
            "evidence": relevant + [item for item in evidence if item["topic"] == VOICE and generic]
        }
        if supporting and not contrary:
            recommendations.append(scoped_card | {"reason": supporting[0]["value"]["summary"]})
        elif generic and not request.environment and not request.usage_conditions and not contrary:
            recommendations.append(scoped_card | {"reason": generic_reason})
        elif contrary and not supporting:
            continue
        elif relevant or generic:
            uncertainty = (
                "요청한 환경에서 결과가 엇갈립니다." if contrary
                else "요청한 환경에서의 통화 성능을 확인할 근거가 부족합니다."
            )
            alternatives.append(scoped_card | {"uncertainty": [uncertainty]})
    return CallDecision(recommendations, alternatives)
