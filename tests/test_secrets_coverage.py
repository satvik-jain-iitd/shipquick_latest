"""Story #660: what the outgoing secret scan sees, and what it does not. Made-up tokens, built at run time."""
import base64
import gzip
import random
import string
from pathlib import Path

import pytest

from test_secrets_push import fake_secret, leak, pytestmark, repo  # noqa: F401  (fixture and skip mark)

RULES = Path(__file__).resolve().parents[1] / "docs" / "PR_RULES.md"


def rand(n, alphabet=string.ascii_letters + string.digits):
    return "".join(random.choices(alphabet, k=n))


def vendor_tokens():
    upper, hexa, digits = string.ascii_uppercase + "234567", "0123456789abcdef", string.digits
    body = "\n".join(rand(64) for _ in range(10))
    return {
        "github-fine": f"k = github_pat_{rand(22)}_{rand(59)}",
        "aws": f"k = AKIA{rand(16, upper)}",
        "slack": f"k = xoxb-{rand(12, digits)}-{rand(12, digits)}-{rand(24)}",
        "stripe": f"k = sk_live_{rand(32)}",
        "google": f"k = AIza{rand(35)}",
        "anthropic": f"k = sk-ant-api03-{rand(93)}AA",
        "openai": f"k = sk-proj-{rand(74)}T3BlbkFJ{rand(74)}",
        "supabase": f"token = sbp_{rand(40, hexa)}",
        "private-key": f"-----BEGIN RSA PRIVATE KEY-----\n{body}\n-----END RSA PRIVATE KEY-----",
        "jwt": f"k = eyJ{rand(20)}.eyJ{rand(40)}.{rand(43)}",
        "telegram": f"telegram_bot_token = {rand(10, digits)}:AA{rand(33)}",
        "twilio": f"k = SK{rand(32, hexa)}",
        "gitlab": f"k = glpat-{rand(20)}",
        "npm": f"k = npm_{rand(36, string.ascii_lowercase + digits)}",
        "sendgrid": f"k = SG.{rand(22)}.{rand(43)}",
    }


def push(repo, ref="feat/a"):
    repo.install()
    return repo.push(ref)


def test_s660_every_vendor_shape_is_blocked_and_redacted(repo):
    tokens = vendor_tokens()
    repo.branch("feat/a", "dev")
    for name, text in tokens.items():
        (repo.work / f"{name}.txt").write_text(text + "\n")
    repo.commit("tokens")
    code, out = push(repo)
    assert code != 0 and not repo.on_remote("feat/a"), out
    assert [n for n in tokens if f"{n}.txt:" not in out] == [], out
    assert [n for n, t in tokens.items() if t.split()[-1] in out and n != "private-key"] == [], out


@pytest.mark.parametrize("encode", [lambda s: s.encode("latin-1"), lambda s: b"\x00\x01" + s.encode("latin-1"),
                                    lambda s: base64.b64encode(s.replace('é ', '').encode())],
                         ids=["latin-1", "binary", "base64"])
def test_s660_a_secret_in_these_file_forms_is_blocked(repo, encode):
    repo.branch("feat/a", "dev")
    (repo.work / "f.dat").write_bytes(encode(f'é k = "{fake_secret()}"\n'))
    repo.commit("file")
    code, out = push(repo)
    assert code != 0 and not repo.on_remote("feat/a"), out


def test_s660_a_reviewed_exception_covers_only_its_own_finding(repo):
    repo.branch("feat/a", "dev", leak())
    sha = repo.git("rev-parse", "HEAD").stdout.strip()
    repo.git("checkout", "-q", "dev")
    (repo.work / ".gitleaksignore").write_text(f"# reviewed\n{sha}:leak.py:github-pat:1\n")
    repo.commit("exception")
    repo.git("push", "-q", "origin", "dev")
    repo.git("checkout", "-q", "feat/a")
    repo.commit("second", leak()[1])
    code, out = push(repo)
    assert code != 0 and "second.py" in out and "leak.py" not in out, out


def in_file(path, encode=str.encode):
    def make(repo, token):
        target = repo.work / path.replace("TOKEN", token)
        target.parent.mkdir(exist_ok=True)
        target.write_bytes(encode(f'k = "{token}"\n'))
        repo.git("add", "-A", "-f")
        repo.git("commit", "-q", "-m", "chore: file")
    return make


def file_name(repo, token):
    (repo.work / f"{token}.txt").write_text("x\n")
    repo.git("add", "-A")
    repo.git("commit", "-q", "-m", "chore: name")


def branch_name(repo, token):
    repo.commit("c")
    repo.git("branch", "-q", f"feat/{token}")
    return f"feat/{token}"


def tag_name(repo, token):
    repo.commit("c")
    repo.git("tag", token)
    return token


def author_name(repo, token):
    repo.env["GIT_AUTHOR_NAME"] = token
    repo.commit("c")


# Each of these passes the scan today. The words on the left must be in docs/PR_RULES.md, so no one reads it as covered.
# When the scan learns one, its test fails: move it to the blocked tests and take its words out of the page.
NOT_SEEN = {
    "UTF-16 text": in_file("u.txt", lambda s: s.encode("utf-16")),
    "compressed files": in_file("c.gz", lambda s: gzip.compress(s.encode())),
    "file names": file_name,
    "branch names": branch_name,
    "tag names": tag_name,
    "author names": author_name,
    "lock files": in_file("yarn.lock"),
    "`node_modules`": in_file("node_modules/x.js"),
    "`.svg`": in_file("a.svg"),
    "`.pdf`": in_file("a.pdf"),
    "`.bin`": in_file("a.bin"),
    "Supabase": lambda repo, _: in_file("s.txt")(repo, "sbp_" + rand(40, "0123456789abcdef")),
}


@pytest.mark.parametrize("words", NOT_SEEN)
def test_s660_what_the_scan_does_not_see_is_written_down(repo, words):
    repo.branch("feat/a", "dev")
    ref = NOT_SEEN[words](repo, fake_secret()) or "feat/a"
    code, out = push(repo, ref)
    assert code == 0, out
    section = RULES.read_text(encoding="utf-8").partition("## 18. What the secret scan does not see")[2]
    assert words in section, f"docs/PR_RULES.md section 18 does not name: {words}"
