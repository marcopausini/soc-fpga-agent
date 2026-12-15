"""CA-11 of WI-033: the defects of the L2 gate G1 that the specification settles as harness defects.

- ADA.R27: the warning of the run bound and of the total bound is written to the summary whenever the summed tokens
  logged for the run reach the bound, also for a run resumed with no new call (the run folder holds the calls of the
  run before the stop).
- ADA.R16: exit 1 is an error before any call or write; the gate G1 that cannot write the answers template of the
  proposals refuses before its consolidation call and before the doubts file and the answers file.
- ADA.R47, ADA.R48, ADA.R77 (ADE32; interface agreement P6): in evaluation mode with `stand_in` proposals no
  questions file of the syr agent exists; the gate G1 writes the answers template of the proposals from the
  proposals the match calls gave each request, in the agreed line forms (D-10, D-11), and shows each proposal with its
  text on the page.

Made-up fixtures only.
"""
import hashlib
import json

import yaml

from archdef import calls as K, config as CF
from archdef.cli import main
from archdef.answers import parse_proposals
from archdef.common import load_yaml
from archdef.store import Store
from archdef import gate as G
from test_ade13_requests import with_stand_in
from test_ade18_gate import configure
from test_ade5_6_7_12_levels import fresh, run_system  # noqa: F401  (fixture)


def set_bounds(project, **run):
    p = project / "architecture/config.yaml"
    c = load_yaml(p)
    c.setdefault("bounds", {}).setdefault("run", {}).update(run)
    p.write_text(yaml.safe_dump(c, sort_keys=False))


# ---------------------------------------------------------------------------------------------- ADA.R27

def test_summary_warns_of_the_run_bound_with_no_call_issued(tmp_path):
    """The run folder holds the usage of the calls before a stop; the resumed run issues none: the warning is in the
    summary lines all the same."""
    run = K.RunFolder(tmp_path / "calls", "widget", "run-system", 7)
    (run.calls / "usage.jsonl").write_text(json.dumps({"name": "x", "summed": 5000}) + "\n")
    cfg = CF.Config(tmp_path, {"thread": {"name": "widget"}, "bounds": {"run": {"run-system": 1000}, "total": 4000,
                                                                          "spent_before": 0}}, tmp_path / "out")
    iss = K.Issuer(run, cfg, K.Backends.from_option("cli"), "run-system", "test")
    lines = "\n".join(iss.summary_lines())
    assert "WARNING run bound: 5000 summed tokens for this run of run-system, bound 1000" in lines
    assert "WARNING total bound: 5000 summed tokens" in lines
    assert iss.summary_lines().count(f"- {iss.warnings[0]}") == 1          # once


def test_resumed_run_with_no_new_call_warns_in_its_summary(fresh, tmp_path, capsys):
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    rd = tmp_path / "calls/widget-run-system-1"
    logged = sum(json.loads(x)["summed"] for x in (rd / "calls/usage.jsonl").read_text().splitlines())
    assert logged > 0
    rj = json.loads((rd / "run.json").read_text())
    rj["complete"] = False                                       # as a run stopped after its last call
    (rd / "run.json").write_text(json.dumps(rj))
    set_bounds(fresh, **{"run-system": 1})
    n = len((rd / "calls/usage.jsonl").read_text().splitlines())
    capsys.readouterr()
    assert run_system(fresh, out) == 0
    assert len((rd / "calls/usage.jsonl").read_text().splitlines()) == n          # no new call
    summ = (rd / "summary.md").read_text()
    assert f"WARNING run bound: {logged} summed tokens for this run of run-system, bound 1" in summ
    assert "WARNING run bound" in capsys.readouterr().out                         # and to the output


# ---------------------------------------------------------------------------------------------- ADA.R16

def test_g1_refused_for_its_proposals_before_any_call_or_write(fresh, tmp_path, capsys):
    """No questions file of the syr agent and no `stand_in`: exit 1 with nothing written and no call issued."""
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path)
    gd = out / "architecture/widget"
    before = {p: p.read_bytes() for p in gd.rglob("*") if p.is_file()}
    fake = tmp_path / "consolidate.yaml"
    fake.write_text(yaml.safe_dump({"calls": {"g1-consolidate": {"replies": [{"yaml": {}}]}}}))
    capsys.readouterr()
    assert main(["gate", "G1", "--project", str(fresh), "--out", str(out), "--backend", f"fake:{fake}"]) == 1
    assert "syr propose --request" in capsys.readouterr().err
    assert {p: p.read_bytes() for p in gd.rglob("*") if p.is_file()} == before        # nothing written
    assert not (gd / "answers/g1.md").exists()
    assert not (tmp_path / "calls/widget-gate-1/calls/usage.jsonl").exists()           # no call


