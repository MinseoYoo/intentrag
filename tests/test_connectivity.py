import unittest

from intentrag.revised.catalog import Catalog
from intentrag.revised.contracts import Criterion


class ConnectivityTest(unittest.TestCase):
    def setUp(self):
        self.catalog = Catalog(
            ["known", "flag"],
            [
                {
                    "product_id": "known",
                    "source_id": "spec",
                    "facts": {
                        "simultaneous_devices": 2,
                        "bluetooth_version": "5.10",
                        "bluetooth_profiles": ["A2DP", "HSP"],
                    },
                },
                {
                    "product_id": "flag",
                    "source_id": "support",
                    "facts": {"multipoint": True},
                },
            ],
        )

    def judge(self, attr, op, value):
        return self.catalog.judge(
            Criterion(
                id="c",
                span="조건",
                role="must",
                attribute=attr,
                operator=op,
                value=value,
            )
        )

    def test_multipoint_does_not_prove_capacity(self):
        rows = self.judge("simultaneous_devices", "ge", 3)
        self.assertEqual(rows["known"]["verdict"], "violated")
        self.assertEqual(rows["flag"]["verdict"], "unknown")
        self.assertFalse(rows["flag"]["sources"])

    def test_dotted_version_and_named_profile(self):
        self.assertEqual(
            self.judge("bluetooth_version", "ge", "5.9")["known"]["verdict"], "met"
        )
        self.assertEqual(
            self.judge("bluetooth_version", "eq", "5.1")["known"]["verdict"], "violated"
        )
        rows = self.judge("bluetooth_profiles", "eq", "a2dp")
        self.assertEqual(rows["known"]["verdict"], "met")
        self.assertEqual(rows["known"]["sources"], ["spec"])
        self.assertEqual(rows["flag"]["verdict"], "unknown")
