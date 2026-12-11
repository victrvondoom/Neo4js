"""Exercise the portable review handoff through its CLI and HTTP download."""
import json
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from functools import partial
from html.parser import HTMLParser
from http.server import HTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urljoin, urlsplit
from urllib.request import ProxyHandler, build_opener

from plateproof.store import build
from plateproof.web import Handler


ROOT = Path(__file__).resolve().parents[1]
REVISED = ROOT / "data/revised.rl"
BASELINE = ROOT / "data/baseline.rl"


class Document(HTMLParser):
    def __init__(self, content):
        super().__init__()
        self.tags = []
        self.attributes = []
        self.words = []
        self.feed(content.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(attrs)

    def handle_data(self, data):
        self.words.append(data)


class Handoff(unittest.TestCase):
    def cli(self, *args, expected=0):
        result = subprocess.run([sys.executable, "-m", "plateproof", "handoff", *args],
                                cwd=ROOT, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, expected, result.stderr.decode("utf-8", "replace"))
        return result.stdout

    def test_committed_demo_matches_the_saved_editions(self):
        self.cli(REVISED, "--baseline", BASELINE, "--check", ROOT / "demo/review-handoff.html")

    def test_delivery_and_verification_use_the_same_saved_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "review.html"
            expected = self.cli("--baseline", BASELINE)
            self.cli(REVISED, "--baseline", BASELINE, "--out", file)
            self.assertEqual(file.read_bytes(), expected)
            self.cli(REVISED, "--baseline", BASELINE, "--check", file)

            self.assertNotEqual(self.cli(REVISED), expected)
            self.cli(REVISED, "--check", file, expected=1)
            changed = expected + b"\n"
            file.write_bytes(changed)
            self.cli(REVISED, "--baseline", BASELINE, "--check", file, expected=1)
            self.assertEqual(file.read_bytes(), changed)

            doc = Document(expected)
            shown = " ".join(doc.words)
            for value in ("Base length (cm)", "Tactile diagram master", "Shared spoken diagram",
                          "Q1", "Q2", "Q3", "Screen reader"):
                self.assertIn(value, shown)
            receipt = json.loads((ROOT / "data/example-receipts/plate.json").read_text(encoding="utf-8"))
            self.assertIn(receipt["fingerprint"], shown)
            self.assertRegex(shown, r"\b8\b")
            self.assertRegex(shown, r"\b12\b")
            self.assertFalse(set(doc.tags) & {"script", "form", "iframe", "object", "embed", "link"})
            self.assertFalse(any(name in {"src", "srcset", "action"} for name, _ in doc.attributes))
            targets = {f"#{value}" for name, value in doc.attributes if name == "id"}
            links = {value for name, value in doc.attributes if name == "href"}
            self.assertTrue(links)
            self.assertLessEqual(links, targets)

    def test_edition_metadata_is_literal_text_and_export_preserves_snapshot(self):
        with tempfile.TemporaryDirectory() as folder:
            edition = Path(folder) / "edition"
            shutil.copytree(ROOT / "examples/geometry", edition)
            file = edition / "edition.json"
            manifest = json.loads(file.read_text(encoding="utf-8"))
            unusual_title = 'பாடம் · <proof-marker>“A & B”</proof-marker>'
            manifest["title"] = unusual_title
            file.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
            store = Path(folder) / "custom.rl"
            build(edition, ROOT / "data/example-receipts", store)
            original = store.read_bytes()

            doc = Document(self.cli(store))
            self.assertIn(unusual_title, " ".join(doc.words))
            self.assertNotIn("proof-marker", doc.tags)
            self.cli(store, "--out", store, expected=2)
            self.assertEqual(store.read_bytes(), original)

    def test_handoff_names_a_withdrawn_option_while_its_question_stays_ready(self):
        with tempfile.TemporaryDirectory() as folder:
            edition = Path(folder) / "edition"
            shutil.copytree(ROOT / "examples/geometry", edition)
            shutil.copyfile(ROOT / "examples/history/measurements.csv", edition / "assets/measurements.csv")
            manifest_path = edition / "edition.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            old_label = "Earlier question-specific description"
            next(asset for asset in manifest["assets"] if asset["id"] == "area-note")["name"] = old_label
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            before = Path(folder) / "before.rl"
            after = Path(folder) / "after.rl"
            build(edition, ROOT / "data/example-receipts", before)

            manifest["questions"][0]["profiles"]["Screen reader"].remove(["area-note"])
            manifest["assets"] = [asset for asset in manifest["assets"] if asset["id"] != "area-note"]
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            build(edition, ROOT / "data/example-receipts", after)

            self.assertNotIn(old_label, " ".join(Document(self.cli(after)).words))
            compared = Document(self.cli(after, "--baseline", before))
            self.assertIn(old_label, " ".join(compared.words))

    def test_desk_download_matches_cli_and_excludes_previews(self):
        with HTTPServer(("127.0.0.1", 0), partial(Handler, store=REVISED, baseline=BASELINE)) as server:
            thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
            thread.start()
            base = f"http://127.0.0.1:{server.server_port}"
            opener = build_opener(ProxyHandler({}))
            try:
                for edition, cli_args in (("revised", (REVISED, "--baseline", BASELINE)),
                                          ("baseline", (BASELINE,))):
                    with self.subTest(edition=edition):
                        with opener.open(f"{base}/handoff.html?edition={edition}", timeout=5) as response:
                            self.assertEqual(response.headers.get_content_type(), "text/html")
                            self.assertEqual(response.headers.get_content_charset(), "utf-8")
                            self.assertEqual(response.headers.get_content_disposition(), "attachment")
                            self.assertEqual(response.read(), self.cli(*cli_args))

                for preview in ("assume=plate", "source=spoken", "assume=", "source=", "second=area-note", "second="):
                    with self.subTest(preview=preview):
                        with self.assertRaises(HTTPError) as refusal:
                            opener.open(f"{base}/handoff.html?edition=revised&{preview}", timeout=5)
                        self.assertEqual(refusal.exception.code, 400)
                        refusal.exception.close()

                for preview in ("assume=plate", "source=spoken"):
                    with self.subTest(desk_preview=preview):
                        with opener.open(f"{base}/?edition=revised&{preview}", timeout=5) as response:
                            doc = Document(response.read())
                        links = [urlsplit(urljoin(base, value)) for name, value in doc.attributes
                                 if name == "href"]
                        downloads = [link for link in links if link.path == "/handoff.html"]
                        self.assertTrue(downloads)
                        for link in downloads:
                            params = parse_qs(link.query, keep_blank_values=True)
                            self.assertEqual(params.get("edition", ["revised"]), ["revised"])
                            self.assertNotIn("assume", params)
                            self.assertNotIn("source", params)
            finally:
                server.shutdown()
                thread.join()
