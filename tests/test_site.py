"""Offline checks of review decisions, publication boundaries and generated links."""

import json
import subprocess
import sys
import unittest
from pathlib import Path
from html.parser import HTMLParser
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import urlsplit
from test_catalog import ROOT, TAX, GOOD, DOC
import maintain


class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls = []

    def handle_starttag(self, tag, attrs):
        for key, value in attrs:
            if key in ("href", "src") and not urlsplit(value).scheme:
                self.urls.append(urlsplit(value).path)


class SiteTests(unittest.TestCase):
    def test_line_resolution_and_reviewer(self):
        proposal = {**GOOD, "evidence": [{"line": 1, "dimension": "memory"}]}
        with patch.object(
            maintain, "model", side_effect=[proposal, {"decision": "hold"}]
        ) as model:
            result = maintain.classify_eligible(
                DOC, TAX, {"decision": "accept", "version": maintain.admission.VERSION}
            )
            self.assertEqual(result["decision"], "hold")
            self.assertEqual(
                model.call_args.args[1]["proposed"]["evidence"][0]["quote"],
                DOC["readme_lines"]["1"],
            )

    def test_general_purpose_tool_blocked_before_classification(self):
        with patch.object(
            maintain, "model", return_value={"decision": "reject"}
        ) as model:
            result = maintain.classify({**DOC, "manifest_dsh": True}, TAX)
            self.assertEqual(result["decision"], "reject")
            self.assertEqual(model.call_count, 1)

    def test_independent_evidence(self):
        gate = {
            "decision": "accept",
            "line": 1,
            "scene": "她还记得上次一起散步的地方。",
        }
        doc = {"readme_lines": {"1": "她还记得上次一起散步的地方。"}}
        with patch.object(maintain, "model", return_value=gate):
            self.assertEqual(maintain.classify(doc, TAX)["decision"], "hold")
        proposal = {**GOOD, "evidence": [{"line": 1, "dimension": "memory"}]}
        with patch.object(
            maintain, "model", side_effect=[gate, proposal, {"decision": "accept"}]
        ) as model:
            result = maintain.classify({**doc, "manifest_dsh": True}, TAX)
            self.assertEqual(result["admission"]["quote"], doc["readme_lines"]["1"])
            self.assertEqual(model.call_count, 3)

    def test_unsupported_line(self):
        with patch.object(
            maintain,
            "model",
            return_value={**GOOD, "evidence": [{"line": 10, "dimension": "memory"}]},
        ) as model:
            with self.assertRaises(KeyError):
                maintain.classify(DOC, TAX)
            self.assertEqual(model.call_count, 1)

    def test_published_snapshot(self):
        with TemporaryDirectory() as tmp:
            data = Path(tmp).resolve()
            out = data / "site"
            catalog = json.loads((ROOT / "data/catalog.json").read_text())
            catalog["projects"][0]["analysis_signature"] = "changed"
            catalog["projects"][0]["description_zh"] = "<script>alert(9)</script>"
            catalog["projects"][0]["github_description"] = "About <title> & 原文"
            catalog["projects"][1]["status"] = "hold"
            for name, value in (("catalog", catalog), ("taxonomy", TAX)):
                (data / (name + ".json")).write_text(json.dumps(value))
            subprocess.run(
                [
                    sys.executable,
                    str(ROOT / "scripts/build.py"),
                    "--data",
                    tmp,
                    "--out",
                    str(out),
                    "--site-url",
                    "https://example.org/fishatlas",
                ],
                check=True,
            )
            public = json.loads((out / "catalog.json").read_text())["projects"]
            self.assertNotIn(catalog["projects"][1]["id"], [p["id"] for p in public])
            home = (out / "index.html").read_text()
            self.assertIn("About &lt;title&gt; &amp; 原文", home)
            self.assertIn('data-cat="agency"', home)
            self.assertIn('data-cat="learning"', home)
            self.assertNotIn('data-cat="growth"', home)
            pages = list(out.rglob("*.html"))
            self.assertEqual(len(pages), len(public) + 5)
            for page in pages:
                doc = page.read_text()
                self.assertNotIn("<script>alert(9)", doc)
                parser = Links()
                parser.feed(doc)
                for url in parser.urls:
                    dest = (page.parent / url).resolve()
                    self.assertTrue(out in dest.parents and dest.is_file(), (page, url))
            self.assertEqual(
                (out / "sitemap.xml").read_text().count("<loc>"), len(pages)
            )