# ---------------------------------------------------------------------------------------------- ADA.R47, ADA.R48

def gate_g1(project, out, tmp_path):
    fake = tmp_path / "consolidate.yaml"
    fake.write_text(yaml.safe_dump({"calls": {"g1-consolidate": {"replies": [{"yaml": {}}]}}}))
    return main(["gate", "G1", "--project", str(project), "--out", str(out), "--backend", f"fake:{fake}"])


def test_g1_in_stand_in_mode_writes_the_proposals_template_from_the_matched_proposals(fresh, tmp_path, capsys):
    with_stand_in(fresh)
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path)                                 # syr.review configured, no questions file in it
    req = out / "architecture/widget/requests"
    before = {p.name: p.read_bytes() for p in req.glob("*.yaml")}
    assert gate_g1(fresh, out, tmp_path) == 0, capsys.readouterr().err
    text = (out / "architecture/widget/answers/g1-proposals.md").read_text()
    secs, answered, every, bad = parse_proposals(text)
    assert bad == [] and not answered and not every                       # D-10 line forms, nothing pre-filled
    assert secs == {u: hashlib.sha256((req / f"{u}.yaml").read_bytes()).hexdigest()[:12] for u in ("2", "3", "4")}
    qs = [ln for ln in text.splitlines() if ln.startswith("### ")]
    assert [q.split(":")[0] for q in qs] == ["### 3 Q1", "### 3 Q2", "### 3 Q0"]
    assert "PRPAAB" in qs[0] and "stop the test tone while the sample link is lost" in qs[0]
    assert "PRPAAC" in qs[1] and "raise an alarm to the host" in qs[1]
    assert {p.name: p.read_bytes() for p in req.glob("*.yaml")} == before   # the request files unchanged
    # the page: each proposal with its text and the question that answers it
    ins = load_yaml(tmp_path / "calls/widget-gate-1/explorer-inputs.yaml")
    shown = [p for f in ins["proposals"] for r in load_yaml(f)["requests"] for p in r.get("proposals") or []]
    assert [(p["id"], p["number"]) for p in shown] == [("PRPAAB", "3 Q1"), ("PRPAAC", "3 Q2")]
    assert all("sample link is lost" in p["text"] for p in shown)
    assert (out / "architecture/widget/gate/g1.html").is_file()


def test_stand_in_proposal_named_by_an_identifier_of_several_units(fresh, tmp_path):
    """Identifiers of the stand-in file given per unit: read in the request's unit; one held by several other units
    is shown as ambiguous, never resolved by a guess."""
    with_stand_in(fresh)
    sp = fresh / "syr/stand-in/proposals.yaml"
    sp.write_text(yaml.safe_dump({"proposals": [
        {"id": "P1", "unit": "3", "text": "Proposal one of unit 3."},
        {"id": "P1", "unit": "4", "text": "Proposal one of unit 4."}]}))
    out = tmp_path / "out"
    rq = out / "architecture/widget/requests"
    rq.mkdir(parents=True)
    for u in ("3", "2"):
        (rq / f"{u}.yaml").write_text(yaml.safe_dump({"unit": u, "requests": [
            {"id": f"RQ{u}AAA", "passages": ["PSGAAK"], "need": "x", "waiting": [], "proposals": ["P1"]}]}))
    cfg = CF.Config(fresh, CF.load(fresh), out)
    text, secs = G.proposals_template(cfg, Store(fresh, cfg, out), ["2", "3"])
    assert secs == ["2", "3"]
    q2 = next(ln for ln in text.splitlines() if ln.startswith("### 2 Q1"))
    q3 = next(ln for ln in text.splitlines() if ln.startswith("### 3 Q1"))
    assert "Proposal one of unit 3." in q3
    assert "units 3, 4" in q2 and "Proposal one" not in q2
