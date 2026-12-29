"""S0.8 to S0.10: the CI must-have checks (story #43). Text checks only: CI installs pytest and nothing else."""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOWS = sorted((ROOT / ".github" / "workflows").glob("*.yml"))
SCRIPT = ROOT / "scripts" / "check_local.sh"
CI = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")


def _jobs():
    """Job names of ci.yml: the two-space keys under `jobs:`."""
    return re.findall(r"^  ([a-z][a-z-]*):\s*$", CI.split("\njobs:\n", 1)[1], re.M)


# ---- S0.8 ----
def test_s08_every_workflow_token_is_read_only():
    for path in WORKFLOWS:
        text = path.read_text(encoding="utf-8")
        assert re.search(r"^permissions:\n  contents: read\n", text, re.M), path.name


def test_s08_every_action_is_pinned_to_a_full_sha_with_its_tag_in_a_comment():
    for path in WORKFLOWS:
        uses = re.findall(r"^\s*-?\s*uses: (\S+)(.*)$", path.read_text(encoding="utf-8"), re.M)
        assert uses, path.name
        for ref, rest in uses:
            if ref.startswith("./"):  # a reusable workflow in this same repo (roadmap-call.yml): the commit that runs is the commit of the caller
                continue
            assert re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref), f"{path.name}: {ref}"
            assert re.search(r"#\s*v\d+(\.\d+)*", rest), f"{path.name}: {ref} has no tag comment"


def test_s08_dependabot_updates_github_actions_weekly():
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert re.search(r'package-ecosystem: "?github-actions"?', text)
    assert re.search(r'directory: "?/"?', text)
    assert re.search(r'interval: "?weekly"?', text)


# ---- S0.9 ----
def test_s09_ci_has_a_secret_scan_job_that_checks_the_binary_checksum():
    assert "\n  secret-scan:\n" in CI
    section = CI.split("\n  secret-scan:\n", 1)[1].split("\n  test:", 1)[0]
    assert "check_secrets_push.sh" in section and "sha256sum -c" in section and "fetch-depth: 0" in section


def test_s09_a_pr_scans_only_its_own_commits_a_push_scans_the_whole_history():
    section = CI.split("\n  secret-scan:\n", 1)[1].split("\n  test:", 1)[0]
    assert 'check_secrets_push.sh - "$BASE_SHA"' in section and "check_secrets_push.sh --history" in section  # a long or forked history must not turn a child's PR red
    assert "pull_request" in section and "else" in section


def test_s09_dependency_review_runs_on_pull_requests():
    assert "dependency-review" in _jobs()
    assert "actions/dependency-review-action@" in CI
    assert re.search(r"dependency-review:\n(?:    .*\n)*?    if: github\.event_name == 'pull_request'", CI)


def test_s09_the_gate_waits_for_the_new_jobs():
    gate = CI.split("\n  gate:\n", 1)[1]
    needs = re.search(r"needs: \[([^\]]*)\]", gate).group(1)
    for job in ("secret-scan", "dependency-review"):
        assert job in needs, job


# ---- S0.10: scripts/check_local.sh, run in a throwaway git repo ----
def _git(cwd, *args):
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


@pytest.fixture
def repo(tmp_path):
    """A repo whose `origin/dev` is the first commit, so check_local.sh has a base to compare with."""
    _git(tmp_path, "init", "-q", "-b", "work")
    _git(tmp_path, "config", "user.email", "t@example.com")
    _git(tmp_path, "config", "user.name", "T")
    (tmp_path / "README.md").write_text("# base\n", encoding="utf-8")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "docs: base")
    _git(tmp_path, "update-ref", "refs/remotes/origin/dev", "HEAD")
    return tmp_path


def run(repo, *checks, base=None):
    env = {**os.environ, "BASE": base} if base else None
    proc = subprocess.run(["bash", str(SCRIPT), *checks], cwd=repo, capture_output=True, text=True, env=env)
    return proc.returncode, proc.stdout + proc.stderr


def commit(repo, files, msg="feat: change"):
    for name, content in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", msg)


def test_s10_merge_marker_at_line_start_fails(repo):
    commit(repo, {"a.py": "x = 1\n<<<<<<< HEAD\ny = 2\n"})
    code, out = run(repo, "markers")
    assert code == 1 and "a.py" in out


