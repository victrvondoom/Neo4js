import json
import random
import shutil
import tempfile
import unittest
from itertools import combinations, product
from pathlib import Path

from plateproof.__main__ import reproduce
from plateproof.audit import audit, minimum_reviews
from plateproof.model import load_edition, make_receipt
from plateproof.store import build

ROOT = Path(__file__).resolve().parents[1]


class Editions(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.edition = self.base / "edition"
        shutil.copytree(ROOT / "examples/geometry", self.edition)
        self.receipts = self.base / "reviews"
        shutil.copytree(ROOT / "data/example-receipts", self.receipts)
        self.store = self.base / "snapshot.rl"

    def generate(self):
        build(self.edition, self.receipts, self.store)
        return audit(self.store)

    def manifest(self, edit):
        doc = self.edition / "edition.json"
        data = json.loads(doc.read_text())
        edit(data)
        doc.write_text(json.dumps(data))

    def test_rehearsals_match_independently_rebuilt_editions(self):
        # Exercise every asset, profile, alternative and edition through real Relate files.
        original = self.edition / "assets/measurements.csv"
        for snapshot in ("revised", "baseline"):
            if snapshot == "baseline":
                shutil.copyfile(ROOT / "examples/history/measurements.csv", original)
            saved = ROOT / "data" / (snapshot + ".rl")
            before = saved.read_bytes()
            _, assets = load_edition(self.edition)
            edits = [(key,) for key in assets] + list(combinations(assets, 2))
            for selection in edits:
                with self.subTest(snapshot=snapshot, selection=selection):
                    second = selection[1] if len(selection) == 2 else None
                    forecast = audit(saved, source=selection[0], second=second)["rehearsal"]
                    files = [self.edition / assets[key]["file"] for key in selection]
                    originals = {path: path.read_bytes() for path in files}
                    try:
                        for path, content in originals.items():
                            path.write_bytes(content + b"\n")
                        actual = self.generate()
                    finally:
                        for path, content in originals.items():
                            path.write_bytes(content)
                    expected = {(n["question"], n["profile"]):
                                [o for o, missing in zip(n["options"], n["missing"]) if not missing]
                                for n in actual["needs"]}
                    self.assertEqual({(n["question"], n["profile"]): n["surviving"]
                                      for n in forecast["pairs"]}, expected)
                    self.assertEqual(forecast["ready_after"], actual["ready"])
                    self.assertEqual(forecast["plan_after"], actual["plan"])
            self.assertEqual(before, saved.read_bytes())

    def test_rehearsal_distinguishes_fallback_from_access_loss(self):
        saved = ROOT / "data/baseline.rl"
        spoken = audit(saved, source="spoken")["rehearsal"]
        self.assertEqual((spoken["ready_after"], spoken["fallback_available"]), (6, 2))
        source = audit(saved, source="measurements")["rehearsal"]
        self.assertEqual((source["ready_after"], source["newly_blocked"]), (2, 4))
        self.assertEqual(source["paths"]["plate"], ["plate", "diagram", "measurements"])
        revised = audit(ROOT / "data/revised.rl", source="measurements")["rehearsal"]
        self.assertEqual(sum(p["outcome"] == "already_blocked" for p in revised["pairs"]), 4)
        with self.assertRaisesRegex(ValueError, "Unknown source"):
            audit(saved, source="absent")
        with self.assertRaisesRegex(ValueError, "one|per request"):
            audit(saved, ["spoken"], source="measurements")

    def test_two_individually_safe_edits_remove_last_option_together(self):
        store = ROOT / "data/baseline.rl"
        together = audit(store, source="spoken", second="area-note")["rehearsal"]
        for key in together["sources"]:
            self.assertEqual(audit(store, source=key)["rehearsal"]["newly_blocked"], 0)
        self.assertEqual(together["ready_after"], 5)
        self.assertEqual([(p["question"], p["profile"]) for p in together["pairs"] if p["combined_only"]],
                         [("Q1", "Screen reader")])
        self.assertEqual(together["plan_after"]["choices"], [["area-note"], ["spoken"]])
        with self.assertRaisesRegex(ValueError, "different"):
            audit(store, source="spoken", second="spoken")
        with self.assertRaisesRegex(ValueError, "first source"):
            audit(store, second="spoken")

    def test_reproduce_and_reopen(self):
        reproduce(self.base)
        baseline = audit(self.base / "baseline.rl")
        revised = audit(self.base / "revised.rl")
        self.assertEqual((baseline["ready"], revised["ready"], revised["total"]), (6, 2, 6))
        self.assertEqual(revised, audit(ROOT / "data/revised.rl"))
        self.assertEqual(revised["plan"]["choices"], [["plate", "spoken"]])
        self.assertEqual(revised["units"]["plate"]["changes"][0]["path"], ["plate", "diagram", "measurements"])
        self.assertEqual(revised["units"]["key"]["state"], "current")
        self.assertEqual(revised["units"]["plate"]["changes"][0]["facts"],
                         [{"label": "Base length (cm)", "before": "8", "after": "12"}])

    def test_preview_read_only_and_scoped(self):
        self.generate()
        before = self.store.read_bytes()
        self.assertEqual(audit(self.store, ["plate"])["ready"], 4)
        self.assertEqual(audit(self.store, ["plate", "spoken"])["ready"], 6)
        self.assertEqual(audit(self.store)["ready"], 2)
        self.assertEqual(self.store.read_bytes(), before)
        with self.assertRaises(ValueError):
            audit(self.store, ["no-such-unit"])

    def test_real_repair_and_new_receipt(self):
        original = self.generate()
        (self.edition / "assets/spoken.txt").write_text("Base twelve centimetres; perpendicular height six.")
        _, assets = load_edition(self.edition)
        proof = make_receipt("spoken", assets, "Test fixture", "2026-12-08T11:00:00Z")
        (self.receipts / "new.json").write_text(json.dumps(proof))
        result = self.generate()
        self.assertEqual(result["ready"], 4)
        self.assertNotEqual(result["units"]["spoken"]["fingerprint"], original["units"]["spoken"]["fingerprint"])
        self.assertEqual(result["plan"]["choices"], [["plate"]])

    def test_dependency_rewiring_counts_even_if_files_are_identical(self):
        rows = lambda doc: next(a for a in doc["assets"] if a["id"] == "spoken")
        self.manifest(lambda doc: rows(doc).update(needs=["measurements"]))
        changes = self.generate()["units"]["spoken"]["changes"]
        self.assertIn(["spoken", "diagram"], [row["path"] for row in changes])
        self.assertIn(["spoken"], [row["path"] for row in changes])

    def test_broken_build_preserves_existing_store(self):
        self.generate()
        original = self.store.read_bytes()
        self.manifest(lambda doc: doc["assets"][0].update(needs=["plate"]))
        with self.assertRaisesRegex(ValueError, "Cyclic"):
            self.generate()
        self.assertEqual(self.store.read_bytes(), original)

    def test_no_receipts_means_unknown(self):
        build(self.edition, None, self.store)
        result = audit(self.store)
        self.assertEqual(result["ready"], 0)
        self.assertEqual({r["state"] for r in result["units"].values()}, {"unreviewed"})

    def test_reject_bad_receipt(self):
        file = self.receipts / "plate.json"
        doc = json.loads(file.read_text()); doc["closure"]["plate"]["hash"] = "0" * 64
        file.write_text(json.dumps(doc))
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            self.generate()

    def test_reject_unknown_asset_and_escape(self):
        self.manifest(lambda doc: doc["questions"][0]["profiles"].update(new=[["undefined"]]))
        with self.assertRaisesRegex(ValueError, "Unknown asset"):
            self.generate()
        self.manifest(lambda doc: doc["assets"][0].update(file="../outside.txt"))
        with self.assertRaisesRegex(ValueError, "outside edition"):
            self.generate()


class Planner(unittest.TestCase):
    def test_mandatory_unit_and_dominated_bundle(self):
        needs = [{"state": "blocked", "missing": [["shared", "a"], ["shared", "a", "extra"],
                                                   ["shared", "b"]]},
                 {"state": "blocked", "missing": [["shared"]]}]
        result = minimum_reviews(needs)
        self.assertEqual(result["choices"], [["a", "shared"], ["b", "shared"]])
        self.assertEqual(result["count"], 2)

    def test_independent_oracle(self):
        rng = random.Random(4792)
        for _ in range(250):
            units = list("abcde")
            needs = []
            for __ in range(rng.randint(1, 6)):
                groups = [rng.sample(units, rng.randint(1, 3)) for ___ in range(rng.randint(1, 3))]
                needs.append({"state": "blocked", "missing": groups})
            # Independent oracle enumerates one accepted route per need, then unions the work.
            unions = {frozenset().union(*choice) for choice in product(*(row["missing"] for row in needs))}
            size = min(map(len, unions))
            result = minimum_reviews(needs)
            self.assertEqual((result["size"], result["count"]), (size, sum(len(u) == size for u in unions)))
            for plan in result["choices"]:
                self.assertIn(frozenset(plan), unions)

    def test_search_bound_and_empty(self):
        needs = [{"state": "blocked", "missing": [[f"asset-{i}"]]} for i in range(17)]
        self.assertFalse(minimum_reviews(needs)["exact"])
        self.assertEqual(minimum_reviews([])["choices"], [[]])
