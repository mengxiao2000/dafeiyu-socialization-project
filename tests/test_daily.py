import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import daily
from observations import observe, day_of, load_day, archive, export

TAX = {
    "categories": [
        {"id": "social", "label": "社会", "dimensions": ["relations"]},
        {"id": "agency", "label": "自主", "dimensions": ["agency"]},
    ]
}
A = "2026-12-22"
B = "2026-12-23"


def project(repo_id, stars, day, **kwargs):
    return dict(
        {
            "id": "example/" + str(repo_id),
            "repo": "Example/" + str(repo_id),
            "github_repo_id": repo_id,
            "status": "approved",
            "stars": stars,
            "metadata_at": day + "T12:31:00Z",
            "dimensions": ["relations", "agency"],
            "primary_category": "social",
            "github_description": "正在更新",
        },
        **kwargs,
    )


class DailyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)

    def write(self, day, rows, run=1):
        return observe(
            self.data, {"projects": rows}, TAX, day, day + "T22:10:00+08:00", run
        )

    def test_observed_changes_and_stale_stars(self):
        first = self.write(A, [project(1, 5, A), project(2, 20, A), project(3, 4, A)])
        self.assertIsNone(first["added"])
        self.assertEqual(first["categories"], {"social": 3, "agency": 3})
        second = self.write(
            B,
            [
                project(1, 9, B, repo="Example/New", id="example/new"),
                project(2, 28, A),
                project(3, 4, B, status="hold"),
                project(4, 500, B),
            ],
            2,
        )
        self.assertEqual(
            [second[k] for k in ["total", "added", "removed", "fresh", "comparable"]],
            [3, 1, 1, 2, 1],
        )
        self.assertEqual(
            second["hot"], [{"repo": "Example/New", "stars": 9, "delta": 4}]
        )
        rows = load_day(self.data, B)["projects"]
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["github_description"], "正在更新")
        export(self.data, [first, second], {x["id"]: x for x in TAX["categories"]})
        with (self.data / "daily.csv").open(encoding="utf-8-sig") as f:
            data = list(csv.reader(f))
        self.assertEqual(data[1][2], "")
        self.assertEqual(data[2][2], "1")

    def test_no_rewrite_or_invented_days(self):
        self.assertEqual(day_of(A + "T16:00:00Z"), B)
        first = self.write(A, [project(1, 2, A)])
        raw = archive(self.data, A).read_bytes()
        self.assertEqual(self.write(A, [project(1, 6, A)]), first)
        with self.assertRaises(ValueError):
            self.write(A, [project(1, 6, A)], 2)
        self.assertEqual(raw, archive(self.data, A).read_bytes())
        self.write("2026-12-25", [project(1, 3, "2026-12-25")], 3)
        self.assertFalse(archive(self.data, B).exists())
        with self.assertRaises(ValueError):
            self.write(B, [project(1, 8, B)], 4)

    def test_interrupted_run_and_recovery(self):
        def plan():
            return daily.plan(self.data, B, "schedule")

        self.assertEqual(plan(), "review")
        with patch("subprocess.check_call") as commit:
            daily.checkpoint(self.data, "reserved", B, 18)
            self.assertEqual(plan(), "partial")
            with self.assertRaises(RuntimeError):
                daily.checkpoint(self.data, "reserved", B, 19)
            daily.checkpoint(self.data, "reviewed", B, 18)
            self.assertEqual(plan(), "resume")
            self.assertEqual(commit.call_count, 2)
        self.assertEqual(daily.plan(self.data, "2026-12-24", "schedule"), "review")

    def test_saved_data_does_not_trigger_another_review(self):
        self.write(A, [project(1, 4, A)], 77)
        self.assertEqual(
            daily.plan(self.data, A, "schedule", success=lambda run: False), "republish"
        )
        daily.save(self.data / "delivery.json", dict(day=A, run=78))
        for event in ("schedule", "workflow_dispatch"):
            self.assertEqual(
                daily.plan(self.data, A, event, success=lambda run: run == 78), "skip"
            )
        self.assertEqual(daily.plan(self.data, A, "push"), "site")
        self.assertEqual(
            daily.plan(self.data, A, "workflow_dispatch", True), "discovery"
        )
        self.assertEqual(daily.plan(self.data, B, "schedule"), "review")
