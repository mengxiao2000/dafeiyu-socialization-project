"""Resume the finite, already screened batch on the next scheduled run."""

import json
from concurrent.futures import ThreadPoolExecutor
import re
from bulk_github import batch
from maintain import NOW, json_io, prepare, classify, apply_approval, inspect


def public_document(row):
    if row.get("visibility") != "PUBLIC" or not row.get("databaseId"):
        raise ValueError("Expected public repository")
    info = {
        "full_name": row["nameWithOwner"],
        "id": row["databaseId"],
        "description": row.get("description"),
        "license": {"spdx_id": (row.get("licenseInfo") or {}).get("spdxId")},
        "stargazers_count": row.get("stargazerCount"),
        "archived": row["isArchived"],
    }
    sha = row["defaultBranchRef"]["target"]["oid"]
    if not re.fullmatch("[a-f0-9]{40}|[a-f0-9]{64}", sha):
        raise ValueError("Invalid commit")
    rd = {"sha": row["rd"]["oid"], "path": "README.md"}
    try:
        pkg = json.loads((row.get("pkg") or {}).get("text") or "{}")
    except ValueError:
        pkg = {}
    basis, doc, url = prepare(
        info, sha, rd, row["rd"]["text"], pkg if isinstance(pkg, dict) else {}
    )
    # Keep the introduction and high-signal lines, preserving the exact line numbers.
    selected = {}
    for number, line in doc["readme_lines"].items():
        if len(selected) < 12 or re.search(
            r"主动|性格|跨会话|记忆|自动|伙伴|心情|情绪|状态|成长|反思|桌宠|形象|感知|互动|交流|语音|关系|人格|人设|日记|兴趣|好感|朋友|唤醒|经验|偏好|授权|隐私|memory|identity|persona|autonom|social|voice|emotion|learn|agent life|desktop pet",
            line,
            re.I,
        ):
            selected[number] = line
            if sum(map(len, selected.values())) > 4700:
                break
    doc["readme_lines"] = selected
    return basis, doc, url


def review(key, row, tax):
    try:
        if row and (row["isArchived"] or row.get("isFork")):
            return "exclude", "archived" if row["isArchived"] else "fork", None
        if row and (row.get("rd") or {}).get("text"):
            basis, doc, url = public_document(row)
        else:
            basis, doc, url = inspect(key)
        if basis["archived"]:
            return "exclude", "archived", None
        if not doc["readme_lines"]:
            return "hold", "no_readme", None
        context = (
            str(doc.get("description")) + " " + " ".join(doc["readme_lines"].values())
        )
        if not basis.get("dsh_manifest") and not re.search(
            r"\bdsh\b|deepseek[ -]?harness|大肥鱼|鲸鱼娘|dafeiyu|鲸鲸", context, re.I
        ):
            return "hold", "uncertain_ecosystem", None
        result = classify(doc, tax)
        if result["decision"] == "accept":
            item = apply_approval(basis, result, url, tax)
            if re.search(
                r"(?:sk-[a-zA-Z0-9_-]{20,}|gh[pousr]_[a-zA-Z0-9]{25,}|Bearer [a-zA-Z0-9_-]{35,})",
                json.dumps(item, ensure_ascii=False),
            ):
                return "hold", "source_redaction", None
            return "accept", "verified", item
        if result["decision"] == "reject":
            return "reject", "out_of_scope", None
        return "hold", "insufficient_evidence", None
    except (
        OSError,
        KeyError,
        AttributeError,
        TypeError,
        ValueError,
        IndexError,
        RuntimeError,
    ) as exc:
        print("Deferred", key, type(exc).__name__, flush=True)
        return "retry", type(exc).__name__, None


def resume(data, catalog, queue, tax, report):
    now = NOW()
    # The first 500 were reviewed in the initial run. Repeated dispatches on
    # the same date must neither spend again nor silently switch to daily mode.
    if report["as_of"][:10] == now[:10]:
        print("History checkpoint already taken today")
        return
    keys = [k for k, v in queue.items() if v.get("historical")]
    if len(keys) != report["pending"]:
        raise ValueError("History queue mismatch")
    ledger = json_io(data / "reviewed.json") or {}
    discovery = json_io(data / "discovery.json")
    reasons = report["reasons"]
    counts = report["outcomes"]
    names = {x["id"] for x in catalog["projects"]}
    ids = {x["github_repo_id"] for x in catalog["projects"]}
    attempted = added = errors = 0
    with ThreadPoolExecutor(max_workers=5) as pool:
        for start in range(0, min(len(keys), 500), 20):
            group = keys[start : min(start + 20, 500)]
            rows = batch(group, docs=True)
            futures = [pool.submit(review, k, rows.get(k), tax) for k in group]
            for key, future in zip(group, futures):
                attempted += 1
                outcome, reason, item = future.result()
                if outcome == "retry":
                    errors += 1
                    q = queue[key]
                    q["attempts"] = q.get("attempts", 0) + 1
                    if q["attempts"] < 3:
                        continue
                    outcome, reason = "hold", "validation_deferred"
                if item:
                    if item["id"] in names or item["github_repo_id"] in ids:
                        outcome, reason = "exclude", "duplicate"
                    else:
                        names.add(item["id"])
                        ids.add(item["github_repo_id"])
                        catalog["projects"].append(item)
                        added += 1
                queue.pop(key)
                ledger[key] = {
                    "checked_at": NOW(),
                    "decision": outcome,
                    "reason": reason,
                    "stage": "verify" if outcome == "accept" else "classify",
                    "github_repo_id": rows.get(key, {}).get("databaseId"),
                }
                counts[outcome] = counts.get(outcome, 0) + 1
                reasons[reason] = reasons.get(reason, 0) + 1
                report["pending"] -= 1
                report["detailed"] += 1
            print(
                "History inspected",
                attempted,
                "approved",
                added,
                "remaining",
                report["pending"],
                flush=True,
            )
            if attempted == errors and report["pending"] == len(keys):
                break
    report.update(as_of=NOW(), after=report["after"] + added)
    if sum(counts.values()) + report["pending"] != report["total"]:
        raise ValueError("Incomplete accounting")
    discovery["pending"] = sum(not x.get("decision") for x in queue.values())
    catalog["updated_at"] = NOW()[:10]
    for filename, record in [
        ("backfill", report),
        ("queue", queue),
        ("catalog", catalog),
        ("discovery", discovery),
        ("reviewed", ledger),
        (
            "last-run",
            {
                "completed_at": NOW(),
                "inspected": attempted,
                "reviewed": attempted,
                "changed": added,
                "deferred_errors": errors,
            },
        ),
    ]:
        json_io(data / (filename + ".json"), record)
