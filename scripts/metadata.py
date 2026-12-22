"""Public About text and a daily time series of GitHub star counts."""

import datetime as dt
import sys
from pathlib import Path
from bulk_github import snapshot_lookup
from maintain import github, ghpath, json_io, NOW


def refresh(catalog, history, now, fetch=github):
    current = dt.datetime.fromisoformat(now)
    today = current.date()
    cutoff = today - dt.timedelta(days=7)
    updated = 0
    for item in catalog["projects"]:
        if item["status"] not in ("approved", "seed"):
            continue
        # Repository IDs survive renames. Keep the earliest sample and latest daily value.
        key = str(item.get("github_repo_id") or item["id"])
        samples = history.setdefault(key, [])
        if (
            not samples
            and isinstance(item.get("stars"), int)
            and item.get("last_checked_at")
        ):
            samples.append([item["last_checked_at"], item["stars"]])
        item["star_delta_7d"] = None
        item["star_window_start"] = None
        try:
            info = fetch(ghpath(item["repo"]))
            if (
                info.get("private")
                or info.get("visibility", "public") != "public"
                or info.get("id") != item.get("github_repo_id")
            ):
                raise ValueError("not the same public repository")
            if info.get("archived"):
                item["status"] = "hold"
                continue
            stars = info["stargazers_count"]
            if not isinstance(stars, int):
                raise ValueError("bad count")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(
                "Metadata unavailable:",
                item["repo"],
                type(exc).__name__,
                file=sys.stderr,
            )
            continue
        samples[:] = [
            s for s in samples if cutoff.isoformat() <= s[0][:10] <= today.isoformat()
        ]
        if samples and samples[-1][0][:10] == now[:10] and len(samples) > 1:
            samples.pop()
        if samples and samples[0][0] < now:
            item["star_window_start"] = samples[0][0]
            item["star_delta_7d"] = stars - samples[0][1]
        if not samples or samples[-1][0] != now:
            samples.append([now, stars])
        item.update(
            stars=stars,
            github_description=info.get("description"),
            metadata_at=now,
            pushed_at=info.get("pushed_at"),
        )
        updated += 1
    if updated:
        catalog["updated_at"] = today.isoformat()
    return updated


if __name__ == "__main__":
    data = Path(sys.argv[1])
    catalog = json_io(data / "catalog.json")
    history = json_io(data / "star-history.json") or {}
    count = refresh(catalog, history, NOW(), snapshot_lookup(catalog))
    if not count:
        raise RuntimeError("No public metadata available")
    print("Refreshed", count, "repositories")
    json_io(data / "catalog.json", catalog)
    json_io(data / "star-history.json", history)
