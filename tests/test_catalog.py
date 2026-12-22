import json, pathlib, sys, unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from maintain import validate_analysis, apply_approval

TAX = json.loads((ROOT / "data/taxonomy.json").read_text())
DOC = {"readme_lines": {"1": "Long-term memory across conversations."}}
GOOD = {
    "decision": "accept",
    "name": "Example",
    "description_zh": "跨会话记忆",
    "focus": "长期记忆",
    "resource_type": "plugin",
    "primary_category": "memory",
    "dimensions": ["memory"],
    "evidence": [{"dimension": "memory", "line": 1, "quote": "Long-term memory"}],
    "risk_notes": [],
}


class Tests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_analysis(GOOD, DOC, TAX)["decision"], "accept")

    def test_hallucinated_quote(self):
        bad = {
            **GOOD,
            "evidence": [
                {"dimension": "memory", "line": 1, "quote": "Guaranteed safe"}
            ],
        }
        with self.assertRaises(ValueError):
            validate_analysis(bad, DOC, TAX)

    def test_dimension_without_evidence(self):
        with self.assertRaises(ValueError):
            validate_analysis({**GOOD, "dimensions": ["memory", "identity"]}, DOC, TAX)

    def test_category_mismatch(self):
        with self.assertRaises(ValueError):
            validate_analysis({**GOOD, "primary_category": "social"}, DOC, TAX)

    def test_hold(self):
        self.assertEqual(
            validate_analysis({"decision": "hold"}, DOC, TAX)["decision"], "hold"
        )

    def test_catalog_integrity(self):
        cat = json.loads((ROOT / "data/catalog.json").read_text())
        ids = [x["id"] for x in cat["projects"]]
        self.assertEqual(len(ids), len(set(ids)))
        cats = {x["id"] for x in TAX["categories"]}
        dims = {x["id"] for x in TAX["dimensions"]}
        for r in cat["projects"]:
            self.assertIn(r["primary_category"], cats)
            self.assertTrue(set(r["dimensions"]) <= dims)
            self.assertTrue(r["source_url"].startswith("https://"))


if __name__ == "__main__":
    unittest.main()
