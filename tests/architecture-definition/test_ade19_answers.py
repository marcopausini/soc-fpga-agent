"""ADE19: `archdef answers G1` (ADA.R80 to ADA.R86, ADA.R114, ADA.R121) on the gate of `test_ade18_gate`, in
evaluation mode with a stand-in's approval row: an answer of each kind of AD §9, a fake amendment reply that edits an
item outside its doubt and changes a type, a prepared edit that changes the type of an item, the next gate after."""
import re

import pytest
import yaml

from archdef.cli import main
from archdef.common import load_yaml
from archdef.forms import schema_errors
from test_ade18_gate import gated  # noqa: F401  (fixture)
from test_ade5_6_7_12_levels import fresh  # noqa: F401  (fixture)

TH = "architecture/widget"


def q(doc, start):
    return next(d for d in doc["doubts"] if d["question"].startswith(start))


def write_answers(out, rows, consent="yes", approval="Approved as a set (stand-in).", skip=()):
    L = ["# Answers of G1", "", "| Row | Answer |", "|---|---|"]
    L += [f"| {n} | {a} |" for n, a in sorted(rows.items()) if n not in skip]
    L += [f"| consent | {consent} |", f"| approval | {approval} |", "| review time | 40 min |"]
    (out / TH / "answers/g1.md").write_text("\n".join(L) + "\n")


