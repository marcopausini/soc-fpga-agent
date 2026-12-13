"""Test cases TC-54 to TC-60, TC-72 to TC-75 (evaluation §3): answers of a gate (§3.5)."""
import copy
import datetime
import json

import yaml
from conftest import U, base_graph, forbid, item

from syr.adapter import Backends

GATE = "items-gate-2"
REC = "a (the result of the calls)"


def Q(qid, doubt, items, *opts, **kw):
    return {"id": qid, "doubt": doubt, "items": items, "recommendation": REC,
            "options": [{"letter": chr(97 + k), "text": t, "effect": e} for k, (e, t) in enumerate(opts)], **kw}


Q0 = {"id": "Q0", "doubt": "Approve the items of chapter 2 as a set", "items": [], "recommendation": "y (the result of the calls)",
      "options": [{"letter": "y", "text": "Approve the chapter's draft items", "effect": "approve"},
                  {"letter": "n", "text": "Approve none; the items stay draft", "effect": "none"}]}


def setup(pj, qs, g=None, status=None):
    g = g or base_graph(pj)
    for iid, st in (status or {}).items():
        item(g, iid)["status"] = st
    pj.write_yaml("syr/graph/2.yaml", g)
    pj.write_yaml("syr/graph/2/questions.yaml", {"questions": [Q0] + qs})
    return g


def answer(pj, text, replies=None):
    pj.write(f"syr/answers/{GATE}.md", text)
    return pj.syr("answers", GATE, "--backend", "fake", backends=Backends("fake", replies or {}, forbid))


def rd(pj):
    return pj.path(f"syr/answers/{GATE}-run")


def request(pj, name):
    return (rd(pj) / "calls" / f"{name}.request.md").read_text()


