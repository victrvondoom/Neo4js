"""The browser review desk must read the committed stores with the pinned Relate engine."""
import contextlib
import hashlib
import io
import json
import shutil
import tempfile
import unittest
from pathlib import Path

from plateproof.__main__ import main
from plateproof.store import ACCESS_QUERY, DEPENDENCY_QUERY, REVIEW_QUERY, export_graph, graph_document

ROOT = Path(__file__).resolve().parents[1]
DESK = ROOT / "docs/desk"
VENDOR = DESK / "vendor/relate-wasm-1.6.0"
PINNED = {
    "relate.js": "34042ab1c6f0932ab43e2ea35934869a0e7601f980c292d936b4031311d396df",
    "relate_bg.wasm": "6f8fbec6a0d2cbd472ca7d035263055931bed21b054c5f26ba77e65c8048e23f",
    "envelope.js": "d8f6cc32068bc491d51b490cc07f3c7b91fa01af271cdcc0233d0a8939c32f7c",
    "snippets/relate-wasm-790feba5c64d2149/js/opfs.js": "493a1c8d8a761ead191addd9701a2dd15276db250cda2323ad3659c1c9c7474e",
}


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            main(list(map(str, argv)))
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue() + err.getvalue()


class BrowserDesk(unittest.TestCase):
    def test_committed_exports_match_saved_stores(self):
        for name in ("baseline", "revised"):
            committed = (DESK / "editions" / f"{name}.json").read_text(encoding="utf-8")
            self.assertEqual(committed, graph_document(ROOT / "data" / f"{name}.rl"), name)

    def test_export_keeps_every_node_relationship_and_source_hash(self):
        store = ROOT / "data/revised.rl"
        doc = export_graph(store)
        self.assertEqual(doc["counts"], {"nodes": 34, "links": 41})
        self.assertEqual(doc["source"]["sha256"], hashlib.sha256(store.read_bytes()).hexdigest())
        self.assertEqual({label for node in doc["nodes"] for label in node["labels"]},
                         {"Edition", "Question", "Need", "Option", "Asset", "Review"})
        ids = {node["id"] for node in doc["nodes"]}
        self.assertTrue(all(link["source"] in ids and link["target"] in ids for link in doc["links"]))

    def test_browser_runs_the_same_cypher_as_the_cli(self):
        engine = (DESK / "engine.js").read_text(encoding="utf-8")
        for query in (ACCESS_QUERY, DEPENDENCY_QUERY, REVIEW_QUERY):
            self.assertIn(f"`{query}`", engine)

    def test_vendored_engine_matches_pinned_release(self):
        notes = (VENDOR / "SOURCE.md").read_text(encoding="utf-8")
        for name, digest in PINNED.items():
            self.assertEqual(hashlib.sha256((VENDOR / name).read_bytes()).hexdigest(), digest, name)
            self.assertIn(digest, notes)
        self.assertIn("Apache License", (VENDOR / "LICENSE").read_text(encoding="utf-8"))
        page = (DESK / "index.html").read_text(encoding="utf-8")
        self.assertIn("script-src 'self' 'wasm-unsafe-eval'", page)
        self.assertNotIn("unsafe-inline", page)

    def test_export_check_and_output_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "nested" / "revised.json"
            self.assertEqual(cli("export", ROOT / "data/revised.rl", "--out", out)[0], 0)
            self.assertEqual(out.stat().st_mode & 0o777, 0o644)
            self.assertEqual(json.loads(out.read_text(encoding="utf-8"))["format"], "plateproof-relate-graph")
            self.assertEqual(cli("export", ROOT / "data/revised.rl", "--check", out)[0], 0)
            code, message = cli("export", ROOT / "data/baseline.rl", "--check", out)
            self.assertEqual(code, 1)
            self.assertIn("differs", message)
            store = Path(tmp) / "copy.rl"
            shutil.copyfile(ROOT / "data/revised.rl", store)
            self.assertEqual(cli("export", store, "--out", store)[0], 2)
            self.assertEqual(store.read_bytes(), (ROOT / "data/revised.rl").read_bytes())
            self.assertEqual(cli("export", store, "--out", Path(tmp) / "graph.txt")[0], 2)
            self.assertEqual(cli("export", Path(tmp) / "missing.rl")[0], 2)


if __name__ == "__main__":
    unittest.main()
