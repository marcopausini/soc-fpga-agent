"""CA-18 of WI-033: the G1 proposals template in a project run, where the requests left open are not handed to the
`syr` agent (ADA.R45, ADA.R92) and the gate writes the empty answers file of the proposals (ADA.R77).

A unit with no questions file of the `syr` agent gets a section stating that its requests stay open, with no question
and no hash line, and the gate goes on; where the agent's questions file exists, the section is as before; outside a
project run the questions file is still required, refused before any call or write (CA-11).

Made-up fixtures only.
"""
import re

import yaml

from archdef import config as CF, gate as G
from archdef.cli import main
from archdef.common import load_yaml
from archdef.store import Store
from test_ade18_gate import configure, review
from test_ade20_project_run import git, repo, run as run_in_repo, set_status  # noqa: F401  (fixture)
from test_ade5_6_7_12_levels import MAP, fresh, run_system  # noqa: F401  (fixture)

TH = "architecture/widget"


def test_project_run_template_states_open_requests_where_syr_has_no_questions_file(fresh, tmp_path):
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path)
    cfg = CF.Config(fresh, CF.load(fresh), out)
    units = G.request_units(cfg, Store(fresh, cfg, out))
    assert units == ["2", "3", "4"]
    sha3 = review(fresh, "3")                                   # the syr agent's questions file of unit 3 only
    text, secs = G.proposals_template(cfg, None, units, project_run=True)
    assert secs == ["2", "3", "4"]
    for u in ("2", "4"):
        assert f"## Unit {u}" in text and f"# The requests of unit {u} stay open" in text
        assert f"{u} sha256:" not in text and f"### {u} Q" not in text          # no hash line, no question
    assert f"3 sha256: {sha3[:12]}" in text and "### 3 Q1:" in text and "### 3 Q0:" in text   # as before
    for ln in text.splitlines():                                # D-10: the agreed line forms only
        assert not ln or ln.startswith("#") or re.match(r"^\S+ sha256: [0-9a-f]{12}$", ln), ln


def test_outside_a_project_run_the_questions_file_is_still_required(fresh, tmp_path):
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path)
    cfg = CF.Config(fresh, CF.load(fresh), out)
    try:
        G.proposals_template(cfg, None, ["2"], project_run=False)
    except Exception as e:                                      # noqa: BLE001
        assert "syr propose --request" in str(e)
    else:
        raise AssertionError("not refused")


def test_gate_g1_of_a_project_run_with_open_requests_goes_on(repo, tmp_path, capsys):
    p = repo
    configure(p, tmp_path)
    git(p, "commit", "-qam", "explorer")
    set_status(p, "approved")
    assert run_in_repo("system", p, f"replay:{MAP}") == 0
    fake = tmp_path / "consolidate.yaml"
    fake.write_text(yaml.safe_dump({"calls": {"g1-consolidate": {"replies": [{"yaml": {}}]}}}))
    capsys.readouterr()
    assert main(["gate", "G1", "--project", str(p), "--backend", f"fake:{fake}"]) == 0, capsys.readouterr().err
    text = (p / TH / "answers/g1-proposals.md").read_text()
    assert "stay open" in text and " sha256:" not in text
    assert (p / TH / "answers/g1.md").is_file()
    doubts = load_yaml(p / TH / "gate/g1-doubts.yaml")["doubts"]
    assert any("request" in (d.get("question") or "").lower() for d in doubts)   # ADA.R122: the open requests, doubts
    assert git(p, "status", "--porcelain") == ""                # committed by the gate's event (ADA.R95)
