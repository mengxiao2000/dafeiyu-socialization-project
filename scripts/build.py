"""Build a portable directory of static pages from a validated public snapshot."""

import argparse, html, json, os, re, shutil
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape
from urllib.parse import urlsplit
from sync_catalog import sync
import admission
from releases import history, local_time
import observations
import pageviews
import hashlib
from visibility import (
    HOME,
    SIZE,
    TOPICS,
    SECTIONS,
    metadata,
    feature,
    collections_for,
    first_seen,
)

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--data", type=Path, default=ROOT / "data")
parser.add_argument("--out", type=Path, default=ROOT / "dist")
parser.add_argument("--site-url", default=os.getenv("SITE_URL", ""))
args = parser.parse_args()
DATA, OUT = args.data, args.out
base = args.site_url.rstrip("/")
repo = os.getenv("GITHUB_REPOSITORY", "mengxiao2000/dafeiyu-socialization-project")
gh = "https://github.com/" + repo


def read(name):
    return json.loads((DATA / name).read_text(encoding="utf8"))


def E(v):
    return html.escape(str(v), quote=True)


catalog = sync(read("catalog.json"))
taxonomy = read("taxonomy.json")
projects = [x for x in catalog["projects"] if x["status"] in ("seed", "approved")]
cats = {c["id"]: c for c in taxonomy["categories"]}
dims = {d["id"]: d for d in taxonomy["dimensions"]}
types = {
    "plugin": "插件",
    "system": "综合系统",
    "template": "人设模板",
    "guide": "教程与研究",
}


def validate(x):
    gate = x.get("admission", {})
    if (
        x["status"] != "approved"
        or gate.get("version") != admission.VERSION
        or not gate.get("scene")
        or not gate.get("quote")
        or not gate.get("url", "").startswith(
            "https://github.com/" + x["repo"] + "/blob/" + x["commit"] + "/"
        )
        or not re.search(r"#L[1-9][0-9]*$", gate.get("url", ""))
    ):
        raise ValueError("Missing direct companion evidence: " + x["id"])
    if (
        not re.fullmatch(r"[a-z0-9_.-]+/[a-z0-9_.-]+", x["id"])
        or x["id"] != x["repo"].lower()
    ):
        raise ValueError("Invalid repository")
    if not set(x["dimensions"]) <= dims.keys() or not set(
        cats[x["primary_category"]]["dimensions"]
    ).intersection(x["dimensions"]):
        raise ValueError("Invalid category")
    if x["resource_type"] not in types:
        raise ValueError("Invalid resource type")
    for url in [x["source_url"]] + [e["url"] for e in x["evidence"]]:
        u = urlsplit(url)
        if u.scheme != "https" or not (
            u.hostname == "github.com" or (u.hostname or "").endswith(".github.io")
        ):
            raise ValueError("Invalid source")
    if x["status"] == "approved" and {e["dimension"] for e in x["evidence"]} != set(
        x["dimensions"]
    ):
        raise ValueError("Missing evidence")


for x in projects:
    validate(x)
if not projects or len({x["id"] for x in projects}) != len(projects):
    raise ValueError("Empty or duplicate catalog")


def slug(x):
    return x["id"].replace("/", "--")


def detail(x):
    return "p/" + slug(x) + "/index.html"


if len(set(map(slug, projects))) != len(projects):
    raise ValueError("Duplicate URL")
# Remove obsolete detail pages in our own output only.
if OUT.resolve() == (ROOT / "dist").resolve() and (OUT / "index.html").is_file():
    for page in (OUT / "p").glob("*--*/index.html"):
        page.unlink()
    for page in (OUT / "page").glob("*/index.html"):
        page.unlink()
    for filename in ("sitemap.xml", "robots.txt"):
        (OUT / filename).unlink(missing_ok=True)
paths = {
    "bookmark": "M6 3h12a1 1 0 0 1 1 1v17l-7-4-7 4V4a1 1 0 0 1 1-1Z",
    "plus": "M12 5v14M5 12h14",
    "search": "M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0Zm-2 5.5 5 5",
    "down": "m6 9 6 6 6-6",
    "right": "M4 12h16m-6-6 6 6-6 6",
    "back": "M20 12H4m6-6-6 6 6 6",
    "close": "M6 6l12 12M6 18 18 6",
    "external": "M7 17 18 6M7 6h11v11",
    "compare": "M10 5H3v14h7zM14 5h7v14h-7z",
    "grid": "M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z",
    "list": "M3 5h1m4 0h13M3 12h1m4 0h13M3 19h1m4 0h13",
    "sort": "M8 20V4L4 8m12-4v16l4-4",
    "filter": "M3 5h18l-7 8v5l-4 2v-7z",
    "star": "m12 2 3 6.4 7 .9-5.1 4.9 1.3 7-6.2-3.5-6.2 3.5 1.3-7L2 9.3l7-.9Z",
    "check": "m4 12 5 5L20 6",
    "book": "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5Q17 3 12 6v14",
    "copy": "M9 9h12v12H9zM5 15H3V3h12v2",
}


