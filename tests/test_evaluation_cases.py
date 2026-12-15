import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from experiments.evaluation_cases import load_cases, summarize
from experiments.generate_scale_cases import generate
from experiments.revised_comparison import main
from tests.support import catalog_root


class LargeEvaluationTest(unittest.TestCase):
    def test_generator_and_validated_family_counts(self):
        cases = generate()
        self.assertEqual(len(cases), 128)
        self.assertEqual(len({c["family"] for c in cases}), 64)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            path.write_text("\n".join(json.dumps(c) for c in cases))
            self.assertEqual(len(load_cases(path)), 128)

    def test_duplicate_ids_and_unsafe_paths_rejected(self):
        case = generate()[0]
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cases.json"
            path.write_text(json.dumps([case, case]))
            with self.assertRaises(ValueError):
                load_cases(path)
            case["id"] = "../outside"
            path.write_text(json.dumps([case]))
            with self.assertRaises(ValueError):
                load_cases(path)

    def test_partial_results_do_not_turn_transport_failure_into_score(self):
        records = [
            {
                "id": "a",
                "family": "one",
                "group": "duration",
                "revised": {"passed": True},
                "baseline_fresh": {"passed": False},
            },
            {
                "id": "b",
                "family": "two",
                "group": "duration",
                "baseline_fresh": {"passed": True},
            },
        ]
        report = summarize(records, ["revised", "baseline_fresh"], 10)
        self.assertEqual(report["summary"]["revised"]["total"], 1)
        self.assertEqual(report["paired"]["total"], 1)
        self.assertEqual(report["planned"], 10)

    def test_validation_never_constructs_model(self):
        root = catalog_root(self)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            path.write_text(json.dumps(generate()[0]))
            with (
                patch(
                    "sys.argv",
                    [
                        "test",
                        "--cases",
                        str(path),
                        "--validate-only",
                        "--output",
                        str(Path(folder) / "run"),
                    ],
                ),
                patch("experiments.revised_comparison.ApiModel") as model,
                patch("experiments.revised_comparison.ROOT", root),
            ):
                self.assertEqual(main(), 0)
                model.assert_not_called()
