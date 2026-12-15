import json
import unittest

from intentrag.revised import RevisedDiscovery
from intentrag.revised.catalog import Catalog
from intentrag.revised.contracts import Criterion
from tests.support import catalog_root


def criterion(**fields):
    return Criterion(
        id="duration",
        span="5시간",
        role="must",
        attribute="continuous_communication_hours",
        operator="ge",
        value=5.0,
        unit="hour",
        **fields,
    )


class RevisedTest(unittest.TestCase):
    def setUp(self):
        self.root = catalog_root(self)

    def engine(self, requirements):
        plan = {
            "goals": [
                {"id": "purchase", "purpose": "통화", "requirements": requirements}
            ]
        }
        return RevisedDiscovery(self.root, lambda _: json.dumps(plan))

    def test_verified_numeric_constraint_selects_eligible_products(self):
        r = criterion().model_dump()
        engine = self.engine([r])
        state = engine.run("5시간 이상 통화할 이어폰")
        self.assertEqual(state["answers"][0]["status"], "ready")
        self.assertEqual(
            {p["product"] for p in state["answers"][0]["recommendations"]},
            {"sony.wf-1000xm4", "sony.wf-c500"},
        )

    def test_no_match_comes_from_exhaustive_attribute_comparison(self):
        r = criterion().model_dump()
        r.update(span="12시간", value=12.0)
        state = self.engine([r]).run("12시간 이상 통화")
        self.assertEqual(state["answers"][0]["status"], "no_match")
        self.assertEqual(state["answers"][0]["recommendations"], [])

    def test_unknown_multipoint_is_not_false(self):
        r = {
            "id": "mp",
            "span": "동시 연결",
            "role": "must",
            "attribute": "multipoint",
            "operator": "eq",
            "value": True,
        }
        state = self.engine([r]).run("두 기기 동시 연결")
        table = state["sections"][0]["table"]
        self.assertEqual(table["sony.wf-c500"]["mp"]["verdict"], "unknown")
        self.assertEqual(
            {p["product"] for p in state["answers"][0]["recommendations"]},
            {"sony.wf-1000xm4", "sony.wf-ls900n"},
        )

    def test_operating_condition_is_not_replaced_with_maximum(self):
        engine = self.engine([])
        result = engine.catalog.judge(criterion(condition="noise_canceling_on"))
        self.assertEqual(result["sony.wf-1000xm4"]["value"], 5.5)
        self.assertEqual(result["sony.wf-c500"]["verdict"], "unknown")

    def test_missing_value_and_conflicting_sources(self):
        facts = [
            {
                "product_id": "p",
                "source_id": "a",
                "facts": {"continuous_communication_hours": {"maximum": 5.0}},
            },
            {
                "product_id": "p",
                "source_id": "b",
                "facts": {"continuous_communication_hours": {"maximum": 6.0}},
            },
        ]
        self.assertEqual(
            Catalog({"p": {}}, facts).judge(criterion())["p"]["verdict"], "unknown"
        )

    def test_maximum_is_unconfirmed_if_another_product_is_unknown(self):
        facts = [
            {
                "product_id": "p",
                "source_id": "a",
                "facts": {"continuous_communication_hours": {"maximum": 5.0}},
            }
        ]
        from intentrag.revised.contracts import Ranking

        order, values, complete = Catalog({"p": {}, "q": {}}, facts).rank(
            ["p", "q"], Ranking(attribute="continuous_communication_hours")
        )
        self.assertEqual(order, ["p", "q"])
        self.assertEqual(values["q"]["status"], "unknown")
        self.assertFalse(complete)

    def test_usage_description_is_not_a_catalogue_mode(self):
        engine = self.engine([])
        for text in (
            "single charge; calls only",
            "한 번 충전",
            "공시 최대 통화 시간 기준",
        ):
            result = engine.catalog.judge(criterion(condition=text))
            self.assertEqual(result["sony.wf-1000xm4"]["value"], 6.0)
        r = criterion(operating_condition="noise_canceling_on")
        self.assertEqual(engine.catalog.judge(r)["sony.wf-1000xm4"]["value"], 5.5)

    def test_multiple_quotations_in_one_source(self):
        requirement = {
            "id": "wind",
            "span": "바람",
            "role": "must",
            "attribute": "experience",
            "operator": "eq",
            "topic": "wind call clarity",
            "search": "wind call",
        }
        plan = {
            "goals": [{"id": "g", "purpose": "통화", "requirements": [requirement]}]
        }
        response = {
            "findings": [
                {
                    "product": "sony.wf-1000xm4",
                    "requirement": "wind",
                    "verdict": "violated",
                    "sources": ["r"],
                    "quotes": ["wind is loud", "calls fail"],
                }
            ]
        }
        engine = RevisedDiscovery(self.root, lambda _: json.dumps(response))
        engine.reviews.rank = lambda _: [
            {
                "rid": "r",
                "product": "sony.wf-1000xm4",
                "text": "wind is loud and calls fail",
            }
        ]
        state = {"query": "바람", "interpretation": plan}
        result = engine.retrieve(state)["sections"][0]
        self.assertEqual(
            result["table"]["sony.wf-1000xm4"]["wind"]["verdict"], "violated"
        )
        self.assertEqual(result["rejected_findings"], [])

    def test_invalid_experience_evidence_remains_unknown(self):
        requirement = {
            "id": "wind",
            "span": "바람",
            "role": "must",
            "attribute": "experience",
            "operator": "eq",
            "topic": "wind call clarity",
            "search": "wind call",
        }
        response = {
            "findings": [
                {
                    "product": "sony.wf-1000xm4",
                    "requirement": "wind",
                    "verdict": "met",
                    "sources": ["r"],
                    "quotes": ["invented clear calls"],
                }
            ]
        }
        engine = RevisedDiscovery(self.root, lambda _: json.dumps(response))
        engine.reviews.rank = lambda _: [
            {
                "rid": "r",
                "product": "sony.wf-1000xm4",
                "text": "wind is loud",
            }
        ]
        state = {
            "query": "바람",
            "interpretation": {
                "goals": [{"id": "g", "purpose": "통화", "requirements": [requirement]}]
            },
        }
        section = engine.retrieve(state)["sections"][0]
        self.assertEqual(
            section["table"]["sony.wf-1000xm4"]["wind"]["verdict"], "unknown"
        )
        self.assertEqual(len(section["rejected_findings"]), 1)

    def clarification_engine(self, role):
        plan = {
            "goals": [
                {
                    "id": "g",
                    "purpose": "두 기기 연결",
                    "requirements": [
                        {
                            "id": "mp",
                            "span": "두 기기 동시 연결",
                            "role": "must",
                            "attribute": "multipoint",
                            "operator": "eq",
                            "value": True,
                        },
                        {
                            "id": "switch",
                            "span": "자동 전환",
                            "role": "prefer",
                            "attribute": "experience",
                            "operator": "eq",
                            "topic": "switching",
                            "search": "switching laptop phone",
                        },
                    ],
                }
            ],
            "clarification": "자동 전환도 원하시나요?",
            "clarification_role": role,
        }

        def complete(prompt):
            title = json.loads(prompt)["output_schema"]["title"]
            return json.dumps(plan if title == "PurchasePlan" else {"findings": []})

        return RevisedDiscovery(self.root, complete)

    def test_preference_question_does_not_block_verified_candidates(self):
        engine = self.clarification_engine("prefer")
        state = engine.run("두 기기 동시 연결이 필수야. 자동 전환은 되면 좋겠어.")
        answer = state["answers"][0]
        self.assertEqual(answer["status"], "ready")
        self.assertEqual(
            {p["product"] for p in answer["recommendations"]},
            {"sony.wf-1000xm4", "sony.wf-ls900n"},
        )
        self.assertEqual(answer["follow_up"], "자동 전환도 원하시나요?")
        self.assertTrue(answer["unverified_preferences"])
        self.assertNotIn(
            "sony.wf-c500", [p["product"] for p in answer["recommendations"]]
        )

    def test_required_question_blocks_unreliable_recommendation(self):
        engine = self.clarification_engine("must")
        state = engine.run("두 기기 동시 연결과 자동 전환이 필요해.")
        self.assertEqual(state["sections"], [])
        self.assertEqual(state["answers"][0]["status"], "clarify")
        self.assertEqual(state["answers"][0]["recommendations"], [])

    def test_legacy_question_keeps_safe_blocking_default(self):
        from intentrag.revised.contracts import PurchasePlan

        plan = PurchasePlan.model_validate(
            {
                "goals": [
                    {
                        "id": "g",
                        "purpose": "통화",
                        "requirements": [criterion().model_dump()],
                    }
                ],
                "clarification": "조건을 확인해 주세요.",
            }
        )
        self.assertEqual(plan.clarification_role, "must")

    def test_public_entry_validates_request(self):
        from intentrag import ProductDiscovery

        engine = ProductDiscovery(self.root, lambda _: "{}")
        with self.assertRaisesRegex(ValueError, "nonempty"):
            engine.run("  ")
        with self.assertRaisesRegex(ValueError, "purchase workflow"):
            engine.run("추천", method="hints")

    def test_published_max_is_value_selection_then_upper_bound(self):
        r = criterion().model_dump()
        r.update(operator="le", value=5.0, selection="published_max")
        engine = self.engine([r])
        state = engine.run("5시간 이하 통화")
        products = {p["product"] for p in state["answers"][0]["recommendations"]}
        self.assertEqual(products, {"sony.wf-c500", "sony.wf-ls900n"})

    def test_rank_only_among_constraint_eligible_products(self):
        plan = {
            "goals": [
                {
                    "id": "g",
                    "purpose": "5시간 이하 중 오래 통화",
                    "requirements": [
                        {**criterion().model_dump(), "operator": "le", "value": 5.0}
                    ],
                    "ranking": {
                        "attribute": "continuous_communication_hours",
                        "direction": "descending",
                    },
                }
            ]
        }
        engine = RevisedDiscovery(self.root, lambda _: json.dumps(plan))
        answer = engine.run("5시간 이하 중 오래 통화")["answers"][0]
        self.assertEqual(answer["recommendations"][0]["product"], "sony.wf-c500")

    def test_maximum_cannot_be_a_threshold_operator(self):
        r = criterion().model_dump()
        r.update(operator="max", value=5.0)
        with self.assertRaises(ValueError):
            Criterion.model_validate(r)
        r.update(operator="le", operating_condition="maximum")
        with self.assertRaises(ValueError):
            Criterion.model_validate(r)
