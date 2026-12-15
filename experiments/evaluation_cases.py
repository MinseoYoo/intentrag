"""Validated external requests and aggregate scores for larger paired evaluations."""

import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from intentrag.discovery import Record


class Gold(Record):
    status: Literal["ready", "no_match", "insufficient_evidence", "clarify"]
    allowed: list[str]
    forbidden: list[str] = Field(default_factory=list)
    sources: dict[str, list[str]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def consistent(self):
        if set(self.allowed) & set(self.forbidden):
            raise ValueError("Allowed and forbidden products overlap")
        if self.status == "ready" and (
            not self.allowed or any(not self.sources.get(pid) for pid in self.allowed)
        ):
            raise ValueError(
                "Ready cases need allowed products and their supporting sources"
            )
        if self.status != "ready" and self.allowed:
            raise ValueError("Non-ready cases must have an empty allowed set")
        if set(self.sources) - set(self.allowed):
            raise ValueError("Source labels must refer to allowed products")
        return self


class EvaluationCase(Record):
    id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,79}$")
    message: str = Field(min_length=1)
    group: str = "unspecified"
    family: str
    provenance: str
    gold: Gold


def load_cases(path: Path):
    text = path.read_text(encoding="utf-8")
    values = (
        json.loads(text)
        if text.lstrip().startswith("[")
        else [json.loads(line) for line in text.splitlines() if line.strip()]
    )
    cases = [EvaluationCase.model_validate(row) for row in values]
    ids, messages = set(), set()
    if not cases:
        raise ValueError("Evaluation file is empty")
    for case in cases:
        normalized = re.sub(r"\s+", "", case.message).casefold()
        if case.id in ids or normalized in messages or not normalized:
            raise ValueError(
                f"Duplicate ID, duplicate message or blank request: {case.id}"
            )
        ids.add(case.id)
        messages.add(normalized)
    return [case.model_dump() for case in cases]


def aggregate(records, arms):
    result = {}
    for arm in arms:
        values = [r[arm] for r in records if arm in r]
        result[arm] = {
            "passed": sum(v["passed"] for v in values),
            "total": len(values),
            "errors": sum(bool(v.get("error")) for v in values),
        }
    return result


def summarize(records, arms, planned):
    groups = sorted({r.get("group", "unspecified") for r in records})
    paired = [r for r in records if "revised" in r and "baseline_fresh" in r]
    wins = sum(
        r["revised"]["passed"] and not r["baseline_fresh"]["passed"] for r in paired
    )
    losses = sum(
        r["baseline_fresh"]["passed"] and not r["revised"]["passed"] for r in paired
    )
    return {
        "summary": aggregate(records, arms),
        "planned": planned,
        "by_group": {
            g: aggregate(
                [r for r in records if r.get("group", "unspecified") == g], arms
            )
            for g in groups
        },
        "by_expected_status": {
            status: aggregate(
                [r for r in records if r.get("expected_status") == status], arms
            )
            for status in sorted(
                {r["expected_status"] for r in records if "expected_status" in r}
            )
        },
        "families": len({r.get("family", r["id"]) for r in paired}),
        "paired": {
            "total": len(paired),
            "revised_wins": wins,
            "baseline_wins": losses,
            "ties": len(paired) - wins - losses,
        },
        "records": records,
    }
