"""CA-14 of WI-033: the rule changes the architect approved (2026-12-15, "all y"), made in the driver.

- ADA.R104: in evaluation mode with `stand_in` proposals (ADA.R48) the answers file of the proposals of G1 is read by
  script, with no call of the `syr` agent: a approved, b rejected, c draft with an issue; Q0 y approves the set except
  the proposals answered c, Q0 n approves none. The hash lines are checked against the request files (D-11).

Made-up fixtures only.
"""
import pytest
import yaml

from archdef.cli import main
from archdef.common import load_yaml
from test_ade13_requests import with_stand_in
from test_ade18_gate import configure
from test_ade5_6_7_12_levels import fresh, run_system  # noqa: F401  (fixture)
from test_ade_ca11 import gate_g1

TH = "architecture/widget"


@pytest.fixture
def stand_in_g1(fresh, tmp_path):
    with_stand_in(fresh)
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path)                                  # no `syr.command`: no syr to call
    assert gate_g1(fresh, out, tmp_path) == 0
    return {"project": fresh, "out": out, "tmp": tmp_path}


def answer(g, *lines):
    p = g["out"] / TH / "answers/g1-proposals.md"
    p.write_text(p.read_text() + "\n".join(lines) + "\n")


def proposals(g):
    return main(["answers", "G1-proposals", "--project", str(g["project"]), "--out", str(g["out"])])


def unit3(g):
    doc = load_yaml(g["out"] / TH / "requests/3.yaml")
    return {p: r["id"] for r in doc["requests"] for p in r.get("proposals") or []}


def test_stand_in_answers_are_read_by_script_with_no_syr_call(stand_in_g1, capsys):
    g = stand_in_g1
    req = unit3(g)
    assert set(req) == {"PRPAAB", "PRPAAC"} and len(set(req.values())) == 1     # one request, two proposals
    answer(g, "3 Q1a", "3 Q2a", "3 Q0y")
    capsys.readouterr()
    assert proposals(g) == 0, capsys.readouterr().err
    sysm = load_yaml(g["out"] / "syr/graph/widget-system.yaml")
    issue = {i["request"]: i for i in sysm["items"] if i.get("request")}
    assert issue[req["PRPAAB"]]["answer"]["text"] == "Answered at G1: proposals PRPAAB, PRPAAC approved."
    assert not list((g["tmp"] / "calls").glob("*answers*/syr-answers.log"))       # no syr call
    assert "no syr call" in (next((g["tmp"] / "calls").glob("*answers*")) / "summary.md").read_text()


def test_stand_in_rejected_proposal_leaves_its_request_open_and_loses_its_allocation(stand_in_g1, capsys):
    g = stand_in_g1
    req = unit3(g)
    allocated = {a["id"] for a in load_yaml(g["out"] / "syr/graph/widget-system.yaml").get("allocated") or []}
    assert "PRPAAB" in allocated                                                   # allocated by the matched proposal
    answer(g, "3 Q1b", "3 Q2a", "3 Q0y")
    assert proposals(g) == 0, capsys.readouterr().err
    sysm = load_yaml(g["out"] / "syr/graph/widget-system.yaml")
    issue = {i["request"]: i for i in sysm["items"] if i.get("request")}
    assert not issue[req["PRPAAB"]].get("answer")                                  # left open
    assert "PRPAAB" not in {a["id"] for a in sysm.get("allocated") or []}          # the rejected allocation removed


def test_stand_in_answers_with_a_changed_request_file_are_refused(stand_in_g1, capsys):
    g = stand_in_g1
    rp = g["out"] / TH / "requests/3.yaml"
    rp.write_text(rp.read_text() + "# changed after the page\n")
    answer(g, "3 Q1a", "3 Q2a", "3 Q0y")
    sysm = (g["out"] / "syr/graph/widget-system.yaml").read_bytes()
    capsys.readouterr()
    assert proposals(g) == 1
    assert "sha256" in capsys.readouterr().err
    assert (g["out"] / "syr/graph/widget-system.yaml").read_bytes() == sysm


def test_stand_in_q0_n_approves_none(stand_in_g1, capsys):
    g = stand_in_g1
    req = unit3(g)
    answer(g, "3 Q1a", "3 Q2a", "3 Q0n")
    assert proposals(g) == 0, capsys.readouterr().err
    sysm = load_yaml(g["out"] / "syr/graph/widget-system.yaml")
    issue = {i["request"]: i for i in sysm["items"] if i.get("request")}
    assert not issue[req["PRPAAB"]].get("answer") and not issue[req["PRPAAC"]].get("answer")