def test_s10_marker_named_inside_a_string_passes(repo):
    commit(repo, {"a.py": 'MARKERS = ("<<<<<<< ", "=======", ">>>>>>> ")\n'})
    assert run(repo, "markers")[0] == 0


def test_s10_unclosed_markdown_block_fails_closed_one_passes(repo):
    commit(repo, {"a.md": "```\ncode\n"})
    assert run(repo, "md-blocks")[0] == 1
    commit(repo, {"a.md": "```\ncode\n```\n"})
    assert run(repo, "md-blocks")[0] == 0


def test_s10_file_over_500kb_fails(repo):
    commit(repo, {"big.txt": "x" * 512001})
    code, out = run(repo, "sizes")
    assert code == 1 and "big.txt" in out


def test_s10_non_conventional_commit_subject_fails(repo):
    commit(repo, {"a.txt": "1\n"}, "bad message on purpose")
    code, out = run(repo, "commits")
    assert code == 1 and "bad message on purpose" in out


def test_s10_conventional_commit_subjects_pass(repo):
    commit(repo, {"a.txt": "1\n"}, "fix(ci): one")
    assert run(repo, "commits")[0] == 0


def test_s10_pr_over_fifty_files_fails_fifty_passes(repo):
    commit(repo, {f"p/f{i}.txt": "x\n" for i in range(51)})
    assert run(repo, "pr-size")[0] == 1
    _git(repo, "reset", "-q", "--hard", "origin/dev")
    commit(repo, {f"p/f{i}.txt": "x\n" for i in range(50)})
    assert run(repo, "pr-size")[0] == 0


# ---- release PR exemption: only a release/* branch going into main (a release aggregates already-
# reviewed dev commits, not new review surface); the same branch going into dev is still capped ----
def test_s10_a_release_branch_into_main_over_fifty_files_is_exempt_from_pr_size(repo):
    _git(repo, "update-ref", "refs/remotes/origin/main", "HEAD")
    _git(repo, "branch", "-m", "release/v0.9.0")
    commit(repo, {f"p/f{i}.txt": "x\n" for i in range(51)})
    code, out = run(repo, "pr-size", base="main")
    assert code == 0 and "skip" in out.lower()


def test_s10_a_release_branch_into_dev_over_fifty_files_still_fails(repo):
    _git(repo, "branch", "-m", "release/v0.9.0")
    commit(repo, {f"p/f{i}.txt": "x\n" for i in range(51)})
    assert run(repo, "pr-size", base="dev")[0] == 1


def test_s10_a_non_release_branch_over_fifty_files_still_fails(repo):
    _git(repo, "branch", "-m", "feat/not-a-release")
    commit(repo, {f"p/f{i}.txt": "x\n" for i in range(51)})
    assert run(repo, "pr-size")[0] == 1


# ---- story #219 (#375 review): recorded reference images are looked at, not read, so they are not review surface.
# Only PNGs under the protected folder ui/ios/ShipQuickUITests/__Snapshots__/ are left out of the count;
# every other file still counts, a __Snapshots__/ folder anywhere else included ----
def test_s219_reference_images_under_snapshots_do_not_count_toward_pr_size(repo):
    files = {f"p/f{i}.txt": "x\n" for i in range(10)}
    files.update({f"ui/ios/ShipQuickUITests/__Snapshots__/X/test{i}.png": "p" for i in range(45)})
    commit(repo, files)
    code, out = run(repo, "pr-size")
    assert code == 0 and "Counted files: 10" in out, out


def test_s219_a_png_outside_snapshots_and_a_non_png_inside_still_count(repo):
    files = {f"p/f{i}.png": "p" for i in range(50)}
    files["ui/ios/ShipQuickUITests/__Snapshots__/X/notes.txt"] = "n\n"
    commit(repo, files)
    assert run(repo, "pr-size")[0] == 1


def test_s219_pngs_in_a_snapshots_folder_outside_the_protected_path_still_count(repo):
    commit(repo, {f"docs/__Snapshots__/x{i}.png": "p" for i in range(51)})
    code, out = run(repo, "pr-size")
    assert code == 1 and "Counted files: 51" in out, out


