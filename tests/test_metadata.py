import unittest
from test_catalog import ROOT
from metadata import refresh
from sync_catalog import sync


class MetadataTests(unittest.TestCase):
    def setUp(self):
        self.x = dict(
            status="approved", repo="Demo/Test", id="demo/test", github_repo_id=1
        )
        self.catalog = {"projects": [self.x]}
        self.history = {}

    def take(self, day, stars, hour="02"):
        info = {
            "description": "Original <About> 原文",
            "stargazers_count": stars,
            "id": 1,
        }
        refresh(
            self.catalog,
            self.history,
            f"2026-12-{day:02}T{hour}:00:00+00:00",
            lambda _: info,
        )

    def test_week(self):
        self.take(1, 20)
        self.assertIsNone(self.x["star_delta_7d"])
        self.assertEqual(self.x["github_description"], "Original <About> 原文")
        self.take(1, 22, "04")
        self.assertEqual(self.x["star_delta_7d"], 2)
        self.take(2, 21)
        self.take(8, 19)
        self.assertEqual(self.x["star_delta_7d"], -1)
        self.take(9, 30)
        self.assertEqual(self.x["star_delta_7d"], 9)

    def test_stale(self):
        self.take(1, 1)
        self.take(2, 3)
        self.take(12, 100)
        self.assertIsNone(self.x["star_delta_7d"])
        self.assertEqual(len(self.history["1"]), 1)

    def test_split(self):
        for dimension in ("learning", "agency"):
            self.x.update(
                primary_category="growth",
                dimensions=[dimension],
                taxonomy_version="1.0",
            )
            sync(self.catalog)
            self.assertEqual(self.x["primary_category"], dimension)
            self.assertEqual(self.x["taxonomy_version"], "1.1")