@pytest.fixture
def answered(gated, tmp_path):
    out, doc = gated["out"], gated["doc"]
    q12 = q(doc, "Question 12:")
    q12["edits"][1]["changes"][0]["set"] = {"type": "functional"}        # a prepared edit that changes a type
    (out / TH / "gate/g1-doubts.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    c1 = sorted(d["number"] for d in doc["doubts"] if d.get("cluster") == "C1")
    own_outside = q(doc, "Question 1:")["changes"][0]
    x = q(doc, f"Question {c1[0]}:" if False else "Question 9:")["changes"][0]
    rows = {d["number"]: d["recommendation"] for d in doc["doubts"] if d["form"] == "full"}
    rows[q(doc, "Question 3:")["number"]] = "b"                                       # option: its prepared edit
    rows[q12["number"]] = "b"                                                          # refused: type change
    unit2 = next(d for d in doc["doubts"] if d.get("unit") == "2")
    rows[unit2["number"]] = "Keep them held until syr answers."                        # keep -> issue answer
    for n in c1:
        rows[n] = "Reword the item so that it names its unit."                          # wording, one batch
    rows[q(doc, "Question 11:")["number"]] = "Reword it as the lead says."              # wording, another batch
    rows[q(doc, "Question 13:")["number"]] = "ruling: the programmable logic keeps one sample clock."
    rows[q(doc, "Question 14:")["number"]] = "ask the board vendor: which link width?"
    rows[q(doc, "Question 15:")["number"]] = "status rejected"
    write_answers(out, rows)
    fake = tmp_path / "amend.yaml"
    fake.write_text(yaml.safe_dump({"calls": {
        "g1-amend-1": {"replies": [{"yaml": {"items": [{"id": x, "allocated-to": ["PLFABR"]},
                                                       {"id": own_outside, "note": "Outside its doubt."},
                                                       {"id": x, "type": "performance"}]}}]},
        "g1-amend-2": {"replies": [{"yaml": {}}]}}}))
    rc = main(["answers", "G1", "--project", str(gated["project"]), "--out", str(out), "--backend", f"fake:{fake}"])
    return {**gated, "rc": rc, "rows": rows, "c1": c1, "x": x, "outside": own_outside, "q12": q12, "unit2": unit2}


def test_answers_applied_by_kind_with_a_ledger_row_each(answered):
    a, out = answered, answered["out"]
    assert a["rc"] == 0
    led = load_yaml(out / TH / "ledgers/applied-g1.yaml")
    assert not schema_errors(led, "applied")
    assert len(led["rows"]) == 20
    by = {r["doubt"]: r for r in led["rows"]}
    for n, ans in a["rows"].items():
        assert by[n]["answer"] == ans                                                  # verbatim (ADA.R84)
    doc = a["doc"]
    n3 = q(doc, "Question 3:")["number"]
    assert by[n3]["applied"] == "prepared-edit" and by[n3]["changed"]                 # ADA.R80
    sysg = load_yaml(out / "syr/graph/widget-system.yaml")
    ch = q(doc, "Question 3:")["edits"][1]["changes"][0]
    it = next(i for i in sysg["items"] if i["id"] == ch["id"])
    assert all(it[k] == v for k, v in ch["set"].items())
    assert by[a["q12"]["number"]]["applied"] == "refused"                             # ADA.R82: type change
    issues = [i for i in sysg["items"] if i.get("kind") == "issue"]
    texts = " ".join(i["text"] for i in issues)
    assert "changes the type of" in texts and "which the doubt does not name" in texts
    u2 = by[a["unit2"]["number"]]
    assert u2["applied"] == "answer"                                                  # keep -> `answer`
    for iid in u2["changed"]:
        it = next(i for i in sysg["items"] if i["id"] == iid)
        assert it["answer"]["text"] == "Keep them held until syr answers."
    assert all(by[n]["applied"] == "amendment" for n in a["c1"])                       # ADA.R81
    calls = sorted(p.name for p in (a["tmp"] / "calls/widget-answers-1/calls").glob("g1-amend-*.request.md"))
    assert calls == ["g1-amend-1.request.md", "g1-amend-2.request.md"]                 # a cluster in one batch
    assert any(x["id"] == a["x"] and x["allocated-to"] == ["PLFABR"] for x in sysg["allocated"])
    rl = load_yaml(out / TH / "rulings/pl.yaml")                                       # ADA.R83
    assert rl["rulings"][0]["text"].startswith("ruling: the programmable logic")
    n14 = q(doc, "Question 14:")["number"]
    assert by[n14]["applied"] == "other-party" and by[n14]["party"] == "the board vendor"
    assert "the board vendor" in (out / TH / "issues.md").read_text()
    n15 = q(doc, "Question 15:")["number"]
    assert by[n15]["applied"] == "status"
    # ADA.R85, ADA.R86: the stand-in's approval row; items approved, the held ones listed
    assert led["approval"]["by"] == "stand-in"
    assert led["approved"] and all(x["held_by"] for x in led["left_draft"])
    st = {i["id"]: i.get("status") for i in sysg["items"]}
    assert all(st[i] == "approved" for i in led["approved"])
    assert "snapshot" in led and led["snapshot"]["files"]                              # ADA.R43
    summ = (a["tmp"] / "calls/widget-answers-1/summary.md").read_text()
    assert "stand-in approvals" in summ and "Checks after the answers" in summ         # ADA.R121
    assert (out / TH / "check/failures.yaml").is_file()


def test_the_next_gate_shows_the_edits_as_changed_since_approval(answered, tmp_path):
    fake = tmp_path / "c2.yaml"
    fake.write_text(yaml.safe_dump({"calls": {"g1-consolidate": {"replies": [{"yaml": {}}]}}}))
    assert main(["gate", "G1", "--project", str(answered["project"]), "--out", str(answered["out"]), "--backend",
                 f"fake:{fake}", "--fresh"]) == 0
    doc = load_yaml(answered["out"] / TH / "gate/g1-doubts.yaml")
    assert answered["x"] in doc["changed_since_approval"]                             # ADA.R114


def test_a_missing_answer_refuses_the_whole_file(gated, capsys):
    out, doc = gated["out"], gated["doc"]
    rows = {d["number"]: d["recommendation"] for d in doc["doubts"]}
    first = min(rows)
    write_answers(out, rows, skip=(first,), consent="")
    before = (out / "syr/graph/widget-system.yaml").read_bytes()
    assert main(["answers", "G1", "--project", str(gated["project"]), "--out", str(out)]) == 1
    assert f"doubts without an answer: {first}" in capsys.readouterr().err
    assert (out / "syr/graph/widget-system.yaml").read_bytes() == before
    assert not (out / TH / "ledgers/applied-g1.yaml").exists()


def test_in_evaluation_mode_an_approval_row_not_a_stand_ins_changes_no_status(gated):
    out, doc = gated["out"], gated["doc"]
    write_answers(out, {d["number"]: d["recommendation"] for d in doc["doubts"]}, approval="Approved as a set.")
    assert main(["answers", "G1", "--project", str(gated["project"]), "--out", str(out)]) == 0
    led = load_yaml(out / TH / "ledgers/applied-g1.yaml")
    assert "approval" not in led and "approved" not in led
    assert not any(i.get("status") == "approved" for i in load_yaml(out / "syr/graph/widget-system.yaml")["items"])
    assert main(["run", "pl", "--project", str(gated["project"]), "--out", str(out)]) == 1   # ADA.R42


def test_a_consent_row_that_is_not_a_plain_affirmative_is_refused(gated, capsys):
    out, doc = gated["out"], gated["doc"]
    rows = {d["number"]: d["recommendation"] for d in doc["doubts"] if d["form"] == "full"}
    for bad in ("yes except 4, 7", "no"):
        write_answers(out, rows, consent=bad)
        assert main(["answers", "G1", "--project", str(gated["project"]), "--out", str(out)]) == 1
        err = capsys.readouterr().err
        assert "row `consent`" in err and "its own row" in err
        assert not (out / TH / "ledgers/applied-g1.yaml").exists()
    write_answers(out, rows, consent="Yes.")
    assert main(["answers", "G1", "--project", str(gated["project"]), "--out", str(out)]) == 0


def test_no_status_is_set_by_a_call(answered):
    led = load_yaml(answered["out"] / TH / "ledgers/applied-g1.yaml")
    amended = {i for r in led["rows"] if r["applied"] == "amendment" for i in r.get("changed") or []}
    sysg = load_yaml(answered["out"] / "syr/graph/widget-system.yaml")
    for i in sysg["items"]:
        if i["id"] in amended:
            assert i.get("status") in (None, "draft", "approved") and not re.search("status", str(i.get("note")))
