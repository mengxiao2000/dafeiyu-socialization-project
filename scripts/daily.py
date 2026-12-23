"""Route daily checks. A saved review and a saved observation are separate checkpoints."""

import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys

from observations import archive, observe
from releases import BEIJING, read


def delivered(run):
    # The previous workflow can fail after saving data but before publishing Pages.
    path = f"repos/{os.environ['GITHUB_REPOSITORY']}/actions/runs/{int(run)}"
    return (
        subprocess.check_output(
            ["gh", "api", path, "--jq", ".conclusion"], text=True
        ).strip()
        == "success"
    )


def plan(data, day, event, discovery=False, success=delivered):
    if event == "push":
        return "site"
    if discovery:
        return "discovery"
    days = read(data / "observations.json", [])
    if days and days[-1]["day"] == day:
        if not archive(data, day).exists():
            raise ValueError("Missing daily archive")
        delivery = read(data / "delivery.json", {})
        run = delivery["run"] if delivery.get("day") == day else days[-1]["run"]
        return "skip" if success(run) else "republish"
    state = read(data / "review-state.json", {})
    if state.get("day") == day:
        return "resume" if state["phase"] == "reviewed" else "partial"
    return "review"


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def checkpoint(data, phase, day, run):
    from subprocess import check_call

    root = data.parent
    file = data / "review-state.json"
    prior = read(file, {})
    if phase == "reserved" and prior.get("day") == day:
        raise RuntimeError("Today's model batch already reserved")
    save(file, dict(day=day, phase=phase, run=int(run)))
    check_call(
        [
            "bash",
            str(Path(__file__).with_name("save-data.sh")),
            str(root),
            "data/review-state.json" if phase == "reserved" else "data",
            phase,
        ]
    )


if __name__ == "__main__":
    command = sys.argv[1]
    data = Path(sys.argv[2])
    now = dt.datetime.now(BEIJING)
    day = os.environ.get("OBSERVATION_DAY") or now.date().isoformat()
    run = int(os.environ["GITHUB_RUN_ID"])
    if command == "plan":
        mode = plan(
            data,
            day,
            os.environ["GITHUB_EVENT_NAME"],
            os.getenv("DISCOVERY_ONLY") == "true",
        )
        print(day, mode)
        if mode == "partial":
            print(
                "::warning::Interrupted review. Refreshing metadata without repeating paid requests."
            )
        with open(os.environ["GITHUB_OUTPUT"], "a") as f:
            print(f"mode={mode}\nday={day}", file=f)
    elif command == "reviewed":
        checkpoint(data, "reviewed", day, run)
    elif command == "capture":
        mode = sys.argv[3]
        if mode in ("review", "resume", "partial"):
            observe(
                data,
                read(data / "catalog.json", None),
                read(data / "taxonomy.json", None),
                day,
                now.isoformat(timespec="seconds"),
                run,
                mode == "partial",
            )
        if mode in ("review", "resume", "partial", "republish"):
            save(data / "delivery.json", dict(day=day, run=run))
    else:
        raise ValueError(command)
