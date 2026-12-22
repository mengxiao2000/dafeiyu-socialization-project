"""Read only the public fields required for snapshots. Batch aliases to save API calls."""

import json
import os
from urllib import request

from discovery import REPO_RE

FIELDS = """nameWithOwner databaseId visibility isArchived isFork stargazerCount description pushedAt"""
DOCS = """licenseInfo{spdxId} defaultBranchRef{target{oid}}
rd:object(expression:"HEAD:README.md"){... on Blob{oid text}}
pkg:object(expression:"HEAD:package.json"){... on Blob{text}}"""


def fetch_group(keys, docs):
    queries = []
    for i, name in enumerate(keys):
        if not REPO_RE.fullmatch(name):
            raise ValueError("invalid repository")
        owner, slug = name.split("/")
        queries.append(
            f"r{i}:repository(owner:{json.dumps(owner)},name:{json.dumps(slug)})"
            + "{"
            + FIELDS
            + " "
            + (DOCS if docs else "")
            + "}"
        )
    payload = json.dumps({"query": "query {" + " ".join(queries) + "}"}).encode()
    req = request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "User-Agent": "Dafeiyu-Socialization-Project",
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        },
    )
    with request.urlopen(req, timeout=40) as response:
        data = json.loads(response.read(9_000_000))["data"]
    return {
        name: data["r" + str(i)]
        for i, name in enumerate(keys)
        if data
        and data.get("r" + str(i), None)
        and data["r" + str(i)].get("visibility") == "PUBLIC"
    }


def batch(keys, docs=False):
    size = 8 if docs else 35
    result = {}
    for i in range(0, len(keys), size):
        parts = [keys[i : i + size]]
        while parts:
            group = parts.pop()
            try:
                result.update(fetch_group(group, docs))
            except (OSError, KeyError, ValueError, TypeError) as exc:
                if (
                    len(group) > 2
                    and docs
                    and not getattr(exc, "code", 0) in (401, 403, 429)
                ):
                    middle = len(group) // 2
                    parts.extend([group[:middle], group[middle:]])
                else:
                    print("Deferred GitHub batch:", len(group), type(exc).__name__)
    return result


def snapshot_lookup(catalog):
    current = batch(
        [x["repo"] for x in catalog["projects"] if x["status"] in ("approved", "seed")]
    )

    def lookup(path):
        row = current[path.removeprefix("/repos/")]
        return {
            "id": row["databaseId"],
            "archived": row["isArchived"],
            "stargazers_count": row["stargazerCount"],
            "description": row.get("description"),
            "pushed_at": row.get("pushedAt"),
        }

    return lookup
