"""Story #652: only named, synthetic pictures may leave CI for a public place. Made-up file names, no real data."""
import os
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_publish.py"


def run(tmp_path, files, allow):
    out = tmp_path / "out"
    out.mkdir()
    for name in files:
        (out / name).parent.mkdir(parents=True, exist_ok=True)
        (out / name).write_text("secret-content")
    listing = tmp_path / "publish.txt"
    if allow is not None:
        listing.write_text("".join(f"{line}\n" for line in allow))
    return subprocess.run([sys.executable, str(SCRIPT), str(out), str(listing)], capture_output=True, text=True)


@pytest.mark.parametrize("name", ["step-143-scrollUntilVisible.png", "run.mp4", "maestro.log", "trace.zip", "sub/window.xml"])
def test_s652_failure_pictures_videos_and_logs_are_refused(tmp_path, name):
    r = run(tmp_path, ["home.png", name], ["home.png"])
    assert r.returncode == 1 and name in r.stdout and "secret-content" not in r.stdout + r.stderr, r.stdout + r.stderr


@pytest.mark.parametrize("name", ["run.mp4", "maestro.log", "trace.zip"])
def test_s652_a_video_log_or_trace_is_refused_even_when_listed(tmp_path, name):
    assert run(tmp_path, [name], [name]).returncode == 1


def test_s652_only_allow_listed_synthetic_files_pass(tmp_path):
    r = run(tmp_path, ["home.png", "sub/cart.jpg"], ["# made-up data only", "home.png", "sub/cart.jpg"])
    assert r.returncode == 0, r.stdout + r.stderr


def test_s652_a_wildcard_does_not_list_a_failure_picture(tmp_path):
    assert run(tmp_path, ["step-1.png"], ["*.png"]).returncode == 1


def test_s652_a_link_out_of_the_folder_is_refused(tmp_path):
    (tmp_path / "private.png").write_text("x")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "home.png").symlink_to(tmp_path / "private.png")
    (tmp_path / "publish.txt").write_text("home.png\n")
    r = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "out"), str(tmp_path / "publish.txt")], capture_output=True, text=True)
    assert r.returncode == 1, r.stdout + r.stderr


@pytest.mark.parametrize("allow", [None, [], ["# nothing yet"]], ids=["missing", "empty", "comments-only"])
def test_s652_a_missing_or_empty_list_refuses(tmp_path, allow):
    assert run(tmp_path, ["home.png"], allow).returncode == 1


def test_s652_a_missing_folder_refuses(tmp_path):
    (tmp_path / "publish.txt").write_text("home.png\n")
    r = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "nope"), str(tmp_path / "publish.txt")], capture_output=True, text=True)
    assert r.returncode == 1, r.stdout + r.stderr


@pytest.mark.parametrize("locked", ["sub", "."], ids=["subfolder", "top-folder"])
def test_s652_an_unreadable_folder_refuses(tmp_path, locked):
    out = tmp_path / "out"
    (out / "sub").mkdir(parents=True)
    (out / "home.png").write_text("x")
    (out / "sub" / "secret.log").write_text("x")
    (tmp_path / "publish.txt").write_text("home.png\n")
    (out / locked).chmod(0)
    try:
        r = subprocess.run([sys.executable, str(SCRIPT), str(out), str(tmp_path / "publish.txt")], capture_output=True, text=True)
    finally:
        (out / locked).chmod(0o755)
    assert r.returncode == 1 and "cannot tell" in r.stdout, r.stdout + r.stderr


def test_s652_an_empty_folder_refuses(tmp_path):
    assert run(tmp_path, [], ["home.png"]).returncode == 1


def test_s652_a_special_file_is_refused(tmp_path):
    (tmp_path / "out").mkdir()
    os.mkfifo(tmp_path / "out" / "home.png")
    (tmp_path / "publish.txt").write_text("home.png\n")
    r = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "out"), str(tmp_path / "publish.txt")], capture_output=True, text=True)
    assert r.returncode == 1 and "not a plain file" in r.stdout, r.stdout + r.stderr


def test_s652_a_name_cannot_fake_an_ok_line(tmp_path):
    r = run(tmp_path, ["a\npublish: ok.log", "é.log"], ["home.png"])
    assert r.returncode == 1 and "\npublish: ok" not in r.stdout and not r.stderr, r.stdout + r.stderr


def test_s652_a_linked_subfolder_is_refused(tmp_path):
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "page.png").write_text("x")
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "home.png").write_text("x")
    (tmp_path / "out" / "sub").symlink_to(tmp_path / "private", target_is_directory=True)
    (tmp_path / "publish.txt").write_text("home.png\n")
    r = subprocess.run([sys.executable, str(SCRIPT), str(tmp_path / "out"), str(tmp_path / "publish.txt")], capture_output=True, text=True)
    assert r.returncode == 1 and "'sub': a link" in r.stdout, r.stdout + r.stderr
