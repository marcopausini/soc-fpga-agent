"""ADE18, ADE19 and ADE20 on the PL and PS levels: `archdef gate G2` on their model; in a project run the gate's commit
holds the explorer's page, and `answers G2` with the project authority's approval row approves items while a
stand-in's row there changes no status (ADA.R85, ADA.R95)."""
import subprocess

import pytest
import yaml

from archdef import config as CF, levels as LV
from archdef.cli import main
from archdef.common import load_yaml
from archdef.store import Store
from test_ade11_12_pl_ps import g1_applied, ready, run as run_level, R  # noqa: F401
from test_ade18_gate import configure
from test_ade19_answers import TH
from test_ade20_project_run import git, repo, run as run_in_repo, set_status, subjects  # noqa: F401
from test_ade5_6_7_12_levels import MAP, fresh  # noqa: F401  (fixture)


def write_g2_answers(p, rows, approval):
    """The answers file of G2 as the project authority fills it, committed (ADA.R96: a written path is clean)."""
    L = ["# Answers of G2", "", "| Row | Answer |", "|---|---|"] + [f"| {n} | {a} |" for n, a in sorted(rows.items())]
    L += ["| consent | yes |", f"| approval | {approval} |", "| review time | 40 min |"]
    (p / TH / "answers/g2.md").write_text("\n".join(L) + "\n")
    git(p, "add", "-A")
    git(p, "commit", "-qm", "answers G2")


def empty_fake(tmp_path):
    p = tmp_path / "nothing.yaml"
    p.write_text(yaml.safe_dump({"calls": {"g2-consolidate": {"replies": [{"yaml": {"clusters": []}}] * 3}}}))
    return f"fake:{p}"


def test_gate_g2_on_the_pl_and_ps_model(fresh, tmp_path):
    configure(fresh, tmp_path)
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    for lv in ("pl", "ps"):
        assert run_level(lv, fresh, out) == 0
    pl_before = (out / "syr/graph/widget-pl.yaml").read_bytes()
    assert main(["gate", "G2", "--project", str(fresh), "--out", str(out), "--backend", empty_fake(tmp_path)]) == 0
    gd = out / TH / "gate"
    doc = load_yaml(gd / "g2-doubts.yaml")
    assert doc["gate"] == "g2" and not any(d.get("level") == "system" for d in doc["doubts"])
    assert (gd / "g2.html").is_file() and (out / TH / "answers/g2.md").is_file()
    assert (out / "syr/graph/widget-system.yaml").is_file()
    assert (out / "syr/graph/widget-pl.yaml").read_bytes() == pl_before      # nothing changed: no doubt, no edit
    assert not (gd / "g1.html").exists()


def test_a_project_run_commits_the_explorer_page_and_the_approval_of_the_authority(repo, tmp_path):
    p = repo
    configure(p, tmp_path)
    git(p, "commit", "-qam", "explorer")
    set_status(p, "approved")
    assert run_in_repo("system", p, f"replay:{MAP}") == 0
    cfg = CF.Config(p, CF.load(p), None)
    snap = LV.take_snapshot(cfg, Store(p, cfg, None), tmp_path / "snapshot-g1")
    (p / TH / "ledgers/applied-g1.yaml").write_text(yaml.safe_dump({
        "gate": "g1", "answers": f"{TH}/answers/g1.md", "rows": [], "snapshot": snap,
        "approval": {"by": "project-authority", "row": "approval", "text": "Approved as a set."}}))
    git(p, "add", "-A")
    git(p, "commit", "-qm", "G1 answers")
    assert run_in_repo("pl", p) == 0 and run_in_repo("ps", p) == 0
    req = next(i["id"] for i in load_yaml(p / "syr/graph/widget-pl.yaml")["items"] if i.get("kind") == "requirement")
    (p / TH / "gate").mkdir(exist_ok=True)
    (p / TH / "gate/g2-lead.yaml").write_text(yaml.safe_dump({"doubts": [{                 # one doubt of the lead (ADA.R79)
        "question": "Is the requirement as the lead reads it?", "items": [req], "recommendation": "a",
        "options": [{"name": "a", "text": "Keep it."}, {"name": "b", "text": "Add a note."}],
        "edits": [{"option": "a", "changes": []}, {"option": "b", "changes": [{"id": req, "set": {"note": "Noted."}}]}],
        "reason": "The lead read the sample."}]}))
    git(p, "add", "-A")
    git(p, "commit", "-qm", "lead's doubts of G2")
    assert main(["gate", "G2", "--project", str(p), "--backend", empty_fake(tmp_path)]) == 0
    assert subjects(p)[0].startswith("[archdef] gate G2")
    files = git(p, "show", "--name-only", "--format=", "HEAD").split()
    assert f"{TH}/gate/g2.html" in files and f"{TH}/gate/g2-doubts.yaml" in files and f"{TH}/answers/g2.md" in files
    assert git(p, "status", "--porcelain") == ""
    # a stand-in's approval row in a project run changes no status (ADA.R85)
    doc = load_yaml(p / TH / "gate/g2-doubts.yaml")
    rows = {d["number"]: d["recommendation"] for d in doc["doubts"] if d["form"] == "full"}
    write_g2_answers(p, rows, "Approved as a set (stand-in).")
    assert main(["answers", "G2", "--project", str(p)]) == 0
    led = load_yaml(p / TH / "ledgers/applied-g2.yaml")
    assert "approval" not in led
    status = lambda: {i["id"] for lv in ("pl", "ps") if (p / f"syr/graph/widget-{lv}.yaml").is_file()
                      for i in load_yaml(p / f"syr/graph/widget-{lv}.yaml")["items"] if i.get("status") == "approved"}
    assert status() == set()
    # the project authority's row approves the items of the levels, in one commit
    # an approval row that is not an explicit affirmative is refused, exit 1, nothing written (corrective action, AEP.R11)
    for bad in ("not yet", "Approved as a set."):
        write_g2_answers(p, rows, bad)
        assert main(["answers", "G2", "--project", str(p)]) == 1
        assert status() == set() and "approval" not in load_yaml(p / TH / "ledgers/applied-g2.yaml")
    write_g2_answers(p, rows, "approved")
    assert main(["answers", "G2", "--project", str(p)]) == 0
    led = load_yaml(p / TH / "ledgers/applied-g2.yaml")
    assert led["approval"]["by"] == "project-authority" and led["approved"]
    assert set(led["approved"]) <= status() and status()
    assert subjects(p)[0].startswith("[archdef] answers G2")
    assert git(p, "status", "--porcelain") == ""
