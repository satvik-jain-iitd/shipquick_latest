"""Story #140: the one parser for .shipquick/roles.yml. Which GitHub accounts play the coder and
reviewer role, who owns the project, and where the ShipQuick kit's home repo is (for a fork). No
account name lives in any other ShipQuick script -- they all call this one.

File shape (a tiny fixed format, not full YAML -- parsed without a dependency):
  coder:
    - account-one
    - account-two
  reviewer:
    - account-three
  owner: account-three
  shipquick_repo: owner/repo
  owner_approver: account  # optional (story #689): the owner's own account; never a coder or reviewer
  coder_sessions:          # optional (ADR-011): agent session names, e.g. proj-dev
    - proj-dev
  reviewer_sessions:       # optional: e.g. proj-qa. One name may never appear twice.
    - proj-qa

Several coders or reviewers are allowed (a list per role). Usage:
  python3 scripts/roles.py get coder|reviewer|owner|shipquick_repo|owner_approver|coder_sessions|reviewer_sessions [--file <path>]
Prints the value (lists comma-separated), or exits 1 with the reason. An unset session list
prints nothing and exits 0: the session checks are opt-in.
"""
import argparse
import re
import sys
import unicodedata
from pathlib import Path

DEFAULT_FILE = ".shipquick/roles.yml"
SESSION_KEYS = ("coder_sessions", "reviewer_sessions")
LIST_ITEM = re.compile(r"^\s*-\s*(\S+)\s*$")
LIST_HEAD = re.compile(r"^(\w+):\s*$")
SCALAR = re.compile(r"^(\w+):\s*(\S+)\s*$")
APPROVER_LINE = re.compile(r"owner_approver: *([A-Za-z0-9](?:-?[A-Za-z0-9]){0,38})")


def parse(text: str) -> dict:
    """{"coder": [...], "reviewer": [...], "owner": "...", "shipquick_repo": "..."}. `#` comments
    and blank lines are ignored."""
    data: dict = {}
    current_list_key = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if not line.strip():
            continue
        m = LIST_ITEM.match(line)
        if m and current_list_key:
            data.setdefault(current_list_key, []).append(m.group(1))
            continue
        current_list_key = None
        m = LIST_HEAD.match(line)
        if m:
            current_list_key = m.group(1)
            data.setdefault(current_list_key, [])
            continue
        m = SCALAR.match(line)
        if m:
            data[m.group(1)] = m.group(2)
    return data


def load(path=DEFAULT_FILE) -> dict:
    """Raises FileNotFoundError or ValueError with a message safe to print and act on."""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"no {path}: run adopt.sh <path> --coder <acct> --reviewer <acct> --owner <acct>, or fill it by hand")
    data = parse(p.read_text(encoding="utf-8"))
    missing = [k for k in ("coder", "reviewer", "owner") if not data.get(k)]
    if missing:
        raise ValueError(f"{path} is missing {', '.join(missing)} -- fill it in before any script trusts it")
    if bool(data.get(SESSION_KEYS[0])) != bool(data.get(SESSION_KEYS[1])):
        raise ValueError(f"{path}: set both coder_sessions and reviewer_sessions, or neither -- one alone "
                         "lets a commit skip Built-by: or a session approve its own work (ADR-011)")
    for k in SESSION_KEYS:
        if k in data and not isinstance(data[k], list):
            raise ValueError(f"{path}: {k} must be a list, one '  - <name>' line per session")
    seen = set()
    for name in (s.lower() for k in SESSION_KEYS for s in data.get(k, [])):
        if name in seen:
            raise ValueError(f"{path}: session {name} appears twice -- one session plays one part (ADR-011)")
        seen.add(name)
    # story #689: optional. The owner's own account, whose approval is his yes on a protected change. Any line that
    # speaks of an approver and is not exactly right refuses: "not set" would bring back the text yes.
    said = []
    for raw in p.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].rstrip()
        if "approver" in "".join(c for c in line if unicodedata.category(c) != "Cf").lower():   # Cf: zero-width marks
            said.append(APPROVER_LINE.fullmatch(line))
    if len(said) > 1 or None in said:
        raise ValueError(f"{path}: owner_approver must be one line, once, `owner_approver: <GitHub login>`")
    approver = said[0][1] if said else None
    if approver and approver.lower() in (a.lower() for a in [*data["coder"], *data["reviewer"]]):
        raise ValueError(f"{path}: owner_approver must not be a coder or reviewer account")
    return data


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("action", choices=["get"])
    ap.add_argument("field", choices=["coder", "reviewer", "owner", "shipquick_repo", "owner_approver", *SESSION_KEYS])
    ap.add_argument("--file", default=DEFAULT_FILE)
    a = ap.parse_args(argv)
    try:
        data = load(a.file)
    except (FileNotFoundError, ValueError) as e:
        print(str(e), file=sys.stderr)
        return 1
    value = data.get(a.field)
    if value is None and a.field in SESSION_KEYS:
        value = []
    if value is None and a.field == "owner_approver":
        value = ""
    if value is None:
        print(f"{a.field} is not set in {a.file}", file=sys.stderr)
        return 1
    print(",".join(value) if isinstance(value, list) else value)
    return 0


if __name__ == "__main__":
    sys.exit(main())
