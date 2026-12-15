import re

RULES = {
    "multipoint": "멀티포인트가 사양에 명시된",
    "listed_2021": "Amazon 최초 등록일이 2021년인",
}
ASPECTS = {
    "comfort": "장시간 착용감",
    "retention": "운동할 때 잘 빠지는지",
    "connection": "블루투스 연결 안정성",
}


def matches(row, rule):
    if rule is None:
        return True
    if rule == "multipoint":
        return bool(row["multipoint_fields"])
    return row["first_available"].endswith(rule.removeprefix("listed_"))


X, C, L = "WF-1000XM4", "WF-C500", "WF-LS900N"
ALIASES = {
    X: [X, "WF1000XM4"],
    C: [C, "WFC500"],
    L: [L, "WFLS900N", "LinkBuds S", "링크버즈 S"],
}


def resolve(q):
    ids = []
    remaining = q
    for model, names in ALIASES.items():
        for name in names:
            pattern = r"(?<![a-z0-9-])" + re.escape(name) + r"(?![a-z0-9-])"
            remaining, n = re.subn(
                pattern, " ", remaining, flags=re.ASCII | re.IGNORECASE
            )
            if n and model not in ids:
                ids.append(model)
    if re.search(
        r"(?<![a-z0-9])(?:wf[ -]?[a-z0-9-]*|linkbuds|링크버즈)",
        remaining,
        re.ASCII | re.IGNORECASE,
    ):
        return None
    return ids