def called(pj):
    p = rd(pj) / "calls" / "usage.jsonl"
    return [json.loads(x)["name"] for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []


def reply(*items):
    return {"replies": [{"yaml": {"items": list(items)}, "usage": U}]}


def amended(iid, text, kind="requirement", **kw):
    src = kw.pop("source", [{"version": "1.0", "section": "2.1", "exact": "The port buffer shall be placed inside the controller block.", "role": "text"}])
    return {"id": iid, "kind": kind, "text": text, "source": src, **kw}


def test_tc_54_refused_answers(pj, capsys):
    setup(pj, [Q("Q1", "doubt one", ["DAAAA5"], ("keep", "Keep"), ("reject DAAAA5", "Reject")),
               Q("Q2", "doubt two", ["RAAAA3"], ("keep", "Keep"), ("reject RAAAA3", "Reject"))])
    before = pj.read("syr/graph/2.yaml")
    for bad, what in (("Q99a\n", "unknown question Q99"), ("Q1z\n", "unknown option z"), ("Q1a\nQ1b\n", "Q1 answered twice"),
                      ("Q1a\ntime: ten\n", "is not a whole number")):
        capsys.readouterr()
        assert answer(pj, bad) == 1
        assert what in capsys.readouterr().err
        assert pj.read("syr/graph/2.yaml") == before and not rd(pj).exists() and not pj.path("syr/rulings.yaml").exists()
    assert answer(pj, "Q1a Q2a\ntime: 12\n") == 0
    assert json.loads((rd(pj) / "run.json").read_text())["time"] == 12


def test_tc_55_rejection(pj):
    g = setup(pj, [Q("Q1", "d", ["DAAAA5"], ("keep", "Keep")), Q("Q2", "d", ["RAAAA3"], ("keep", "Keep"), ("reject RAAAA3", "Reject"))])
    assert answer(pj, "Q2b\n") == 0
    after = pj.graph()
    exp = copy.deepcopy(g)
    item(exp, "RAAAA3")["status"] = "rejected"
    assert after == exp


def test_tc_56_ruling_amendment(pj):
    setup(pj, [Q("Q1", "d", ["RAAAA2"], ("keep", "Keep")), Q("Q2", "d", ["XAAAA6"], ("keep", "Keep")),
               Q("Q3", "A source shall placed as a decision", ["DAAAA5"], ("keep", "Keep"))])
    ruling = "Make it a requirement of the controller block, wording as in the source."
    bad = amended("DAAAA5", "The controller block shall hold the port buffer.")  # no type: a check fails
    outside = {**item(base_graph(pj), "RAAAA2"), "text": "The router shall provide three frame ports."}
    good = amended("DAAAA5", "The controller block shall hold the port buffer.", type="functional", area="ports")
    replies = {"amendment-Q3": reply(bad, outside), "amendment-Q3-fix": reply(good)}
    assert answer(pj, f"Q3: {ruling}\n", replies) == 0
    assert ruling in request(pj, "amendment-Q3")
    g = pj.graph()
    assert item(g, "RAAAA2") == item(base_graph(pj), "RAAAA2")  # outside change rejected
    d = item(g, "DAAAA5")
    assert d["kind"] == "requirement" and d["type"] == "functional" and d["status"] == "draft"
    assert called(pj) == ["amendment-Q3", "amendment-Q3-fix"]  # the checks of §3.3 ran on the result (SYRA.R21)
    fix = yaml.safe_load((rd(pj) / "inputs" / "amendment-Q3-fix.yaml").read_text())
    assert any(f["item"] == "DAAAA5" for f in fix["failures"])
    run = json.loads((rd(pj) / "run.json").read_text())
    assert any("outside its question" in r for r in run["applied"])
    r = pj.yaml("syr/rulings.yaml")["rulings"][0]
    assert r["answer"] == ruling and "DAAAA5" in r["applied"] and "RAAAA2" in r["applied"]


def test_tc_57_approved_and_baselined(pj):
    g = base_graph(pj)
    item(g, "QAAAA7")["iss"] = "ISS-7"
    item(g, "QAAAA8")["concerns"] = ["XAAAA6"]
    setup(pj, [Q("Q1", "a doubt", ["RAAAA2"], ("keep", "Keep")),
               Q("Q2", "new issue ISS-7: Is a third port needed?", ["QAAAA7", "RAAAA2"], ("keep", "Leave the issue open"), issue="ISS-7", category="new-issue"),
               Q("Q3", "new issue ISS-8: Section 2.2 is a stub", ["XAAAA6"], ("keep", "Leave the issue open"), issue="ISS-8", category="new-issue"),
               Q("Q4", "a doubt", ["RAAAA3"], ("keep", "Keep"), ("reject RAAAA3", "Reject the item")),
               Q("Q5", "a doubt", ["XAAAA6"], ("keep", "Keep"), ("supersede XAAAA6 by DAAAA5", "Supersede it")),
               Q("Q6", "new issue ISS-9: Is the buffer size fixed?", ["DAAAA5"], ("keep", "Leave the issue open"), issue="ISS-9", category="new-issue")],
          g=g, status={"RAAAA2": "approved", "RAAAA3": "approved", "XAAAA6": "baselined", "DAAAA5": "frozen"})
    new2 = {**item(g, "RAAAA2"), "text": "The router shall provide two frame ports and no third."}
    for k in ("id", "status", "level"):
        new2.pop(k, None)
    new2["id"] = "RAAAA2"
    new1 = {**new2, "text": "The router shall provide three frame ports."}
    text = ("Q1: The router has three ports.\nQ2: No third port; say so in the requirement.\nQ3: The buffer holds 32 frames.\nQ4b\nQ5b\n"
            "Q6: The buffer holds 32 frames.\n")
    assert answer(pj, text, {"amendment-Q1": reply(new1), "amendment-Q2": reply(new2)}) == 0
    assert called(pj) == ["amendment-Q1", "amendment-Q2"]  # Q1: SYRA.R75; Q3, Q6: no call (SYRA.R65)
    out = pj.graph()
    assert item(out, "RAAAA2")["text"].endswith("and no third.")  # the second applied
    assert item(out, "RAAAA3")["status"] == "approved" and item(out, "XAAAA6") == {**item(g, "XAAAA6"), "status": "baselined"}
    rep = json.loads((rd(pj) / "run.json").read_text())["applied"]
    has = lambda q, s: any(r.startswith(q + ":") and s in r for r in rep)  # noqa: E731
    assert has("Q1", "not applied: RAAAA2 is approved: it changes only through an issue that concerns it")
    assert has("Q3", "not applied: XAAAA6 is baselined: the change needs a change request")
    assert has("Q4", "not applied: RAAAA3 is approved")
    assert has("Q5", "not applied: XAAAA6 is baselined: the change needs a change request")
    assert has("Q6", "not applied: DAAAA5 is frozen: the change needs a change request")
    assert item(out, "DAAAA5") == {**item(g, "DAAAA5"), "status": "frozen"}
    assert "supersede" not in json.dumps(pj.yaml("syr/rulings.yaml"))


def test_tc_58_q0(pj):
    g = setup(pj, [], status={"DAAAA5": "rejected"})
    assert answer(pj, "Q0y\n") == 0
    out = pj.graph()
    assert {i["id"]: i["status"] for i in out["items"]} == {i["id"]: ("rejected" if i["id"] == "DAAAA5" else "approved") for i in g["items"]}
    g = setup(pj, [], status={"DAAAA5": "rejected"})
    assert answer(pj, "Q0n\n") == 0
    assert pj.graph() == g


def test_tc_59_rulings_and_issue_rows(pj):
    g = base_graph(pj)
    item(g, "QAAAA7")["iss"] = "ISS-7"
    setup(pj, [Q("Q1", "a doubt", ["DAAAA5"], ("keep", "Keep")),
               Q("Q2", "new issue ISS-7: How many ports?", [], ("keep", "Leave the issue open"), issue="ISS-7", category="new-issue"),
               Q("Q3", "issue ISS-5: Is the buffer size fixed?", [], ("keep", "Leave the issue open"), issue="ISS-5", category="new-issue")], g=g)
    earlier = pj.read("reference/earlier-issues.md")
    rep = {"amendment-Q1": reply(amended("DAAAA5", "The port buffer is placed inside the controller block.", kind="decision",
                                         subtype="allocation", element="CTRLAA", area="ports")),
           "amendment-Q2": reply(), "amendment-Q3": reply()}
    assert answer(pj, "Q1: Keep the allocation, wording unchanged.\nQ2: Two ports | no more.\nQ3: Yes, 64 frames.\n", rep) == 0
    rs = pj.yaml("syr/rulings.yaml")["rulings"]
    r1 = rs[0]
    assert {"gate", "question", "items", "answer", "date", "applied"} <= set(r1)
    assert (r1["gate"], r1["question"], r1["items"], r1["answer"], r1["date"]) == (GATE, "Q1", ["DAAAA5"], "Keep the allocation, wording unchanged.",
                                                                                 datetime.date.today().isoformat())
    new = pj.read("syr/issues.md")
    row7 = next(ln for ln in new.splitlines() if ln.startswith("| ISS-7 "))
    assert "| closed |" in row7 and "Two ports \\| no more." in row7
    row5 = [ln for ln in new.splitlines() if ln.startswith("| ISS-5 ")]
    assert len(row5) == 1 and "Is the buffer size fixed?" in row5[0] and "| closed |" in row5[0] and "Yes, 64 frames." in row5[0]
    assert "| RQ-2 §2.1 |" in row5[0]  # the raiser read through the other file's configured column (`Statements`)
    assert pj.read("reference/earlier-issues.md") == earlier


def test_tc_60_supersede(pj):
    setup(pj, [Q("Q1", "a doubt", ["XAAAA6"], ("keep", "Keep"), ("supersede XAAAA6 by DAAAA5", "Supersede it"))])
    x0 = item(pj.graph(), "XAAAA6")
    assert answer(pj, "Q1b\n") == 0
    assert item(pj.graph(), "XAAAA6") == x0
    r = pj.yaml("syr/rulings.yaml")["rulings"][0]
    assert r["supersede"] == {"old": "XAAAA6", "new": "DAAAA5", "done": False}
    assert answer(pj, "Q0y\n") == 0  # DAAAA5 approved
    x1 = item(pj.graph(), "XAAAA6")
    assert x1["status"] == "superseded" and set(x1) == set(x0) and {**x1, "status": x0["status"]} == x0
    r = pj.yaml("syr/rulings.yaml")["rulings"][0]
    assert r["supersede"]["done"] is True and "XAAAA6 superseded on the approval of DAAAA5" in r["applied"]


def test_tc_72_amend_and_issue_options(pj):
    setup(pj, [Q("Q1", "A source shall placed as a decision", ["DAAAA5"], ("keep", "Keep it a decision"), ("amend DAAAA5", "Make it a requirement"),
                 ("issue", "Raise an issue on it")),
               Q("Q2", "A change a corrective call made: XAAAA6", ["XAAAA6"], ("keep", "Keep the change"), ("issue", "Raise an issue on it"))])
    good = amended("DAAAA5", "The controller block shall hold the port buffer.", type="functional", area="ports")
    assert answer(pj, "Q1b Q2b\n", {"amendment-Q1": reply(good)}) == 0
    req = request(pj, "amendment-Q1")
    assert "Make it a requirement" in req and "items-Q1" in req
    g = pj.graph()
    assert item(g, "DAAAA5")["kind"] == "requirement"
    new = [i for i in g["items"] if i["id"] not in {x["id"] for x in base_graph(pj)["items"]}]
    assert len(new) == 1 and new[0]["kind"] == "issue" and new[0]["concerns"] == ["XAAAA6"] and new[0]["text"] == "A change a corrective call made: XAAAA6"
    assert new[0]["iss"] == "ISS-13" and new[0]["status"] == "draft"
    row = next(ln for ln in pj.read("syr/issues.md").splitlines() if ln.startswith("| ISS-13 "))
    assert "A change a corrective call made: XAAAA6" in row and "| open |" in row


def test_tc_73_order(pj):
    setup(pj, [Q("Q1", "a doubt", ["DAAAA5"], ("keep", "Keep"))])
    seen = {}

    def fn(call):
        p = next(x for x in call.inputs if str(x).endswith("items-Q1.yaml"))
        seen["status"] = yaml.safe_load(open(p))[0]["status"]
        return {"items": [amended("DAAAA5", "The port buffer sits inside the controller block.", kind="decision",
                                  subtype="allocation", element="CTRLAA", area="ports")]}
    assert answer(pj, "Q0y\nQ1: Say sits.\n", {"amendment-Q1": {"replies": [{"fn": fn, "usage": U}]}}) == 0
    assert seen["status"] == "draft"
    d = item(pj.graph(), "DAAAA5")
    assert d["text"] == "The port buffer sits inside the controller block." and d["status"] == "approved"
    assert all(i["status"] == "approved" for i in pj.graph()["items"])


def test_tc_74_ruling_adds_items_to_approved(pj):
    g = setup(pj, [Q("Q1", "a doubt", ["RAAAA2"], ("keep", "Keep")), Q("Q2", "a doubt", ["XAAAA6"], ("keep", "Keep")),
                   Q("Q3", "a doubt", ["RAAAA3", "XAAAA6"], ("keep", "Keep")), Q("Q4", "a doubt", ["DAAAA5"], ("keep", "Keep"))],
              status={"RAAAA2": "approved", "RAAAA3": "approved", "XAAAA6": "baselined", "DAAAA5": "frozen"})
    changed = amended("RAAAA2", "The router shall provide four frame ports.", type="functional", area="ports")
    added = amended("new-1", "The router shall count the frames of each port.", type="functional", area="ports")
    ch3 = amended("RAAAA3", "The router shall drop malformed frames silently.", type="functional", area="ports")
    ch6 = {**item(g, "XAAAA6"), "text": "A changed text."}
    for k in ("status", "level"):
        ch6.pop(k, None)
    text = ("Q1: Add a requirement that counts the frames.\nQ2: The buffer holds 32 frames.\nQ3: Change both.\n"
            "Q4: The buffer holds 32 frames.\n")
    assert answer(pj, text, {"amendment-Q1": reply(changed, added), "amendment-Q3": reply(ch3, ch6)}) == 0
    assert called(pj) == ["amendment-Q1", "amendment-Q3"]  # Q2 baselined only, Q4 frozen only: no call (SYRA.R77)
    out = pj.graph()
    assert item(out, "RAAAA2") == item(g, "RAAAA2")  # the approved item unchanged
    new = [i for i in out["items"] if i["id"] not in {x["id"] for x in g["items"]}]
    assert len(new) == 1 and new[0]["text"] == "The router shall count the frames of each port." and new[0]["status"] == "draft"
    assert new[0]["level"] == "system"
    assert item(out, "RAAAA3") == item(g, "RAAAA3") and item(out, "XAAAA6") == item(g, "XAAAA6")
    rep = json.loads((rd(pj) / "run.json").read_text())["applied"]
    assert any(r.startswith("Q1:") and "not applied: RAAAA2 is approved" in r for r in rep)
    assert any(r.startswith("Q2:") and "not applied: XAAAA6 is baselined: the change needs a change request" in r for r in rep)
    assert any(r.startswith("Q3:") and "not applied: RAAAA3 is approved" in r for r in rep)
    assert any(r.startswith("Q3:") and "not applied: XAAAA6 is baselined" in r for r in rep)
    assert any(r.startswith("Q4:") and "not applied: DAAAA5 is frozen: the change needs a change request" in r for r in rep)


def test_tc_75_answers_file_applied_once(pj, capsys):
    setup(pj, [Q("Q1", "d", ["DAAAA5"], ("keep", "Keep")), Q("Q2", "d", ["RAAAA3"], ("keep", "Keep"), ("reject RAAAA3", "Reject"))])
    assert answer(pj, "Q2b\n") == 0
    graph, rulings = pj.read("syr/graph/2.yaml"), (rd(pj) / "run.json").read_text()
    capsys.readouterr()
    assert answer(pj, "Q2b\n") == 1  # the same file again
    assert "SYRA.R76" in capsys.readouterr().err
    assert pj.read("syr/graph/2.yaml") == graph and (rd(pj) / "run.json").read_text() == rulings
    assert answer(pj, "Q2b \n") == 0  # one byte changed: applied


def test_tc_75_stopped_run_resumed(pj):
    setup(pj, [Q("Q1", "d", ["RAAAA3"], ("keep", "Keep"), ("issue", "Raise an issue on it")),
               Q("Q2", "d", ["DAAAA5"], ("keep", "Keep"))])
    good = amended("DAAAA5", "The controller block shall hold the port buffer.", type="functional", area="ports")
    big = {"replies": [{"yaml": {"items": [good]}, "usage": {**U, "output_tokens": 10 ** 9}}]}
    text = "Q1b\nQ2: Make it a requirement.\n"
    assert answer(pj, text, {"amendment-Q2": big}) == 3  # Q1 applied, then stopped after the call of Q2
    run = json.loads((rd(pj) / "run.json").read_text())
    assert "applied_files" not in run and run["questions_applied"] == {"Q1": "Q1b"}
    rows = lambda: [ln for ln in pj.read("syr/issues.md").splitlines() if ln.startswith("| ISS-13 ")]  # noqa: E731
    assert len(rows()) == 1
    pj.config["bounds"]["run"]["answers"] = 10 ** 10
    pj.save_config()
    assert answer(pj, text, {}) == 0  # resumed, not refused; no reply scripted: the recorded call is not issued again
    assert len(rows()) == 1 and not any(ln.startswith("| ISS-14 ") for ln in pj.read("syr/issues.md").splitlines())
    assert called(pj) == ["amendment-Q2"]
    assert item(pj.graph(), "DAAAA5")["kind"] == "requirement"
    run = json.loads((rd(pj) / "run.json").read_text())
    assert len(run["applied_files"]) == 1
    assert sum(1 for r in pj.yaml("syr/rulings.yaml")["rulings"] if r["question"] == "Q2") == 1


def test_tc_75_changed_answer_after_stop(pj, capsys):
    setup(pj, [Q("Q1", "d", ["RAAAA3"], ("keep", "Keep"), ("issue", "Raise an issue on it")),
               Q("Q2", "d", ["DAAAA5"], ("keep", "Keep"))])
    good = amended("DAAAA5", "The controller block shall hold the port buffer.", type="functional", area="ports")
    big = {"replies": [{"yaml": {"items": [good]}, "usage": {**U, "output_tokens": 10 ** 9}}]}
    assert answer(pj, "Q1b\nQ2: Make it a requirement.\n", {"amendment-Q2": big}) == 3
    graph = pj.read("syr/graph/2.yaml")
    capsys.readouterr()
    assert answer(pj, "Q1a\nQ2: Make it a requirement.\n", {}) == 1  # SYRA.R81
    assert "SYRA.R81" in capsys.readouterr().err and pj.read("syr/graph/2.yaml") == graph


def test_tc_75_stop_on_corrective_restores(pj):
    setup(pj, [Q("Q1", "A source shall placed as a decision", ["DAAAA5"], ("keep", "Keep"))])
    bad = amended("DAAAA5", "The controller block shall hold the port buffer.")  # no type: a check fails
    add = amended("new-1", "The router shall count the frames of each port.", type="functional", area="ports")
    iss = amended("new-2", "Is the frame count reset at start-up?", kind="issue", concerns=["RAAAA3"])
    good = amended("DAAAA5", "The controller block shall hold the port buffer.", type="functional", area="ports")
    graph, issues = pj.read("syr/graph/2.yaml"), pj.read("syr/issues.md")
    big_fix = {"replies": [{"yaml": {"items": [good]}, "usage": {**U, "output_tokens": 10 ** 9}}]}
    text = "Q1: Make it a requirement.\n"
    assert answer(pj, text, {"amendment-Q1": reply(bad, add, iss), "amendment-Q1-fix": big_fix}) == 3
    assert pj.read("syr/graph/2.yaml") == graph and pj.read("syr/issues.md") == issues  # SYRA.R82
    assert not pj.path("syr/rulings.yaml").exists() or not pj.yaml("syr/rulings.yaml")["rulings"]
    pj.config["bounds"]["run"]["answers"] = 10 ** 10
    pj.save_config()
    assert answer(pj, text, {}) == 0  # both recorded calls replayed (SYRA.R83)
    g = pj.graph()
    assert sum(1 for i in g["items"] if i["text"] == "The router shall count the frames of each port.") == 1
    assert sum(1 for i in g["items"] if i.get("kind") == "issue" and i["text"] == "Is the frame count reset at start-up?") == 1
    assert sum(1 for ln in pj.read("syr/issues.md").splitlines() if "Is the frame count reset at start-up?" in ln) == 1
