import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from releases import history, local_time, record, summary


class ReleaseTests(unittest.TestCase):
    def test_counts_only_visible_changes(self):
        def item(i, stars, status="approved"):
            return dict(id=i, status=status, stars=stars)

        before = {"projects": [item("a", 5), item("b", 2)]}
        after = {"projects": [item("a", 6), item("b", 2, "hold"), item("c", 3)]}
        self.assertEqual(
            summary(before, after, {"reviewed": 8}),
            "审核 8 项，新增 1 项，停止展示 1 项，1 个项目的星标数有变化。当前收录 2 项。",
        )

    def test_history_survives_reruns_and_orders_by_beijing_time(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            (data / "catalog.json").write_text('{"projects":[]}')
            previous = data / "previous"
            record(
                data,
                1,
                "push",
                "2027-01-02T16:10:00Z",
                previous,
                "标题\n\n更新说明：内容",
            )
            record(data, 1, "push", "2027-01-02T16:13:00Z", previous, "重试")
            record(data, 2, "schedule", "2027-01-02T16:00:00Z", previous)
            rows = [x for x in history(data) if x["id"] in (1, 2)]
            self.assertEqual([r["title"] for r in rows], ["标题", "每日图鉴更新"])
            self.assertEqual(rows[0]["text"], "内容")
            self.assertEqual(
                local_time(rows[0]).isoformat(), "2027-01-03T00:10:00+08:00"
            )
            self.assertEqual(len(json.loads((data / "updates.json").read_text())), 2)
