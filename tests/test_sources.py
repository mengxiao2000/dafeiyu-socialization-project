"""Offline checks for supplementary discovery, evidence and batch checkpoints."""

import unittest
from unittest.mock import Mock
from test_catalog import ROOT
import admission
import sources
import history_scan


class SourceTests(unittest.TestCase):
    def test_registry_handles_stale_cache_and_rejects_other_hosts(self):
        entry = {"name": "life.md", "sha": "a" * 40}
        read = Mock(
            return_value="| 1 | 3 | [plugin](https://github.com/o/dsh-fish) | 大肥鱼日记 |\n| 1 | 3 | [x](https://github.com.example/o/dsh-fish) | 大肥鱼 |"
        )
        cache = {}
        hits, n, errors = sources.directory([entry], cache, read)
        self.assertEqual((hits, n, errors), ({"o/dsh-fish": "life.md"}, 1, 0))
        sources.directory([entry], cache, read)
        read.assert_called_once()
        read.side_effect = OSError()
        self.assertEqual(
            sources.directory([dict(entry, sha="b" * 40)], cache, read), (hits, 1, 1)
        )
        self.assertEqual(cache["life.md"]["sha"], entry["sha"])

    def test_references(self):
        text = "https://github.com/a/dsh-fish.git https://github.com/a/random https://github.com/o/dsh-t https://github.com/../dsh-t"
        self.assertEqual(sources.links("o/dsh-t", text), {"a/dsh-fish"})

    def test_split_and_resume(self):
        todo = [["q", "2026-12-01", "2026-12-02", 1]]
        queries = {"q": "test"}
        fetch = Mock(
            side_effect=[
                {"items": [], "total_count": 1400},
                OSError(),
                {"items": [{"full_name": "o/test"}], "total_count": 1},
            ]
        )
        rows, log = history_scan.advance(todo, queries, fetch, 3, 0)
        self.assertTrue(log[0]["split"])
        self.assertEqual(rows, [{"full_name": "o/test"}])
        self.assertEqual(todo, [["q", "2026-12-01", "2026-12-01", 1]])
        self.assertIn("error", log[1])

    def test_schedule(self):
        cat = {"projects": [{"id": str(i), "status": "approved"} for i in range(8)]}
        state = {}
        self.assertEqual(len(sources.monthly_plan(cat, state, "2026-12-30")), 4)
        sources.mark_reviewed(state, "0", "hold")
        sources.mark_reviewed(state, "0", "accept")
        self.assertEqual(len(sources.monthly_plan(cat, state, "2026-12-31")), 7)
        self.assertEqual(state["monthly"]["held"], 1)
        self.assertEqual(len(sources.monthly_plan(cat, state, "2027-01-01")), 1)
        self.assertEqual(state["monthly"]["reviewed"], 0)

    def test_weekly_checkpoints(self):
        state = {
            "weekly_at": "2026-12-01",
            "windows": [["社区 · 大肥鱼", "2026-12-01", "2026-12-02", 1]],
        }
        api = Mock(
            side_effect=[
                [{"name": "a.md", "sha": "b" * 40}],
                {"items": [], "total_count": 0},
                [{"name": "a.md", "sha": "b" * 40}],
            ]
        )
        batch = Mock(
            return_value={"o/my": {"rd": {"text": "https://github.com/o/dsh-fish"}}}
        )
        for day in ("2026-12-08", "2026-12-09"):
            sources.refresh(
                {},
                {"at": day},
                state,
                {"projects": [{"repo": "o/my", "status": "approved"}]},
                api,
                batch,
                read=lambda x: (
                    "| 1 | 1 | [x](https://github.com/o/dsh-fish) | 大肥鱼 |"
                ),
                delay=0,
            )
        batch.assert_called_once()
        self.assertEqual(state["weekly"]["references"], 1)
        self.assertEqual(state["windows"], [])

    def test_require_specific_community_evidence(self):
        doc = {"readme_lines": {"1": "她会记得你的习惯。", "2": "大肥鱼桌宠"}}
        gate = {
            "decision": "accept",
            "scene": "记得你的习惯",
            "line": 1,
            "ecosystem_line": 1,
        }
        self.assertEqual(
            admission.assess(doc, Mock(return_value=gate))["decision"], "hold"
        )
        gate["ecosystem_line"] = 2
        self.assertEqual(
            admission.assess(doc, Mock(return_value=gate))["decision"], "accept"
        )
