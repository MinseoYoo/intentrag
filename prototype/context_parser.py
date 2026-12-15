"""Experimental request parser that combines cues about the shopper's situation."""

import re
from dataclasses import replace

from .first_response import COMMUNICATION, MULTIPOINT, VOICE, understand

RECOMMEND = re.compile(r"추천|골라|어떤 게|뭐가|어느 게")
CONVERSATION = re.compile(r"통화|전화|회의|미팅|얘기|대화")
FIRST_PERSON = r"내가|제가|내\s*말|제\s*말|내\s*(?:목소리|소리)|제\s*(?:목소리|소리)"
REPEAT = r"못\s*듣|안\s*들|묻히|묻혀|다시\s*물|되묻|되물|또\s*말|묻힌|날아간"


CALL_CONTEXT = {
    "wind": r"바람|강풍",
    "walking": r"산책|걸으|걸을|걸어|걷|보행",
    "subway": r"지하철",
}


def understand_context(message):
    request = _interpret(message)
    if request.purpose not in {"send", "receive"} or request.issue:
        return request
    conditions = tuple(key for key, pattern in CALL_CONTEXT.items() if re.search(pattern, message))
    environment = request.environment
    if not environment and conditions:
        environment = ", ".join(
            {"wind": "바람이 부는 환경", "walking": "보행 중", "subway": "지하철"}[key]
            for key in conditions
        )
    return replace(request, environment=environment, usage_conditions=conditions)


def _interpret(message):
    """Add context rules while retaining the original parser for explicit requests."""
    request = understand(message)
    if request.issue and not request.issue.startswith("지원하는 모델과 확인할"):
        return request

    text = message.casefold()
    recommends = RECOMMEND.search(text)
    section = ("recommendations",)
    if recommends and CONVERSATION.search(text):
        # Check who has trouble hearing whom before applying the generic call default.
        receiving = re.search(rf"(?:내가|제가)\s*[^.!?]{{0,30}}(?:{REPEAT})", text)
        sending = re.search(rf"(?:{FIRST_PERSON})[^.!?]{{0,45}}(?:{REPEAT})", text)
        if receiving:
            purpose = "receive"
        elif sending:
            purpose = "send"
        else:
            purpose = ""
        if purpose:
            environment = request.environment
            if not environment:
                location = re.search(r"지하철|버스|공원|카페|사무실|실내", text)
                if location:
                    environment = location[0]
            return replace(
                request, sections=section, topics=(*dict.fromkeys((*request.topics, VOICE)),),
                purpose=purpose, environment=environment, issue="",
            )
        if not request.purpose and re.search(r"안\s*들린대|잘\s*안\s*들려", text):
            return replace(
                request, issue="누가 듣기 어려운지 넣어 새로 검색해 주세요. 예: 상대방에게 내 목소리가 잘 들리는 이어폰을 골라줘.",
            )

    two_devices = re.search(r"(?:두|2)\s*(?:대|장치|기기)|(?:노트북|컴퓨터|pc).*?(?:폰|휴대폰)", text)
    switching = re.search(r"붙어\s*있|동시|다시\s*연결|재페어링|재연결|블루투스\s*설정", text)
    if recommends and two_devices and switching and not request.conditions.get(MULTIPOINT):
        return replace(
            request, sections=(*dict.fromkeys((*section, *request.sections)),),
            conditions=request.conditions | {MULTIPOINT: True},
            topics=(*dict.fromkeys((*request.topics, MULTIPOINT)),), issue="",
        )

    topics = infer_listening_topics(text, request.topics)
    if topics:
        if recommends:
            sections = tuple(dict.fromkeys((*section, *request.sections)))
        elif request.scope:
            sections = ("product_answers",)
        else:
            return request
        return replace(
            request, sections=sections,
            topics=tuple(dict.fromkeys((*request.topics, *topics))), issue="",
        )
    return request


def infer_listening_topics(text, known_topics):
    """Infer evidence topics from the symptom and its use context."""
    topics = []
    sustained = re.search(r"장시간|오전부터|계속\s*꽂|내내|연달아|(?:몇|\d+|두|세|한)\s*시간|(?:두|세|\d+)\s*번", text)
    pressure = re.search(r"[귀귓][^.!?]{0,30}(?:눌|통증|아프|아파|욱신|뻐근)", text)
    if sustained and pressure:
        topics.append("comfort")

    exercise = re.search(r"헬스|운동|달리|뛰|러닝|줄넘기|착지", text)
    clauses = re.split(r"[.!?,]|대신|하지만", text)
    if exercise and any(
        re.search(r"빠지|빠져|떨어|나뒹굴|흘러내", clause)
        and not re.search(r"안\s*빠|빠지지\s*않|안\s*떨어|떨어지지\s*않", clause)
        for clause in clauses
    ):
        topics.append("retention")

    if re.search(r"블루투스|연결|음악|재생", text) and re.search(r"끊겼|끊겨|끊기|뚝뚝|연결이 풀", text):
        topics.append("connection")

    playback = re.search(r"영상|영화|음악", text)
    battery_context = re.search(r"케이스\s*없이|케이스를\s*안|충전\s*없이|방전", text)
    if playback and battery_context and COMMUNICATION not in known_topics:
        topics.append("music_playback_hours")
    return topics
