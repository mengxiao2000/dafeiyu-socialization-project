"""Partition repository searches by creation date and persist pending pages."""

import datetime as dt
import time
from urllib.parse import urlencode

START = "2008-01-01"
EXTRA = {
    "社区 · 中文名称": '"大肥鱼" in:name,description',
    "生态 · 养成": '"DSH" "养成" in:name,description,readme',
    "生态 · 角色扮演": '"DSH" "角色扮演" in:name,description',
    "生态 · 陪伴": '"DSH" "陪伴" in:name,description',
    "生态 · 生活": '"DSH" "日记" in:name,description',
    "生态 · 亲密": '"DeepSeek Harness" "亲密度" in:name,description,readme',
    "生态 · 英文": '"DeepSeek Harness" "companion" in:name,description',
    "生态 · 角色卡": '"DeepSeek Harness" "角色卡" in:name,description,readme',
    "生态 · 关系": '"大肥鱼" "关系" in:name,description,readme',
    "生态 · 习惯": '"DSH" "作息" in:name,description,readme',
}


def seed(queries, end):
    return [[name, START, end, 1] for name in queries]


def step(tasks, queries, fetch):
    name, lo, hi, page = tasks[0]
    q = queries[name] + f" fork:false archived:false created:{lo}..{hi}"
    data = fetch(
        "/search/repositories?"
        + urlencode(dict(q=q, per_page=100, page=page, sort="stars", order="desc"))
    )
    total = int(data["total_count"])
    if data.get("incomplete_results"):
        raise ValueError("partial GitHub response")
    rows = [
        x
        for x in data["items"]
        if not any(x.get(f) for f in ("private", "archived", "fork", "disabled"))
    ]
    if total > 950 and lo != hi:
        first = dt.date.fromisoformat(lo)
        last = dt.date.fromisoformat(hi)
        pivot = max(
            first, last - dt.timedelta(days=min(29, (last - first).days // 2 + 1))
        )
        tasks.pop(0)
        tasks.extend(
            [
                [name, lo, pivot.isoformat(), 1],
                [name, (pivot + dt.timedelta(days=1)).isoformat(), hi, 1],
            ]
        )
        return [], dict(
            group=name, first=lo, last=hi, page=page, total=total, split=True
        )
    if total > 1000:
        raise ValueError("daily result limit exceeded")
    if page * 100 < total and len(data["items"]) < 100:
        raise ValueError("truncated GitHub page")
    tasks.pop(0)
    if page * 100 < total:
        tasks.append([name, lo, hi, page + 1])
    return rows, dict(
        group=name, first=lo, last=hi, page=page, total=total, returned=len(rows)
    )


def advance(tasks, queries, fetch, budget, delay=2.3):
    rows = []
    report = []
    for _ in range(budget):
        if not tasks:
            break
        try:
            batch, entry = step(tasks, queries, fetch)
            rows.extend(batch)
            report.append(entry)
        except (ValueError, KeyError, TypeError, OSError) as err:
            report.append(dict(group=tasks[0][0], error=type(err).__name__))
            tasks.append(tasks.pop(0))
            if getattr(err, "code", None) in (403, 429):
                break
        time.sleep(delay)
    return rows, report
