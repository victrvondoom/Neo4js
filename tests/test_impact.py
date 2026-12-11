import json
import shutil
import tempfile
import unittest
from pathlib import Path

from plateproof.audit import audit, compare_reports, impact
from plateproof.store import build

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "data/baseline.rl"


class EditionComparison(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.edition = Path(temp.name) / "edition"
        self.store = Path(temp.name) / "after.rl"
        shutil.copytree(ROOT / "examples/geometry", self.edition)
        shutil.copyfile(ROOT / "examples/history/measurements.csv", self.edition / "assets/measurements.csv")
        self.manifest = self.edition / "edition.json"

    def save(self):
        build(self.edition, ROOT / "data/example-receipts", self.store)

    def test_reviewed_fallback_loss_and_gain_while_all_pairs_stay_ready(self):
        (self.edition / "assets/spoken.txt").write_text("A revised spoken description.", encoding="utf-8")
        self.save()
        result = impact(BASELINE, self.store)
        self.assertEqual(result["before"], result["after"])
        self.assertEqual(result["after"], {"ready": 6, "total": 6})
        self.assertEqual(result["changes"], [])
        self.assertEqual(result["plan"]["size"], 0)
        self.assertEqual(result["route_changes"], [
            {"question": question, "profile": "Screen reader", "before": "ready", "after": "ready",
             "lost": [["spoken"]], "gained": [], "retained": [[fallback]]}
            for question, fallback in (("Q1", "area-note"), ("Q2", "side-note"))
        ])
        reverse = impact(self.store, BASELINE)
        for loss, gain in zip(result["route_changes"], reverse["route_changes"], strict=True):
            self.assertEqual(gain, {**loss, "lost": [], "gained": loss["lost"]})

    def test_profile_replaced_by_new_blocked_profile(self):
        doc = json.loads(self.manifest.read_text(encoding="utf-8"))
        profiles = doc["questions"][2]["profiles"]
        del profiles["Tactile diagram"]
        # The measurements are only a source in this edition; no review receipt exists.
        profiles["Read aloud"] = [["measurements"]]
        self.manifest.write_text(json.dumps(doc), encoding="utf-8")
        self.save()
        result = impact(BASELINE, self.store)
        changes = [
            {"question": "Q3", "profile": "Read aloud", "before": "absent", "after": "blocked"},
            {"question": "Q3", "profile": "Tactile diagram", "before": "ready", "after": "absent"},
        ]
        self.assertEqual(result["changes"], changes)
        self.assertEqual(result["route_changes"], [
            {**changes[0], "lost": [], "gained": [], "retained": []},
            {**changes[1], "lost": [["dots"]], "gained": [], "retained": []},
        ])

    def test_option_order_and_repeated_equivalent_options_are_immaterial(self):
        doc = json.loads(self.manifest.read_text(encoding="utf-8"))
        profiles = doc["questions"][0]["profiles"]
        profiles["Screen reader"].reverse()
        profiles["Tactile diagram"][0].reverse()
        profiles["Tactile diagram"].append(["key", "plate"])
        self.manifest.write_text(json.dumps(doc), encoding="utf-8")
        self.save()
        self.assertEqual(impact(BASELINE, self.store)["route_changes"], [])

    def test_hypothetical_review_cannot_be_used_in_a_saved_comparison(self):
        saved = audit(ROOT / "data/revised.rl")
        preview = audit(ROOT / "data/revised.rl", ["spoken"])
        for before, after in ((saved, preview), (preview, saved)):
            with self.assertRaisesRegex(ValueError, "preview"):
                compare_reports(before, after)
