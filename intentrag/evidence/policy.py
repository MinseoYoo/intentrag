"""Explainable bounded acquisition and decision rules, independent of adapters."""

from .domain import Action, Status


def applicable(intent, requirement, product):
    goal = next(g for g in intent.goals if g.id == requirement.goal)
    entity = next(e for e in intent.entities if e.id == requirement.entity)
    return (not goal.products or product in goal.products) and (
        not entity.products or product in entity.products
    )


def rejected(intent, cells, product, goal_id):
    """Safe pruning only from unconflicted official must-have counterevidence."""
    return any(
        r.goal == goal_id
        and r.role == "must"
        and r.evidence_type == "official"
        and cells[product][r.id].status == Status.CONTRADICTED
        for r in intent.requirements
    )


def dependency_ready(requirement, product, cells, *, acquisition=True):
    for d in requirement.dependencies:
        if d.relation == "after" and not acquisition:
            continue
        status = cells[product][d.requirement].status
        if status == Status.UNRESOLVED:
            return False
        if d.relation == "if_supported" and status != Status.SUPPORTED:
            return False
    return True


def propagate_not_applicable(intent, cells):
    # Topological fixed point, bounded by DAG node count.
    for _ in intent.requirements:
        for table in cells.values():
            for r in intent.requirements:
                cell = table[r.id]
                if cell.status != Status.UNRESOLVED:
                    continue
                if any(
                    d.relation == "if_supported"
                    and table[d.requirement].status
                    in {Status.CONTRADICTED, Status.NOT_APPLICABLE}
                    for d in r.dependencies
                ):
                    cell.status = Status.NOT_APPLICABLE
                    cell.reasons.append("Conditional scope does not apply")


def enumerate_actions(intent, cells, budget, mode="adaptive"):
    actions = []
    for product in sorted(cells):
        for r in intent.requirements:
            cell = cells[product][r.id]
            if cell.status == Status.NOT_APPLICABLE or not dependency_ready(
                r, product, cells, acquisition=mode != "structured"
            ):
                continue
            if mode != "structured" and rejected(intent, cells, product, r.goal):
                continue
            max_attempts = (
                1
                if r.evidence_type == "official" or mode != "adaptive"
                else budget.attempts_per_cell
            )
            if cell.attempts >= max_attempts:
                continue
            if cell.attempts and cell.status == Status.SUPPORTED:
                continue
            if cell.attempts and r.evidence_type == "official":
                continue
            # Explicit priorities, not a learned probability or Shannon information gain.
            weight = {"must": 4, "verify": 2, "prefer": 1}[r.role]
            dependents = sum(
                any(d.requirement == r.id for d in child.dependencies)
                for child in intent.requirements
            )
            gap = 1.5 if cell.status == Status.CONFLICTING else 1.0
            cost = 1.0 if r.evidence_type == "official" else 3.0
            utility = (weight * gap + dependents) / (1 + cell.attempts)
            actions.append(
                Action(
                    product=product,
                    requirement=r.id,
                    target_entity=r.entity,
                    source="official" if r.evidence_type == "official" else "review",
                    query=(r.alternate_search or r.search)
                    if cell.attempts
                    else r.search,
                    prerequisite=[d.requirement for d in r.dependencies],
                    attempt=cell.attempts,
                    limit=budget.documents_per_action,
                    estimated_cost=cost,
                    expected_utility=utility,
                    purpose="check_conflict"
                    if cell.status == Status.CONFLICTING
                    else "fill_gap"
                    if cell.attempts
                    else "resolve",
                )
            )
    if mode == "structured":
        # Stable requirement order. No state-aware skipping of rejected candidates.
        order = {r.id: i for i, r in enumerate(intent.requirements)}
        return sorted(actions, key=lambda a: (order[a.requirement], a.product))
    return sorted(
        actions,
        key=lambda a: (
            -a.expected_utility / a.estimated_cost,
            a.attempt,
            a.requirement,
            a.product,
        ),
    )


def decide(intent, cells, top_k=2):
    answers = []
    for goal in intent.goals:
        requirements = [r for r in intent.requirements if r.goal == goal.id]
        eligible, unknown, excluded = [], [], []
        for product in sorted(cells):
            if goal.products and product not in goal.products:
                continue
            table = cells[product]
            active = [r for r in requirements if applicable(intent, r, product)]
            must = [r for r in active if r.role == "must"]
            if any(table[r.id].status == Status.CONTRADICTED for r in must):
                excluded.append(product)
                continue
            # Block unresolved conditional applicability; NOT_APPLICABLE is safe only
            # when explicit scope or a disproven conditional established it.
            missing = [
                r.id
                for r in must
                if table[r.id].status not in {Status.SUPPORTED, Status.NOT_APPLICABLE}
            ]
            support = [r for r in active if table[r.id].status == Status.SUPPORTED]
            # An experiential purchase purpose cannot be declared fulfilled without
            # any supported experience, even when it was phrased as a preference.
            experience_gap = (
                any(r.evidence_type == "experience" for r in active)
                and not any(r.evidence_type == "experience" for r in support)
                and not any(
                    r.evidence_type == "official" and r.role == "must" for r in support
                )
            )
            if missing or not support or experience_gap:
                unknown.append(
                    {
                        "product": product,
                        "requirements": missing
                        or [
                            r.id
                            for r in active
                            if table[r.id].status != Status.SUPPORTED
                        ],
                    }
                )
                continue
            preferred = sum(
                table[r.id].status == Status.SUPPORTED
                for r in active
                if r.role == "prefer"
            )
            citations = list(
                dict.fromkeys(
                    o.passage.source_id
                    for r in support
                    for o in table[r.id].observations
                )
            )
            eligible.append(
                {
                    "product": product,
                    "preference_score": preferred,
                    "sources": citations,
                    "supported_requirements": [r.id for r in support],
                    "unverified_preferences": [
                        r.id
                        for r in active
                        if r.role == "prefer" and table[r.id].status != Status.SUPPORTED
                    ],
                    "experience_caveat": "Buyer reports are contextual observations, not a guarantee or population estimate."
                    if any(r.evidence_type == "experience" for r in support)
                    else "",
                }
            )
        eligible.sort(key=lambda p: (-p["preference_score"], p["product"]))
        ranking_complete = True
        if goal.rank_by:

            def rank_value(pick, rank_by=goal.rank_by):
                cell = cells[pick["product"]][rank_by]
                if cell.status != Status.SUPPORTED:
                    return None
                return cell.observations[0].passage.value

            ranking_complete = not unknown and all(
                rank_value(p) is not None for p in eligible
            )
            known = [p for p in eligible if rank_value(p) is not None]
            known.sort(key=rank_value, reverse=goal.descending)
            eligible = known + [p for p in eligible if rank_value(p) is None]
        answers.append(
            {
                "purpose": goal.purpose,
                "status": "ready"
                if eligible
                else "insufficient_evidence"
                if unknown
                else "no_match",
                "recommendations": eligible[:top_k],
                "alternatives": unknown,
                "excluded": excluded,
                "ranking_complete": ranking_complete,
                "follow_up": intent.clarification
                if intent.clarification_role == "prefer"
                else "",
            }
        )
    return answers
