import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from experiments.comparison_report import (
    create_packet,
    paired_outcomes,
    reviewed_scores,
)


class ComparisonReportTest(unittest.TestCase):
    def test_exact_pair_diff(self):
        result = paired_outcomes(
            [(True, True), (False, True), (True, False), (False, True)]
        )
        self.assertEqual(result["revised_wins"], 2)
        self.assertEqual(result["baseline_wins"], 1)
        self.assertEqual(result["difference_pp"], 25)

    def test_blind_packet_hides_arm_names_and_preserves_mapping(self):
        row = {
            "id": "a",
            "query": "通話",
            "baseline_fresh": {"passed": False, "state": {"answers": []}},
            "revised": {"passed": True, "state": {"answers": []}},
        }
        with TemporaryDirectory() as folder:
            path = Path(folder) / "packet"
            create_packet({"records": [row]}, path)
            text = (path / "blind.jsonl").read_text()
            self.assertNotIn("baseline_fresh", text)
            self.assertNotIn('"revised"', text)
            private = json.loads((path / "private-map.json").read_text())
            self.assertEqual(len(private), 2)
            with (path / "review.csv").open() as f:
                self.assertEqual(len(list(csv.DictReader(f))), 2)

    def test_missing_disagreement_and_invalid_na(self):
        mapping = {
            "a": {"recommendation_present": True},
            "b": {"recommendation_present": False},
        }
        with TemporaryDirectory() as folder:
            paths = []
            for name, purpose in [("one", "pass"), ("two", "fail")]:
                path = Path(folder) / (name + ".csv")
                path.write_text(
                    "review_id,reviewer,purpose_met,claims_supported,attribution_correct,uncertainty_appropriate\n"
                    f"a,{name},{purpose},pass,pass,pass\n"
                )
                paths.append(path)
            scores = reviewed_scores(paths, mapping)
            self.assertEqual(scores["a"]["status"], "disagreement")
            self.assertEqual(scores["b"]["status"], "pending")
            paths[0].write_text(
                "review_id,reviewer,purpose_met,claims_supported,attribution_correct,uncertainty_appropriate\n"
                "a,one,pass,na,na,pass\n"
            )
            with self.assertRaises(ValueError):
                reviewed_scores([paths[0]], mapping)
