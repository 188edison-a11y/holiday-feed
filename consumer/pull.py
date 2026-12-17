"""Python 3.10+. Usage: python3 pull.py OWNER/REPO /absolute/path/calendar.json"""

import json
import os
import re
import sys
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import urlopen


def require(test, reason):
    if not test:
        raise ValueError(reason)


def validate(feed, today, fresh=True):
    require(
        feed["schema"] == 1 and set(feed["regions"]) == {"CN", "TW", "HK", "JP", "SG"},
        "bad schema or regions",
    )
    for r, years in feed["regions"].items():
        require(str(today.year) in years, f"{r}: missing current year")
        for y, record in years.items():
            first = date(int(y), 1, 1)
            age = (today - date.fromisoformat(record["verifiedOn"])).days
            require(
                age >= 0 and (not fresh or int(y) < today.year or age <= 14),
                f"{r} {y}: stale or future feed",
            )
            count = (date(int(y) + 1, 1, 1) - first).days
            require(
                len(record["single"]) == len(record["double"]) == count,
                f"{r} {y}: truncated year",
            )
            for i, (one, two) in enumerate(zip(record["single"], record["double"])):
                d = first + timedelta(days=i)
                require(
                    one["announcedWork"] == two["announcedWork"]
                    and one["name"] == two["name"],
                    "conflicting calendars",
                )
                holiday = one["type"] == "holiday"
                for row, weekend in [(one, (6,)), (two, (5, 6))]:
                    require(
                        row["date"] == d.isoformat()
                        and row["weekday"] == (d.weekday() + 1) % 7,
                        "invalid date",
                    )
                    rest = d.weekday() in weekend
                    work = row["announcedWork"]
                    require(
                        isinstance(work, bool) and not (holiday and work),
                        "conflicting day",
                    )
                    kind = (
                        "holiday"
                        if holiday
                        else "makeup"
                        if rest and work
                        else "rest"
                        if rest
                        else "work"
                    )
                    require(
                        row["type"] == kind
                        and row["isWorkday"] is (kind in ("work", "makeup"))
                        and row["extraWork"] is (kind == "makeup"),
                        f"{r} {d}: bad workday",
                    )
            require(
                10 <= sum(row["type"] == "holiday" for row in record["single"]) <= 60,
                "invalid holiday count",
            )
    require(
        feed["version"]
        == max(
            v["verifiedOn"]
            for years in feed["regions"].values()
            for v in years.values()
        ),
        "bad version",
    )


def install(raw, target, today):
    data = json.loads(raw)
    validate(data, today)
    if target.exists():
        current = target.read_bytes()
        if current == raw:
            return "unchanged"
        previous = json.loads(current)
        for r, years in previous["regions"].items():
            for year, info in years.items():
                require(
                    data["regions"][r][year]["verifiedOn"] >= info["verifiedOn"],
                    "calendar rollback",
                )
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as f:
            tmp = Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, target)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    return "installed"


def main():
    if len(sys.argv) != 3 or not re.fullmatch(
        r"[a-zA-Z0-9_.-]+/[a-zA-Z0-9_.-]+", sys.argv[1]
    ):
        sys.exit("Usage: python3 pull.py OWNER/REPO /path/to/calendar.json")
    url = (
        f"https://raw.githubusercontent.com/{sys.argv[1]}/main/public/v1/calendar.json"
    )
    today = datetime.now(timezone(timedelta(hours=8))).date()
    for attempt in range(3):
        try:
            with urlopen(url, timeout=30) as response:
                raw = response.read(16000001)
                require(len(raw) < 16000001, "response too large")
            break
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2**attempt)
    print(today, install(raw, Path(sys.argv[2]), today))
    if today.month == 12:
        for r, years in json.loads(raw)["regions"].items():
            if str(today.year + 1) not in years:
                sys.exit(f"{r}: missing next calendar year, check source")


if __name__ == "__main__":
    main()