def ic(key):
    return f'<svg class="ic {key}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="{paths[key]}"/></svg>'


def sprite(name, root=""):
    return f'<img class="sprite" src="{root}assets/{name}.svg" alt="">'


navs = [
    ("index.html", "资源图鉴"),
    ("topics/index.html", "专题"),
    ("guides/index.html", "养成指南"),
    ("taxonomy/index.html", "分类方法"),
    ("stats/index.html", "统计"),
    ("updates/index.html", "更新日志"),
]
pages = []
views = pageviews.load(DATA)
view_start = pageviews.START
next_day = view_start + pageviews.dt.timedelta(days=len(views))
view_script = f'data-since="{view_start}" data-next="{next_day}" data-total="{sum(views.values())}" data-scope="{pageviews.SCOPE}" data-site="{pageviews.PRODUCTION}"'


def write(
    rel,
    title,
    body,
    depth=0,
    desc=None,
    project=None,
    links=(),
    directory=False,
):
    root = "../" * depth
    nav = "".join(
        f'<a {"aria-current=page" if rel == url or ((directory or project) and i == 0) or (rel.startswith("topics/") and i == 1) else ""} href="{root + url}">{text}</a>'
        for i, (url, text) in enumerate(navs)
    )
    head_tags = metadata(
        base, rel, title, desc or SECTIONS[rel.split("/")[0]], project, links
    )
    if depth and not directory:
        body = f'<main class="wrap page"><a class="back" href="{root}index.html">{ic("back")} 返回图鉴</a>{body}</main>'
    doc = f'''<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{head_tags}
<link rel="icon" href="{root}assets/lab.svg"><link rel="stylesheet" href="{root}assets/style.css?v=8"><script src="{root}assets/app.js?v=6" defer></script>
<script src="{root}assets/views.js" {view_script} defer></script></head>
<body><header><div class="wrap top"><a class="brand" href="{root}index.html">{sprite("lab", root)}<b>Dafeiyu <span>Socialization Project</span></b></a>
<nav>{nav}</nav><div class="actions"><a class="saved" href="{root}index.html?saved=1" aria-label="我的收藏">{ic("bookmark")}<span>我的收藏</span></a>
<a class="cta" href="{root}submit/index.html">{ic("plus")}提交资源</a></div></div></header>
{body}
<footer><div class="wrap"><div>大肥鱼社会化计划 · Dafeiyu Socialization Project<small>每天更新 · <a href="{root}taxonomy/index.html#art">插画署名与许可</a></small><a class="pv-link" href="{root}stats/index.html#traffic">全站浏览 <b data-views>—</b> 次</a></div><div><a href="{root}updates/index.html">更新日志</a><a href="{root}topics/index.html">养成专题</a><a href="{root}catalog.json">公开数据</a><a href="{E(gh)}">GitHub {ic("external")}</a></div></div></footer>
<div id="toast" role="status" hidden></div></body></html>'''
    target = OUT / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(doc, encoding="utf8")
    pages.append(rel)


# Founding collection art. Names always come from GitHub, never from the model.
covers = {
    "alterssss/dsh-bili-whale": "lab",
    "scorp1o117/dsh-soul-md": "identity",
    "morgiana-v3/dsh-feed-the-seek": "affect",
    "wxy11117/dsh-memory": "memory",
    "mochi-fish/dsh-fish": "learning",
    "aureth-labs/dsh-aurabot": "social",
    "chenkezhen480/dsh-world": "star",
    "cactusisland/dafeiyu": "book",
    "lidu-china/dsh-dafeiyu-emotion": "expression",
    "yuanstarstar/dafeiyu-hub": "lab",
}


def cover(x):
    return x["repo"].split("/", 1)[1], covers.get(x["id"], x["primary_category"])


def categories(x):
    first = x["primary_category"]
    return [first] + [
        k
        for k, v in cats.items()
        if k != first and set(v["dimensions"]).intersection(x["dimensions"])
    ]


def bookmark(x):
    return f'<button type="button" class="save" data-save="{x["id"]}" aria-label="收藏 {E(cover(x)[0])}" aria-pressed="false">{ic("bookmark")}</button>'


def status(x):
    return "文档双审通过" if x["status"] == "approved" else "初始收录，待复核"


