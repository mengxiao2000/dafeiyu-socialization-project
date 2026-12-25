import datetime as dt
from io import BytesIO
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from pageviews import START, archive, load, read_count, section


class PageviewsTests(unittest.TestCase):
    def test_archive_excludes_today_and_never_recounts(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            fetch = Mock(side_effect=[8, 0, 19])
            today = START + dt.timedelta(days=2)
            self.assertEqual(list(archive(folder, today, fetch).values()), [8, 0])
            self.assertEqual(archive(folder, today, fetch), load(folder))
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(
                list(archive(folder, today + dt.timedelta(days=1), fetch).values()),
                [8, 0, 19],
            )
            section(folder, load(folder))
            self.assertIn(str(START) + ",8", (folder / "pageviews.csv").read_text())

    @patch("builtins.print")
    def test_gap_is_retried_not_converted_to_zero(self, log):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            today = START + dt.timedelta(days=3)
            fetch = Mock(side_effect=[6, TimeoutError(), -2, 3, 5])
            self.assertEqual(list(archive(folder, today, fetch).values()), [6])
            self.assertEqual(list(archive(folder, today, fetch).values()), [6])
            self.assertEqual(list(archive(folder, today, fetch).values()), [6, 3, 5])

    @patch("pageviews.urlopen")
    def test_only_read_queries_and_explicit_unknown_key(self, fetch):
        fetch.side_effect = [
            BytesIO(b'{"value":12}'),
            HTTPError("url", 404, "missing", {}, BytesIO(b'{"error":"Key not found"}')),
            HTTPError("url", 404, "unknown", {}, BytesIO(b"{}")),
        ]
        self.assertEqual(read_count(START), 12)
        self.assertIn("/get/", fetch.call_args.args[0])
        self.assertEqual(read_count(START), 0)
        with self.assertRaises(HTTPError):
            read_count(START)
