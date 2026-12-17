"""Exploratory, query-only complexity routing over frozen KuaiSearch runs."""

import hashlib
import json
import re
from pathlib import Path

from ablation import paired

ROOT = Path("runs/purchase")
ARMS = "ABCDEF"
ROUTES = {"simple": "A", "moderate": "B", "complex": "F"}
# Count distinct attribute families. Synonyms within a family count only once.
FEATURES = [
    "防水|防雨",
    "防油",
    "防滑",
    "保暖|加绒|加厚|冬季|冬天|德绒",
    "透气|凉爽|夏季|夏天",
    "轻便|便携|小支|迷你|超薄",
    "耐用|耐磨",
    "大容量|加大",
    "防晒|遮阳",
    "显瘦|修身",
    "宽松",
    "减龄",
    "高弹",
    "降噪|隔音",
    "续航|长待机",
    "充电|快充",
    "高清|高分辨率",
    "护眼",
    "静音|无声",
    "吸力",
    "自动|智能",
    "遮光",
    "冷暖",
    "除臭",
    "防风",
    "无线|蓝牙",
    "防摔",
    "柔软|舒适",
    "便宜|平价|实惠",
    "大码|小码",
    r"\d+(?:\.\d+)?(?:寸|英寸|斤|公斤|米|cm|ml|毫升|岁|小时)",
]
CONTEXT = "家用|办公|通勤|宿舍|上铺|上班|旅游|旅行|户外|跑步|运动|睡觉|游戏|通话|骑行|登山|地毯"
AUDIENCE = "儿童|婴儿|宝宝|学生|老人|老年|中老年|孕妇|宠物|小孩|青少年"
IMPLICIT = "怎么办|适合我|经常|担心|容易出汗|总是|不想|希望|怕冷|怕热"


def classify(query):
    features = [pattern for pattern in FEATURES if re.search(pattern, query.lower())]
    context = bool(re.search(CONTEXT, query))
    audience = bool(re.search(AUDIENCE, query))
    implicit = bool(re.search(IMPLICIT, query))
    count = len(features) + context + audience
    level = "complex" if count >= 2 or implicit else "moderate" if count else "simple"
    return {
        "level": level,
        "features": features,
        "context": context,
        "audience": audience,
        "implicit": implicit,
    }


def main():
    raw = (ROOT / "dataset.jsonl").read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if digest != json.loads((ROOT / "manifest.json").read_text())["sha256"]:
        raise ValueError("Dataset changed")
    cases = [
        r for r in map(json.loads, raw.splitlines()) if r["segment"] == "condition"
    ]
    decisions = {r["id"]: classify(r["query"]) for r in cases}
    for split in ("dev", "test"):
        path = ROOT / f"ablation-{split}-condition-ABCDEF.jsonl"
        if (
            json.loads(path.with_suffix(".json").read_text())["dataset_sha256"]
            != digest
        ):
            raise ValueError("Ablation dataset mismatch")
        rows = list(map(json.loads, path.read_text().splitlines()))
        labels = {r["id"]: set(r["purchased"]) for r in cases if r["split"] == split}
        if len(rows) != len(labels) or {r["id"] for r in rows} != labels.keys():
            raise ValueError("Missing or duplicate ablation rows")
        for r in rows:
            for arm in ARMS:
                if r[arm]["hit"] != bool(
                    labels[r["id"]].intersection(r[arm]["selected"])
                ):
                    raise ValueError("Purchase mismatch")
            r["decision"] = decisions[r["id"]]
            r["route"] = ROUTES[r["decision"]["level"]]
            r["router"] = r[r["route"]]
            for key, choices in (("oracle", ARMS), ("oracle_ABF", "ABF")):
                r[key] = {"hit": any(r[a]["hit"] for a in choices)}
        summary = {}
        for level in ("all", *ROUTES):
            group = [
                r for r in rows if level == "all" or r["decision"]["level"] == level
            ]
            summary[level] = {"n": len(group)}
            for arm in [*ARMS, "router", "oracle", "oracle_ABF"]:
                summary[level][arm] = sum(r[arm]["hit"] for r in group)
        summary["vs"] = {a: paired(rows, "router", a) for a in "ABF"}
        summary["implicit"] = sum(r["decision"]["implicit"] for r in rows)
        summary["estimated_calls"] = sum(
            {"A": 0, "B": 1, "F": 2}[r["route"]] for r in rows
        )
        out = ROOT / f"router-{split}.json"
        out.write_text(
            json.dumps({"summary": summary, "rows": rows}, indent=2, ensure_ascii=False)
        )
        print(split, summary)


if __name__ == "__main__":
    main()
