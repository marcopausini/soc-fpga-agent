"""ADE18: `archdef gate` (ADA.R69 to ADA.R79, ADA.R109, ADA.R113, ADA.R122) on the system level of the fixture, with
raised doubts, a lead's doubts file and a fake consolidation reply; and the G1 proposals template (interface agreement
with the `syr` agent, D-10 to D-13) against a fake syr review folder."""
import hashlib
import json
import random
import re
import sys

import pytest
import yaml

from archdef import config as CF, gate as G
from archdef.cli import check_inputs, main
from archdef.common import load_yaml
from archdef.forms import schema_errors
from test_ade5_6_7_12_levels import fresh, run_system  # noqa: F401  (fixture)

EXPLORER = '''import sys, pathlib, yaml
a = sys.argv[1:]
ins = yaml.safe_load(open(a[1]))
for k in ("doubts", "sample", "tree"):
    assert pathlib.Path(ins[k]).is_file(), k
out = pathlib.Path(a[a.index("--out") + 1])
out.write_text("<html>" + str(len(yaml.safe_load(open(ins["doubts"]))["doubts"])) + " doubts</html>")
pathlib.Path(a[a.index("--report") + 1]).write_text("ok: true\\n")
'''


def model(project, out):
    return check_inputs(project, CF.Config(project, CF.load(project), out), out).model


def configure(project, tmp_path, **gate):
    (tmp_path / "explorer.py").write_text(EXPLORER)
    p = project / "architecture/config.yaml"
    c = yaml.safe_load(p.read_text())
    c["explorer"] = [sys.executable, str(tmp_path / "explorer.py")]
    c["syr"]["review"] = "syr/review"
    c["gate"].update(gate)
    p.write_text(yaml.safe_dump(c, sort_keys=False))


def review(project, unit, requests=(), q0=None, stale=False, proposals=("PRPAAA",), earlier=()):
    """A fake questions file of the syr agent in its form (`syr/review/proposals-<unit>.yaml`: gate, unit,
    request_file, requests with their answer (`proposals`, `covered_by: {id, sid}` with `sid: null` for a proposal,
    or `none`), one question per proposal, a draft the propose call carried (`earlier`) with `earlier: true` and
    `source: script` (D-15), then Q0 with no recommendation) and, with `q0`, its applied record (`g1_sha256`, `q0`,
    `questions_sha256`)."""
    d = project / "syr/review"
    d.mkdir(parents=True, exist_ok=True)
    reqs = list(requests) or [{"id": "RQAAAA", "need": "A made-up need.", "passages": ["PASAAA"],
                               "answer": {"proposals": list(proposals)}}]
    qs = [{"id": f"Q{k}", "category": "proposal", "doubt": f"Approve the proposal {p} of unit {unit}?", "items": [p],
           "options": [{"letter": "a", "text": "Approve the proposal", "effect": "approve"},
                       {"letter": "b", "text": "Reject the proposal", "effect": "reject"},
                       {"letter": "c", "text": "Raise an issue on the proposal", "effect": "issue"}],
           "recommendation": "a", "reason": "It answers the request.", "source": "call",
           "requests": [reqs[0]["id"]]} for k, p in enumerate(proposals, 1)]
    for x in qs:
        if x["items"][0] in earlier:
            x.update({"source": "script", "earlier": True})
    qs.append({"id": "Q0", "category": "approval", "doubt": "Approve the set of the unit's proposals.",
               "items": list(proposals), "options": [{"letter": "y", "text": "Approve the gate's set of items"},
                                                     {"letter": "n", "text": "Approve none; the items stay draft"}]})
    doc = {"gate": f"proposals-{unit}", "unit": unit,
           "request_file": {"path": f"architecture/widget/requests/{unit}.yaml", "sha256": "0" * 64},
           "requests": reqs, "questions": qs, "checks": []}
    p = d / f"proposals-{unit}.yaml"
    p.write_text(yaml.safe_dump(doc, sort_keys=False))
    sha = hashlib.sha256(p.read_bytes()).hexdigest()
    if q0:
        (d / f"proposals-{unit}.applied.yaml").write_text(yaml.safe_dump(
            {"g1_sha256": "0" * 64, "q0": q0, "questions_sha256": ("f" * 64) if stale else sha}))
    return sha


def opt2(note):
    return [{"name": "a", "text": "Keep the model as it is."}, {"name": "b", "text": f"Change it: {note}"}]


