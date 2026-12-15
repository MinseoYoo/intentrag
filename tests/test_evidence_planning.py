"""Algorithm invariants and observable counterfactuals; no network calls."""

import json
import unittest

from pydantic import ValidationError

from intentrag.evidence import Budget, EvidenceDiscovery, Intent, ModelReply
from intentrag.evidence.adapters import SnapshotRetrieval


def plan(requirements=None, **changes):
    data = {
        "query": "연속 통화 5시간 이상 필수, 착용감은 편하면 좋아",
        "goals": [{"id": "g", "purpose": "회의용 이어폰"}],
        "entities": [{"id": "p"}],
        "requirements": requirements
        or [
            {
                "id": "hours",
                "goal": "g",
                "entity": "p",
                "span": "5시간 이상",
                "meaning": "통화 5시간 이상",
                "role": "must",
                "evidence_type": "official",
                "attribute": "continuous_communication_hours",
                "operator": "ge",
                "value": 5.0,
            }
        ],
    }
    data.update(changes)
    return Intent.model_validate(data)


def experience(**changes):
    data = {
        "id": "comfort",
        "goal": "g",
        "entity": "p",
        "span": "착용감",
        "meaning": "편안한 착용",
        "role": "prefer",
        "evidence_type": "experience",
        "search": "comfortable",
    }
    data.update(changes)
    return data


def snapshot(facts=None, reviews=None, products=None):
    return SnapshotRetrieval(
        products or ["a", "b"],
        facts
        if facts is not None
        else [
            {
                "source_id": "sa",
                "product_id": "a",
                "facts": {"continuous_communication_hours": {"off": 6.0, "on": 4.0}},
            },
            {
                "source_id": "sb",
                "product_id": "b",
                "facts": {"continuous_communication_hours": {"off": 3.0}},
            },
        ],
        reviews
        if reviews is not None
        else [
            {"rid": "ra", "product": "a", "text": "comfortable for hours"},
            {"rid": "rb", "product": "b", "text": "comfortable for hours"},
        ],
    )


class FakeModel:
    name = "local-fixture-not-performance-evaluation"

    def __init__(self, reply=None):
        self.reply = reply
        self.requests = []

    def count_tokens(self, prompt):
        return len(prompt.encode())

    def generate(self, prompt, *, max_output_tokens, timeout):
        self.requests.append(json.loads(prompt))
        if self.reply is not None:
            response = self.reply(json.loads(prompt))
        else:
            inputs = json.loads(prompt)["inputs"]
            response = {
                "findings": [
                    {
                        "source_id": p["source_id"],
                        "quote": p["text"],
                        "polarity": "support",
                        "confidence": 0.8,
                        "reason": "fixture",
                        "context": inputs["requirement"]["context"],
                    }
                    for p in inputs["passages"]
                ]
            }
        text = json.dumps(response)
        return ModelReply(
            text, len(prompt.encode()), min(len(text.encode()), max_output_tokens)
        )


MODEL_BUDGET = Budget(llm_calls=20, tokens=200000, seconds=30.0)


