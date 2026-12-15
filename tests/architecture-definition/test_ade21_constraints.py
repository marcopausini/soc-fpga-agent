"""ADE21: no project marker, no file of WI-031 changed, every prompt's SHA-256 in the log lines (ADA.R99, ADA.R100,
ADA.R102)."""
import hashlib
import json
import subprocess
from pathlib import Path

import pytest

from test_ade5_6_7_12_levels import fresh  # noqa: F401  (the fixture)

ROOT = Path(__file__).resolve().parents[2]
MARKERS = ROOT.parent.parent.parent / "soc-fpga-sfu/project-markers.txt"
PROMPTS = ROOT / "tools/architecture-definition/archdef/prompts"


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True)


@pytest.mark.skipif(not MARKERS.is_file(), reason="the markers file of the project is not beside this clone")
def test_no_project_marker():
    r = git("grep", "-n", "-E", "-f", str(MARKERS))
    assert r.returncode == 1 and not r.stdout, r.stdout[:2000]


def test_no_file_of_wi031_changed():
    base = git("merge-base", "HEAD", "main").stdout.strip()
    if not base:
        pytest.skip("no main branch to compare with")
    changed = git("diff", "--name-only", base, "HEAD").stdout.split()
    assert not [p for p in changed if p.startswith("tools/syr/")]


def test_every_prompt_sha256_in_the_log(fresh, tmp_path):
    from test_ade5_6_7_12_levels import run_system
    assert run_system(fresh, tmp_path / "out") == 0
    lines = [json.loads(x) for x in (tmp_path / "calls/widget-run-system-1/calls/usage.jsonl").read_text().splitlines()]
    sysha = hashlib.sha256((PROMPTS / "system.md").read_bytes()).hexdigest()
    assert lines and all(x["sha256"]["system"] == sysha and len(x["sha256"]["task"]) == 64 for x in lines)