def edits(iid, field="note", value="Changed at G1."):
    return [{"option": "a", "changes": []}, {"option": "b", "changes": [{"id": iid, "set": {field: value}}]}]


@pytest.fixture
def gated(fresh, tmp_path):
    """The system level run; raised doubts, a lead's doubt, a fake consolidation reply; `archdef gate G1`."""
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path, words=50)
    for u in ("2", "3", "4"):
        review(fresh, u)
    m = model(fresh, out)
    own = sorted(m.own(), key=lambda i: i["id"])
    dec = [i["id"] for i in own if i.get("kind") == "decision"]
    reqs = sorted(i["id"] for i in m.items if i.get("_syr") and i.get("kind") == "requirement")
    oreq = sorted(i["id"] for i in own if i.get("request"))
    raised = []
    targets = [i["id"] for i in own if i.get("kind") in ("context", "scenario")] + reqs
    for n in range(16):
        iid = targets[n % len(targets)]
        syr = iid in reqs
        raised.append({"question": f"Question {n + 1}: is the item {iid} as the source states it?", "items": [iid],
                       "options": opt2(f"variant {n + 1}"), "recommendation": "a", "reason": "It follows the source.",
                       "edits": edits(iid, "allocated-to", ["PLFABR"]) if syr else edits(iid), "cause": "agent's note"})
    raised[0].update(items=[dec[0]], context=["PLFABR", "CARDSY"], edits=edits(dec[0]))        # container as context
    raised[1].update(items=[dec[0], dec[1]], edits=edits(dec[0]))                              # changes more items
    raised[4].update(items=[dec[1]], edits=edits(dec[1], "derives-from", ["ZZZZZZ"]))         # an edit that fails
    raised[5]["edits"] = raised[5]["edits"][:1]                                               # an option without edit
    raised[6]["question"] = f"Is {dec[0]} placed right?"
    raised[7]["cause"] = "project-wide decision"
    dup = dict(raised[2], items=[reqs[-1]])                                                  # the same question
    note = {"question": "The tone level is read back once a second.", "items": [dec[0]], "options": []}
    stale = {"question": "Is the removed item still needed?", "items": [dec[1]], "options": opt2("x"),
             "edits": edits(dec[1]), "recommendation": "a", "reason": "r", "premise": {dec[1]: "0" * 12}}
    gd = out / "architecture/widget/gate"
    gd.mkdir(parents=True, exist_ok=True)
    (gd / "g1-doubts.yaml").write_text(yaml.safe_dump({"gate": "g1", "doubts": [],
                                                        "raised": raised + [dup, note, stale]}))
    (gd / "g1-lead.yaml").write_text(yaml.safe_dump({"doubts": [{
        "question": "Is the gain stage one design?", "items": [dec[1]], "options": opt2("two designs"),
        "edits": edits(dec[1]), "recommendation": "a", "reason": "The lead read the sample."}]}))
    fake = tmp_path / "consolidate.yaml"
    fake.write_text(yaml.safe_dump({"calls": {"g1-consolidate": {"replies": [{"yaml": {
        "clusters": [{"id": "C1", "question": "Is each item as the source states it?", "doubts": [9, 10]}],
        "verdicts": [{"number": 17, "verdict": "withdraw", "reason": "The item changed since the doubt was raised."}],
        "against": [{"number": 4, "gate": "SYR", "row": "ISS-3", "text": "Keep the source's wording."}],
        "merges": {"issues": [{"keep": oreq[0], "merge": [oreq[1]]}], "parameters": []}}}]}}}))
    rc = main(["gate", "G1", "--project", str(fresh), "--out", str(out), "--backend", f"fake:{fake}"])
    return {"rc": rc, "out": out, "project": fresh, "dec": dec, "oreq": oreq, "tmp": tmp_path,
            "doc": load_yaml(gd / "g1-doubts.yaml") if (gd / "g1-doubts.yaml").is_file() else None}


def by_q(doc, start):
    return next(d for d in doc["doubts"] if d["question"].startswith(start))


