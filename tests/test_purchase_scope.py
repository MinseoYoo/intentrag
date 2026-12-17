import json
import unittest

from intentrag import ProductDiscovery
from tests.support import catalog_root


class PurchaseScopeTest(unittest.TestCase):
    def test_independent_purchases_and_shared_constraints(self):
        root = catalog_root(self)
        for group, expected in [
            ("primary", ["no_match", "no_match"]),
            ("other", ["no_match", "ready"]),
        ]:
            with self.subTest(group=group):
                goals = [
                    {
                        "id": "deep",
                        "purpose": "침수",
                        "requirements": [
                            {
                                "id": "rating",
                                "span": "IPX7",
                                "role": "must",
                                "attribute": "water_resistance",
                                "operator": "eq",
                                "value": "IPX7",
                            }
                        ],
                    },
                    {
                        "id": "light",
                        "purchase_group": group,
                        "purpose": "운동",
                        "requirements": [
                            {
                                "id": "rating",
                                "span": "IPX4",
                                "role": "must",
                                "attribute": "water_resistance",
                                "operator": "eq",
                                "value": "IPX4",
                            }
                        ],
                    },
                ]
                engine = ProductDiscovery(
                    root, lambda _, goals=goals: json.dumps({"goals": goals})
                )
                answers = engine.run("IPX7 IPX4")["answers"]
                self.assertEqual([a["status"] for a in answers], expected)

    def test_case_water_rating_requires_case_source(self):
        from intentrag.revised.catalog import Catalog
        from intentrag.revised.contracts import Criterion

        body = Criterion(
            id="rating",
            span="IPX4",
            role="must",
            attribute="water_resistance",
            operator="eq",
            value="IPX4",
        )
        case = body.model_copy(update={"component": "charging_case"})
        facts = [
            {
                "product_id": "p",
                "source_id": "body",
                "facts": {"water_resistance": "IPX4"},
            }
        ]
        catalog = Catalog(["p"], facts)
        self.assertEqual(catalog.judge(case)["p"]["verdict"], "unknown")
        facts.append(
            {
                "product_id": "p",
                "source_id": "case",
                "component": "charging_case",
                "facts": {"water_resistance": "IPX7"},
            }
        )
        self.assertEqual(catalog.judge(case)["p"]["verdict"], "violated")
        self.assertEqual(catalog.judge(body)["p"]["sources"], ["body"])
        self.assertEqual(
            catalog.judge(case.model_copy(update={"value": "IPX7"}))["p"]["sources"],
            ["case"],
        )

    def test_missing_official_evidence_preserves_required_span(self):
        root = catalog_root(self)
        span = "케이스에서 소리가 나는 기능"
        query = f"IPX4 이어폰 중 {span}을 공식 자료로 확인해줘."
        for role, expected in [("must", "insufficient_evidence"), ("prefer", "ready")]:
            with self.subTest(role=role):
                requirements = [
                    {
                        "id": "ip",
                        "span": "IPX4",
                        "attribute": "water_resistance",
                        "role": "must",
                        "operator": "eq",
                        "value": "IPX4",
                    },
                    {
                        "id": "locate",
                        "span": span,
                        "attribute": "unsupported",
                        "role": role,
                        "operator": "eq",
                        "component": "charging_case",
                    },
                ]
                plan = {
                    "goals": [
                        {"id": "one", "purpose": query, "requirements": requirements}
                    ]
                }
                state = ProductDiscovery(
                    root, lambda _, plan=plan: json.dumps(plan)
                ).run(query)
                answer = state["answers"][0]
                self.assertEqual(answer["status"], expected)
                for judgments in state["sections"][0]["table"].values():
                    self.assertEqual(
                        judgments["locate"], {"verdict": "unknown", "sources": []}
                    )
                if role == "must":
                    self.assertIn(span, answer["explanation"])
                    self.assertFalse(answer["recommendations"])
