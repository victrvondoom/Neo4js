"""Build a standalone Relate graph, then read audit inputs through Cypher."""
import hashlib
import json
import os
import re
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory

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
NODE_QUERY = "MATCH (n) RETURN id(n) AS id, labels(n) AS labels, properties(n) AS properties ORDER BY id"
LINK_QUERY = """
MATCH (a)-[r]->(b)
RETURN id(a) AS source, type(r) AS type, id(b) AS target, properties(r) AS properties
ORDER BY source, type, target
"""
GRAPH_FORMAT = "plateproof-relate-graph"
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")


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


def export_graph(path):
    """Copy every node and relationship of a saved store for the browser review desk.

    Labels and relationship types are checked here and again in the browser because
    Cypher cannot take them as parameters.
    """
    store = Path(path)
    read(store)
    content = store.read_bytes()
    with relate.connect(str(store), read_only=True) as db:
        nodes = [dict(row) for row in db.execute(NODE_QUERY)]
        links = [dict(row) for row in db.execute(LINK_QUERY)]
    for name in [label for node in nodes for label in node["labels"]] + [link["type"] for link in links]:
        if not NAME.fullmatch(name):
            raise ValueError(f"Unsupported label or relationship type {name!r}")
    return {"format": GRAPH_FORMAT, "version": 1,
            "source": {"name": store.name, "bytes": len(content),
                       "sha256": hashlib.sha256(content).hexdigest(), "engine": f"relate-db {relate.__version__}"},
            "counts": {"nodes": len(nodes), "links": len(links)}, "nodes": nodes, "links": links}


def graph_document(path):
    return json.dumps(export_graph(path), ensure_ascii=False, indent=1, sort_keys=True) + "\n"


def write_graph(path, document):
    """Replace a graph document atomically with ordinary, publishable file permissions."""
    target = Path(path)
    if target.suffix.lower() != ".json":
        raise ValueError("Use a .json output file for the graph document")
    target.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=target.parent, delete=False) as stream:
        stage = Path(stream.name)
        stream.write(document)
    try:
        stage.chmod(0o644)
        stage.replace(target)
    finally:
        stage.unlink(missing_ok=True)
