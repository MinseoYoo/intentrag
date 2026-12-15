"""Purchase policy contracts. No model, index, framework or filesystem imports."""

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Record(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, allow_inf_nan=False
    )


class Status(str, Enum):
    UNRESOLVED = "UNRESOLVED"
    SUPPORTED = "SUPPORTED"
    CONTRADICTED = "CONTRADICTED"
    INSUFFICIENT = "INSUFFICIENT"
    CONFLICTING = "CONFLICTING"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class Entity(Record):
    id: str = Field(min_length=1)
    kind: Literal["product", "earbuds", "case"] = "product"
    products: list[str] = Field(default_factory=list)  # empty = fixed catalog


class Dependency(Record):
    requirement: str
    relation: Literal["after", "if_supported"] = "after"


class Requirement(Record):
    id: str = Field(min_length=1)
    goal: str
    entity: str
    span: str = Field(min_length=1)
    meaning: str = Field(min_length=1)
    role: Literal["must", "prefer", "verify"]
    origin: Literal["explicit", "inferred"] = "explicit"
    uncertainty: str = ""
    context: str = ""
    evidence_type: Literal["official", "experience"]
    attribute: str = ""
    operator: Literal["eq", "ge", "le", "known"] = "eq"
    value: float | bool | str | None = None
    selection: Literal["published_max", "specific_mode"] = "published_max"
    operating_condition: str = ""
    search: str = ""
    alternate_search: str = ""
    dependencies: list[Dependency] = Field(default_factory=list)

    @model_validator(mode="after")
    def valid_predicate(self):
        if self.role == "must" and (self.origin == "inferred" or self.uncertainty):
            raise ValueError(
                "Uncertain/inferred interpretation cannot become a hard filter"
            )
        if self.evidence_type == "official":
            if not self.attribute or (self.operator != "known" and self.value is None):
                raise ValueError("Official evidence needs an attribute and a target")
            if self.operator in {"ge", "le"} and (
                type(self.value) not in {int, float} or self.value < 0
            ):
                raise ValueError("Numeric predicates need a nonnegative number")
            if self.selection == "specific_mode" and not self.operating_condition:
                raise ValueError("Specific mode needs an explicit condition")
        elif not self.search:
            raise ValueError("Experience needs a retrieval query")
        return self


class Goal(Record):
    id: str
    purpose: str = Field(min_length=1)
    products: list[str] = Field(default_factory=list)
    rank_by: str = ""  # official requirement ID, operator=known
    descending: bool = True


class Intent(Record):
    query: str = Field(min_length=1)
    goals: list[Goal] = Field(min_length=1, max_length=5)
    entities: list[Entity] = Field(min_length=1)
    requirements: list[Requirement] = Field(min_length=1, max_length=24)
    clarification: str = ""
    clarification_role: Literal["must", "prefer"] = "must"

    @model_validator(mode="after")
    def valid_links(self):
        if not self.query.strip():
            raise ValueError("Supply a nonempty purchase request")
        goals = {g.id: g for g in self.goals}
        entities = {e.id: e for e in self.entities}
        requirements = {r.id: r for r in self.requirements}
        if any(
            len(mapping) != len(items)
            for mapping, items in (
                (goals, self.goals),
                (entities, self.entities),
                (requirements, self.requirements),
            )
        ):
            raise ValueError("IDs must be unique within each type")
        for r in self.requirements:
            if (
                r.goal not in goals
                or r.entity not in entities
                or r.span not in self.query
            ):
                raise ValueError("Dangling goal/entity or ungrounded original span")
            if len({d.requirement for d in r.dependencies}) != len(r.dependencies):
                raise ValueError("Duplicate dependency")
            for d in r.dependencies:
                if d.requirement not in requirements:
                    raise ValueError("Dangling dependency")
                if requirements[d.requirement].goal != r.goal:
                    raise ValueError("Cross-goal dependencies are not supported")
        visiting, visited = set(), set()

        def visit(rid):
            if rid in visiting:
                raise ValueError("Cyclic acquisition dependencies")
            if rid in visited:
                return
            visiting.add(rid)
            for d in requirements[rid].dependencies:
                visit(d.requirement)
            visiting.remove(rid)
            visited.add(rid)

        for rid in requirements:
            visit(rid)
        for g in self.goals:
            own = [r for r in self.requirements if r.goal == g.id]
            if not own:
                raise ValueError("Every goal needs evidence requirements")
            if g.rank_by and not any(
                r.id == g.rank_by
                and r.evidence_type == "official"
                and r.operator == "known"
                for r in own
            ):
                raise ValueError(
                    "Ranking needs an official value requirement in its goal"
                )
        return self


class Passage(Record):
    source_id: str
    product: str
    entity_kind: Literal["product", "earbuds", "case"] = "product"
    source_type: Literal["official", "review"]
    text: str
    value: float | bool | str | None = None
    provenance: dict = Field(default_factory=dict)


class Finding(Record):
    source_id: str
    quote: str = Field(min_length=1)
    polarity: Literal["support", "contradict"]
    confidence: float = Field(ge=0, le=1)
    reason: str = Field(min_length=1)
    context: str = ""


class Observation(Record):
    passage: Passage
    finding: Finding


class Cell(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: Status = Status.UNRESOLVED
    observations: list[Observation] = Field(default_factory=list)
    attempts: int = 0
    seen: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class Action(Record):
    product: str
    requirement: str
    target_entity: str
    source: Literal["official", "review"]
    query: str
    prerequisite: list[str]
    attempt: int
    limit: int
    estimated_cost: float
    expected_utility: float
    purpose: Literal["resolve", "fill_gap", "check_conflict"]


class Budget(Record):
    retrieval_calls: int = Field(default=12, ge=0)
    documents: int = Field(default=36, ge=0)
    llm_calls: int = Field(default=0, ge=0)
    tokens: int = Field(default=0, ge=0)
    seconds: float = Field(default=10.0, gt=0)
    attempts_per_cell: int = Field(default=2, ge=1, le=4)
    documents_per_action: int = Field(default=3, ge=1, le=20)


def compare(value, requirement):
    """Type-safe comparison: bool is not a number, missing is never false."""
    if value is None:
        return None
    if requirement.operator == "known":
        return True
    target = requirement.value
    if requirement.operator == "eq":
        if isinstance(target, bool):
            return value == target if type(value) is bool else None
        if type(target) in {int, float}:
            return value == target if type(value) in {int, float} else None
        return value == target if type(value) is type(target) else None
    if type(value) not in {int, float}:
        return None
    return value >= target if requirement.operator == "ge" else value <= target


def update_cell(cell, observations, *, official=False):
    """Accumulate evidence; later retrieval cannot silently erase a conflict."""
    keys = {
        (o.passage.source_id, o.finding.quote, o.finding.polarity)
        for o in cell.observations
    }
    for observation in observations:
        key = (
            observation.passage.source_id,
            observation.finding.quote,
            observation.finding.polarity,
        )
        if key not in keys:
            cell.observations.append(observation)
            keys.add(key)
    signs = {o.finding.polarity for o in cell.observations}
    # Different official values conflict even if both pass the requested threshold.
    values = {
        (type(o.passage.value).__name__, str(o.passage.value))
        for o in cell.observations
    }
    if len(signs) > 1 or (official and len(values) > 1):
        cell.status = Status.CONFLICTING
    elif signs:
        cell.status = Status.SUPPORTED if "support" in signs else Status.CONTRADICTED
    else:
        cell.status = Status.INSUFFICIENT