class EvidencePlanningTests(unittest.TestCase):
    def test_simple_official_single_action_one_product(self):
        result = EvidenceDiscovery(snapshot(products=["a"])).run_plan(plan())
        self.assertEqual(result["usage"]["retrieval_calls"], 1)
        self.assertEqual(result["usage"]["llm_calls"], 0)
        self.assertEqual(result["answers"][0]["recommendations"][0]["product"], "a")

    def test_missing_not_negative(self):
        result = EvidenceDiscovery(snapshot(facts=[])).run_plan(plan())
        self.assertEqual(
            result["evidence_state"]["a"]["hours"]["status"], "INSUFFICIENT"
        )
        self.assertEqual(result["answers"][0]["status"], "insufficient_evidence")
        self.assertEqual(result["answers"][0]["excluded"], [])

    def test_conflicting_official_values_preserve_sources(self):
        port = snapshot()
        port.facts.append(
            {
                "source_id": "sa2",
                "product_id": "a",
                "facts": {"continuous_communication_hours": 7.0},
            }
        )
        result = EvidenceDiscovery(port).run_plan(plan())
        cell = result["evidence_state"]["a"]["hours"]
        self.assertEqual(cell["status"], "CONFLICTING")
        self.assertEqual(len(cell["observations"]), 2)
        self.assertEqual(result["answers"][0]["recommendations"], [])

    def test_adaptive_prunes_reviews_only_after_official_counterevidence(self):
        base = plan()
        intent = plan([base.requirements[0].model_dump(), experience()])
        engine = EvidenceDiscovery(snapshot(), FakeModel())
        static = engine.run_plan(intent, mode="structured", budget=MODEL_BUDGET)
        adaptive = engine.run_plan(intent, budget=MODEL_BUDGET)
        self.assertTrue(
            any(
                e["action"]["product"] == "b" and e["action"]["source"] == "review"
                for e in static["trace"]
            )
        )
        self.assertFalse(
            any(
                e["action"]["product"] == "b" and e["action"]["source"] == "review"
                for e in adaptive["trace"]
            )
        )
        self.assertEqual(adaptive["answers"][0]["excluded"], ["b"])

    def test_after_edge_changes_first_action_without_changing_applicability(self):
        first = experience(dependencies=[{"requirement": "hours", "relation": "after"}])
        intent = plan([first, plan().requirements[0].model_dump()])
        engine = EvidenceDiscovery(snapshot(), FakeModel())
        a = engine.run_plan(intent, budget=MODEL_BUDGET, mode="structured")
        b = engine.run_plan(intent, budget=MODEL_BUDGET, mode="dependency")
        self.assertEqual(a["trace"][0]["action"]["requirement"], "comfort")
        self.assertEqual(b["trace"][0]["action"]["requirement"], "hours")

    def test_second_page_changes_insufficient_to_supported(self):
        reviews = [
            {"rid": "r1", "product": "a", "text": "comfortable box"},
            {"rid": "r2", "product": "a", "text": "comfortable wear"},
        ]

        def judge(prompt):
            p = prompt["inputs"]["passages"][0]
            return {
                "findings": []
                if p["source_id"] == "r1"
                else [
                    {
                        "source_id": p["source_id"],
                        "quote": p["text"],
                        "polarity": "support",
                        "confidence": 0.9,
                        "reason": "fixture",
                    }
                ]
            }

        engine = EvidenceDiscovery(
            snapshot(reviews=reviews, products=["a"]), FakeModel(judge)
        )
        intent = plan([experience(role="must")])
        budget = MODEL_BUDGET.model_copy(update={"documents_per_action": 1})
        adaptive = engine.run_plan(intent, budget=budget)
        static = engine.run_plan(intent, budget=budget, mode="structured")
        self.assertEqual(adaptive["answers"][0]["status"], "ready")
        self.assertEqual(static["answers"][0]["status"], "insufficient_evidence")
        self.assertEqual(
            [e["after"] for e in adaptive["trace"]], ["INSUFFICIENT", "SUPPORTED"]
        )
        self.assertEqual(adaptive["usage"]["documents"], 2)

    def test_experience_contradiction_is_not_irreversible_pruning(self):
        reviews = [
            {"rid": "r1", "product": "a", "text": "comfortable negative"},
            {"rid": "r2", "product": "a", "text": "comfortable positive"},
        ]

        def judge(prompt):
            p = prompt["inputs"]["passages"][0]
            return {
                "findings": [
                    {
                        "source_id": p["source_id"],
                        "quote": p["text"],
                        "polarity": "contradict"
                        if p["source_id"] == "r1"
                        else "support",
                        "confidence": 0.8,
                        "reason": "fixture",
                    }
                ]
            }

        result = EvidenceDiscovery(
            snapshot(products=["a"], reviews=reviews), FakeModel(judge)
        ).run_plan(
            plan([experience(role="must")]),
            budget=MODEL_BUDGET.model_copy(update={"documents_per_action": 1}),
        )
        self.assertEqual(
            result["evidence_state"]["a"]["comfort"]["status"], "CONFLICTING"
        )
        self.assertEqual(result["answers"][0]["status"], "insufficient_evidence")
        self.assertEqual(result["answers"][0]["excluded"], [])

    def test_component_scope_does_not_inherit_product_spec(self):
        intent = plan(entities=[{"id": "p", "kind": "case"}])
        result = EvidenceDiscovery(snapshot()).run_plan(intent)
        self.assertEqual(
            result["evidence_state"]["a"]["hours"]["status"], "INSUFFICIENT"
        )

    def test_product_scope_is_independent_per_goal(self):
        intent = plan(entities=[{"id": "p", "products": ["a"]}])
        result = EvidenceDiscovery(snapshot()).run_plan(intent)
        self.assertEqual(
            result["evidence_state"]["b"]["hours"]["status"], "NOT_APPLICABLE"
        )
        self.assertEqual(result["answers"][0]["recommendations"][0]["product"], "a")

    def test_conditional_scope_becomes_not_applicable(self):
        intent = plan(
            [
                plan().requirements[0].model_dump(),
                experience(
                    dependencies=[{"requirement": "hours", "relation": "if_supported"}]
                ),
            ]
        )
        result = EvidenceDiscovery(snapshot()).run_plan(intent)
        self.assertEqual(
            result["evidence_state"]["b"]["comfort"]["status"], "NOT_APPLICABLE"
        )

    def test_optional_preference_gap_does_not_block_verified_hard_constraint(self):
        intent = plan([plan().requirements[0].model_dump(), experience()])
        result = EvidenceDiscovery(snapshot()).run_plan(intent)
        self.assertEqual(result["answers"][0]["status"], "ready")
        self.assertEqual(
            result["answers"][0]["recommendations"][0]["unverified_preferences"],
            ["comfort"],
        )

    def test_pure_experience_without_evaluator_abstains(self):
        result = EvidenceDiscovery(snapshot()).run_plan(plan([experience()]))
        self.assertEqual(result["answers"][0]["status"], "insufficient_evidence")

    def test_budget_exhaustion_leaves_unresolved_not_negative(self):
        result = EvidenceDiscovery(snapshot()).run_plan(
            plan(), budget=Budget(retrieval_calls=0)
        )
        self.assertEqual(result["stop_reason"], "retrieval_budget")
        self.assertEqual(result["evidence_state"]["a"]["hours"]["status"], "UNRESOLVED")

    def test_document_budget_enforced(self):
        result = EvidenceDiscovery(snapshot()).run_plan(
            plan(), budget=Budget(documents=1)
        )
        self.assertEqual(result["usage"]["documents"], 1)
        self.assertEqual(result["usage"]["retrieval_calls"], 1)

    def test_model_budget_prevents_external_call(self):
        model = FakeModel()
        result = EvidenceDiscovery(snapshot(), model).run_plan(
            plan([experience()]), budget=Budget(llm_calls=0)
        )
        self.assertEqual(model.requests, [])
        self.assertEqual(result["stop_reason"], "model_budget")

    def test_wrong_quote_is_inference_failure_not_search_failure(self):
        model = FakeModel(
            lambda _: {
                "findings": [
                    {
                        "source_id": "ra",
                        "quote": "fabricated",
                        "polarity": "support",
                        "confidence": 1.0,
                        "reason": "fixture",
                    }
                ]
            }
        )
        result = EvidenceDiscovery(snapshot(products=["a"]), model).run_plan(
            plan([experience()]), budget=MODEL_BUDGET
        )
        self.assertIn(
            "inference_failure:ValueError",
            result["evidence_state"]["a"]["comfort"]["errors"],
        )
        self.assertEqual(result["answers"][0]["status"], "insufficient_evidence")

    def test_wrong_product_from_port_is_retrieval_failure(self):
        port = snapshot(products=["a"])
        original = port.retrieve
        port.retrieve = lambda *args: [
            p.model_copy(update={"product": "other"}) for p in original(*args)
        ]
        result = EvidenceDiscovery(port).run_plan(plan())
        self.assertEqual(result["trace"][0]["failure"], "retrieval_failure")
        self.assertEqual(result["answers"][0]["status"], "insufficient_evidence")

    def test_no_match_requires_all_candidates_disproven(self):
        req = plan().requirements[0].model_dump()
        req["value"] = 20.0
        result = EvidenceDiscovery(snapshot()).run_plan(plan([req]))
        self.assertEqual(result["answers"][0]["status"], "no_match")

    def test_specific_mode_not_published_max(self):
        req = plan().requirements[0].model_dump()
        req.update(selection="specific_mode", operating_condition="on")
        result = EvidenceDiscovery(snapshot()).run_plan(plan([req]))
        self.assertEqual(
            result["evidence_state"]["a"]["hours"]["status"], "CONTRADICTED"
        )
        self.assertEqual(
            result["evidence_state"]["b"]["hours"]["status"], "INSUFFICIENT"
        )

    def test_ranking_only_eligible_products(self):
        req = plan().requirements[0].model_dump()
        rank = {
            **req,
            "id": "rank",
            "operator": "known",
            "role": "verify",
            "value": None,
        }
        result = EvidenceDiscovery(snapshot()).run_plan(
            plan(
                [req, rank], goals=[{"id": "g", "purpose": "회의용", "rank_by": "rank"}]
            )
        )
        self.assertEqual(
            [p["product"] for p in result["answers"][0]["recommendations"]], ["a"]
        )

    def test_invalid_graph_and_uncertain_must_rejected(self):
        req = plan().requirements[0].model_dump()
        for update in [
            {"dependencies": [{"requirement": "hours"}]},
            {"dependencies": [{"requirement": "missing"}]},
            {"origin": "inferred"},
            {"uncertainty": "ambiguous"},
            {"value": float("nan")},
        ]:
            with self.subTest(update=update), self.assertRaises(ValidationError):
                plan([{**req, **update}])

    def test_interpretation_and_judgment_share_meter(self):
        expected = plan().model_dump()
        model = FakeModel(lambda _: expected)
        result = EvidenceDiscovery(snapshot(), model).run(
            expected["query"], budget=MODEL_BUDGET
        )
        self.assertEqual(result["usage"]["llm_calls"], 1)
        self.assertGreater(result["usage"]["tokens"], 0)

    def test_clarification_uses_no_retrieval(self):
        result = EvidenceDiscovery(snapshot()).run_plan(
            plan(clarification="조건을 확인해 주세요")
        )
        self.assertEqual(result["answers"][0]["status"], "clarify")
        self.assertEqual(result["usage"]["retrieval_calls"], 0)

    def test_missing_competitor_prevents_global_ranking_claim(self):
        req = plan().requirements[0].model_dump()
        req.update(operator="known", role="verify", value=None)
        result = EvidenceDiscovery(
            snapshot(
                facts=[
                    {
                        "source_id": "sa",
                        "product_id": "a",
                        "facts": {"continuous_communication_hours": 6.0},
                    }
                ]
            )
        ).run_plan(
            plan([req], goals=[{"id": "g", "purpose": "최장 통화", "rank_by": "hours"}])
        )
        self.assertFalse(result["answers"][0]["ranking_complete"])

    def test_missing_conditional_premise_is_blocked_not_inapplicable(self):
        intent = plan(
            [
                plan().requirements[0].model_dump(),
                experience(
                    dependencies=[{"requirement": "hours", "relation": "if_supported"}]
                ),
            ]
        )
        result = EvidenceDiscovery(snapshot(facts=[])).run_plan(intent)
        self.assertEqual(
            result["evidence_state"]["a"]["comfort"]["status"], "UNRESOLVED"
        )
        self.assertFalse(
            any(e["action"]["source"] == "review" for e in result["trace"])
        )

    def test_cannot_truncate_official_sources_to_hide_conflict(self):
        port = snapshot(products=["a"])
        port.facts.append(
            {
                "source_id": "sa2",
                "product_id": "a",
                "facts": {"continuous_communication_hours": 2.0},
            }
        )
        result = EvidenceDiscovery(port).run_plan(
            plan(), budget=Budget(documents_per_action=1)
        )
        self.assertEqual(result["answers"][0]["status"], "insufficient_evidence")
        self.assertEqual(result["trace"][0]["failure"], "retrieval_failure")

    def test_conflict_is_not_resolved_by_more_support(self):
        def judge(prompt):
            p = prompt["inputs"]["passages"][0]
            signs = ["support", "contradict"] if p["source_id"] == "r1" else ["support"]
            return {
                "findings": [
                    {
                        "source_id": p["source_id"],
                        "quote": p["text"],
                        "polarity": sign,
                        "confidence": 0.8,
                        "reason": "fixture",
                    }
                    for sign in signs
                ]
            }

        reviews = [
            {
                "rid": "r1",
                "product": "a",
                "text": "comfortable",
            },
            {"rid": "r2", "product": "a", "text": "comfortable"},
        ]
        result = EvidenceDiscovery(
            snapshot(products=["a"], reviews=reviews), FakeModel(judge)
        ).run_plan(
            plan([experience(role="must")]),
            budget=MODEL_BUDGET.model_copy(update={"documents_per_action": 1}),
        )
        self.assertEqual(
            [e["after"] for e in result["trace"]], ["CONFLICTING", "CONFLICTING"]
        )
        self.assertEqual(result["trace"][1]["action"]["purpose"], "check_conflict")

    def test_failures_consume_bounded_attempts_and_keep_nonnegative_state(self):
        port = snapshot()

        def fail(*args):
            raise TimeoutError("fixture")

        port.retrieve = fail
        result = EvidenceDiscovery(port).run_plan(
            plan([experience(role="must")]), budget=Budget(attempts_per_cell=2)
        )
        self.assertEqual(result["usage"]["retrieval_calls"], 4)
        self.assertTrue(
            all(
                c["comfort"]["status"] == "INSUFFICIENT"
                for c in result["evidence_state"].values()
            )
        )

    def test_too_few_tokens_never_calls_model(self):
        model = FakeModel()
        result = EvidenceDiscovery(snapshot(), model).run_plan(
            plan([experience()]), budget=Budget(llm_calls=2, tokens=1)
        )
        self.assertEqual(model.requests, [])
        self.assertEqual(result["stop_reason"], "model_budget")

    def test_model_usage_cannot_exceed_reservation_silently(self):
        model = FakeModel()
        model.generate = lambda prompt, **kw: ModelReply(
            "{}", len(prompt.encode()) + 1, 1
        )
        result = EvidenceDiscovery(snapshot(products=["a"]), model).run_plan(
            plan([experience(role="must")]), budget=MODEL_BUDGET
        )
        self.assertEqual(result["trace"][0]["failure"], "inference_failure")
        self.assertLessEqual(result["usage"]["tokens"], MODEL_BUDGET.tokens)

    def test_unknown_product_and_unrecognized_mode_rejected(self):
        engine = EvidenceDiscovery(snapshot())
        with self.assertRaisesRegex(ValueError, "Unknown product"):
            engine.run_plan(
                plan(entities=[{"id": "p", "products": ["not-in-catalog"]}])
            )
        with self.assertRaisesRegex(ValueError, "mode"):
            engine.run_plan(plan(), mode="unbounded-agent")

    def test_wrong_context_from_semantic_judge_rejected(self):
        model = FakeModel(
            lambda _: {
                "findings": [
                    {
                        "source_id": "ra",
                        "quote": "comfortable for hours",
                        "polarity": "support",
                        "confidence": 1.0,
                        "reason": "fixture",
                        "context": "office",
                    }
                ]
            }
        )
        result = EvidenceDiscovery(snapshot(products=["a"]), model).run_plan(
            plan([experience(context="running", role="must")]), budget=MODEL_BUDGET
        )
        self.assertEqual(result["trace"][0]["failure"], "inference_failure")
        self.assertEqual(result["answers"][0]["recommendations"], [])

    def test_two_goals_do_not_share_counterevidence_or_scope(self):
        req = plan().requirements[0].model_dump()
        second = {**req, "id": "short", "goal": "g2", "operator": "le", "value": 4.0}
        result = EvidenceDiscovery(snapshot()).run_plan(
            plan(
                [req, second],
                goals=[
                    {"id": "g", "purpose": "긴 통화"},
                    {"id": "g2", "purpose": "다른 용도"},
                ],
            )
        )
        self.assertEqual(result["answers"][0]["recommendations"][0]["product"], "a")
        self.assertEqual(result["answers"][1]["recommendations"][0]["product"], "b")


if __name__ == "__main__":
    unittest.main()
