"""Collect public candidate URLs only. Keep search state apart from published entries."""

import datetime as dt
import os
import re
import time
from urllib.parse import urlencode, urlsplit

# Keep separate queries so an active subcommunity cannot fill all result pages.
QUERIES = {
    "社区 · 大肥鱼": '"大肥鱼" "DeepSeek" in:name,description,readme',
    "社区 · 鲸鱼娘": '"鲸鱼娘" in:name,description,readme',
    "社区 · 养鱼": '"养鱼" "DSH" in:name,description,readme',
    "社区 · 仓库名": "dafeiyu in:name",
    "社区 · 鱼插件": "dsh-fish in:name",
    "社区 · 鲸鱼": "dsh-whale in:name",
    "社区 · B站": "topic:dsh-plugin B站 in:name,description,readme",
    "人格 · 中文": "topic:dsh-plugin 人设 in:name,description,readme",
    "人格 · 英文": "topic:dsh-plugin persona in:name,description,readme",
    "记忆 · 中文": "topic:dsh-plugin 长期记忆 in:name,description,readme",
    "记忆 · 英文": "topic:dsh-plugin memory in:name,description",
    "情感 · 中文": "topic:dsh-plugin 心情 in:name,description,readme",
    "情感 · 英文": "topic:dsh-plugin emotion in:name,description,readme",
    "学习成长": "topic:dsh-plugin 成长 in:name,description,readme",
    "自主行动": "topic:dsh-plugin 主动聊天 in:name,description,readme",
    "社会 · 关系": "topic:dsh-plugin 关系记忆 in:name,description,readme",
    "社会 · 陪伴": "topic:dsh-plugin companion in:name,description,readme",
    "表达 · 桌宠": "topic:dsh-plugin 桌宠 in:name,description,readme",
    "表达 · 语音": "topic:dsh-plugin 语音陪伴 in:name,description,readme",
}
NPM = ["dafeiyu", "大肥鱼", "keywords:dsh-plugin companion", "keywords:dsh-plugin 桌宠"]
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
FISH = re.compile(
    r"大肥鱼|养鱼|鲸鱼娘|鲸鲸|dafeiyu|dsh-(?:bili-whale|fish|world|bigfish|feiyu|whale)",
    re.I,
)
CONTEXT = re.compile(r"dsh[-_ ]|deepseek[- ]?harness|dafeiyu|大肥鱼|鲸鱼娘", re.I)


def npm_repo(package):
    link = (package.get("links") or {}).get("repository") or ""
    path = urlsplit(link.removeprefix("git+"))
    if (
        path.scheme not in ("http", "https", "git", "ssh")
        or path.hostname != "github.com"
    ):
        return None
    name = path.path.strip("/").removesuffix(".git")
    if not REPO_RE.fullmatch(name):
        return None
    detail = " ".join(
        str(package.get(k) or "") for k in ("name", "description", "keywords")
    )
    if not CONTEXT.search(name + " " + detail):
        return None
    return name


def scan(github, get_json, previous, submitted, delay=2.2):
    candidates = {}
    report = {
        "at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "queries": [],
        "next": dict(previous.get("next", {})),
        "submissions": len(submitted),
    }

    since = previous.get("incremental_since")
    if since:
        report["incremental_since"] = since
        report["mode"] = "incremental"
        report["next"] = {}

    def add(name, source, description="", pushed=None):
        if (
            not name
            or not REPO_RE.fullmatch(name)
            or name.lower() == os.getenv("GITHUB_REPOSITORY", "").lower()
            or any(p in (".", "..") for p in name.split("/"))
        ):
            return
        hit = candidates.setdefault(
            name.lower(), {"repo": name, "sources": [], "fish": False}
        )
        if pushed and pushed > hit.get("pushed_at", ""):
            hit["pushed_at"] = pushed
        if source not in hit["sources"]:
            hit["sources"].append(source)
        hit["fish"] |= bool(FISH.search(name + " " + description))

    for name in submitted:
        add(name, "投稿")
    # Always check the newest results; use the remaining search budget for older pages.
    offset = previous.get("offset", 0) % len(QUERIES)
    keys = list(QUERIES)
    historical = [
        k
        for k in keys[offset:] + keys[:offset]
        if not since and report["next"].get(k, 1) > 1
    ][:7]
    report["offset"] = (keys.index(historical[-1]) + 1) % len(keys) if historical else 0
    pages = [(k, 1) for k in keys] + [(k, report["next"][k]) for k in historical]
    for k, page in pages:
        q = QUERIES[k] + " archived:false fork:false"
        if since:
            q += " pushed:>=" + dt.datetime.fromisoformat(since).strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
        row = {"source": "GitHub", "group": k, "q": q, "page": page}
        report["queries"].append(row)
        try:
            data = github(
                "/search/repositories?"
                + urlencode(
                    {
                        "q": q,
                        "sort": "updated",
                        "order": "desc",
                        "per_page": 100,
                        "page": page,
                    }
                )
            )
            items = data["items"]
            total = int(data["total_count"])
            row.update(
                total=total,
                returned=len(items),
                incomplete=bool(data.get("incomplete_results")),
            )
            for r in items:
                if not any(
                    r.get(f) for f in ("archived", "private", "fork", "disabled")
                ):
                    add(
                        r["full_name"],
                        k,
                        r.get("description") or "",
                        r.get("pushed_at"),
                    )
            if since and page * 100 < min(total, 1000):
                pages.append((k, page + 1))
            if not since and not row["incomplete"]:
                if total <= 100:
                    report["next"][k] = 1
                elif page > 1:
                    report["next"][k] = page + 1 if page * 100 < min(total, 1000) else 2
                else:
                    report["next"][k] = max(2, report["next"].get(k, 2))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            row["error"] = type(exc).__name__
        time.sleep(delay)
    for term in NPM:
        row = {"source": "npm", "group": "npm · " + term, "q": term, "page": 1}
        report["queries"].append(row)
        try:
            data = get_json(
                "https://registry.npmjs.org/-/v1/search?"
                + urlencode({"text": term, "size": 100})
            )
            repos = set()
            for item in data["objects"]:
                package = item["package"]
                name = npm_repo(package)
                if name:
                    repos.add(name.lower())
                    add(name, row["group"], package.get("description") or "")
            row.update(
                total=data["total"],
                returned=len(data["objects"]),
                repositories=len(repos),
            )
        except (OSError, ValueError, KeyError, TypeError) as exc:
            row["error"] = type(exc).__name__
    report["unique"] = len(candidates)
    report["errors"] = sum("error" in row for row in report["queries"])
    if (
        since
        and not report["errors"]
        and not any(x.get("incomplete") for x in report["queries"])
    ):
        report["incremental_since"] = report["at"]
    return candidates, report