def card(x):
    name, pic = cover(x)
    labels = categories(x)
    original = x.get("github_description") or "作者尚未填写仓库简介"
    delta = x.get("star_delta_7d")
    since = x.get("star_window_start")
    metric = f"{delta:+,}" if delta else ("0" if delta == 0 else "待采集")
    period = f"自 {since[:10]} 起的星标净变化" if since else "等待下一次快照"
    tags = "".join(f'<span class="tag {k}">{cats[k]["label"]}</span>' for k in labels)
    if len(labels) > 3:
        tags += f'<span class="more" title="{"、".join(cats[k]["label"] for k in labels[3:])}">+{len(labels) - 3}</span>'
    stars = f"{x['stars']:,}" if x.get("stars") is not None else "待核实"
    return f'''<article class="item" data-id="{x["id"]}" data-name="{E(name)}" data-tags="{" ".join(labels)}" data-dims="{" ".join(x["dimensions"])}" data-type="{x["resource_type"]}" data-date="{E(x.get("last_checked_at") or "")}" data-stars="{x.get("stars") or 0}" data-delta="{delta if delta is not None else ""}">
<div class="itemhead"><div class="avatar {pic}">{sprite(pic)}</div><div class="identitytext"><h3><a href="{detail(x)}">{E(name)}</a></h3><small>{E(x["repo"].split("/")[0])}</small></div>{bookmark(x)}</div>
<p class="original" dir="auto">{E(original)}<span class="match" hidden></span></p><div class="tags">{tags}<span class="kind">{types[x["resource_type"]]}</span></div>
<div class="bottom"><span title="GitHub Stars">{ic("star")}<span class="star-count">{stars}</span><em title="{E(period)}">{metric}</em></span><button class="compare" aria-pressed="false">{ic("plus")}对比</button></div></article>'''


rank = list(covers)
ordered = sorted(projects, key=lambda x: rank.index(x["id"]) if x["id"] in rank else 99)
tabs = "".join(
    f'<button data-cat="{k}" aria-pressed="{str(k == "all").lower()}">{sprite(k)}{v["label"]}</button>'
    for k, v in {"all": {"label": "全部"}, **cats}.items()
)


def select(key, label, options, icon):
    return (
        f'<label class="select">{ic(icon)}<select id="{key}" aria-label="{label}">'
        + "".join(f'<option value="{k}">{v}</option>' for k, v in options.items())
        + f"</select>{ic('down')}</label>"
    )


typebox = select(
    "type",
    "资源类型",
    {
        "all": "全部类型",
        **{
            k: v
            for k, v in types.items()
            if any(x["resource_type"] == k for x in projects)
        },
    },
    "filter",
)
sortbox = select(
    "sort",
    "资源排序",
    {
        "default": "默认排序",
        "hot": "最近热门",
        "stars": "星标最多",
        "added": "最近收录",
        "recent": "最近检查",
        "name": "名称排序",
    },
    "sort",
)
starts = [x["star_window_start"][:10] for x in projects if x.get("star_window_start")]
first = min(starts) if starts else ""
sort_note = (
    f"按近 7 天 GitHub 星标净增量排序，增量相同时总星标高的在前。最早快照为 {first}，新收录项目从首次记录起算。"
    if first
    else "正在积累星标快照，暂按星标总数排序。"
)
body = f"""<main><section class="hero" aria-labelledby="project-name">
<div class="sea" aria-hidden="true"><div class="surf"></div></div>
<div class="wrap scene">
<div class="intro">
<h1 id="project-name">大肥鱼<span>社会化计划</span></h1>
<p>从记住第一句话，到交上第一个朋友。<br><span>探索大肥鱼的养成插件与开源项目。</span></p>
</div>
<div class="finder">
<label class="searchbox">{ic("search")}<input type="search" id="search" aria-label="搜索资源" placeholder="想让她做什么？也可以搜仓库名" aria-describedby="search-help"><kbd>/</kbd></label>
<div class="examples" aria-label="搜索示例"><span>试试</span><button>主动找我聊天</button><button>记住我的喜好</button><button>写日记</button></div>
<span id="search-help" class="visually-hidden">可输入仓库名、GitHub 链接或常见养成场景。用空格组合多个条件。</span></div>
<div class="pod">
<div class="drift" aria-hidden="true"><i></i><i></i><i></i><i></i><i></i><i></i><b></b><b></b><b></b><b></b></div>
<img class="whale" src="assets/friendship.webp" alt="一只蓝色大肥鱼游出水面，变成好奇的鲸鱼娘，学着记日记，最后和新朋友击掌" width="1983" height="793" fetchpriority="high">
</div>
<button type="button" class="motion" hidden aria-label="暂停动效" title="暂停动效"><svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true" fill="currentColor"><path d="M5 4h3v12H5zm7 0h3v12h-3z"/><path d="M6 3.5V16.5L16 10Z"/></svg></button>
</div></section>
<div class="wrap catalog"><div class="tabs" aria-label="功能分类">{tabs}</div>
<section id="resources"><div class="toolbar"><h2><span id="heading">全部资源</span><span id="count" aria-live="polite">{len(projects)}</span></h2>
<button id="reset" hidden>重置筛选</button><div class="filters">{typebox}{sortbox}
<div class="layout"><button aria-label="网格视图" data-view="grid" aria-pressed="true">{ic("grid")}</button><button aria-label="列表视图" data-view="list" aria-pressed="false">{ic("list")}</button></div></div></div>
<p id="hot-note" hidden>{E(sort_note)}</p><p id="match-note" hidden></p><div id="items"><!--cards--></div><p id="load-state" role="status" hidden></p><!--pager-->
<div id="empty" hidden>{sprite("lab")}<h3></h3><button class="cta" id="clear">查看全部资源</button></div></section>
<div class="tray" hidden><span></span><button id="show" class="cta">七维对比</button><button id="cancel" aria-label="清空对比">{ic("close")}</button></div>
<dialog><div class="dialoghead"><h2>七维功能对比</h2><button aria-label="关闭对比">{ic("close")}</button></div><div class="scroll"><table><thead></thead><tbody>{"".join(f'<tr data-dim="{k}"><th>{v["label"]}</th></tr>' for k, v in dims.items())}</tbody></table></div><p>✓ 有文档依据　— 尚未确认</p><a href="taxonomy/index.html">了解分类方法 {ic("right")}</a></dialog>
</div></main>"""


