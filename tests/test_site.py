"""Offline checks of review decisions, publication boundaries and generated links."""

import json
import math
import re
import xml.etree.ElementTree as ET
from visibility import SIZE, TOPICS, collections_for, metadata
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
        self.headings = 0

    def handle_starttag(self, tag, attrs):
        if tag == "h1":
            self.headings += 1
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
            self.assertEqual(
                len(pages),
                len(public) + 6 + len(TOPICS) + math.ceil(len(public) / SIZE),
            )
            titles = set()
            canonical = set()
            cards = []
            sitemap = {
                node.text for node in ET.parse(out / "sitemap.xml").findall(".//{*}loc")
            }
            self.assertEqual(
                len(json.loads((out / "cards.json").read_text())["rows"]), len(public)
            )
            self.assertEqual(
                set(json.loads((out / "proofs.json").read_text())),
                {x["id"] for x in public},
            )
            self.assertLess(len(home.encode()), 160000)
            self.assertTrue((out / "assets/share.jpg").is_file())
            self.assertTrue((out / "assets/friendship.webp").is_file())
            self.assertNotIn('class="journey"', home)
            self.assertNotIn('href="topics/start/', home)
            self.assertIn('class="star-count"', home)
            self.assertIn("CC BY-NC-SA 4.0", (out / "taxonomy/index.html").read_text())
            log = (out / "updates/index.html").read_text()
            self.assertNotIn("插画与角色设定", log)
            self.assertGreaterEqual(log.count("<article>"), 12)
            self.assertEqual(log.count("<article>"), log.count("<time "))
            for page in pages:
                doc = page.read_text()
                self.assertEqual(doc.count("assets/views.js"), 1)
                self.assertNotIn("<script>alert(9)", doc)
                title = re.search(r"<title>(.*?)</title>", doc)[1]
                self.assertIn("大肥鱼社会化计划", title)
                self.assertIn("Dafeiyu Socialization Project", doc)
                self.assertNotIn(title, titles)
                titles.add(title)
                ld = json.loads(
                    re.search(
                        r'<script type="application/ld\+json">(.*?)</script>', doc
                    )[1]
                )
                canonical.add(re.search(r'<link rel="canonical" href="(.*?)"', doc)[1])
                self.assertIn(ld["url"], canonical)
                self.assertIn('property="og:image"', doc)
                ids = re.findall('class="item" data-id="(.*?)"', doc)
                self.assertLessEqual(len(ids), SIZE)
                cards.extend(ids)
                parser = Links()
                parser.feed(doc)
                self.assertEqual(parser.headings, 1)
                for url in parser.urls:
                    dest = (page.parent / url).resolve()
                    self.assertTrue(out in dest.parents and dest.is_file(), (page, url))
            self.assertEqual(sitemap, canonical)
            self.assertCountEqual(cards, [x["id"] for x in public])
            self.assertEqual(
                (out / "sitemap.xml").read_text().count("<loc>"), len(pages)
            )


class VisibilityTests(unittest.TestCase):
    def test_weekly_window_uses_first_listing(self):
        sample = json.loads((ROOT / "data/catalog.json").read_text())["projects"][0]
        a = dict(sample, first_listed_at="2026-12-15", last_checked_at="2026-12-22")
        b = dict(sample, first_listed_at="2026-12-16", last_checked_at="2026-12-22")
        self.assertEqual(collections_for([a, b], "2026-12-22")["new"], [b])

    def test_verification_scope(self):
        with patch.dict("os.environ", {"GOOGLE_SITE_VERIFICATION": "a_test-value"}):
            self.assertIn(
                'content="a_test-value"',
                metadata(
                    "https://example.com/project", "index.html", "title", "summary"
                ),
            )
            self.assertNotIn(
                'content="a_test-value"',
                metadata(
                    "https://example.com/project",
                    "topics/index.html",
                    "title",
                    "summary",
                ),
            )
