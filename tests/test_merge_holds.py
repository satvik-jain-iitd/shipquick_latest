"""Story #655: a hold, a standing objection or a stale base stops the merge gate."""
import pytest

from test_review_merge import env, good  # noqa: F401 (env is a fixture)


def stops(result, merged, words):
    assert result.returncode == 1 and "pr merge" not in merged, (result.stdout, result.stderr)
    assert words in result.stderr, result.stderr


def test_s655_a_clean_pr_still_merges(env):  # noqa: F811
    r, merged = env(pr={**good(), "labels": [{"name": "size:S"}]})
    assert r.returncode == 0 and "pr merge" in merged, r.stderr


@pytest.mark.parametrize("label", ["do-not-merge", "hold", "Do-Not-Merge"])
def test_s655_a_hold_label_refuses(env, label):  # noqa: F811
    stops(*env(pr={**good(), "labels": [{"name": label}]}), "held by the label")


def test_s655_a_standing_change_request_refuses(env):  # noqa: F811
    pr = good()
    pr["reviews"].insert(0, {"author": {"login": "some-owner"}, "state": "CHANGES_REQUESTED", "commit": {"oid": "old"}, "body": "no"})
    pr["reviews"].append({"author": {"login": "some-owner"}, "state": "COMMENTED", "commit": {"oid": "abc123"}, "body": "note"})
    stops(*env(pr=pr), "some-owner asked for changes")


def test_s655_a_draft_still_refuses(env):  # noqa: F811
    stops(*env(pr={**good(), "isDraft": True}), "draft")


def test_s655_a_head_behind_its_base_refuses(env):  # noqa: F811
    r, merged = env(behind="2")
    stops(r, merged, "2 commit(s) behind dev")
    assert merged.calls.rstrip().splitlines()[-1].find("compare/dev...abc123") >= 0, merged.calls


@pytest.mark.parametrize("answer", ["", "null"])
def test_s655_an_unreadable_compare_refuses(env, answer):  # noqa: F811
    stops(*env(behind=answer), "cannot tell whether")