def test_s219_cis_pr_size_job_leaves_out_the_same_reference_images():
    section = CI.split("\n  pr-size:\n", 1)[1].split("\n  frontend-design:", 1)[0]
    anchored = "^ui\\/ios\\/ShipQuickUITests\\/__Snapshots__\\/.*\\.png$"
    assert section.count(anchored) == 2, "both awk lines must anchor the exclusion to the protected folder"


def test_s10_cis_pr_size_job_has_the_same_release_exemption_scoped_to_main():
    section = CI.split("\n  pr-size:\n", 1)[1].split("\n  frontend-design:", 1)[0]
    assert "release/*" in section and "skip pr-size" in section
    assert "base_ref" in section.split("skip pr-size", 1)[0], "the exemption must check the base is main, not only the head branch name"


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is installed on the Mac; CI runs the secret-scan job instead")
def test_s09_a_planted_secret_fails_and_a_clean_repo_passes(repo):
    assert run(repo, "secrets")[0] == 0
    fake = "k9Zx3QpL7vB2" + "nM8tR5wY1cD6hJ4aS0fG"  # built at run time: the literal must not sit in this repo (the scan would flag it)
    commit(repo, {"cfg.py": f'API_SECRET_KEY = "{fake}"\n'})
    code, out = run(repo, "secrets")
    assert code == 1 and "generic-api-key" in out


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks is installed on the Mac")
def test_s10_the_fast_commit_check_reads_only_staged_files(repo):
    fake = "p4Wq8ZxK2mV7" + "nB5tR1yL9cD3hJ6aS0fG"  # run-time key, see above
    (repo / "cfg.py").write_text(f'API_SECRET_KEY = "{fake}"\n', encoding="utf-8")
    _git(repo, "add", "cfg.py")
    code, out = run(repo, "secrets-staged")
    assert code == 1 and "generic-api-key" in out
    _git(repo, "commit", "-q", "-m", "feat: key")           # now it is history, not staged
    assert run(repo, "secrets-staged")[0] == 0               # the fast check does not rescan old commits
    assert run(repo, "secrets")[0] == 1                      # the full scan still finds it


def test_s10_ci_and_the_script_use_the_same_marker_pattern():
    pattern = r"'^(<<<<<<< |=======$|>>>>>>> )'"
    assert pattern in CI
    assert pattern in SCRIPT.read_text(encoding="utf-8")
    assert not re.search(r'grep -r "<<<<<<<\\\|', CI), "the old unanchored grep is still in ci.yml"


