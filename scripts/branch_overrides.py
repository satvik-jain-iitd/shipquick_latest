#!/usr/bin/env python3
"""Story #658: read .shipquick/branch-overrides.json (stdin) and print the gate files that may differ on a code branch.

usage: branch_overrides.py <gate-file-list> < branch-overrides.json
Exit 0 prints one name per line. Exit 1 prints why the list is refused: a weak list is never read as a short one.
"""
import json
import sys
from pathlib import Path

NAME = ".shipquick/branch-overrides.json"
# the files that hold the gate itself together: these are always equal to the kit branch
NEVER = (".github/workflows/shipquick-call.yml", "knowledge/shipquick_latest", ".gitmodules", ".shipquick/roles.yml", NAME)


def no_twin_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError("a key is written twice")
    return dict(pairs)


def parse(text, gate_files):
    data = json.loads(text, object_pairs_hook=no_twin_keys)
    if not isinstance(data, dict) or sorted(data) != ["may_differ", "version"] or data["version"] != 1:
        raise ValueError('it must be {"version": 1, "may_differ": [...]} and nothing else')
    names = data["may_differ"]
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise ValueError("may_differ must be a list of file names")
    if len(names) != len(set(names)):
        raise ValueError("a file is listed twice")
    for name in names:
        if name in NEVER:
            raise ValueError(f"{name} can never be listed")
        if name not in gate_files:
            raise ValueError(f"{name!r} is not a gate file (use exact names from scripts/gate_files.txt, no patterns)")
    return names


def main():
    lines = Path(sys.argv[1]).read_text(encoding="utf-8").splitlines()
    gate_files = [line for line in lines if line.strip() and not line.startswith("#")]
    try:
        names = parse(sys.stdin.read(), gate_files)
    except (ValueError, RecursionError) as error:
        print(f"{NAME}: {error}")
        return 1
    print("\n".join(names))
    return 0


if __name__ == "__main__":
    sys.exit(main())
