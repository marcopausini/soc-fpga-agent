"""CA-14 of WI-033: the rule changes the architect approved (2026-12-15, "all y"), made in the driver.

- ADA.R104: in evaluation mode with `stand_in` proposals (ADA.R48) the answers file of the proposals of G1 is read by
  script, with no call of the `syr` agent: a approved, b rejected, c draft with an issue; Q0 y approves the set except
  the proposals answered c, Q0 n approves none. The hash lines are checked against the request files (D-11).
- ADA.R57, ADA.R59: a level's corrective call carries the failing items of the level; a failure on an item of another
  level is held at once by the issue of its rule at the level of its items, lifted when that level starts.
- AD §8 "Doubt form": a doubt the gate marked lacking is information, not a failure; the doubts file of a gate already
  answered is not checked.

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



def statuses(g, text):
    """The per-proposal statuses ADA.R104 reads by script from the answers `text` (the hash lines of the file kept)."""
    from archdef import answers as A, config as CF
    from archdef.store import Store
    cfg = CF.Config(g["project"], CF.load(g["project"]), g["out"])
    store = Store(g["project"], cfg, g["out"])
    secs = A.parse_proposals(text)[0]
    return {p: st for (_, _, p), st in A.stand_in_statuses(cfg, store, secs, text).items()}


def ledger(g):
    from archdef import config as CF
    from archdef.layout import Layout
    cfg = CF.Config(g["project"], CF.load(g["project"]), g["out"])
    return load_yaml(g["out"] / Layout(cfg).applied("g1-proposals"))["rows"]


def test_stand_in_answer_c_keeps_the_proposal_draft_and_its_request_issue_open(stand_in_g1, capsys):
    g = stand_in_g1
    req = unit3(g)
    answer(g, "3 Q1c", "3 Q2a", "3 Q0y")
    text = (g["out"] / TH / "answers/g1-proposals.md").read_text()
    assert statuses(g, text) == {"PRPAAB": "draft", "PRPAAC": "approved"}       # c: draft, outside the set of Q0 y
    assert proposals(g) == 0, capsys.readouterr().err
    sysm = load_yaml(g["out"] / "syr/graph/widget-system.yaml")
    issue = {i["request"]: i for i in sysm["items"] if i.get("request")}
    assert not issue[req["PRPAAB"]].get("answer")                                  # the request's issue stays open
    assert "PRPAAB" in {a["id"] for a in sysm.get("allocated") or []}             # a draft keeps its allocation
    assert {"answer": f"Request {req['PRPAAB']} left open: a proposal stays draft.", "applied": "answer"} in ledger(g)


def test_stand_in_q0_y_approves_the_set_except_the_proposals_answered_c(stand_in_g1):
    g = stand_in_g1
    sha = (g["out"] / TH / "answers/g1-proposals.md").read_text()
    assert statuses(g, sha + "3 Q1a\n3 Q2a\n3 Q0y\n") == {"PRPAAB": "approved", "PRPAAC": "approved"}
    assert statuses(g, sha + "3 Q1a\n3 Q2c\n3 Q0y\n") == {"PRPAAB": "approved", "PRPAAC": "draft"}
    assert statuses(g, sha + "3 Q1b\n3 Q2c\n3 Q0y\n") == {"PRPAAB": "rejected", "PRPAAC": "draft"}


def test_stand_in_q0_n_approves_none_of_the_set(stand_in_g1, capsys):
    g = stand_in_g1
    req = unit3(g)
    sha = (g["out"] / TH / "answers/g1-proposals.md").read_text()
    assert statuses(g, sha + "3 Q1a\n3 Q2a\n3 Q0n\n") == {"PRPAAB": "draft", "PRPAAC": "draft"}
    assert statuses(g, sha + "3 Q1a\n3 Q2c\n3 Q0n\n") == {"PRPAAB": "draft", "PRPAAC": "draft"}
    answer(g, "3 Q1a", "3 Q2a", "3 Q0n")
    assert proposals(g) == 0, capsys.readouterr().err
    sysm = load_yaml(g["out"] / "syr/graph/widget-system.yaml")
    issue = {i["request"]: i for i in sysm["items"] if i.get("request")}
    assert not issue[req["PRPAAB"]].get("answer")                                  # left open
    assert {"PRPAAB", "PRPAAC"} <= {a["id"] for a in sysm.get("allocated") or []}  # none rejected: allocations kept
    assert {"answer": f"Request {req['PRPAAB']} left open: a proposal stays draft.", "applied": "answer"} in ledger(g)


# ---------------------------------------------------------------------------------------------- ADA.R57, ADA.R59

def fake_level(tmp_path, level, extra):
    from test_ade11_12_pl_ps import R
    from test_ade5_12_stage_inputs import fake_of
    f = fake_of(R / level / "map.yaml", tmp_path, level)
    m = load_yaml(f)
    m["calls"].update(extra)
    f.write_text(yaml.safe_dump(m))
    return f


def names(tmp_path, run):
    import json
    p = tmp_path / "calls" / run / "calls/usage.jsonl"
    return [json.loads(x)["name"] for x in p.read_text().splitlines()] if p.is_file() else []


def test_a_failure_on_an_item_of_another_level_is_held_at_once_and_lifted_when_that_level_starts(
        fresh, tmp_path, monkeypatch):
    from archdef.checks import products as P
    from test_ade11_12_pl_ps import ready
    from test_ade_ca12 import tree_module
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    gain = tree_module(fresh, out, "gain")                                         # a module of the PL level
    monkeypatch.setitem(P.PRODUCT_RULES, "empty-view", lambda inp: [(gain, f"{gain}: a made-up failure")])
    empty = {"replies": [{"yaml": {"items": []}}] * 2}
    fk = fake_level(tmp_path, "ps", {"ps-corrective-empty-view": empty})
    assert main(["run", "ps", "--project", str(fresh), "--out", str(out), "--backend", f"fake:{fk}"]) == 0
    assert "ps-corrective-empty-view" not in names(tmp_path, "widget-run-ps-1")      # not the PS level's item
    pl = load_yaml(out / "syr/graph/widget-pl.yaml")["items"]
    hold = [i for i in pl if i.get("check") == ["empty-view"]]
    assert len(hold) == 1 and hold[0]["concerns"] == [gain] and "held at once" in hold[0]["text"]
    assert hold[0].get("status") != "superseded"
    fk = fake_level(tmp_path, "pl", {"pl-corrective-empty-view": empty})
    assert main(["run", "pl", "--project", str(fresh), "--out", str(out), "--backend", f"fake:{fk}"]) == 0
    assert "pl-corrective-empty-view" in names(tmp_path, "widget-run-pl-1")          # its own level corrects it
    pl = {i["id"]: i for i in load_yaml(out / "syr/graph/widget-pl.yaml")["items"]}
    assert pl[hold[0]["id"]].get("status") == "superseded"                          # lifted when the PL level started
    own = [i for i in pl.values() if i.get("check") == ["empty-view"] and "held at once" not in i["text"]]
    assert own and gain in own[0]["concerns"]                                       # still failing: the PL level's hold


# ---- AD §8 "Doubt form" as amended (CA-14): a gate not yet answered; a doubt marked lacking is information

def _doubt3(fx):
    return next(d for d in fx.doubts["doubts"] if d["number"] == 3)


def test_doubt_form_does_not_check_the_doubts_file_of_a_gate_already_answered(fx, tmp_path):
    from archdef.checks import run as CR
    _doubt3(fx).pop("recommendation")                       # the fixture's G1 is answered: applied-g1 is in the ledgers
    assert fx.doubts["gate"] == "g1" and [a["gate"] for a in fx.applied] == ["g1"]
    assert CR.failing_rules(fx.run(tmp_path)) == []
    fx.doubts["gate"] = "g2"                                # a gate not yet answered: checked
    assert CR.failing_rules(fx.run(tmp_path)) == ["doubt-form"]


def test_a_doubt_the_gate_marked_lacking_is_information_not_a_failure(fx, tmp_path):
    from archdef.checks import run as CR
    fx.doubts["gate"] = "g2"
    d = _doubt3(fx)
    d.pop("recommendation")
    d["lacking"] = ["lacks recommendation"]
    res = fx.run(tmp_path)
    assert CR.failing_rules(res) == [], CR.report(res)
    assert res["info"]["doubt marked lacking"] == ["g1-doubts.yaml doubt 3: marked lacking at the gate "
                                                   "(lacks recommendation)"]


def test_a_doubt_marked_lacking_that_changes_a_vanished_item_still_fails(fx, tmp_path):
    """The exemption covers the missing parts only (the architect's answer at the acceptance of WI-033)."""
    from archdef.checks import run as CR
    fx.doubts["gate"] = "g2"
    d = _doubt3(fx)
    d.pop("recommendation")
    d["lacking"] = ["lacks recommendation"]
    d["changes"] = list(d.get("changes") or []) + ["ZZZZZZ"]
    res = fx.run(tmp_path)
    assert CR.failing_rules(res) == ["doubt-form"], CR.report(res)
