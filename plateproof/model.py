"""Load an edition and bind review evidence to the files an adaptation depends on."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import stat
from datetime import datetime
from pathlib import Path


def digest(value):
    return hashlib.sha256(value).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}", value):
        raise ValueError(f"Invalid identifier {value!r}")
    return value


def nonempty(value, label):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Expected text for {label}")
    return value


def unique_list(values, label, allow_empty=False):
    if not isinstance(values, list) or (not values and not allow_empty):
        raise ValueError(f"Expected a list for {label}")
    for value in values:
        identifier(value)
    if len(set(values)) != len(values):
        raise ValueError(f"Duplicate identifier in {label}")
    return sorted(values)


def observe_csv(content, probes):
    """Store only cells explicitly selected by the publisher for the review desk."""
    if not probes:
        return {}
    if not isinstance(probes, list) or len(probes) > 32:
        raise ValueError("Expected up to 32 CSV observations")
    facts = {}
    with io.StringIO(content.decode("utf-8-sig"), newline="") as stream:
        reader = csv.DictReader(stream)
        columns = set(reader.fieldnames or [])
        for probe in probes:
            name = nonempty(probe["label"], "observation label")
            if name in facts or not {probe["key"], probe["column"]} <= columns:
                raise ValueError(f"Invalid or duplicate CSV observation {name}")
            facts[name] = None
        for row in reader:
            for probe in probes:
                if row[probe["key"]] != probe["row"]:
                    continue
                label = probe["label"]
                if facts[label] is not None or row[probe["column"]] is None:
                    raise ValueError(f"Ambiguous or incomplete CSV cell for {label}")
                facts[label] = row[probe["column"]]
        if any(value is None for value in facts.values()):
            raise ValueError("Missing observed CSV row")
    return facts


def evidence(asset, assets):
    """Canonical closure. Including the edge lists makes dependency rewiring observable."""
    found = {}
    visiting = set()

    def visit(key):
        if key in visiting:
            raise ValueError(f"Cyclic dependency at {key}")
        if key in found:
            return
        if key not in assets:
            raise ValueError(f"Unknown asset {key}")
        visiting.add(key)
        item = assets[key]
        for parent in item["needs"]:
            visit(parent)
        visiting.remove(key)
        found[key] = {"file": item["file"], "hash": item["hash"], "needs": item["needs"]}
        if item.get("facts"):
            found[key]["facts"] = item["facts"]

    visit(asset)
    return found


def fingerprint(asset, closure):
    return digest(canonical({"schema": 1, "asset": asset, "closure": closure}))


def load_edition(directory):
    root = Path(directory).resolve()
    doc = json.loads((root / "edition.json").read_text(encoding="utf-8"))
    if doc.get("schema") != 1:
        raise ValueError("Expected edition schema 1")
    nonempty(doc["title"], "edition title")
    assets = {}
    for row in doc["assets"]:
        key = identifier(row["id"])
        if key in assets:
            raise ValueError(f"Duplicate asset {key}")
        rel = nonempty(row["file"], "file")
        path = root / rel
        if Path(rel).is_absolute() or ".." in Path(rel).parts or not path.resolve().is_relative_to(root):
            raise ValueError(f"File outside edition: {rel}")
        if not stat.S_ISREG(path.stat().st_mode):
            raise ValueError(f"Expected a regular file: {rel}")
        facts = {}
        if row.get("observe"):
            content = path.read_bytes()
            file_hash = digest(content)
            facts = observe_csv(content, row["observe"])
        else:
            with path.open("rb") as stream:
                file_hash = hashlib.file_digest(stream, "sha256").hexdigest()
        assets[key] = {"name": nonempty(row["name"], "asset name"), "file": rel,
                       "hash": file_hash, "facts": facts,
                       "needs": unique_list(row["needs"], key, allow_empty=True)}
    for key in assets:
        evidence(key, assets)
    seen = set()
    for q in doc["questions"]:
        qid = identifier(q["id"])
        if qid in seen or not q["profiles"]:
            raise ValueError(f"Duplicate or empty question {qid}")
        seen.add(qid)
        nonempty(q["title"], qid)
        for profile, choices in q["profiles"].items():
            nonempty(profile, "profile")
            if not isinstance(choices, list) or not choices:
                raise ValueError(f"No access options for {qid} / {profile}")
            for bundle in choices:
                keys = unique_list(bundle, "access option")
                if not set(keys) <= assets.keys():
                    raise ValueError(f"Unknown asset in {qid} / {profile}")
    if not seen:
        raise ValueError("An edition needs at least one question")
    return doc, assets


def make_receipt(asset, assets, reviewer, when):
    closure = evidence(asset, assets)
    nonempty(reviewer, "reviewer")
    stamp = datetime.fromisoformat(when.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Receipt time must have a timezone")
    return {"schema": 1, "asset": asset, "reviewer": reviewer, "at": when,
            "closure": closure, "fingerprint": fingerprint(asset, closure)}


def read_receipts(directory, assets):
    if directory is None:
        return []
    folder = Path(directory)
    if not folder.is_dir():
        raise ValueError(f"Missing receipt directory {folder}")
    rows = []
    for path in sorted(folder.glob("*.json")):
        if path.is_symlink() or not path.is_file():
            raise ValueError(f"Unsafe receipt path {path.name}")
        row = json.loads(path.read_text(encoding="utf-8"))
        asset = identifier(row["asset"])
        if row["schema"] != 1 or row["fingerprint"] != fingerprint(asset, row["closure"]):
            raise ValueError(f"Invalid receipt fingerprint in {path.name}")
        nonempty(row["reviewer"], "reviewer")
        stamp = datetime.fromisoformat(row["at"].replace("Z", "+00:00"))
        if stamp.tzinfo is None:
            raise ValueError(f"Missing timezone in {path.name}")
        if asset in assets:
            rows.append(row)
    return rows