def test_gate_merges_consolidates_ranks_and_writes_every_file(gated, capsys):
    assert gated["rc"] == 0
    doc, out, dec = gated["doc"], gated["out"], gated["dec"]
    assert not schema_errors(doc, "doubts")
    ds = doc["doubts"]
    assert len(ds) == 20                                                         # 16 + lead + 3 open requests
    assert sum(d["form"] == "full" for d in ds) == 12 and sum(d["form"] == "consent" for d in ds) == 8
    assert [d["rank"] for d in sorted(ds, key=lambda d: d["rank"])] == list(range(1, 21))
    full = [d for d in ds if d["form"] == "full"]
    assert min(d["rank"] for d in [x for x in ds if x["form"] == "consent"]) > max(d["rank"] for d in full)
    # ADA.R71: the same question merged, the note kept a note
    q3 = by_q(doc, "Question 3:")
    assert len(q3["changes"]) == 2
    assert doc["notes"] == [{"items": [dec[0]], "text": "The tone level is read back once a second."}]
    # ADA.R69, ADA.R70: the stale doubt withdrawn with its reason; cluster; ruling gone against; merge applied
    assert doc["withdrawn"][0]["reason"] == "The item changed since the doubt was raised."
    assert {d["number"] for d in ds if d.get("cluster") == "C1"} == {9, 10}
    assert next(d for d in ds if d["number"] == 4)["against_ruling"]["row"] == "ISS-3"
    sysg = load_yaml(out / "syr/graph/widget-system.yaml")
    merged = next(i for i in sysg["items"] if i["id"] == gated["oreq"][1])
    assert merged["answer"]["text"].startswith(f"Merged into the issue {gated['oreq'][0]}")
    summ = (gated["tmp"] / "calls/widget-gate-1/summary.md").read_text()
    assert "assembled, checked and generated again" in summ
    # ADA.R73: spread from changed items only; class and rank
    x, y = by_q(doc, "Question 1:"), by_q(doc, "Question 2:")
    assert x["spread"] < y["spread"] and x["rank"] > y["rank"]
    assert by_q(doc, "Question 8:")["class"] == "major" and next(d for d in ds if d["number"] == 4)["class"] == "major"
    assert all(d["class"] == "major" for d in ds if d["rank"] <= 2)
    # ADA.R79: the lead's doubt; ADA.R122: one doubt per unit of the open requests
    assert by_q(doc, "Is the gain stage")["cause"] == "lead"
    assert sorted(d["unit"] for d in ds if d["cause"] == "open request") == ["2", "3", "4"]
    # ADA.R113: a prepared edit per option, checked; the one that adds a failure marked
    assert by_q(doc, "Question 5:")["edits"][1]["checked"] is False
    assert all(e["checked"] for d in ds if not d["question"].startswith("Question 5:") for e in d["edits"])
    # ADA.R76: the doubt with an option without its edit marked lacking
    assert "without a prepared edit" in by_q(doc, "Question 6:")["lacking"][0]
    assert [d["number"] for d in ds if d.get("lacking")] == [by_q(doc, "Question 6:")["number"]]
    # ADA.R75: no identifier outside a label
    for d in ds:
        for s in [d["question"], d["reason"]] + [o["text"] for o in d["options"]]:
            for mt in re.finditer(r"\b[A-Z2-9]{6}\b", s):
                assert s[mt.start() - 1:mt.start()] == "(" and s[mt.end():mt.end() + 1] == ")", s
    assert f"({dec[0]})" in by_q(doc, "Is ")["question"] or any(f"({dec[0]})" in d["question"] for d in ds)
    # ADA.R74: evidence of the passages of the stated items
    assert any(e.get("passage") for d in ds for e in d.get("evidence") or [])
    # ADA.R77: answers file, one row per doubt; proposals file at G1; sample from the seed; explorer run
    ans = (out / "architecture/widget/answers/g1.md").read_text()
    assert sorted(int(n) for n in re.findall(r"^\| (\d+) \| \|$", ans, re.M)) == sorted(d["number"] for d in ds)
    assert "| approval | |" in ans and "| consent | |" in ans
    assert (out / "architecture/widget/answers/g1-proposals.md").is_file()
    smp = load_yaml(out / "architecture/widget/gate/g1-sample.yaml")
    assert [s["section"] for s in smp["sections"]] == sorted(random.Random(7).sample(["1", "2", "3", "4"], 3))
    assert (out / "architecture/widget/gate/g1.html").read_text() == "<html>20 doubts</html>"
    ins = load_yaml(gated["tmp"] / "calls/widget-gate-1/explorer-inputs.yaml")
    assert ins["gate"] == "G1" and ins["bound"]["full_form"] == 12 and len(ins["proposals"]) == 3
    # ADA.R78: words and major doubts against the bound, the warning when over
    assert "Words to read:" in summ and "major" in summ and "WARNING load bound" in summ
    # Doubt form passes on the doubts file: the lacking one is marked (ADA.R76) and reported as information
    # (AD §8 "Doubt form" as amended by CA-14 of WI-033)
    from archdef.checks import products as P
    inp = check_inputs(gated["project"], CF.Config(gated["project"], CF.load(gated["project"]), out), out)
    assert P.check_doubt_form(inp) == []
    assert any("without a prepared edit" in x for x in P.info_doubts_lacking(inp))


