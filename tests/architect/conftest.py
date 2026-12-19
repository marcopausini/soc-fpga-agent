"""Fixture of the architect tests: the made-up project of `fixtures/project/`, an invented composite part type (`qz7`,
one block `qzcore`) and an invented bought IP (`qzfilt`), with a stand-in data sheet, its derived copy and an invented
vendor driver. Copied for each test into a temporary folder, made a Git repository, each part type tagged as approved
at its device gate. No project or vendor content."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
PROJECT = HERE / "fixtures" / "project"
SCRIPTS = HERE.parents[1] / ".claude" / "skills" / "architect" / "scripts"
sys.path.insert(0, str(SCRIPTS))
GIT_ENV = {"GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
           "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
PARTS = ("qz7", "qzcore", "qzfilt")


@pytest.fixture
def project(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    for k, v in GIT_ENV.items():
        monkeypatch.setenv(k, v)
    root = tmp_path / "soc-fpga-dut"
    shutil.copytree(PROJECT, root)
    for args in (["init", "-q"], ["add", "-A"], ["commit", "-q", "-m", "fixture"]) + tuple(["tag", f"sya-part-{t}-v1"] for t in PARTS):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)
    return root