def route(n):
    return "index.html" if n == 1 else f"page/{n}/index.html"


def pager(n, total, root):
    numbers = sorted({1, total, *range(max(1, n - 2), min(total, n + 2) + 1)})
    parts = []
    if n > 1:
        parts.append(f'<a rel="prev" href="{root + route(n - 1)}#resources">上一页</a>')
    for i, num in enumerate(numbers):
        if i and num > numbers[i - 1] + 1:
            parts.append("<span>…</span>")
        current = ' aria-current="page"' if n == num else ""
        parts.append(f'<a{current} href="{root + route(num)}#resources">{num}</a>')
    if n < total:
        parts.append(f'<a rel="next" href="{root + route(n + 1)}#resources">下一页</a>')
    return '<div id="pager" aria-label="资源分页">' + "".join(parts) + "</div>"


def listing(x):
    return [
        x["repo"],
        x.get("github_description"),
        cover(x)[1],
        categories(x),
        x["dimensions"],
        x["resource_type"],
        x.get("stars"),
        x.get("star_delta_7d"),
        x.get("star_window_start"),
        x["last_checked_at"],
        first_seen(x),
    ]


def proof(x):
    return [
        x["admission"]["scene"],
        list(
            dict.fromkeys(
                [x["admission"]["quote"]] + [e["quote"] for e in x["evidence"]]
            )
        ),
        x["description_zh"] + " " + x.get("focus", ""),
    ]


def save_index(name, values):
    raw = json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
    suffix = hashlib.sha256(raw).hexdigest()[:12]
    (OUT / (name + ".json")).write_bytes(raw)
    return name + ".json?v=" + suffix


OUT.mkdir(parents=True, exist_ok=True)
cards_file = save_index(
    "cards",
    {
        "labels": {k: v["label"] for k, v in cats.items()},
        "dims": {k: v["label"] for k, v in dims.items()},
        "types": types,
        "rows": [listing(x) for x in ordered],
    },
)
search_file = save_index("proofs", {x["id"]: proof(x) for x in ordered})
total = (len(ordered) + SIZE - 1) // SIZE
for n in range(1, total + 1):
    root = "../../" if n > 1 else ""
    section = ordered[(n - 1) * SIZE : n * SIZE]
    landing = (
        body.replace('src="assets/', f'src="{root}assets/')
        .replace('href="topics/', f'href="{root}topics/')
        .replace('href="taxonomy/', f'href="{root}taxonomy/')
        .replace(
            'id="items"',
            f'id="items" data-root="{root}" data-page="{n}" data-size="{SIZE}" data-files="{cards_file} {search_file}"',
        )
    )
    grid = (
        "".join(card(x) for x in section)
        .replace('src="assets/', f'src="{root}assets/')
        .replace('href="p/', f'href="{root}p/')
    )
    landing = landing.replace("<!--cards-->", grid).replace(
        "<!--pager-->", pager(n, total, root)
    )
    title = HOME if n == 1 else f"大肥鱼开源项目图鉴 · 第 {n} 页"
    desc = f"按使用场景查找 {len(projects):,} 个大肥鱼、鲸鱼娘与 DeepSeek Harness 开源项目，比较长期记忆、主动聊天、桌宠互动等能力，查看原始简介和文档依据。"
    if n > 1:
        desc = (
            f"资源图鉴第 {n} 页，从 {section[0]['repo']} 到 {section[-1]['repo']}。"
            + desc
        )
    write(
        route(n),
        title,
        landing,
        2 if n > 1 else 0,
        desc,
        links=[(x["repo"], detail(x)) for x in section],
        directory=True,
    )


