"""Command-line entry points for building, inspecting and previewing editions."""
import argparse
import json
import os
import shutil
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path

import relate

from .audit import audit, impact
from .handoff import handoff, write_handoff
from .model import load_edition, make_receipt
from .store import build, graph_document, write_graph

ROOT = Path(__file__).resolve().parents[1]
DEFAULT = ROOT / "data" / "revised.rl"


def output_json(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def reproduce(output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        edition = Path(tmp) / "edition"
        shutil.copytree(ROOT / "examples/geometry", edition)
        receipts = Path(tmp) / "receipts"
        receipts.mkdir()
        source = edition / "assets/measurements.csv"
        shutil.copyfile(ROOT / "examples/history/measurements.csv", source)
        doc, assets = load_edition(edition)
        units = {key for q in doc["questions"] for opts in q["profiles"].values()
                 for bundle in opts for key in bundle}
        for key in sorted(units):
            row = make_receipt(key, assets, "Demonstration fixture", "2026-12-01T10:00:00+00:00")
            (receipts / (key + ".json")).write_text(output_json(row), encoding="utf-8")
        build(edition, receipts, output / "baseline.rl")
        build(ROOT / "examples/geometry", receipts, output / "revised.rl")
        # Store fixtures separately so a new edition can reuse or replace individual receipts.
        target = output / "example-receipts"
        target.mkdir(exist_ok=True)
        for file in sorted(receipts.glob("*.json")):
            shutil.copyfile(file, target / file.name)


def render(report):
    lines = [report["title"], f'{report["ready"]}/{report["total"]} question/profile pairs ready.']
    for n in report["needs"]:
        lines.append(f'{n["question"]} | {n["profile"]} | {n["state"]} | {n["title"]}')
    plan = report["plan"]
    if not plan["exact"]:
        lines.append(f'Exact plan unavailable above {plan["limit"]} pending units.')
    elif plan["size"]:
        lines.append(f'Minimum distinct reviews: {plan["size"]} (' + ', '.join(plan["choices"][0]) + ')')
    for key, unit in report["units"].items():
        for change in unit["changes"]:
            lines.append(f'{key}: ' + ' -> '.join(change["path"]))
            for fact in change["facts"]:
                lines.append(f'  {fact["label"]}: {fact["before"]} -> {fact["after"]}')
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m plateproof", description="Accessible edition review evidence")
    subs = parser.add_subparsers(dest="command", required=True)
    a = subs.add_parser("audit", help="Read a saved Relate store")
    a.add_argument("store", type=Path, nargs="?", default=DEFAULT)
    a.add_argument("--json", action="store_true")
    a.add_argument("--assume", action="append", default=[], metavar="ASSET", help="Preview a hypothetical review")
    i = subs.add_parser("impact", help="Compare readiness across two saved editions")
    i.add_argument("before", type=Path)
    i.add_argument("after", type=Path)
    h = subs.add_parser("handoff", help="Export or verify an offline editorial handoff")
    h.add_argument("store", type=Path, nargs="?", default=DEFAULT)
    h.add_argument("--baseline", type=Path, help="Include reviewed route changes since this earlier snapshot")
    dest = h.add_mutually_exclusive_group()
    dest.add_argument("--out", type=Path, help="Write an HTML file (default: stdout)")
    dest.add_argument("--check", type=Path, help="Compare an existing handoff with the selected saved editions")
    x = subs.add_parser("export", help="Copy a saved store into the browser review desk format")
    x.add_argument("store", type=Path, nargs="?", default=DEFAULT)
    target = x.add_mutually_exclusive_group()
    target.add_argument("--out", type=Path, help="Write the graph document (default: stdout)")
    target.add_argument("--check", type=Path, help="Compare an existing graph document with the store")
    rehearsal = subs.add_parser("rehearse", help="Predict access after one asset changes")
    rehearsal.add_argument("store", type=Path)
    rehearsal.add_argument("source", help="Asset ID from the edition manifest")
    rehearsal.add_argument("second", nargs="?", help="Optional second asset edited in the same revision")
    b = subs.add_parser("build", help="Import an edition and receipts into a new snapshot")
    b.add_argument("edition", type=Path)
    b.add_argument("--receipts", type=Path)
    b.add_argument("--out", type=Path, required=True)
    v = subs.add_parser("review", help="Record a completed editorial review of a unit and its sources")
    v.add_argument("edition", type=Path)
    v.add_argument("asset")
    v.add_argument("--by", required=True, help="Public reviewer name or agreed pseudonym")
    v.add_argument("--receipts", required=True, type=Path)
    v.add_argument("--confirm-reviewed", action="store_true", required=True)
    s = subs.add_parser("serve", help="Open the local review desk")
    s.add_argument("--store", type=Path, default=DEFAULT)
    s.add_argument("--baseline", type=Path, help="Optional earlier snapshot to compare")
    s.add_argument("--port", type=int, default=8765)
    r = subs.add_parser("reproduce", help="Rebuild the original and revised teaching fixture")
    r.add_argument("--out", required=True, type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "audit":
            report = audit(args.store, args.assume)
            print(output_json(report) if args.json else render(report))
        elif args.command == "impact":
            print(output_json(impact(args.before, args.after)))
        elif args.command == "handoff":
            document = handoff(args.store, args.baseline).encode("utf-8")
            if args.check is not None:
                if args.check.read_bytes() != document:
                    parser.exit(1, "Handoff differs from the report generated from these snapshots.\n")
                print("Handoff matches the report generated from these snapshots.")
            elif args.out is not None:
                inputs = {path.resolve() for path in (args.store, args.baseline) if path is not None}
                if args.out.resolve() in inputs:
                    raise ValueError("Choose an output file separate from the edition snapshots")
                write_handoff(args.out, document)
                print(args.out)
            else:
                sys.stdout.buffer.write(document)
        elif args.command == "export":
            document = graph_document(args.store)
            if args.check is not None:
                if args.check.read_text(encoding="utf-8") != document:
                    parser.exit(1, f"{args.check} differs from the graph in {args.store}.\n")
                print(f"{args.check} matches the graph in {args.store}.")
            elif args.out is not None:
                if args.out.resolve() == args.store.resolve():
                    raise ValueError("Choose an output file separate from the edition snapshot")
                write_graph(args.out, document)
                print(args.out)
            else:
                sys.stdout.write(document)
        elif args.command == "rehearse":
            print(output_json(audit(args.store, source=args.source, second=args.second)["rehearsal"]))
        elif args.command == "build":
            build(args.edition, args.receipts, args.out)
            print(args.out)
        elif args.command == "review":
            _, assets = load_edition(args.edition)
            row = make_receipt(args.asset, assets, args.by, datetime.now(timezone.utc).isoformat())
            args.receipts.mkdir(parents=True, exist_ok=True)
            name = args.receipts / (args.asset + "-" + uuid.uuid4().hex + ".json")
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.receipts, delete=False) as f:
                f.write(output_json(row))
            os.replace(f.name, name)
            print(name)
        elif args.command == "reproduce":
            reproduce(args.out)
            print(f"Built baseline.rl, revised.rl and example-receipts in {args.out}")
        else:
            from .web import serve
            baseline = args.baseline or (ROOT / "data/baseline.rl" if args.store == DEFAULT else None)
            serve(args.store, baseline, args.port)
    except (OSError, ValueError, KeyError, TypeError, relate.Error) as exc:
        parser.exit(2, f"plateproof: {exc}\n")


if __name__ == "__main__":
    main()
