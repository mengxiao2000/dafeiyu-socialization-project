"""Read-only discovery from a public plugin directory and cited projects."""

import os
import re
from urllib import request
from discovery import REPO_RE, FISH

REGISTRY = "dshworks/awesome-dsh-plugins"
LINE = re.compile(
    r"^\|[^|]*\|\s*\d+\s*\|.*?\]\(https://github\.com/([a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+)(?:/[^)]*)?\)[^|]*\|([^|]*)",
    re.I,
)
LINK = re.compile(r"https://github\.com/([a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+)", re.I)
SIGNAL = re.compile(
    r"养成|养鱼|人格|陪伴|人设|心情|日记|亲密|好感|伙伴|作息|角色扮演|情绪|情感|角色卡|主动搭话|主动找|主动聊天|共同经历|群友|桌宠|相处|个性|性格|社交|交友|记忆|习惯|成长|关系|companion|persona|friend|mood|emotion|roleplay|role.play|desktop.pet|affinity|waifu|soul|whale|养鲸|记得你",
    re.I,
)
STRONG = re.compile(
    r"鲸鱼娘|鯨魚娘|大肥鱼|大肥魚|鲸鲸|蓝鲸娘|肥鱼|dafeiyu|whale.girl|dsh-(?:bili-whale|fish|whale|feiyu|bigfish)|相处习惯|感情陪伴|长期陪伴|养成|好感度|亲密度|主动搭话|记得你|情感陪伴",
    re.I,
)


def valid(name):
    return bool(
        REPO_RE.fullmatch(name)
        and all(x not in (".", "..") and not x.startswith(".") for x in name.split("/"))
        and name.lower() not in {os.getenv("GITHUB_REPOSITORY", "").lower(), REGISTRY}
    )


def score(name, description=""):
    text = name.split("/")[-1] + " " + (description or "")
    return len(set(m.group().lower() for m in SIGNAL.finditer(text))) + 2 * bool(
        STRONG.search(text)
    )


def parse_directory(text):
    found = {}
    rows = 0
    for line in text.splitlines():
        m = LINE.match(line)
        if not m:
            continue
        rows += 1
        name, desc = m.groups()
        if valid(name) and score(name, desc) >= 2:
            found[name] = desc.strip()
    if not rows:
        raise ValueError("Unrecognized directory format")
    return found, rows


def read_directory(entry):
    sha = entry["sha"]
    if not re.fullmatch(r"[a-f0-9]{40}", sha):
        raise ValueError("Invalid blob")
    req = request.Request(
        "https://api.github.com/repos/" + REGISTRY + "/git/blobs/" + sha,
        headers={
            "Accept": "application/vnd.github.raw+json",
            "User-Agent": "Dafeiyu-Socialization-Project",
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        },
    )
    with request.urlopen(req, timeout=50) as response:
        raw = response.read(12000001)
    if len(raw) > 12000000:
        raise ValueError("Directory too large")
    return raw.decode("utf8")


def directory(entries, cache, read=read_directory):
    hits = {}
    errors = 0
    row_count = 0
    for entry in entries:
        key = entry["name"]
        if not re.fullmatch("[a-z0-9-]+[.]md", key):
            continue
        state = cache.get(key, {})
        if state.get("sha") != entry["sha"]:
            try:
                projects, n = parse_directory(read(entry))
                state = {"sha": entry["sha"], "projects": list(projects), "rows": n}
                cache[key] = state
            except (OSError, ValueError, KeyError, TypeError):
                errors += 1
        row_count += state.get("rows", 0)
        for name in state.get("projects", []):
            hits[name] = key
    return hits, row_count, errors


def links(parent, text):
    found = set()
    for line in text.splitlines():
        for m in LINK.finditer(line):
            name = m.group(1).rstrip(".").removesuffix(".git")
            if not valid(name) or name.lower() == parent.lower():
                continue
            if not (
                FISH.search(name)
                or SIGNAL.search(name)
                or re.search(
                    r"dsh[-_]|feiyu|dafei|yangyu|jingyu|小鲸|大肥鱼|鲸鱼娘", name, re.I
                )
            ):
                continue
            found.add(name)
    return found


