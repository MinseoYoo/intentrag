import unittest

from experiments.discovery_matrix import BudgetDiscovery, coverage, gold
from tests.support import catalog_root


class MatrixTest(unittest.TestCase):
    def setUp(self):
        self.engine = BudgetDiscovery(catalog_root(self), lambda _: "{}", 6, 2)

    def test_joint_source_cap_and_no_unretrieved_facts(self):
        section = self.engine.section("multipoint", ["multipoint"], [], 2)
        self.assertLessEqual(len(section["facts"]) + len(section["reviews"]), 2)
        self.assertTrue(
            all(f["product_id"] in section["eligible"] for f in section["facts"])
        )

    def test_expansion_updates_eligible_gold(self):
        self.assertEqual(gold({"id": "F01"}, self.engine), {"sony.wf-1000xm5"})
        self.assertEqual(
            gold({"id": "F06"}, self.engine),
            {"sony.wf-ls900n", "sony.wf-c510"},
        )
        self.assertEqual(gold({"id": "F10"}, self.engine), set())

    def test_unretrieved_evidence_is_not_covered(self):
        section = {"facts": [], "reviews": []}
        self.assertFalse(coverage({"id": "F09"}, self.engine, [section]))
        self.assertIsNone(coverage({"id": "F10"}, self.engine, [section]))