def source(url, text):
    return f'<a target="_blank" rel="noopener noreferrer" href="{E(url)}">{E(text)} {ic("external")}</a>'


def block(title, body):
    return f'<section class="panel"><h2>{E(title)}</h2>{body}</section>'


groups = collections_for(projects, catalog["updated_at"])


def topic_link(k, prefix):
    pic, title, desc, _, _ = TOPICS[k]
    return f'<a class="subject" href="{prefix}{k}/index.html">{sprite(pic, prefix + "../")}<h2>{title}</h2><p>{desc}</p><b>浏览专题 {ic("right")}</b></a>'


intro = "从第一次设置昵称，到她主动发来一条消息，按你想体验的相处方式找项目。"
write(
    "topics/index.html",
    "大肥鱼养成专题",
    f'<div class="title">{sprite("lab", "../")}<h1>大肥鱼养成专题</h1></div><p class="lead">{intro}</p><div class="subjects">'
    + "".join(topic_link(k, "") for k in TOPICS)
    + "</div>",
    1,
    intro,
    links=[(val[1], "topics/" + k + "/index.html") for k, val in TOPICS.items()],
)
for k, (pic, title, intro, advice, query) in TOPICS.items():
    group = groups[k]
    visible = group[:24]
    body = f'<div class="title">{sprite(pic, "../../")}<h1>{title}</h1></div><p class="lead">{intro}</p>'
    body += block(
        "怎么看这份榜单" if k in ("new", "hot") else "怎么挑选",
        f'<p>{advice}</p><a href="../../{E("guides/index.html" if k == "start" else "index.html" + query)}">{"查看分步养成指南" if k == "start" else "去图鉴筛选和对比"} {ic("right")}</a>',
    )
    note = f"共 {len(group):,} 项" + ("，展示前 24 项" if len(group) > 24 else "")
    if k not in ("new", "hot"):
        note += " · 按 GitHub 星标排序"
    body += f'<div class="subjecthead"><h2>相关项目</h2><small>{note}</small></div><div class="picks">'
    for x in visible:
        metric = f"{x['stars'] or 0:,} ★"
        if k == "hot":
            metric = f"{x['stars'] or 0:,} ★ · 净增 {x['star_delta_7d']:+,}"
        if k == "new":
            metric = first_seen(x)[:10] + " 收录"
        body += f'<a class="pick" href="../../{detail(x)}"><small>{E(x["repo"].split("/")[0])} · {E(metric)}</small><h3>{E(cover(x)[0])}</h3><p>{E(x["admission"]["scene"])}</p></a>'
    if not group:
        body += "<p>这期暂无符合条件的项目，可以看看其他专题。</p>"
    body += '</div><a class="back" href="../index.html">查看全部养成专题 →</a>'
    write(
        "topics/" + k + "/index.html",
        title,
        body,
        2,
        intro,
        links=[(x["repo"], detail(x)) for x in visible],
    )

