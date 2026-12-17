"""Read only published calendars. Each adapter returns (days off, announced workdays)."""

import csv
import html
import json
import re
import ssl
import subprocess
import time
from datetime import date, datetime, timedelta
from functools import lru_cache
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

URLS = {
    "CN": "https://raw.githubusercontent.com/NateScarlet/holiday-cn/master/{y}.json",
    "TW": "https://raw.githubusercontent.com/ruyut/TaiwanCalendar/master/data/{y}.json",
    "HK": "https://www.1823.gov.hk/common/ical/tc.ics",
    "JP": "https://www8.cao.go.jp/chosei/shukujitsu/syukujitsu.csv",
    "SG": "https://www.mom.gov.sg/employment-practices/public-holidays",
}
DAY = timedelta(days=1)


class Unpublished(Exception):
    pass


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def dates(y):
    start = date(y, 1, 1)
    return [start + i * DAY for i in range((date(y + 1, 1, 1) - start).days)]


@lru_cache(None)
def download(url):
    for attempt in range(3):
        try:
            req = Request(
                url, headers={"User-Agent": "HolidayFeed/1.0 (daily calendar sync)"}
            )
            with urlopen(req, timeout=25) as f:
                data = f.read(3000001)
                check(0 < len(data) <= 3000000, "unexpected response size")
                return data
        except OSError as err:
            # macOS may have a newer trust store than the Python distribution.
            if isinstance(err, URLError) and isinstance(
                err.reason, ssl.SSLCertVerificationError
            ):
                return subprocess.check_output(
                    [
                        "curl",
                        "-q",
                        "-fsS",
                        "--max-time",
                        "30",
                        "--max-filesize",
                        "3000000",
                        url,
                    ]
                )
            if isinstance(err, HTTPError) and err.code == 404:
                raise Unpublished(url) from err
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def add(out, d, name):
    check(
        d not in out and isinstance(name, str) and 0 < len(name.strip()) <= 120,
        f"bad event {d}",
    )
    out[d] = name.strip()


def cn(raw, y):
    doc = json.loads(raw)
    check(
        doc["year"] == y and doc["papers"], "wrong year or missing annual announcement"
    )
    off, work = {}, {}
    for r in doc["days"]:
        check(type(r["isOffDay"]) is bool, "invalid CN event")
        add(off if r["isOffDay"] else work, date.fromisoformat(r["date"]), r["name"])
    names = set(off.values())
    check(
        {"元旦", "春节", "清明节", "劳动节", "端午节", "中秋节", "国庆节"} <= names
        or (
            len(names) >= 6
            and all(
                any(n in s for s in names)
                for n in ["元旦", "春节", "清明", "劳动", "端午", "中秋", "国庆"]
            )
        ),
        "incomplete CN holidays",
    )
    check(24 <= len(off) <= 45 and 1 <= len(work) <= 14, "CN calendar size")
    count = sum("春节" in s for s in off.values())
    check(7 <= count <= 13, "incomplete spring festival")
    return off, work


def tw(raw, y):
    rows = json.loads(raw)
    days = dates(y)
    check(len(rows) == len(days), "incomplete TW year")
    rest, off, work = {}, {}, {}
    for d, r in zip(days, rows):
        check(
            r["date"] == d.strftime("%Y%m%d") and type(r["isHoliday"]) is bool,
            "bad TW day",
        )
        label = (r.get("description") or "").strip()
        if r["isHoliday"]:
            rest[d] = label
        elif d.weekday() >= 5:
            add(work, d, label or "补班")
    # Adopt full consecutive government breaks. Exclude ordinary unnamed weekends.
    for d in sorted(rest):
        if d - DAY in rest:
            continue
        span = []
        while d in rest:
            span.append(d)
            d += DAY
        names = list(dict.fromkeys(rest[x] for x in span if rest[x]))
        if names or any(x.weekday() < 5 for x in span):
            for x in span:
                add(off, x, rest[x] or "、".join(names) or "连续假期")
    check(
        110 <= len(rest) <= 135 and 20 <= len(off) <= 55 and len(work) <= 12,
        "TW calendar size",
    )
    return off, work


def hk(raw, y):
    text = re.sub(r"\r?\n[ \t]", "", raw.decode("utf-8-sig")).replace("\r", "")
    off = {}
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, re.DOTALL):
        d = datetime.strptime(
            re.search(r"(?m)^DTSTART(?:;VALUE=DATE)?:(\d{8})$", block)[1], "%Y%m%d"
        ).date()
        if d.year == y:
            add(off, d, re.search(r"(?m)^SUMMARY:(.+)$", block)[1])
    if not off and "BEGIN:VEVENT" in text:
        raise Unpublished(y)
    check(len(off) == 17, "check HK general holidays")
    return off, {}


def jp(raw, y):
    off = {}
    for r in csv.reader(raw.decode("cp932").splitlines()):
        if r and r[0].startswith(str(y) + "/"):
            add(off, date(*map(int, r[0].split("/"))), r[1])
    if not off and b"1955/" in raw:
        raise Unpublished(y)
    check(16 <= len(off) <= 25 and max(off).month >= 11, "check JP calendar")
    return off, {}


MONTHS = [
    "January",
    "February",
    "March",
    "April",
    "May",
    "June",
    "July",
    "August",
    "September",
    "October",
    "November",
    "December",
]


def sg(raw, y):
    text = raw.decode("utf8")
    if f'id="Year-{y}"' not in text and "RptHolidayTabContent" in text:
        raise Unpublished(y)
    part = text.split(f'id="Year-{y}"', 1)[1].split("</table>", 1)[0]
    off = {}
    for row in re.findall(r"<tr\b[^>]*>(.*?)</tr>", part, re.DOTALL | re.IGNORECASE):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", row, re.DOTALL | re.IGNORECASE)
        if not cells:
            continue
        name = html.unescape(cells[-1].split("<span")[0].strip())
        check("<" not in name, "unexpected SG name")
        for day, month in re.findall(r"(\d{1,2})\s+([A-Za-z]+)\s+" + str(y), cells[0]):
            add(off, date(y, MONTHS.index(month) + 1, int(day)), name)
    check(len(off) == 11 and date(y, 12, 25) in off, "incomplete SG holidays")
    for d, name in list(off.items()):
        if d.weekday() == 6:
            monday = d + DAY
            check(
                monday not in off
                and re.search(
                    rf"Monday,\s+{monday.day} {MONTHS[monday.month - 1]} {y}, will be a public holiday",
                    part,
                ),
                "verify SG substitute date",
            )
            add(off, monday, name + " (补假)")
    return off, {}


PARSERS = {"CN": cn, "TW": tw, "HK": hk, "JP": jp, "SG": sg}


def load(region, y):
    url = URLS[region].format(y=y)
    off, work = PARSERS[region](download(url), y)
    check(
        not off.keys() & work.keys() and all(d.year == y for d in [*off, *work]),
        "date conflict",
    )
    check(
        date(y, 1, 1) in off and all(d.weekday() >= 5 for d in work),
        "invalid January 1 or makeup day",
    )
    return url, off, work
