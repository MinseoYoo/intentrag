import json
import unittest
from pathlib import Path
from types import SimpleNamespace

from archive.experiments.multi import evaluate
from archive.experiments.order import measure
from experiments.routes import Engine
from pilot.sony.audit import rows
from pilot.sony.extract import ACCESSORY, extract


class Additional(unittest.TestCase):
    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError, "incomplete"):
            extract(Path("README.md"), Path("README.md"), None, None, True)

    def test_accessory(self):
        self.assertFalse(
            ACCESSORY.search("Sony LinkBuds S Compatible with iPhone and Android")
        )
        self.assertTrue(ACCESSORY.search("Cover compatible with Sony LinkBuds S"))

    def test_contrasts(self):
        cases = rows(Path("archive/pilot/sony/scenarios.jsonl"))
        self.assertEqual(len({q["id"] for q in cases}), 12)
        self.assertEqual(len({q["family"] for q in cases}), 3)

    def test_selector(self):
        data = json.loads(Path("experiments/demo.json").read_text())
        engine = Engine(data["products"])
        for selected, route in [
            ([0, 1], "parallel"),
            ([1, 0], "parallel"),
            ([2], None),
            ([], None),
            ([1, 1], None),
        ]:
            selector = SimpleNamespace(
                select=lambda *_, ids=selected: SimpleNamespace(inds=ids)
            )
            result = evaluate(engine, selector, data["queries"][2])
            self.assertEqual(result["route"], route)
            self.assertEqual(result["success"], int(route == "parallel"))

    def test_order(self):
        data = json.loads(Path("experiments/demo.json").read_text())
        for row in measure(data):
            self.assertEqual(row["orders"], 720)
            self.assertEqual(row["both_ok"], 48)


class Consensus(unittest.TestCase):
    def test_preserve_initial_disagreement(self):
        from tempfile import TemporaryDirectory

        from archive.experiments.pilot_demo import demo
        from archive.pilot.sony.compare import score

        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / "demo"
            demo(dest)
            root = dest / "synthetic"
            gradefile = root / "grader1.jsonl"
            first = rows(gradefile)
            first[0]["screen"] = False
            gradefile.write_text("".join(json.dumps(r) + "\n" for r in first))
            self.assertEqual(score(root)["unresolved"], [0])
            self.assertFalse(score(root)["advance"])
            consensus = root / "consensus.jsonl"
            original = rows(root / "grader2.jsonl")[0]
            consensus.write_text(json.dumps(original))
            with self.assertRaises(ValueError):
                score(root)
            consensus.write_text(json.dumps(dict(original, reason="mock adjudication")))
            report = score(root)
            self.assertEqual(report["initial_agreement"], 23)
            self.assertEqual(report["unresolved"], [])
            self.assertTrue(report["advance"])


class SentenceScope(unittest.TestCase):
    def test_no_cross_sentence_binding(self):
        from archive.pilot.sony.compare import render
        from archive.pilot.sony.tag import tag

        r = {
            "rid": "x",
            "model": "A",
            "text": "I was walking in the wind. At home they couldn't hear me. The tone is a wind chime.",
        }
        tagged = {**r, **tag(r)}
        self.assertTrue(tagged["reaction"])
        self.assertFalse(tagged["wind"])
        self.assertEqual(
            render(
                {"models": ["A"], "conditions": ["wind", "walking"]}, [tagged], True
            )["state"],
            "unknown",
        )

    def test_separate_environments(self):
        from archive.pilot.sony.compare import render
        from archive.pilot.sony.tag import tag

        r = {
            "rid": "y",
            "model": "A",
            "text": "Walking indoors they can hear me well. In the wind they cannot hear me.",
        }
        data = [{**r, **tag(r)}]
        for conditions, expected in [
            (["wind"], "absent"),
            (["walking"], "present"),
            (["wind", "walking"], "unknown"),
        ]:
            self.assertEqual(
                render({"models": ["A"], "conditions": conditions}, data, True)[
                    "state"
                ],
                expected,
            )


class ApiConfiguration(unittest.TestCase):
    def test_shared_config_and_override(self):
        import os
        from tempfile import TemporaryDirectory
        from unittest.mock import patch

        from experiments.llm import ApiModel, settings

        with TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text(
                "LLM_BASE_URL=https://example.org/v1\nLLM_API_KEY=fake-secret\nLLM_MODEL=example\n"
            )
            with patch.dict(os.environ, {"INTENTRAG_ENV_FILE": str(path)}, clear=True):
                self.assertEqual(settings()[0].hostname, "example.org")
                self.assertNotIn("fake-secret", repr(ApiModel()))
                os.environ["LLM_API_KEY"] = "override"
                with self.assertRaises(RuntimeError):
                    settings()
                os.environ["LLM_MODEL"] = "custom"
                self.assertEqual(settings()[0].hostname, "api.openai.com")
                os.environ["LLM_BASE_URL"] = "http://example.org"
                with self.assertRaises(ValueError):
                    settings()
