"""One public changelog entry per workflow run, independent of the latest audit snapshot."""

import datetime as dt
import json
import os
import sys
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEIJING = dt.timezone(dt.timedelta(hours=8))


def local_time(entry):
    return dt.datetime.fromisoformat(entry["at"].replace("Z", "+00:00")).astimezone(
        BEIJING
    )


def read(path, default):
    return json.loads(path.read_text(encoding="utf8")) if path.exists() else default


def history(data):
    records = read(ROOT / "data/release-history.json", []) + read(
        data / "updates.json", []
    )
    unique = {int(x["id"]): x for x in records}
    return sorted(
        unique.values(), key=lambda x: (local_time(x), int(x["id"])), reverse=True
    )


def visible(catalog):
    return {
        str(x.get("github_repo_id") or x["id"]): x
        for x in catalog["projects"]
        if x["status"] in ("approved", "seed")
    }


def summary(before, after, review=None):
    old, new = visible(before), visible(after)
    additions = len(new.keys() - old.keys())
    removals = len(old.keys() - new.keys())
    changes = sum(
        new[k].get("stars") != old[k].get("stars") for k in old.keys() & new.keys()
    )
    desc = []
    if review and review.get("reviewed"):
        desc.append(f"审核 {review['reviewed']:,} 项")
    if additions:
        desc.append(f"新增 {additions:,} 项")
    if removals:
        desc.append(f"停止展示 {removals:,} 项")
    if changes:
        desc.append(f"{changes:,} 个项目的星标数有变化")
    if not desc:
        desc.append("收录数量和星标数均无变化")
    return "，".join(desc) + f"。当前收录 {len(new):,} 项。"


def record(data, run_id, event, at, previous, commit="", mode=None):
    file = data / "updates.json"
    rows = read(file, [])
    if any(int(x["id"]) == run_id for x in rows):
        return
    catalog = read(data / "catalog.json", None)
    review = read(data / "last-run.json", {})
    if review == read(previous / "last-run.json", {}):
        review = None
    title = "每日图鉴更新" if event == "schedule" else "图鉴数据更新"
    text = summary(read(previous / "catalog.json", {"projects": []}), catalog, review)
    if mode == "resume":
        title = "每日图鉴更新"
        text = (
            "已接续上次保存的审核结果，完成星标同步和快照归档。"
            + f"共收录 {len(visible(catalog)):,} 个项目。"
        )
    elif mode == "partial":
        title = "同步星标与仓库简介"
        text = "本次审核中断，已保存元数据快照，未重复调用模型。"
    elif event == "push":
        lines = commit.strip().splitlines()
        title = lines[0][:95] if lines else "网站更新"
        note = next(
            (
                line.removeprefix("更新说明：").strip()
                for line in lines[1:]
                if line.startswith("更新说明：")
            ),
            "",
        )
        if note:
            text = note
        elif not review:
            text = f"图鉴共收录 {len(visible(catalog)):,} 个项目。"
    elif event == "discovery":
        scan = read(data / "discovery.json", {})
        title = "候选仓库检索"
        text = f"新增候选 {scan.get('new_candidates', 0):,} 个，当前有 {scan.get('pending', 0):,} 个项目等待审核。"
    rows.append(dict(id=run_id, at=at, title=title, text=text))
    temp = file.with_suffix(".tmp")
    temp.write_text(
        json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    temp.replace(file)


if __name__ == "__main__":
    event = (
        "discovery"
        if os.environ.get("DISCOVERY_ONLY") == "true"
        else os.environ["GITHUB_EVENT_NAME"]
    )
    record(
        Path(sys.argv[1]),
        int(os.environ["GITHUB_RUN_ID"]),
        event,
        dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        Path(sys.argv[2]),
        subprocess.check_output(["git", "log", "-1", "--format=%B"], text=True),
        mode=os.getenv("MODE"),
    )
