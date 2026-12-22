"""Keep exact GitHub names. Apply scene descriptions only to reviewed versions."""

from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[1]


def sync(catalog):
    notes = json.loads((ROOT / "data/synopses.json").read_text())
    for x in catalog["projects"]:
        if x.get("last_checked_at") and x.get("status") == "approved":
            x.setdefault("first_listed_at", x["last_checked_at"])
        x["name"] = x["repo"].split("/", 1)[1]
        # v1.0 already recorded separate README evidence for both dimensions.
        if x.get("taxonomy_version") == "1.0":
            if x["primary_category"] == "growth":
                prefer_agency = x["id"] in {
                    "minedalang/dsh-dafeiyu-life",
                    "yuanstarstar/dafeiyu-hub",
                }
                x["primary_category"] = (
                    "agency"
                    if "agency" in x["dimensions"]
                    and (prefer_agency or "learning" not in x["dimensions"])
                    else "learning"
                )
            x["taxonomy_version"] = "1.1"
        note = notes.get(x["id"])
        if note and note["signature"] == x.get("analysis_signature"):
            x["description_zh"] = note["summary"]
            x["focus"] = note["tip"]
            x["synopsis_source"] = "editorial"
    return catalog


if __name__ == "__main__":
    import sys

    path = Path(sys.argv[1]) / "catalog.json"
    path.write_text(
        json.dumps(sync(json.loads(path.read_text())), ensure_ascii=False, indent=2)
        + "\n"
    )
