"""Typed purchase judgments, with values and provenance preserved."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Order(Record):
    ids: list[str]


class Criterion(Record):
    id: str = Field(min_length=1)
    span: str = Field(min_length=1)
    role: Literal["must", "prefer", "verify"]
    attribute: Literal[
        "continuous_communication_hours", "multipoint", "water_resistance", "experience"
    ]
    operator: Literal["eq", "ge", "le"]
    value: float | bool | str | None = None
    unit: Literal["hour"] | None = None
    selection: Literal["published_max", "specific_mode"] = "published_max"
    condition: str | None = Field(
        default=None,
        description="Free-text usage context. Never a catalogue lookup key.",
    )
    operating_condition: (
        Literal[
            "noise_canceling_on",
            "noise_canceling_off",
            "ambient_on",
            "ambient_off",
        ]
        | None
    ) = Field(
        default=None,
        description="Only an explicitly specified catalogue operating mode; single charge and calls only are context, not modes.",
    )
    topic: str = ""
    environment: str = ""
    search: str = ""

    @model_validator(mode="after")
    def compatible_value(self):
        if self.attribute == "continuous_communication_hours":
            if self.unit != "hour" or self.operator not in ("ge", "le"):
                raise ValueError("Call duration requires hours and ge/le")
            if type(self.value) not in (int, float) or self.value < 0:
                raise ValueError(
                    "Call duration requires a nonnegative numeric threshold"
                )
        elif self.attribute == "multipoint":
            if self.operator != "eq" or type(self.value) is not bool:
                raise ValueError("Multipoint requires a boolean equality")
        elif self.attribute == "water_resistance":
            if self.operator != "eq" or not isinstance(self.value, str):
                raise ValueError("Water resistance requires an exact rating")
        elif not self.search or not self.topic:
            raise ValueError("Experience requires an English search and topic")
        if self.operating_condition is not None:
            self.selection = "specific_mode"
        if self.selection == "specific_mode" and self.operating_condition is None:
            raise ValueError("Specific mode requires an operating condition")
        return self


class Ranking(Record):
    attribute: Literal["continuous_communication_hours"]
    direction: Literal["ascending", "descending"] = "descending"
    selection: Literal["published_max", "specific_mode"] = "published_max"
    operating_condition: (
        Literal[
            "noise_canceling_on", "noise_canceling_off", "ambient_on", "ambient_off"
        ]
        | None
    ) = None

    @model_validator(mode="after")
    def mode_is_valid(self):
        if self.operating_condition:
            self.selection = "specific_mode"
        if self.selection == "specific_mode" and not self.operating_condition:
            raise ValueError("Specific-mode ranking requires a mode")
        return self


class Goal(Record):
    id: str = Field(min_length=1)
    purpose: str = Field(min_length=1)
    requirements: list[Criterion] = Field(default_factory=list)
    ranking: Ranking | None = None

    @model_validator(mode="after")
    def has_judgment(self):
        if not self.requirements and self.ranking is None:
            raise ValueError("Goal requires constraints or a ranking objective")
        return self


class PurchasePlan(Record):
    goals: list[Goal] = Field(min_length=1, max_length=5)
    clarification: str = ""
    clarification_role: Literal["must", "prefer"] = Field(
        default="must",
        description="must blocks a reliable purchase decision; prefer asks about an optional refinement.",
    )


class ExperienceFinding(Record):
    product: str
    requirement: str
    verdict: Literal["met", "violated", "unknown"]
    sources: list[str]
    quotes: list[str]


class Findings(Record):
    findings: list[ExperienceFinding]
