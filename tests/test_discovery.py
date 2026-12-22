import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import discovery
import maintain
from sync_catalog import sync


class SearchTests(unittest.TestCase):
    def test_older_pages_dedup_and_external_links(self):
        def github(url):
            self.assertIn("archived:false", parse_qs(urlsplit(url).query)["q"][0])
            return {
                "total_count": 255,
                "items": [
                    {"full_name": "Alice/DSH-Fish"},
                    {"full_name": "x/secret", "private": True},
                    {"full_name": "y/skipped", "fork": True},
                ],
            }

        def npm(url):
            return {
                "total": 1,
                "objects": [
                    {
                        "package": {
                            "name": "dsh-fish",
                            "links": {
                                "repository": "git+https://github.com/alice/dsh-fish.git"
                            },
                        }
                    }
                ],
            }

        with patch.dict(discovery.QUERIES, {"a": "dsh-fish"}, clear=True):
            hits, first = discovery.scan(github, npm, {}, ["alice/DSH-fish"], 0)
            _, second = discovery.scan(github, npm, first, [], 0)
            _, third = discovery.scan(github, npm, second, [], 0)
        self.assertEqual(list(hits), ["alice/dsh-fish"])
        self.assertIn("a", hits["alice/dsh-fish"]["sources"])
        self.assertIn("npm · dafeiyu", hits["alice/dsh-fish"]["sources"])
        self.assertEqual([d["next"]["a"] for d in (first, second, third)], [2, 3, 2])
        self.assertIsNone(
            discovery.npm_repo(
                {
                    "name": "dsh-plugin",
                    "links": {"repository": "https://github.com.example.org/a/b"},
                }
            )
        )

    def test_version_specific_synopsis(self):
        data = json.loads((ROOT / "data/catalog.json").read_text())
        for x in data["projects"]:
            self.assertEqual(x["name"], x["repo"].split("/")[1])
        x = data["projects"][0]
        x.update(analysis_signature="changed", description_zh="新版", name="模型起名")
        sync(data)
        self.assertEqual(x["description_zh"], "新版")
        self.assertEqual(x["name"], x["repo"].split("/")[1])

    def test_review_budget_and_unchanged(self):
        cat = json.loads((ROOT / "data/catalog.json").read_text())
        first = cat["projects"][0]
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            maintain.json_io(data / "catalog.json", {"projects": [first]})
            maintain.json_io(
                data / "taxonomy.json",
                json.loads((ROOT / "data/taxonomy.json").read_text()),
            )
            hits = {
                name: {"repo": name, "sources": ["test"], "fish": True}
                for name in ["a/one", "b/two", "c/three"]
            }

            def inspect(repo, old):
                if old:
                    return first, {}, None
                return {"github_repo_id": 1, "archived": False, "repo": repo}, {}, None

            with (
                patch.object(
                    maintain,
                    "scan",
                    return_value=(hits, {"unique": 3, "queries": [{}], "errors": 0}),
                ),
                patch.object(maintain, "submissions", return_value=[]),
                patch.object(maintain, "inspect", side_effect=inspect),
                patch.object(
                    maintain, "classify", return_value={"decision": "hold"}
                ) as model,
                patch.dict(maintain.os.environ, {"DEEPSEEK_API_KEY": "dummy"}),
                patch.object(
                    sys, "argv", ["maintain", "--data", folder, "--max-reviews", "1"]
                ),
            ):
                maintain.main()
            self.assertEqual(model.call_count, 1)
            self.assertEqual(maintain.json_io(data / "last-run.json")["inspected"], 2)
            self.assertEqual(maintain.json_io(data / "discovery.json")["pending"], 2)
