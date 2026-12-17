"""Freeze real purchased sessions, retaining all exposed candidates."""

import hashlib
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(sys.argv[1])
GROUPS = {
    "earbuds": "蓝牙耳机|无线耳机|入耳式耳机",
    "robot_vacuums": "扫地机器人|扫拖机器人",
    "monitors": "电脑显示器|显示屏电脑|显示器",
    "backpacks": "双肩包|旅行背包|电脑背包|登山包",
}
CONDITION = re.compile(
    "防水|降噪|轻便|便携|跑步|运动|睡觉|通话|续航|游戏|办公|护眼|充电|高清|大容量|旅行|旅游|学生|上班|笔记本|宠物|吸力|毛发|静音|地毯|自动|家用|老人|儿童|防滑|保暖|宽松|加厚|加绒|显瘦|耐用|透气|防晒"
)
MODEL = re.compile(
    r"[a-z]+[- ]?\d|\d[- ]?[a-z]+|苹果|华为|小米|索尼|联想|三星|漫步者|戴尔"
)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def records(name):
    with (ROOT / f"{name}.jsonl").open("rb") as source:
        for line in source:
            yield json.loads(line)


stats = Counter()
groups = defaultdict(list)
seen_queries = set()
seen_sessions = set()
for row in records("recall"):
    stats["total"] += 1
    purchased = set(row["purchased_item_ids"])
    if not purchased:
        continue
    stats["purchased"] += 1
    query = unicodedata.normalize("NFKC", row["query"]).strip().lower()
    category = next((k for k, v in GROUPS.items() if re.search(v, query)), "other")
    stats[category + "_purchase"] += 1
    candidates = set(row["impressed_item_ids"])
    if not purchased <= candidates or len(candidates) <= 5:
        stats["outside_or_small"] += 1
        continue
    session = (row["user_id"], row["session_id"])
    normalized = re.sub(r"\s+", "", query)
    if not normalized or session in seen_sessions or normalized in seen_queries:
        stats["duplicate_or_empty"] += 1
        continue
    seen_sessions.add(session)
    seen_queries.add(normalized)
    signal = (
        "condition" if CONDITION.search(query) and not MODEL.search(query) else "other"
    )
    qid = digest(normalized)
    split = "dev" if int(qid[:8], 16) % 5 == 0 else "test"
    groups[category, signal, split].append((qid, row))
    stats[f"{category}_{signal}_{split}"] += 1

if stats["total"] != 555553:
    raise ValueError("Incomplete KuaiSearch-Lite recall file")
selected = []
for key, rows in sorted(groups.items()):
    category, signal, split = key
    limit = 20 if split == "dev" else 80
    for qid, row in sorted(rows)[:limit]:
        selected.append(
            {
                "id": qid,
                "category": category,
                "segment": signal,
                "split": split,
                "query": row["query"],
                "candidates": sorted(
                    set(row["impressed_item_ids"]),
                    key=lambda item: digest(f"{qid}:{item}"),
                ),
                "purchased": sorted(set(row["purchased_item_ids"])),
            }
        )
needed = {item for row in selected for item in row["candidates"]}
titles = {}
for count, item in enumerate(records("items"), 1):
    if item["item_id"] in needed and item["item_title"]:
        titles[item["item_id"]] = item["item_title"]
if count != 6634118:
    raise ValueError(f"Unexpected item count: {count}")
out = ROOT / "dataset.jsonl.tmp"
with out.open("w") as output:
    for row in selected:
        if not all(item in titles for item in row["candidates"]):
            stats["missing_titles"] += 1
            continue
        row["candidates"] = {item: titles[item] for item in row["candidates"]}
        print(json.dumps(row, ensure_ascii=False), file=output)
        stats["written"] += 1
if not stats["written"]:
    raise ValueError("No complete sessions")
stats["sha256"] = hashlib.sha256(out.read_bytes()).hexdigest()
out.replace(ROOT / "dataset.jsonl")
(ROOT / "manifest.json").write_text(json.dumps(dict(stats), indent=2))
print(dict(stats))