def test_s10_pre_commit_runs_the_local_checks():
    text = (ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8")
    assert "scripts/check_local.sh" in text
    assert "pre-push" in text
    assert "secrets-staged" in text.split("stages: [pre-push]")[0], "the commit stage must use the staged-only secret check"


def test_s10_this_repo_passes_its_own_marker_and_markdown_checks():
    for check in ("markers", "md-blocks"):
        code, out = run(ROOT, check)
        assert code == 0, out


# ---- story #121: check_local.sh runs the same frontend-design gate on the commit log (no PR body exists yet before a push) ----
def test_s121_frontend_design_passes_with_nothing_configured(repo):
    commit(repo, {"a.txt": "1\n"}, "feat: a change")
    assert run(repo, "frontend-design")[0] == 0


def test_s121_frontend_design_fails_when_a_configured_path_is_touched_with_no_board(repo):
    commit(repo, {"docs/frontend-paths.txt": "frontend/*\n"}, "chore: frontend paths")
    _git(repo, "update-ref", "refs/remotes/origin/dev", "HEAD")
    commit(repo, {"frontend/screen.tsx": "x\n"}, "feat: a screen with no board")
    code, out = run(repo, "frontend-design")
    assert code == 1 and "frontend/screen.tsx" in out


def test_s121_frontend_design_passes_when_a_commit_message_names_the_board(repo):
    commit(repo, {"docs/frontend-paths.txt": "frontend/*\n"}, "chore: frontend paths")
    _git(repo, "update-ref", "refs/remotes/origin/dev", "HEAD")
    commit(repo, {"frontend/screen.tsx": "x\n"}, "feat: a screen\n\nDesign board: Production/Login\nApproved: 2026-10-30")
    assert run(repo, "frontend-design")[0] == 0


def test_s121_ci_has_a_frontend_design_job_on_every_pr_and_the_gate_waits_for_it():
    assert "frontend-design" in _jobs()
    section = CI.split("\n  frontend-design:\n", 1)[1].split("\n  team-block:", 1)[0]
    assert "check_frontend_design.sh" in section
    assert "--head" in section and "head_ref" in section   # PR #123 blocker: checkout is detached, the branch name must be passed explicitly
    gate = CI.split("\n  gate:\n", 1)[1]
    needs = re.search(r"needs: \[([^\]]*)\]", gate).group(1)
    assert "frontend-design" in needs


# ---- S0.8 (stacked PRs, rule 23): CI runs on a PR whatever its base branch is ----
def test_s08_ci_runs_on_pull_requests_into_any_branch():
    on_block = CI.split("\npermissions:", 1)[0]
    assert re.search(r"^  pull_request:\s*$", on_block, re.M), "no pull_request trigger"
    assert not re.search(r"^  pull_request:\n    branches:", on_block, re.M), "pull_request is limited to some base branches"


# ---- S0.13 (story #44): the roadmap workflow builder is tested in CI too ----
def test_s13_ci_runs_the_roadmap_node_tests():
    assert "node --test roadmap/*.test.js" in CI
    assert "actions/setup-node@" in CI  # the pin test above checks it is a full SHA with its tag


# ---- story #113: a Dependabot PR has no teammate block, and dependency bumps target dev, not main ----
def test_s113_team_block_job_exempts_dependabot_before_checking_the_block():
    section = CI.split("\n  team-block:\n", 1)[1].split("\n  secret-scan:", 1)[0]
    step = section.split('Check the teammate block in the PR body', 1)[1]
    assert re.search(r"dependabot", step, re.I), "team-block has no Dependabot exemption, same pattern as check_closes.py"
    assert step.lower().index("dependabot") < step.index("check_block.py"), "the exemption must run before the block check"


def test_s113_dependabot_bumps_target_dev():
    text = (ROOT / ".github" / "dependabot.yml").read_text(encoding="utf-8")
    assert re.search(r'target-branch: "?dev"?', text)


# ---- story #120: a dev -> main (app promotion) PR's UAT checklist is checked in CI too ----
def test_s120_ci_has_a_uat_checklist_job_scoped_to_main_only():
    assert "uat-checklist" in _jobs()
    section = CI.split("\n  uat-checklist:\n", 1)[1].split("\n  secret-scan:", 1)[0]
    assert "github.base_ref == 'main'" in section
    assert "check_uat.py" in section
    assert "has_dev_link.sh" in section   # exempt by project (story #122), never by PR title


def test_s120_the_gate_waits_for_uat_checklist():
    gate = CI.split("\n  gate:\n", 1)[1]
    needs = re.search(r"needs: \[([^\]]*)\]", gate).group(1)
    assert "uat-checklist" in needs


# ---- story #126: a release freeze is a mechanism, not a sentence ----
def test_s126_ci_has_a_freeze_job_scoped_to_main_only():
    assert "freeze" in _jobs()
    section = CI.split("\n  freeze:\n", 1)[1].split("\n  secret-scan:", 1)[0]
    assert "github.base_ref == 'main'" in section
    assert "check_freeze.py" in section
    assert ".shipquick/freeze" in section


def test_s126_the_gate_waits_for_freeze():
    gate = CI.split("\n  gate:\n", 1)[1]
    needs = re.search(r"needs: \[([^\]]*)\]", gate).group(1)
    assert "freeze" in needs


# ---- story #131: harden the merge gate ----
def test_s131_ci_has_a_disable_comments_job_on_every_pr():
    assert "disable-comments" in _jobs()
    section = CI.split("\n  disable-comments:\n", 1)[1].split("\n  secret-scan:", 1)[0]
    assert "if: github.event_name == 'pull_request'" in section
    assert "check_disable_comments.py" in section


def test_s131_the_gate_waits_for_disable_comments():
    gate = CI.split("\n  gate:\n", 1)[1]
    needs = re.search(r"needs: \[([^\]]*)\]", gate).group(1)
    assert "disable-comments" in needs
