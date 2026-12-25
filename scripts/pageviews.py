"""Archive only aggregate page views from completed Beijing calendar days."""

import csv
import datetime as dt
import json
import sys
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import urlopen

from releases import BEIJING

START = dt.date(2026, 12, 25)
SCOPE = "mengxiao2000-dafeiyu-project-1506466621"
PRODUCTION = "https://mengxiao2000.github.io/dafeiyu-socialization-project/"


def validate(value):
    if type(value) is not int or not 0 <= value <= 2**53 - 1:
        raise ValueError("Invalid view count")
    return value


def read_count(day):
    url = f"https://abacus.jasoncameron.dev/get/{SCOPE}/pv-{day}"
    try:
        with urlopen(url, timeout=6) as response:
            return validate(json.loads(response.read(2048))["value"])
    except HTTPError as error:
        # Only the provider's missing-key response means no recorded views.
        if error.code == 404 and json.loads(error.read(2048)) == {
            "error": "Key not found"
        }:
            return 0
        raise


def load(data):
    path = data / "pageviews.json"
    rows = json.loads(path.read_text()) if path.exists() else {}
    for i, day in enumerate(sorted(rows)):
        if day != (START + dt.timedelta(days=i)).isoformat():
            raise ValueError("Unexpected gap in daily page views")
        validate(rows[day])
    return rows


def archive(data, today, fetch=read_count):
    rows = load(data)
    start = START + dt.timedelta(days=len(rows))
    for offset in range(min(14, (today - start).days)):
        day = (start + dt.timedelta(days=offset)).isoformat()
        try:
            rows[day] = validate(fetch(day))
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as error:
            print(f"::warning::Page views for {day} deferred ({type(error).__name__})")
            break
    path = data / "pageviews.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
    tmp.replace(path)
    return rows


def section(folder, rows):
    folder.mkdir(exist_ok=True)
    with (folder / "pageviews.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["日期（北京时间）", "全站浏览量（PV）"])
        writer.writerows(sorted(rows.items()))
    sample = {day: rows[day] for day in sorted(rows)[-7:]}
    link = (
        '<a href="pageviews.csv" download>下载每日浏览量 CSV</a>'
        if rows
        else "<small>首个统计日结束后归档</small>"
    )
    return f"""<section id="traffic" class="stats sheet" aria-labelledby="pv-title">
    <div class="stat-controls"><h2 id="pv-title">全站浏览量</h2>{link}</div>
    <div class="pv-values"><div>累计浏览<strong data-views>—</strong></div><div>今日浏览<strong id="pv-today">—</strong></div>
    <div>昨日浏览<strong id="pv-yesterday">—</strong></div></div>
    <p id="pv-status" role="status">自 {START} 起统计，按北京时间分日。</p>
    <div id="pv-days" hidden></div>
    <details><summary>浏览量怎么算？</summary>
    <p>正式站点每次打开或刷新页面计 1 次，搜索、排序和筛选不另计。重复访问会累加，浏览量与独立访客数不同。按北京时间从 {START} 开始记录，首日只覆盖上线后的时段。图表显示最近七天内有记录的日期。</p>
    <p>浏览器向 <a href="https://v2.jasoncameron.dev/abacus/" rel="noreferrer">Abacus</a> 发送项目标识和日期。该服务可见请求 IP 与浏览器信息。计数不使用 Cookie，不发送访问路径、搜索词或访客 ID。开启 DNT 或 GPC 时跳过计数。拦截、网络故障与自动请求可能影响结果。</p></details>
    <script type="application/json" id="pv-archive">{json.dumps(sample)}</script></section>"""


if __name__ == "__main__":
    archive(Path(sys.argv[1]), dt.datetime.now(BEIJING).date())