for x in projects:
    name, pic = cover(x)
    ds = "".join(
        f'<div class="row"><span>{v["label"]}</span>'
        + ("<b>有文档依据</b>" if k in x["dimensions"] else "未确认")
        + "</div>"
        for k, v in dims.items()
    )
    evidence = "".join(
        f"<li>{source(e['url'], dims[e['dimension']]['label'] + ' · ' + e['note'].split(' · ')[-1] if 'dimension' in e else e['note'])}<blockquote>{E(e.get('quote', ''))}</blockquote></li>"
        for e in x["evidence"]
    )
    gate = x["admission"]
    relevance = block(
        "与养成的关系",
        f"<p>{E(gate['scene'])}</p><blockquote>{E(gate['quote'])}</blockquote>"
        + source(gate["url"], "查看 README 原文"),
    )
    risks = "".join(f"<li>{E(r)}</li>" for r in x.get("risk_notes", []))
    info = "".join(
        f'<div class="row"><span>{k}</span>{E(v if v is not None else "未核实")}</div>'
        for k, v in [
            ("资源类型", types[x["resource_type"]]),
            ("主分类", cats[x["primary_category"]]["label"]),
            ("清单版本", x.get("version")),
            (
                "GitHub 星标",
                f"{x['stars']:,}" if x.get("stars") is not None else "待核实",
            ),
            ("星标同步", (x.get("metadata_at") or "待同步")[:10]),
            ("许可证", x.get("license")),
            ("检查日期", (x.get("last_checked_at") or "")[:10]),
            ("审核状态", status(x)),
        ]
    )
    tips = block("使用提示", f"<ul>{risks}</ul>") if risks else ""
    body = f"""<div class="title">{sprite(pic, "../../")}<h1>{E(name)}</h1>{bookmark(x)}</div>
    <div class="columns"><div>{block("使用场景", f"<p>{E(x['description_zh'])}</p><p class='tip'>{E(x['focus'])}</p>" + source(x["source_url"], x["repo"]))}
    {relevance}
    {block("文档证据", f"<ul>{evidence}</ul>")}
    {tips}</div>
    <aside>{block("七维功能档案", ds + '<p>未确认表示当前文档证据不足。</p><a href="../../taxonomy/index.html">查看分类依据 →</a>')}{block("资源信息", info)}</aside></div>"""
    related = [
        k
        for k in ("chat", "memory", "life", "desktop", "messaging", "start", "plugins")
        if x in groups[k]
    ]
    if related:
        body += block(
            "相关养成专题",
            "".join(
                f'<a class="guide" href="../../topics/{k}/index.html">{TOPICS[k][1]} {ic("right")}</a>'
                for k in related[:3]
            ),
        )
    title = f"{name}｜{feature(x, cats)} · {x['repo'].split('/')[0]}"
    write(detail(x), title, body, 2, x["description_zh"], project=x)
refs = [
    ("Park et al. (2023) · Generative Agents", "https://arxiv.org/abs/2304.03442"),
    (
        "Wang et al. (2024) · Autonomous Agents Survey",
        "https://doi.org/10.1007/s11704-024-40231-1",
    ),
    (
        "Tseng et al. (2024) · Two Tales of Persona",
        "https://aclanthology.org/2024.findings-emnlp.969/",
    ),
    (
        "Hu et al. (2025) · Memory in the Age of AI Agents",
        "https://arxiv.org/abs/2512.13564",
    ),
    (
        "Guzman & Lewis (2020) · Human–Machine Communication",
        "https://doi.org/10.1177/1461444819858691",
    ),
    ("Zhou et al. (2024) · SOTOPIA", "https://arxiv.org/abs/2310.11667"),
    (
        "Nickerson et al. (2013) · Taxonomy Development",
        "https://doi.org/10.1057/ejis.2012.26",
    ),
]


def head(pic, title):
    return f'<div class="title">{sprite(pic, "../")}<h1>{title}</h1></div>'


body = (
    head("book", "分类方法")
    + block(
        "哪些项目会收录",
        "<p>先看项目是否属于 DeepSeek Harness 或大肥鱼社区，再看文档能否举出具体的养成场景。两个条件都满足，才进入七维分类。</p><p>比如，鲸鱼娘隔几天还记得你不喝咖啡，下次聊天时会换一种推荐。这个场景体现了你们相处的连续性。只保存编程任务进度、检索会话日志或转发消息的工具不收录。</p>",
    )
    + block(
        "社会性智能体养成框架 · SACF v" + taxonomy["version"],
        "<p>本站根据资源如何维持角色的连续性、推动成长和支持社会交互来分类。三个层次会相互影响。每个项目有一个主分类，也会出现在其他有文档依据的维度里。</p><p>学习看经历如何改变后续行为，自主看角色何时能自己发起行动。比如，每晚主动写日记属于自主。根据日记里的反馈调整下一次选择，则体现学习。</p>",
    )
)
for layer in dict.fromkeys(d["layer"] for d in dims.values()):
    content = ""
    for key, d in dims.items():
        if d["layer"] != layer:
            continue
        cat = next(k for k, v in cats.items() if key in v["dimensions"])
        content += f'<h3><a href="../index.html?category={cat}">{sprite(cat, "../")}{d["label"]} {ic("right")}</a></h3><p>{E(d["definition"].replace("；", "。"))}</p>'
    body += block(layer, content)