def test_gate_again_gives_the_same_files(gated, tmp_path):
    """Run again on the model the first run's merges left (the merged open request is answered), twice: the same
    files (ADA.R6)."""
    out = gated["out"]
    fake = tmp_path / "consolidate.yaml"
    fake.write_text(yaml.safe_dump({"calls": {"g1-consolidate": {"replies": [{"yaml": {}}, {"yaml": {}}]}}}))
    assert main(["gate", "G1", "--project", str(gated["project"]), "--out", str(out), "--backend",
                 f"fake:{fake}", "--fresh"]) == 0
    before = {p: (out / p).read_bytes() for p in ("architecture/widget/gate/g1-doubts.yaml",
                                                   "architecture/widget/gate/g1-sample.yaml")}
    assert main(["gate", "G1", "--project", str(gated["project"]), "--out", str(out), "--backend",
                 f"fake:{fake}", "--fresh"]) == 0
    after = {p: (out / p).read_bytes() for p in before}
    d1, d2 = yaml.safe_load(before["architecture/widget/gate/g1-doubts.yaml"]), yaml.safe_load(
        after["architecture/widget/gate/g1-doubts.yaml"])
    assert [d["question"] for d in d1["doubts"]] == [d["question"] for d in d2["doubts"]]
    assert before["architecture/widget/gate/g1-sample.yaml"] == after["architecture/widget/gate/g1-sample.yaml"]


# ---------------------------------------------------------------------------------------------- D-12, D-13

def test_g1_proposals_template_leaves_out_only_units_applied_y_on_the_current_questions(fresh, tmp_path):
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path)
    from archdef.store import Store
    units = G.request_units(CF.Config(fresh, CF.load(fresh), out), Store(fresh, CF.load(fresh), out))
    assert units == ["2", "3", "4"]
    sha2 = review(fresh, "2", q0="y")                    # approved on the current questions: left out
    sha3 = review(fresh, "3", q0="y", stale=True)        # approved on another questions file: included
    sha4 = review(fresh, "4", q0="n")                    # withheld: included
    cfg = CF.Config(fresh, CF.load(fresh), out)
    text, secs = G.proposals_template(cfg, None, units)
    assert secs == ["3", "4"]
    assert f"3 sha256: {sha3[:12]}" in text and f"4 sha256: {sha4[:12]}" in text and sha2[:12] not in text
    for ln in text.splitlines():                          # D-10: the agreed line forms only
        assert (not ln or ln.startswith("#") or re.match(r"^\S+ sha256: [0-9a-f]{12}$", ln)), ln
    assert text.count("Q0:") == 2                          # one Q0 per section (D-6)
    (fresh / "syr/review/proposals-4.applied.yaml").unlink()
    assert G.proposals_template(cfg, None, units)[1] == ["3", "4"]     # no applied record: included


def test_g1_proposals_template_refused_without_the_questions_file(fresh, tmp_path):
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path)
    cfg = CF.Config(fresh, CF.load(fresh), out)
    with pytest.raises(Exception) as e:
        G.proposals_template(cfg, None, ["2"])
    assert "syr propose --request" in str(e.value)


def test_explorer_failure_stops_the_gate(gated, tmp_path, capsys):
    (gated["tmp"] / "explorer.py").write_text("import sys\nsys.exit(3)\n")
    assert main(["gate", "G1", "--project", str(gated["project"]), "--out", str(gated["out"]), "--backend",
                 f"fake:{tmp_path / 'consolidate.yaml'}", "--fresh"]) == 1
    assert "explorer stopped with exit 3" in capsys.readouterr().err
    assert json.loads((gated["tmp"] / "calls/widget-gate-2/run.json").read_text())["complete"] is False
