"""Exercise the portable review handoff through its CLI and HTTP download."""
import json
import os
import shutil
import stat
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
        self.tables = {}
        self.cell_text = None
        self.feed(content.decode("utf-8"))
        self.close()

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attributes.extend(attrs)
        if tag == "table":
            self.rows = []
            self.tables[dict(attrs).get("aria-label")] = self.rows
        elif tag == "tr":
            self.rows.append([])
        elif tag in ("th", "td"):
            self.cell_text = []

    def handle_endtag(self, tag):
        if tag in ("th", "td"):
            self.rows[-1].append(" ".join(" ".join(self.cell_text).split()))
            self.cell_text = None

    def handle_data(self, data):
        self.words.append(data)
        if self.cell_text is not None:
            self.cell_text.append(data)


class Handoff(unittest.TestCase):
    def cli(self, *args, expected=0, umask=-1):
        result = subprocess.run([sys.executable, "-m", "plateproof", "handoff", *args],
                                cwd=ROOT, capture_output=True, timeout=15, umask=umask)
        self.assertEqual(result.returncode, expected, result.stderr.decode("utf-8", "replace"))
        return result

    def test_committed_demo_matches_the_saved_editions(self):
        self.cli(REVISED, "--baseline", BASELINE, "--check", ROOT / "demo/review-handoff.html")

    @unittest.skipUnless(os.name == "posix", "POSIX permission bits")
    def test_new_export_respects_umask_and_replacement_preserves_permissions(self):
        with tempfile.TemporaryDirectory() as folder:
            for mask, mode in ((0o022, 0o644), (0o027, 0o640), (0o077, 0o600)):
                with self.subTest(umask=mask):
                    file = Path(folder) / f"review-{mask:o}.html"
                    self.cli(REVISED, "--out", file, umask=mask)
                    self.assertEqual(stat.S_IMODE(file.stat().st_mode), mode)

            file = Path(folder) / "existing.html"
            for mode, mask in ((0o660, 0o077), (0o600, 0o022)):
                with self.subTest(existing_mode=mode):
                    file.write_bytes(b"previous report")
                    file.chmod(mode)
                    self.cli(REVISED, "--out", file, umask=mask)
                    self.assertEqual(stat.S_IMODE(file.stat().st_mode), mode)
                    self.cli(REVISED, "--check", file)

    def test_missing_output_directory_names_the_requested_path(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "missing" / "review.html"
            result = self.cli(REVISED, "--out", file, expected=2)
            self.assertIn(str(file), result.stderr.decode())
            self.assertFalse(file.parent.exists())

    def test_saved_edition_decisions_and_route_changes(self):
        doc = Document(self.cli(REVISED, "--baseline", BASELINE).stdout)
        shown = " ".join(" ".join(doc.words).split())
        self.assertIn("2 of 6 question/profile pairs ready. 4 awaiting review.", shown)
        self.assertIn("Correct and review 2 distinct artifacts to restore", shown)
        self.assertIn("Reviewed access moved from 6 of 6 to 2 of 6 question/profile pairs.", shown)
        self.assertIn("Base length (cm): 8 → 12", shown)

        changes = "Changes in reviewed routes by question and access profile"
        readiness = "Readiness by question and access profile"
        self.assertCountEqual(doc.tables, (changes, readiness))
        rows = doc.tables[changes]
        self.assertEqual(rows[0], ["Question / profile", "Access", "Lost route", "Gained route", "Still reviewed"])
        self.assertIn(["Q1 Screen reader", "Ready → Blocked", "Area question description Shared spoken diagram",
                       "None", "None"], rows[1:])
        self.assertIn(["Q1 Tactile diagram", "Ready → Blocked", "Tactile symbol key + Tactile diagram master",
                       "None", "None"], rows[1:])
        decisions = [(row[0], row[1]) for row in doc.tables[readiness][1:]]
        self.assertCountEqual(decisions, [
            ("Q1 · Find the triangle’s area Screen reader", "Blocked"),
            ("Q1 · Find the triangle’s area Tactile diagram", "Blocked"),
            ("Q2 · Compare the two legs Screen reader", "Blocked"),
            ("Q2 · Compare the two legs Tactile diagram", "Blocked"),
            ("Q3 · Add two numbers Screen reader", "Ready"),
            ("Q3 · Add two numbers Tactile diagram", "Ready"),
        ])
        self.assertEqual(list(Document(self.cli(REVISED).stdout).tables), [readiness])

    def test_delivery_and_verification_use_the_same_saved_evidence(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "review.html"
            expected = self.cli("--baseline", BASELINE).stdout
            self.cli(REVISED, "--baseline", BASELINE, "--out", file)
            self.assertEqual(file.read_bytes(), expected)
            self.cli(REVISED, "--baseline", BASELINE, "--check", file)

            self.assertNotEqual(self.cli(REVISED).stdout, expected)
            self.cli(REVISED, "--check", file, expected=1)
            changed = expected + b"\n"
            file.write_bytes(changed)
            self.cli(REVISED, "--baseline", BASELINE, "--check", file, expected=1)
            self.assertEqual(file.read_bytes(), changed)

            doc = Document(expected)
            shown = " ".join(doc.words)
            receipt = json.loads((ROOT / "data/example-receipts/plate.json").read_text(encoding="utf-8"))
            self.assertIn(receipt["fingerprint"], shown)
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

            doc = Document(self.cli(store).stdout)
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

            self.assertNotIn(old_label, " ".join(Document(self.cli(after).stdout).words))
            compared = Document(self.cli(after, "--baseline", before).stdout)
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
                            self.assertEqual(response.read(), self.cli(*cli_args).stdout)

                for preview in ("assume=plate", "source=spoken", "assume=", "source="):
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