body += block(
    "延伸阅读",
    "<ul>" + "".join(f"<li>{source(url, name)}</li>" for name, url in refs) + "</ul>",
)
body += block(
    "收录与更新方式",
    "<p>每天北京时间 10:17 启动，15:37 和 21:47 检查是否需要补跑。图鉴从 GitHub、社区插件目录、npm 和投稿中查找新项目，同步仓库简介和星标。每周补查历史仓库和项目引用，每月分批复核已收录项目。</p>"
    "<p>DeepSeek Flash 先核实生态关联和具体养成场景，再分类并复核原文。详情页链接到对应版本的 README。审核依据为公开文档，每日最多检查 80 个仓库，其中最多 50 个进入模型审核。</p>"
    + source(gh + "/blob/catalog-data/data/discovery.json", "检索明细")
    + "　"
    + source(gh + "/blob/catalog-data/data/backfill.json", "历史审核")
    + "　"
    + source(gh + "/blob/catalog-data/data/coverage.json", "补查与投稿统计"),
)
body += '<section class="panel" id="art"><h2>插画与角色设定</h2>' + (
    "<p>《大肥鱼交朋友》画的是一只小鲸鱼从初识世界、记下日常到结交朋友的过程。本站使用 AI 辅助改编，新增成长阶段、水手服造型、动作与场景。</p><p>"
    + source("https://space.bilibili.com/4456176", "上善无形")
    + " 创作了鲸鱼娘原始形象，"
    + source("https://www.pixiv.net/artworks/148186519", "ZipZipPipe")
    + " 加入 DeepSeek 元素，"
    + source("https://github.com/YunYueSama/codex-deepseek-pet", "YunYueSama")
    + " 提供 Q 版设定参考。封面参考了 "
    + source(
        "https://github.com/xiaoweigen/deepseek-dafeiyu-assets/blob/7e7a888845877b30314d36a7f274dc3bd6f330b1/images/base-six-views.png",
        "xiaoweigen 的基础六视图",
    )
    + "。</p><p>封面、分享图和项目介绍头图按 "
    + source(
        "https://creativecommons.org/licenses/by-nc-sa/4.0/deed.zh-hans",
        "CC BY-NC-SA 4.0",
    )
    + " 共享，使用时请署名，仅限非商业用途，改编作品以相同方式共享。</p>"
    + source(
        "https://github.com/xiaoweigen/deepseek-dafeiyu-assets/blob/7e7a888845877b30314d36a7f274dc3bd6f330b1/NOTICE.md",
        "完整署名与来源",
    )
    + "</section>"
)
write("taxonomy/index.html", "分类方法", body, 1)
guides = [
    (
        "让它记住上次聊过的事",
        "先用虚构信息做一次跨会话测试。告诉角色一个偏好，新开会话后观察它能否在相关话题中主动想起。修改这条偏好，再看旧记录会不会被覆盖。安装前查清记忆存在哪里，能否导出和删除。",
        ["memory"],
    ),
    (
        "让角色保持自己的说话方式",
        "选一张人设卡，写清称呼、语气和交流边界。分别在闲聊和任务场景里观察它如何回应。更换工作区后再试一次，检查角色设置是否隔离。",
        ["identity", "expression"],
    ),
    (
        "留意心情如何变化",
        "同一个玩笑，角色今天和明天会作何反应？看看心情由什么事件触发，过多久会回到平常状态。",
        ["affect"],
    ),
    (
        "观察学习怎样改变选择",
        "告诉她这次推荐的视频为什么不合口味。等下次再聊起同类内容，看看她是否用之前的反馈调整了选片习惯。",
        ["learning"],
    ),
    (
        "让她自己安排一天",
        "试试让她按作息浏览视频、写日记或发起聊天。先了解每项活动的触发条件、频率和暂停方式。",
        ["agency"],
    ),
    (
        "给社交设置边界",
        "先在测试会话中确认角色能区分不同对象。启用群聊前，检查私聊记忆是否隔离，主动消息是否需要确认，并保留一键停止外发的方式。",
        ["social"],
    ),
]
body = head("learning", "养成指南")
for title, desc, choices in guides:
    body += block(
        title,
        f"<p>{desc}</p>"
        + "".join(
            f'<a class="guide" href="../index.html?category={key}">{sprite(key, "../")}浏览{cats[key]["label"]}资源 {ic("right")}</a>'
            for key in choices
        ),
    )
