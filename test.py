import copy
import hashlib
import json
import tempfile
from datetime import date
from pathlib import Path
from unittest import TestCase, main

import build
import sources
from consumer.pull import install, validate


class CalendarTests(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = build.OUT.read_bytes()
        cls.doc = json.loads(cls.raw)
        cls.day = date.fromisoformat(cls.doc["version"])

    def test_all_years(self):
        # The service separately checks freshness against its own clock.
        validate(self.doc, self.day, fresh=False)

    def test_boundaries(self):
        def day(region, d, schedule="single"):
            return next(
                row
                for row in self.doc["regions"][region][d[:4]][schedule]
                if row["date"] == d
            )

        for y, start in [(2026, 15), (2027, 5)]:
            for n in range(start, start + 9):
                for mode in ("single", "double"):
                    row = day("CN", f"{y}-02-{n:02d}", mode)
                    self.assertEqual(row["type"], "holiday")
                    self.assertFalse(row["isWorkday"])
            for mode in ("single", "double"):
                row = day("CN", f"{y}-02-14", mode)
                self.assertTrue(row["announcedWork"] and row["isWorkday"])
                self.assertIs(row["extraWork"], y == 2027 or mode == "double")
                for n in (start - 1, start + 9):
                    self.assertTrue(day("CN", f"{y}-02-{n:02d}", mode)["isWorkday"])
        self.assertTrue(day("CN", "2026-02-14")["announcedWork"])
        self.assertEqual(day("CN", "2026-02-14")["type"], "work")
        self.assertEqual(day("CN", "2026-02-14", "double")["type"], "makeup")
        self.assertEqual(day("CN", "2027-02-14")["type"], "makeup")
        self.assertEqual(day("CN", "2026-02-07")["type"], "work")
        for r, d in [
            ("TW", "2026-02-14"),
            ("TW", "2027-12-31"),
            ("HK", "2026-04-04"),
            ("JP", "2026-05-06"),
            ("SG", "2027-02-08"),
        ]:
            self.assertEqual(day(r, d)["type"], "holiday")

    def test_no_overwrite_on_upstream_failure(self):
        def fail(r, y):
            raise TimeoutError("offline")

        doc = copy.deepcopy(self.doc)
        self.assertEqual(len(build.update(doc, self.day, fail)), 10)
        self.assertEqual(doc, self.doc)
        with self.assertRaises(ValueError):
            sources.tw(b"[]", 2026)
        with self.assertRaises(ValueError):
            sources.cn(b'{"year":2026,"papers":["url"],"days":[]}', 2026)

    def test_manifest(self):
        root = build.OUT.parent
        manifest = json.loads((root / "manifest.json").read_bytes())
        self.assertEqual(manifest["schema"], 1)
        self.assertEqual(manifest["version"], self.doc["version"])
        self.assertEqual(manifest["verifiedOn"], self.doc["version"])
        self.assertEqual(set(manifest["regions"]), set(self.doc["regions"]))
        expected = {"calendar.json": self.doc}
        for r, years in self.doc["regions"].items():
            self.assertEqual(set(manifest["regions"][r]), set(years))
            for y, entry in years.items():
                self.assertEqual(
                    manifest["regions"][r][y],
                    {k: entry[k] for k in ("source", "verifiedOn")},
                )
                for mode in ("single", "double"):
                    expected[f"{r}/{y}/{mode}.json"] = entry[mode]
        self.assertEqual(set(manifest["files"]), set(expected))
        self.assertEqual(
            {p.relative_to(root).as_posix() for p in root.rglob("*.json")},
            set(expected) | {"manifest.json"},
        )
        for path, value in expected.items():
            data = (root / path).read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(), manifest["files"][path])
            self.assertEqual(json.loads(data), value)

    def test_repeat(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build.write_files(self.doc, root)
            times = {p: p.stat().st_mtime_ns for p in root.rglob("*.json")}
            build.write_files(self.doc, root)
            for p, t in times.items():
                self.assertEqual(t, p.stat().st_mtime_ns)
                self.assertEqual(
                    p.read_bytes(),
                    (build.OUT.parent / p.relative_to(root)).read_bytes(),
                )

    def test_partial_and_unpublished(self):
        doc = copy.deepcopy(self.doc)
        for years in doc["regions"].values():
            years.pop("2027", None)

        def get(region, y):
            if y == 2027:
                raise sources.Unpublished(y)
            if region == "HK":
                raise TimeoutError()
            return "test", {date(y, 1, 1): "New Year"}, {}

        errors = build.update(doc, date(2026, 6, 1), get)
        self.assertEqual(len(errors), 1)
        self.assertEqual(
            doc["regions"]["HK"]["2026"], self.doc["regions"]["HK"]["2026"]
        )
        self.assertEqual(doc["regions"]["JP"]["2026"]["source"], "test")
        self.assertTrue(all("2027" not in years for years in doc["regions"].values()))

    def test_consumer(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "snapshot.json"
            self.assertEqual(install(self.raw, dest, self.day), "installed")
            self.assertEqual(install(self.raw, dest, self.day), "unchanged")
            bad = copy.deepcopy(self.doc)
            bad["regions"]["CN"]["2026"]["single"].pop()
            for raw in (b"<html>", json.dumps(bad).encode()):
                with self.assertRaises(ValueError):
                    install(raw, dest, self.day)
                self.assertEqual(dest.read_bytes(), self.raw)


if __name__ == "__main__":
    main()
