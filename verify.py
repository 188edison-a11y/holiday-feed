"""Check a public Raw snapshot against the local release and run offline tests on it."""

import argparse
import json
import re
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import urlopen

import build
import test


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", help="OWNER/holiday-feed")
    parser.add_argument("--ref", default="main")
    args = parser.parse_args()
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", args.repo):
        parser.error("expected OWNER/REPO")
    base = f"https://raw.githubusercontent.com/{args.repo}/{args.ref}/public/v1/"
    with tempfile.TemporaryDirectory() as tmp:

        def fetch(path):
            local = (build.OUT.parent / path).read_bytes()
            with urlopen(base + path, timeout=40) as response:
                data = response.read(len(local) + 1)
                if response.status != 200 or data != local:
                    raise ValueError(
                        f"{path}: HTTP {response.status}, release mismatch"
                    )
            json.loads(data)
            target = Path(tmp) / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            print("HTTP 200", path, len(data))

        fetch("manifest.json")
        files = json.loads((Path(tmp) / "manifest.json").read_bytes())["files"]
        with ThreadPoolExecutor(5) as pool:
            list(pool.map(fetch, files))
        build.OUT = Path(tmp) / "calendar.json"
        suite = unittest.defaultTestLoader.loadTestsFromModule(test)
        if not unittest.TextTestRunner().run(suite).wasSuccessful():
            raise SystemExit(1)


if __name__ == "__main__":
    main()
