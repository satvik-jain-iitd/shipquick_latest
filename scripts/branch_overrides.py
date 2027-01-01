#!/usr/bin/env python3
"""Story #658: read .shipquick/branch-overrides.json (stdin) and print the gate files that may differ on a code branch.

usage: branch_overrides.py <gate-file-list> < branch-overrides.json
       branch_overrides.py --hooks <hook-config-here> < hook-config-of-the-kit-branch
Exit 0 prints one name per line (--hooks prints nothing). Exit 1 prints why: a weak list is never read as a short one.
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
    if not isinstance(data, dict) or sorted(data) != ["may_differ", "version"] or type(data["version"]) is not int or data["version"] != 1:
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


def hook_parts(text):
    """The top-level settings of a pre-commit config, and its hooks as (repo without hooks, hook) pairs."""
    import yaml   # comes with pre-commit; without it the file cannot be read, so the caller fails
    data = yaml.safe_load(text)
    hooks = [({k: v for k, v in repo.items() if k != "hooks"}, hook) for repo in data["repos"] for hook in repo["hooks"]]
    return {k: v for k, v in data.items() if k != "repos"}, hooks


def check_hooks(kit_text, here_text):
    """Why the copy here does not keep the ShipQuick hooks of the kit copy, or "" when it does. Words are not enough:
    the hooks git would run must be the kit's, field for field, under the same top-level settings."""
    kit_top, kit_hooks = hook_parts(kit_text)
    top, hooks = hook_parts(here_text)
    ours = [(repo, hook) for repo, hook in kit_hooks
            if hook.get("id") == "shipquick-kit" or "check_local.sh" in str(hook.get("entry", ""))]
    ids = {hook.get("id") for _, hook in ours}
    if "shipquick-kit" not in ids or not ids - {"shipquick-kit"}:
        return "the kit branch copy has no ShipQuick hooks to compare with"
    changed = [str(hook.get("id")) for repo, hook in ours if (repo, hook) not in hooks]
    if changed:
        return "these hooks are missing or changed: " + ", ".join(changed)
    if top != kit_top:
        return "the settings outside repos differ from the kit branch copy"
    return ""


def main():
    if sys.argv[1] == "--hooks":
        try:
            why = check_hooks(sys.stdin.read(), Path(sys.argv[2]).read_text(encoding="utf-8"))
        except Exception as error:   # any file that cannot be read this way is a fail, never a pass
            why = f"cannot be read as a hook config ({type(error).__name__})"
        print(why, end="")
        return 1 if why else 0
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