write("guides/index.html", "养成指南", body, 1)
days = observations.read(DATA / "observations.json", [])
observations.export(OUT / "stats", days, cats)
body = head("lab", "图鉴统计")
if days:
    labels = {k: v["label"] for k, v in cats.items()}
    payload = json.dumps(dict(days=days, labels=labels), ensure_ascii=False).replace(
        "<", r"\u003c"
    )
    options = "".join(
        f'<option value="{d["day"]}">{d["day"]}</option>' for d in reversed(days)
    )
    metrics = "".join(
        f'<option value="{k}">{E(v)}项目</option>' for k, v in labels.items()
    )
    body += f"""<div class="stats">
    <div class="stat-controls"><label>观测日期 <select id="stat-day">{options}</select></label>
    <a href="daily.csv" download>下载统计表 CSV {ic("external")}</a></div>
    <p id="interval"></p>
    <div id="totals" aria-live="polite"></div>
    <div class="stat-grid">
    <section class="sheet"><div class="stat-controls"><h2>收录趋势</h2>
    <select id="metric" aria-label="趋势指标"><option value="total">全部项目</option><option value="added">新增项目</option><option value="removed">停止展示</option>{metrics}</select></div>
    <div id="plot"></div><p id="plot-note"></p></section>
    <section class="sheet"><h2>七个维度</h2><p>按首页分类统计，同一项目可计入多个维度。</p><div id="breakdown"></div></section>
    </div>
    <section class="sheet"><div class="stat-controls"><h2>星标增长榜</h2><a href="../topics/hot/index.html">近七天热门 {ic("right")}</a></div>
    <p id="ranking-note"></p><ol id="ranking"></ol></section>
    <section class="sheet"><h2>每日快照</h2>
    <p>按北京时间归档。新增包括恢复展示的项目，首日仅作基线。点击日期查看当天统计，下载文件包含仓库简介、分类、状态和星标采集时间。</p>
    <div class="snapshot-scroll"><table><thead><tr><th>日期</th><th>在册</th><th>新增</th><th>停止展示</th><th>星标已同步</th><th>数据文件</th></tr></thead><tbody>"""
    for d in reversed(days):
        day = d["day"]
        path = (
            "https://raw.githubusercontent.com/"
            + repo
            + "/catalog-data/data/snapshots/"
            + day
            + ".json.gz"
        )
        cells = "".join(
            f"<td>{d[k] if d[k] is not None else '—'}</td>"
            for k in ("total", "added", "removed", "fresh")
        )
        flag = "（审核中断）" if d["partial"] else ""
        body += f'<tr><td><button data-day="{day}">{day}</button>{flag}</td>{cells}<td><a href="{E(path)}">JSON.gz</a></td></tr>'
    body += f"""</tbody></table></div><div class="stat-links"><a href="observations.json">统计数据 JSON</a>
    <a href="{E(gh)}/tree/catalog-data/data/snapshots">历史归档 {ic("external")}</a></div></section>
    <script type="application/json" id="observations">{payload}</script>
    <script src="../assets/stats.js" defer></script></div>"""
else:
    body += block("每日快照", "<p>首份观测记录归档后，这里会显示收录与星标变化。</p>")
body += pageviews.section(OUT / "stats", views)
write("stats/index.html", "图鉴统计", body, 1)
body = head("memory", "更新日志")
body += '<ol class="releases">'
for entry in history(DATA):
    when = local_time(entry)
    url = gh + "/actions/runs/" + str(int(entry["id"]))
    body += f"""<li id="update-{int(entry["id"])}">
    <article><div class="release-byline">
    <time datetime="{when.isoformat()}" title="北京时间">{when:%Y 年 %m 月 %d 日　%H:%M}</time>
    <a href="{E(url)}" aria-label="查看{when:%m月%d日 %H:%M}发布记录">发布记录 {ic("external")}</a>
    </div><h2>{E(entry["title"])}</h2>
    <p>{E(entry["text"])}</p></article></li>"""
body += "</ol>"
write("updates/index.html", "更新日志", body, 1)
body = (
    head("social", "提交资源")
    + block(
        "推荐开源项目",
        '<p>欢迎推荐与大肥鱼智能体养成相关的公开 GitHub 仓库。请写明它支持哪些养成功能，并附上 README 中的相关段落。自动审核只读取仓库的公开内容。</p><p>投稿会公开显示，请勿提交密钥、聊天记录或个人资料。提交后，项目会进入待核查队列。</p><a class="cta" href="'
        + E(gh)
        + '/issues/new?template=resource.yml">前往 GitHub 投稿 '
        + ic("external")
        + "</a>",
    )
    + block(
        "反馈纠错",
        "<p>发现描述错误、链接失效或需要申请移除时，请附上本站详情页和相关公开依据。</p>"
        + source(gh + "/issues/new", "提交纠错"),
    )
)
write("submit/index.html", "提交资源", body, 1)
shutil.copytree(ROOT / "assets", OUT / "assets", dirs_exist_ok=True)
(OUT / "catalog.json").write_text(
    json.dumps({**catalog, "projects": projects}, ensure_ascii=False, indent=2)
)
if base:
    # Public proof of control limited to this GitHub Pages project path.
    key = (ROOT / "data/indexnow.txt").read_text().strip()
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise ValueError("Invalid public IndexNow key")
    (OUT / (key + ".txt")).write_text(key)
    urls = [base + "/" + x.removesuffix("index.html") for x in pages]
    (OUT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + "".join("<url><loc>" + xml_escape(u) + "</loc></url>" for u in urls)
        + "</urlset>"
    )
    (OUT / "robots.txt").write_text(
        "User-agent: *\nAllow: /\nSitemap: " + base + "/sitemap.xml\n"
    )
print(f"Built {len(pages)} HTML pages with {len(projects)} public resources.")
