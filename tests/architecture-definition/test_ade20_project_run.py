"""ADE20: project runs on a temporary Git repository (ADA.R4, ADA.R42, ADA.R94 to ADA.R96, ADA.R120): the method
status, the branch, a dirty written path, the PL level on G1 answers without approval, one commit per driver event with
the trailer of ADA.R95, the PL and PS levels started together, and a run under `--out` that commits nothing."""
import json
import subprocess
import threading

import pytest
import yaml

from archdef import config as CF, levels as LV
from archdef.cli import main
from archdef.store import Store
from test_ade5_6_7_12_levels import HERE, MAP, fresh  # noqa: F401  (fixture)

R = HERE / "fixtures/replies"
TRAILER = ("Archdef-Run", "Archdef-Driver", "Archdef-Prompts", "Archdef-Model", "Archdef-Effort", "Archdef-Seed",
           "Archdef-Tokens", "Archdef-Run-Folder")


def git(p, *a):
    return subprocess.run(["git", "-C", str(p), *a], capture_output=True, text=True, check=True).stdout


def set_status(p, status):
    c = p / "architecture/config.yaml"
    d = yaml.safe_load(c.read_text())
    d["method"]["status"] = status
    c.write_text(yaml.safe_dump(d, sort_keys=False))
    git(p, "commit", "-qam", f"method {status}")


@pytest.fixture
def repo(fresh):
    p = fresh
    git(p, "init", "-q", "-b", "main")
    git(p, "config", "user.email", "test@example.invalid")
    git(p, "config", "user.name", "Test")
    git(p, "add", "-A")
    git(p, "commit", "-qm", "fixture")
    git(p, "branch", "run-syr")
    git(p, "checkout", "-qb", "run-widget")
    return p


def run(level, p, backend=None, *extra):
    return main(["run", level, "--project", str(p), "--backend",
                 backend or f"replay:{R / level / 'map.yaml'}", *extra])


def subjects(p):
    return git(p, "log", "--format=%s").splitlines()


def test_project_run_refusals_then_one_commit_per_event(repo, capsys):
    p = repo
    assert run("system", p, f"replay:{MAP}") == 1 and "ADA.R94" in capsys.readouterr().err      # draft
    set_status(p, "approved")
    git(p, "checkout", "-q", "main")
    git(p, "merge", "-q", "run-widget")
    assert run("system", p, f"replay:{MAP}") == 1 and "ADA.R96" in capsys.readouterr().err      # other branch
    git(p, "checkout", "-q", "run-widget")
    (p / "architecture/widget/placement/sample-reading.md").write_text("A reading.\n")
    assert run("system", p, f"replay:{MAP}") == 1 and "uncommitted" in capsys.readouterr().err  # dirty path
    (p / "architecture/widget/placement/sample-reading.md").unlink()
    branches = git(p, "branch", "--list")
    n = len(subjects(p))
    assert run("system", p, f"replay:{MAP}") == 0
    assert len(subjects(p)) == n + 1 and subjects(p)[0].startswith("[archdef] run system")
    body = git(p, "log", "-1", "--format=%B")
    assert all(f"{k}: " in body for k in TRAILER)
    files = git(p, "show", "--name-only", "--format=", "HEAD").split()
    assert files and all(f.startswith(("architecture/widget/", "syr/graph/widget-", "spec/")) for f in files)
    assert git(p, "status", "--porcelain") == ""                                               # only its files, all
    assert git(p, "branch", "--list") == branches
    # the PL level on G1 answers without an approval row (ADA.R42)
    (p / "architecture/widget/ledgers/applied-g1.yaml").write_text(yaml.safe_dump({"gate": "g1", "rows": []}))
    git(p, "add", "-A")
    git(p, "commit", "-qm", "G1 answers without approval")
    assert run("pl", p) == 1 and "ADA.R42" in capsys.readouterr().err


def test_pl_and_ps_together_in_a_project_run(repo, tmp_path):
    p = repo
    set_status(p, "approved")
    assert run("system", p, f"replay:{MAP}") == 0
    cfg = CF.Config(p, CF.load(p), None)
    snap = LV.take_snapshot(cfg, Store(p, cfg, None), tmp_path / "snapshot-g1")
    (p / "architecture/widget/ledgers/applied-g1.yaml").write_text(yaml.safe_dump({
        "gate": "g1", "answers": "architecture/widget/answers/g1.md", "rows": [], "snapshot": snap,
        "approval": {"by": "project-authority", "row": "approval", "text": "Approved as a set."}}))
    git(p, "add", "-A")
    git(p, "commit", "-qm", "G1 answers")
    n = len(subjects(p))
    rc = {}
    ts = [threading.Thread(target=lambda lv=lv: rc.__setitem__(lv, run(lv, p))) for lv in ("pl", "ps")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert rc == {"pl": 0, "ps": 0}
    subj = subjects(p)[:len(subjects(p)) - n]
    assert sorted(s.split(" (")[0] for s in subj) == ["[archdef] run pl", "[archdef] run ps"]
    spans = sorted((s["acquired"], s["released"]) for lv in ("pl", "ps") for s in
                   json.loads((tmp_path / f"calls/widget-run-{lv}-1/run.json").read_text())["lock"])
    assert len(spans) == 2 and spans[0][1] <= spans[1][0]
    for k in range(2):                                     # each commit holds only its level's files
        lv = subj[k].split("run ")[1].split(" ")[0]
        files = git(p, "show", "--name-only", "--format=", f"HEAD~{k}").split()
        assert f"syr/graph/widget-{'ps' if lv == 'pl' else 'pl'}.yaml" not in files
    items = [i for lv in ("pl", "ps") if (p / f"syr/graph/widget-{lv}.yaml").is_file()
             for i in yaml.safe_load((p / f"syr/graph/widget-{lv}.yaml").read_text())["items"] if i.get("kind") == "issue"]
    assert len({i["iss"] for i in items}) == len(items)
    assert git(p, "status", "--porcelain") == ""


def test_a_run_under_out_writes_nothing_in_the_repository(repo, tmp_path):
    set_status(repo, "approved")
    head = git(repo, "rev-parse", "HEAD")
    assert run("system", repo, f"replay:{MAP}", "--out", str(tmp_path / "o")) == 0
    assert git(repo, "rev-parse", "HEAD") == head and git(repo, "status", "--porcelain") == ""
