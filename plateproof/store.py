"""Build a standalone Relate graph, then read audit inputs through Cypher."""
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory

import relate

from .model import canonical, load_edition, read_receipts


ACCESS_QUERY = """
MATCH (q:Question)-[:REQUIRES]->(n:Need)-[:ACCEPTS]->(o:Option)-[:USES]->(a:Asset)
RETURN q.id AS question, q.title AS title, n.profile AS profile, o.id AS option, a.id AS asset
ORDER BY question, profile, option, asset
"""
DEPENDENCY_QUERY = """
MATCH (a:Asset)-[:DERIVED_FROM]->(up:Asset)
RETURN a.id AS asset, up.id AS upstream ORDER BY asset, upstream
"""
REVIEW_QUERY = """
MATCH (r:Review)-[:CHECKED]->(a:Asset)
RETURN a.id AS asset, r.reviewer AS reviewer, r.at AS at,
       r.fingerprint AS fingerprint, r.closure AS closure
"""


def build(directory, receipts, output):
    doc, assets = load_edition(directory)
    reviews = read_receipts(receipts, assets)
    out = Path(output)
    if out.suffix != ".rl":
        raise ValueError("Output must be a single-file .rl store")
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / "graph.rl"
        with relate.connect(str(stage)) as db:
            run = db.execute
            run("CREATE (:Edition {title:$title, schema:1})", {"title": doc["title"]})
            for key, row in assets.items():
                run("CREATE (:Asset {id:$id, name:$name, file:$file, hash:$hash, facts:$facts})",
                    {"id": key, "facts": canonical(row["facts"]).decode(), **{k: row[k] for k in ("name", "file", "hash")}})
            for key, row in assets.items():
                for parent in row["needs"]:
                    run("MATCH (a:Asset {id:$id}), (b:Asset {id:$parent}) "
                        "CREATE (a)-[:DERIVED_FROM]->(b)", {"id": key, "parent": parent})
            for q in doc["questions"]:
                run("MATCH (e:Edition) CREATE (e)-[:INCLUDES]->(:Question {id:$id, title:$title})",
                    {"id": q["id"], "title": q["title"]})
                for i, (profile, options) in enumerate(q["profiles"].items()):
                    need = f"{q['id']}/{i}"
                    run("MATCH (q:Question {id:$qid}) CREATE (q)-[:REQUIRES]->"
                        "(:Need {id:$id, profile:$profile})", {"qid": q["id"], "id": need, "profile": profile})
                    for j, option in enumerate(options):
                        oid = f"{need}/{j}"
                        run("MATCH (n:Need {id:$need}) CREATE (n)-[:ACCEPTS]->(:Option {id:$id})",
                            {"need": need, "id": oid})
                        for key in option:
                            run("MATCH (o:Option {id:$option}), (a:Asset {id:$id}) "
                                "CREATE (o)-[:USES]->(a)", {"option": oid, "id": key})
            for row in reviews:
                run("MATCH (a:Asset {id:$asset}) CREATE (:Review {reviewer:$reviewer, at:$at, "
                    "fingerprint:$fingerprint, closure:$closure})-[:CHECKED]->(a)",
                    {k: row[k] for k in ("reviewer", "at", "fingerprint", "asset")} |
                    {"closure": canonical(row["closure"]).decode()})
        os.replace(stage, out)


def read(path):
    if not Path(path).is_file():
        raise ValueError(f"Store does not exist: {path}")
    with relate.connect(str(path), read_only=True) as db:
        editions = list(db.execute("MATCH (e:Edition) RETURN e.title AS title, e.schema AS schema"))
        if len(editions) != 1 or editions[0]["schema"] != 1:
            raise ValueError("Expected a PlateProof edition store, schema 1")
        assets = {r["id"]: {"name": r["name"], "file": r["file"], "hash": r["hash"], "facts": json.loads(r["facts"] or "{}"), "needs": []}
                  for r in db.execute("MATCH (a:Asset) RETURN a.id AS id, a.name AS name, "
                                      "a.file AS file, a.hash AS hash, a.facts AS facts")}
        for r in db.execute(DEPENDENCY_QUERY):
            assets[r["asset"]]["needs"].append(r["upstream"])
        reviews = {}
        for r in db.execute(REVIEW_QUERY):
            row = dict(r)
            row["closure"] = json.loads(row["closure"])
            reviews.setdefault(row["asset"], []).append(row)
        access = [dict(r) for r in db.execute(ACCESS_QUERY)]
    return editions[0]["title"], assets, access, reviews
