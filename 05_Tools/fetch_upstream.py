#!/usr/bin/env python3
"""Download the upstream printed parts of this build at the audited commits.

    python3 05_Tools/fetch_upstream.py [--out 06_Upstream_STLs] [--verify-only]

Reads 05_Tools/upstream_parts.json, downloads every file from its GitHub repository at the
pinned commit and checks the SHA-256 recorded on 2026-12-04.  Files are stored as
<out>/<group>/<quantity>x_<file name>.  Nothing here is redistributed with Valkyrie-4: the
parts stay under their own licences (see "repositories" in the JSON file).
"""
import argparse
import hashlib
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
MANIFEST = TOOLS / "upstream_parts.json"


def url_of(part, repositories):
    commit = repositories[part["repo"]]["commit"]
    return f"https://raw.githubusercontent.com/{part['repo']}/{commit}/{urllib.parse.quote(part['path'])}"


def target_of(part, out):
    name = Path(part["path"]).name
    return out / part["group"].replace(" ", "_") / f"{part['qty']}x_{name}"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=TOOLS.parent / "06_Upstream_STLs")
    parser.add_argument("--verify-only", action="store_true", help="check the hashes of files already downloaded")
    args = parser.parse_args()
    manifest = json.loads(MANIFEST.read_text())
    bad = 0
    for part in manifest["parts"]:
        target = target_of(part, args.out)
        if not target.exists():
            if args.verify_only:
                print(f"MISSING  {target.relative_to(args.out)}")
                bad += 1
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with urllib.request.urlopen(url_of(part, manifest["repositories"]), timeout=180) as reply:
                data = reply.read()
        else:
            data = target.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest != part["sha256"]:
            print(f"HASH MISMATCH  {part['repo']}/{part['path']}: {digest} != {part['sha256']}")
            bad += 1
            continue
        if not target.exists():
            target.write_bytes(data)
        print(f"ok  {part['qty']:>2} x  {target.relative_to(args.out)}")
    if args.out.exists():
        (args.out / ".gitignore").write_text("# downloaded by 05_Tools/fetch_upstream.py - not part of this repository\n*\n")
    pieces = sum(p["qty"] for p in manifest["parts"])
    print(f"fetch_upstream: {len(manifest['parts']) - bad}/{len(manifest['parts'])} files verified ({pieces} pieces to print)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
