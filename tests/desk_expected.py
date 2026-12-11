"""Write the Python decisions that the browser review desk must reproduce exactly.

Usage: python tests/desk_expected.py OUTPUT.json
"""
import json
import random
import shutil
import sys
import tempfile
from itertools import permutations
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from plateproof.audit import audit, compare_reports, minimum_reviews  # noqa: E402
from plateproof.model import load_edition, make_receipt  # noqa: E402
from plateproof.store import build, export_graph, read  # noqa: E402

EDITIONS = ("baseline", "revised")


def outcome(store, **options):
    try:
        return {"report": audit(store, options.pop("assume", ()), **options)}
    except ValueError as exc:
        return {"error": str(exc)}


def rereviewed(folder):
    """The revised workbook after new reviews, with receipt times that a naive port would misorder."""
    edition, receipts = folder / "edition", folder / "receipts"
    shutil.copytree(ROOT / "examples/geometry", edition)
    shutil.copytree(ROOT / "data/example-receipts", receipts)
    _, current = load_edition(edition)
    shutil.copyfile(ROOT / "examples/history/measurements.csv", edition / "assets/measurements.csv")
    _, earlier = load_edition(edition)
    shutil.copyfile(ROOT / "examples/geometry/assets/measurements.csv", edition / "assets/measurements.csv")
    receipts_to_add = [
        # Equal times: the larger fingerprint is the latest receipt.
        ("plate", current, "Reviewer A", "2026-12-09T09:00:00Z"),
        ("plate", earlier, "Reviewer B", "2026-12-09T09:00:00+00:00"),
        # 09:30 at +05:30 is earlier than 08:00 UTC, so the stale receipt is latest.
        ("spoken", current, "Reviewer C", "2026-12-09T09:30:00.250000+05:30"),
        ("spoken", earlier, "Reviewer D", "2026-12-09T08:00:00Z"),
        # Microseconds decide which receipt is latest.
        ("area-note", earlier, "Reviewer E", "2026-12-09T10:00:00.000002Z"),
        ("area-note", current, "Reviewer F", "2026-12-09T10:00:00.000001Z"),
    ]
    # Seconds decide. If they were ignored, the tie-break by fingerprint would choose the other receipt.
    current_wins_tie = (make_receipt("side-note", current, "-", "2026-12-10T15:00:00Z")["fingerprint"]
                        > make_receipt("side-note", earlier, "-", "2026-12-10T15:00:00Z")["fingerprint"])
    later, sooner = (earlier, current) if current_wins_tie else (current, earlier)
    receipts_to_add += [("side-note", sooner, "Reviewer G", "2026-12-10T12:00:00-03:00"),
                        ("side-note", later, "Reviewer H", "2026-12-10T15:00:05Z")]
    for i, (asset, assets, reviewer, when) in enumerate(receipts_to_add):
        (receipts / f"renewal-{i}.json").write_text(json.dumps(make_receipt(asset, assets, reviewer, when)))
    store = folder / "rereviewed.rl"
    build(edition, receipts, store)
    return store


def planner_cases():
    rng = random.Random(9137)
    cases = [[{"state": "blocked", "missing": [[f"asset-{i}"]]} for i in range(17)], [],
             [{"state": "blocked", "missing": [["shared", "a"], ["shared", "a", "extra"], ["shared", "b"]]},
              {"state": "blocked", "missing": [["shared"]]}, {"state": "ready", "missing": [[], ["x"]]}]]
    for _ in range(300):
        units = list("abcdefgh")
        cases.append([{"state": "blocked",
                       "missing": [rng.sample(units, rng.randint(1, 4)) for __ in range(rng.randint(1, 4))]}
                      for ___ in range(rng.randint(1, 7))])
    return [{"needs": needs, "expected": minimum_reviews(needs)} for needs in cases]


def scenarios(folder):
    stores = {name: ROOT / "data" / f"{name}.rl" for name in EDITIONS}
    stores["rereviewed"] = rereviewed(folder)
    cases = []
    for edition, store in stores.items():
        assets = sorted(read(store)[1])
        saved = audit(store)
        pending = sorted(key for key, unit in saved["units"].items() if unit["state"] != "current")
        options = [{}, {"include_sources": True}, {"assume": pending}, {"assume": ["no-such-unit"]},
                   {"source": "no-such-asset"}, {"second": assets[0]}, {"source": assets[0], "second": assets[0]},
                   {"source": assets[0], "assume": pending[:1]}]
        options += [{"assume": [key]} for key in pending]
        options += [{"source": key} for key in assets]
        options += [{"source": a, "second": b} for a, b in permutations(assets, 2)]
        for option in options:
            if "assume" in option and not option["assume"]:
                continue
            cases.append({"edition": edition, "options": option, "expected": outcome(store, **dict(option))})
    comparisons = [{"before": a, "after": b, "expected": compare_reports(audit(stores[a]), audit(stores[b]))}
                   for a, b in permutations(stores, 2)]
    return {"scenarios": cases, "comparisons": comparisons, "planner": planner_cases(),
            "extra_editions": {"rereviewed": export_graph(stores["rereviewed"])}}


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        result = scenarios(Path(tmp))
    Path(sys.argv[1]).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
