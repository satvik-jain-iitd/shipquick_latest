#!/usr/bin/env python3
"""Story #652: refuse to publish any test output that is not a named, synthetic picture.

Usage: python3 scripts/check_publish.py <folder to publish> <allow list>
The allow list holds one exact file name per line, relative to the folder; `#` starts a comment. Listing a file
says its data is made up. There are no wildcards: a test tool's own failure picture has a name nobody listed.
Videos, logs and traces are refused even when listed. Exit 0 only when every file passes; anything unclear is 1.
Only file names are printed, never content.
"""
import sys
from pathlib import Path

PICTURES = {".png", ".jpg", ".jpeg", ".webp"}


def main() -> int:
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    folder, listing = Path(sys.argv[1]), Path(sys.argv[2])
    try:
        lines = listing.read_text(encoding="utf-8").splitlines()
        allowed = {l.strip() for l in lines if l.strip() and not l.strip().startswith("#")}
        if not folder.is_dir():
            raise OSError(f"{folder} is not a folder")
        files = sorted(p for p in folder.rglob("*") if p.is_symlink() or not p.is_dir())
    except (OSError, UnicodeDecodeError) as e:
        print(f"publish: refused, cannot tell what would be published ({e})")
        return 1
    if not allowed:
        print(f"publish: refused, {listing} names no file")
        return 1
    bad = []
    for p in files:
        name = p.relative_to(folder).as_posix()
        if p.is_symlink():
            bad.append((name, "a link"))
        elif p.suffix.lower() not in PICTURES:
            bad.append((name, "not a picture"))
        elif name not in allowed:
            bad.append((name, "not on the allow list"))
    for name, why in bad:
        print(f"publish: refused, {name}: {why}")
    if bad:
        return 1
    print(f"publish: ok, {len(files)} file(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
