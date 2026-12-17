"""Run from the repository root. No credentials, web server or packages needed."""

import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import sources

OUT = Path("public/v1/calendar.json")
ASIA = timezone(timedelta(hours=8))


def render(url, off, work, y, today):
    entry = {"source": url, "verifiedOn": today.isoformat()}
    for schedule in ["single", "double"]:
        rows = []
        for d in sources.dates(y):
            rest = d.weekday() == 6 or (schedule == "double" and d.weekday() == 5)
            extra = rest and d in work
            kind = (
                "holiday"
                if d in off
                else "makeup"
                if extra
                else "rest"
                if rest
                else "work"
            )
            rows.append(
                {
                    "date": d.isoformat(),
                    "weekday": (d.weekday() + 1) % 7,
                    "name": off.get(d, work.get(d)),
                    "type": kind,
                    "isWorkday": kind in ("work", "makeup"),
                    "announcedWork": d in work,
                    "extraWork": extra,
                }
            )
        entry[schedule] = rows
    return entry


def update(feed, today, get=sources.load):
    errors = []
    for region in sources.URLS:
        feed["regions"].setdefault(region, {})

    def refresh(region):
        table = feed["regions"][region]
        for year in (today.year, today.year + 1):
            key = str(year)
            previous = table.get(key)
            try:
                entry = render(*get(region, year), year, today)
                # Record a real check each Monday (or first successful check that week).
                if (
                    previous
                    and all(
                        previous[k] == entry[k] for k in ("source", "single", "double")
                    )
                    and (
                        date.fromisoformat(previous["verifiedOn"]).isocalendar()[:2]
                        == today.isocalendar()[:2]
                    )
                ):
                    continue
                table[key] = entry
            except Exception as e:  # noqa: BLE001 - isolate upstream failures by region and year
                if (
                    isinstance(e, sources.Unpublished)
                    and not previous
                    and year > today.year
                    and today.month < 12
                ):
                    print(f"{region} {year}: awaiting publication")
                    continue
                errors.append(f"{region} {year}: {type(e).__name__}: {str(e)[:160]}")

    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(refresh, sources.URLS))
    return errors


def encode(value):
    result = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return (result.replace('},{"date":', '},\n{"date":') + "\n").encode()


def artifacts(feed):
    manifest = {
        "schema": feed["schema"],
        "version": feed["version"],
        "verifiedOn": feed["version"],
        "regions": {},
        "files": {},
    }

    def register(path, value):
        data = encode(value)
        manifest["files"][path] = hashlib.sha256(data).hexdigest()
        return path, data

    yield register("calendar.json", feed)
    for region, years in sorted(feed["regions"].items()):
        manifest["regions"][region] = {}
        for year, entry in sorted(years.items()):
            metadata = {k: entry[k] for k in ("source", "verifiedOn")}
            manifest["regions"][region][year] = metadata
            for mode in ("single", "double"):
                yield register(f"{region}/{year}/{mode}.json", entry[mode])
    yield (
        "manifest.json",
        (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode(),
    )


def write_files(feed, root=OUT.parent):
    for path, data in artifacts(feed):
        target = root / path
        if target.exists() and target.read_bytes() == data:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        temp = target.with_suffix(".tmp")
        temp.write_bytes(data)
        os.replace(temp, target)


def main():
    today = datetime.now(ASIA).date()
    old = OUT.read_bytes() if OUT.exists() else b""
    feed = json.loads(old) if old else {"schema": 1, "regions": {}}
    errors = update(feed, today)
    for message in sorted(errors):
        print("Upstream error:", message, file=sys.stderr)
    if any(str(today.year) not in feed["regions"][r] for r in sources.URLS):
        sys.exit("Current year missing. Publication cancelled.")
    feed["version"] = max(
        item["verifiedOn"]
        for years in feed["regions"].values()
        for item in years.values()
    )
    write_files(feed)
    print("Calendar ready:", feed["version"], "errors:", len(errors))
    if errors:
        # Only Actions handles partial failures, after tests and publication of the good regions.
        if os.getenv("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a") as f:
                print("partial=true", file=f)
        else:
            sys.exit(2)


if __name__ == "__main__":
    main()
