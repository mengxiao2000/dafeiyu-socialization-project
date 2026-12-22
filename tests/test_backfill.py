import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from test_catalog import TAX
import backfill
import maintain
import discovery


class HistoricalTests(unittest.TestCase):
    def test_resume_and_switch_to_incremental(self):
        with tempfile.TemporaryDirectory() as folder:
            data = Path(folder)
            queue = {f"org/project{i}": {"historical": True} for i in range(236)}
            for name, value in {
                "taxonomy": TAX,
                "catalog": {"projects": []},
                "queue": queue,
                "discovery": {"incremental_since": "2026-12-21T00:00:00+00:00"},
                "backfill": {
                    "pending": 236,
                    "total": 1477,
                    "detailed": 500,
                    "outcomes": {"reject": 1241},
                    "reasons": {},
                    "after": 0,
                    "as_of": "2026-12-22",
                },
            }.items():
                maintain.json_io(data / (name + ".json"), value)
            with (
                patch.dict(os.environ, DEEPSEEK_API_KEY="dummy"),
                patch.object(sys, "argv", ["maintain", "--data", folder]),
                patch.object(backfill, "batch", return_value={}) as batch,
                patch.object(
                    backfill,
                    "review",
                    return_value=("hold", "insufficient_evidence", None),
                ) as review,
                patch.object(maintain, "submissions", return_value=[]),
                patch.object(
                    maintain,
                    "scan",
                    return_value=({}, {"unique": 0, "queries": [{}], "errors": 0}),
                ) as scan,
                patch.object(maintain, "NOW", return_value="2026-12-22") as now,
                patch.object(backfill, "NOW", return_value="2026-12-23"),
            ):
                maintain.main()
                batch.assert_not_called()
                now.return_value = "2026-12-23"
                maintain.main()
                self.assertEqual(review.call_count, 236)
                report = maintain.json_io(data / "backfill.json")
                self.assertEqual((report["detailed"], report["pending"]), (736, 0))
                self.assertEqual(maintain.json_io(data / "queue.json"), {})
                self.assertEqual(len(maintain.json_io(data / "reviewed.json")), 236)
                maintain.main()
                scan.assert_not_called()
                now.return_value = "2026-12-24"
                maintain.main()
                scan.assert_called_once()

    def test_new_push_only(self):
        old = {"checked_at": "2026-12-22T00:00:00+00:00"}
        self.assertFalse(maintain.changed_since_review({}, old))
        self.assertFalse(
            maintain.changed_since_review({"pushed_at": "2026-12-21T00:00:00Z"}, old)
        )
        self.assertTrue(
            maintain.changed_since_review({"pushed_at": "2026-12-23T00:00:00Z"}, old)
        )

    def test_paging_and_retry_window(self):
        calls = []

        def github(url):
            args = parse_qs(urlsplit(url).query)
            self.assertIn("pushed:>=2026-12-21T00:00:00Z", args["q"][0])
            calls.append(args["page"][0])
            return {
                "total_count": 101,
                "items": [
                    {"full_name": "org/project", "pushed_at": "2026-12-22T00:00:00Z"}
                ],
                "incomplete_results": True,
            }

        previous = {"incremental_since": "2026-12-21T00:00:00+00:00"}
        with (
            patch.object(discovery, "QUERIES", {"test": "DSH"}),
            patch.object(discovery, "NPM", []),
        ):
            hits, report = discovery.scan(github, None, previous, [], delay=0)
        self.assertEqual(calls, ["1", "2"])
        self.assertEqual(len(hits), 1)
        self.assertEqual(report["incremental_since"], previous["incremental_since"])