def add_candidate(hits, name, source, pushed=None):
    if not valid(name):
        return
    hit = hits.setdefault(
        name.lower(), {"repo": name, "fish": bool(FISH.search(name)), "sources": []}
    )
    if source not in hit["sources"]:
        hit["sources"].append(source)
    if pushed and pushed > hit.get("pushed_at", ""):
        hit["pushed_at"] = pushed


def cited_repositories(catalog, read_batch):
    parents = [
        row["repo"] for row in catalog["projects"] if row["status"] == "approved"
    ]
    found = set()
    fetched = 0
    for i in range(0, len(parents), 8):
        for name, x in read_batch(parents[i : i + 8], docs=True).items():
            text = (x.get("rd") or {}).get("text")
            if not text:
                continue
            fetched += 1
            found.update(links(name, text))
    return sorted(found), fetched, len(parents)


def refresh(
    hits,
    report,
    state,
    catalog,
    github,
    read_batch,
    *,
    read=read_directory,
    delay=2.3,
    budget=90,
):
    """Run daily with persisted week and month checkpoints, including delayed cron runs."""
    import datetime as dt
    from discovery import QUERIES
    import history_scan

    day = dt.date.fromisoformat(report["at"][:10])
    out = {}
    try:
        entries = github("/repos/" + REGISTRY + "/contents/lists")
        if not isinstance(entries, list) or not entries:
            raise ValueError("Empty registry")
        found, n, errors = directory(entries, state.setdefault("directory", {}), read)
        if not n:
            raise ValueError("Empty registry")
        for name in found:
            add_candidate(hits, name, "社区目录")
        out.update(
            directory_rows=n, directory_repos=len(found), directory_errors=errors
        )
    except (OSError, TypeError, KeyError, ValueError) as exc:
        out["directory_errors"] = 1
        print("Directory deferred", type(exc).__name__)
    last = dt.date.fromisoformat(state.get("weekly_at", "2000-01-01"))
    if day - last >= dt.timedelta(days=7):
        queries = {**QUERIES, **history_scan.EXTRA}
        todo = state.get("windows") or history_scan.seed(queries, day.isoformat())
        rows, log = history_scan.advance(todo, queries, github, budget, delay)
        for row in rows:
            if score(row["full_name"], row.get("description")) >= 1:
                add_candidate(hits, row["full_name"], "历史回溯", row.get("pushed_at"))
        state["windows"] = todo
        stats = dict(
            at=day.isoformat(),
            pages=len(log),
            returned=len(rows),
            remaining=len(todo),
            errors=sum("error" in x for x in log),
        )
        try:
            refs, read_count, total = cited_repositories(catalog, read_batch)
            for name in refs:
                add_candidate(hits, name, "项目引用")
            stats.update(documents=read_count, published=total, references=len(refs))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            stats["reference_error"] = type(exc).__name__
        if stats["errors"] < len(log) and stats.get("documents", 0) > 0:
            state["weekly_at"] = day.isoformat()
        state["weekly"] = stats
    out["weekly"] = state.get("weekly", {})
    report["sources"] = out
    report["unique"] = len(hits)


def monthly_plan(catalog, state, day):
    """Track all projects from the start of the month, splitting model work across days."""
    import calendar, datetime as dt

    visible = {x["id"]: x for x in catalog["projects"] if x["status"] == "approved"}
    current = state.get("monthly", {})
    if current.get("month") != day[:7]:
        current = {
            "month": day[:7],
            "total": len(visible),
            "todo": sorted(visible),
            "reviewed": 0,
            "held": 0,
            "removed": 0,
        }
        state["monthly"] = current
    todo = [k for k in current["todo"] if k in visible]
    current["removed"] += len(current["todo"]) - len(todo)
    current["todo"] = todo
    date = dt.date.fromisoformat(day)
    days = calendar.monthrange(date.year, date.month)[1] - date.day + 1
    return todo[: (len(todo) + days - 1) // days]


def mark_reviewed(state, name, decision):
    month = state.get("monthly", {})
    if name in month.get("todo", []):
        month["todo"].remove(name)
        month["reviewed"] += 1
        if decision != "accept":
            month["held"] += 1
