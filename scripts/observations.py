"""One immutable, compressed observation per Beijing day. Keep the web index small."""

import csv
import datetime as dt
import gzip
import json
from pathlib import Path

from releases import BEIJING, read, visible

FIELDS = (
    "github_repo_id id repo status archived stars metadata_at github_description "
    "description_zh resource_type primary_category dimensions taxonomy_version "
    "first_listed_at last_checked_at pushed_at license commit source_url"
).split()


def day_of(stamp):
    return (
        dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        .astimezone(BEIJING)
        .date()
        .isoformat()
    )


def archive(data, day):
    return data / "snapshots" / (dt.date.fromisoformat(day).isoformat() + ".json.gz")


def load_day(data, day):
    with gzip.open(archive(data, day), "rt", encoding="utf8") as f:
        return json.load(f)


def observe(data, catalog, tax, day, at, run, partial=False):
    index = data / "observations.json"
    days = read(index, [])
    if days and days[-1]["day"] == day:
        if int(run) != days[-1]["run"] or not archive(data, day).is_file():
            raise ValueError("Observation already recorded or incomplete")
        return days[-1]
    if (days and days[-1]["day"] > day) or archive(data, day).exists():
        raise ValueError("Append observations in chronological order")
    rows = [{k: x.get(k) for k in FIELDS} for x in catalog["projects"]]
    rows.sort(key=lambda x: x["id"])
    for x in rows:
        x["categories"] = [
            c["id"]
            for c in tax["categories"]
            if c["id"] == x["primary_category"]
            or set(c["dimensions"]).intersection(x["dimensions"] or [])
        ]
        x["fresh"] = bool(
            x["metadata_at"]
            and day_of(x["metadata_at"]) == day
            and isinstance(x["stars"], int)
        )
    doc = dict(
        schema=1, day=day, captured_at=at, run=int(run), partial=partial, projects=rows
    )
    new = visible(doc)
    if not new or len(new) != sum(x["status"] in ("approved", "seed") for x in rows):
        raise ValueError("Empty or duplicate snapshot")
    old = visible(load_day(data, days[-1]["day"])) if days else {}
    counts = {
        c["id"]: sum(c["id"] in x["categories"] for x in new.values())
        for c in tax["categories"]
    }
    comparable = [
        k for k in new.keys() & old.keys() if new[k]["fresh"] and old[k]["fresh"]
    ]
    gains = [
        dict(
            repo=new[k]["repo"],
            stars=new[k]["stars"],
            delta=new[k]["stars"] - old[k]["stars"],
        )
        for k in comparable
        if new[k]["stars"] > old[k]["stars"]
    ]
    gains.sort(key=lambda x: (-x["delta"], -x["stars"], x["repo"]))
    row = dict(
        day=day,
        at=at,
        run=int(run),
        total=len(new),
        added=len(new.keys() - old.keys()) if days else None,
        removed=len(old.keys() - new.keys()) if days else None,
        categories=counts,
        fresh=sum(x["fresh"] for x in new.values()),
        comparable=len(comparable),
        hot=gains[:5],
        partial=partial,
    )
    path = archive(data, day)
    path.parent.mkdir(exist_ok=True)
    packed = gzip.compress(
        json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode(),
        compresslevel=6,
        mtime=0,
    )
    if json.loads(gzip.decompress(packed)) != doc:
        raise ValueError("Snapshot verification failed")
    with path.open("xb") as out:
        out.write(packed)
    days.append(row)
    index.write_text(json.dumps(days, ensure_ascii=False, indent=2) + "\n")
    return row


def export(folder, days, cats):
    folder.mkdir(exist_ok=True)
    (folder / "observations.json").write_text(json.dumps(days, ensure_ascii=False))
    with (folder / "daily.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "日期（北京时间）",
                "在册",
                "新增",
                "停止展示",
                "同步星标",
                "可比项目",
                "审核中断",
            ]
            + [c["label"] for c in cats.values()]
        )
        for d in days:
            writer.writerow(
                [
                    d[k]
                    for k in (
                        "day",
                        "total",
                        "added",
                        "removed",
                        "fresh",
                        "comparable",
                        "partial",
                    )
                ]
                + [d["categories"].get(k) for k in cats]
            )
