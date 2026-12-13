"""Test cases TC-49 to TC-53 (evaluation §3): views and review page (§3.4)."""
import json
import re

import yaml
from conftest import base_graph, item

from syr import views as V
from syr.common import dump_yaml


def a(sec, ex, role="text"):
    return {"version": "1.0", "section": sec, "exact": ex, "role": role}


def it(iid, kind, src, **kw):
    return {"id": iid, "kind": kind, "text": kw.pop("text", f"Made-up item {iid}."), "source": src, **kw, "status": "draft", "level": "system"}


def review(pj, g, calls=None, run=None):
    pj.write_yaml("syr/graph/2.yaml", g)
    for rel, data in (calls or {}).items():
        pj.write_yaml(f"syr/graph/2/{rel}", data)
    if run is not None:
        pj.write("syr/graph/2/run.json", json.dumps(run))
    assert pj.syr("review", "2") == 0
    rd = pj.rundir()
    return (rd / "views.md").read_text(), (rd / "review.md").read_text(), yaml.safe_load((rd / "questions.yaml").read_text())["questions"]


def test_tc_49_views(pj):
    g = base_graph(pj)
    item(g, "RAAAA2")["derives-from"] = ["XAAAA6"]
    item(g, "RAAAA3")["derives-from"] = ["RAAAA2"]
    item(g, "QAAAA7")["iss"] = "ISS-7"  # open: RAAAA2 held
    item(g, "DAAAA5")["ext-ref"] = [{"doc": "Board guide", "section": "2"}]
    views, _, _ = review(pj, g)
    head = [ln for ln in views.splitlines() if ln.startswith("## ")]
    assert head == ["## Exceptions", "## By functional area", "## By type", "## By derivation", "## External references"]
    exc = views.split("## By functional area")[0]
    assert "### Held items" in exc and "`RAAAA2`" in exc.split("### Held items")[1].split("###")[0] and "held by ISS-7" in exc
    der = views.split("## By derivation")[1].split("## External references")[0].splitlines()
    i = next(k for k, ln in enumerate(der) if ln.startswith("- `XAAAA6`"))
    assert der[i + 1].startswith("  - `RAAAA2`") and der[i + 2].startswith("    - `RAAAA3`")
    ext = views.split("## External references")[1]
    assert "### Board guide" in ext and "`DAAAA5`" in ext and "(section 2)" in ext


def test_tc_50_review_page(pj):
    g = base_graph(pj)
    item(g, "DAAAA5")["element"] = "NOPE22"  # an allocation failing graph.tree-ref
    g["items"].append(it("XAAAA9", "context", [a("2.1", "The buffer holds 64 frames.")], subtype="other", area="ports"))  # split
    g["items"].append(it("XAAAA8", "context", [a("2.1", "The clock of the ports is given in §1.1.")], subtype="other", area="ports"))  # cross-reference
    g["without_item"] = [s for s in g["without_item"] if not s["exact"].startswith("The clock of the ports")]
    tri = {"triage": {str(pj.n("The port buffer")): "requirement"}}  # the decision's passage triaged requirement
    _, page, _ = review(pj, g, calls={"calls/triage.result.yaml": tri})
    heads = [ln for ln in page.splitlines() if ln.startswith("## ")]
    assert heads == ["## 1. What a check holds", "## 2. Counts by kind and type", "## 3. Doubts found by script", "## 4. What could have gone wrong",
                     "## 5. Comparison with the earlier set", "## 6. Sampled section", "## 7. Items by functional area", "## Review time",
                     "## Items whose passages name another chapter"]
    four = page.split("## 4.")[1].split("## 5.")[0]
    cats = {}
    for blk in four.split("\n\n"):
        pass
    parts = re.split(r"\n(?=[A-Z][^\n]*:\n)", four)
    for p in parts:
        title = p.strip().split(":\n")[0]
        cats[title] = p
    assert "passage %d" % pj.n("RQ-4") in cats["Passages without item"]
    assert "`DAAAA5`" in cats["Items whose kind differs from the triage of their passages"] and "triaged `requirement`" in cats["Items whose kind differs from the triage of their passages"]
    assert "`DAAAA5`" in cats["Allocations to an element the product tree does not name"]
    assert "`XAAAA6`" in cats["Passages cited by more than one item (split)"] and "`XAAAA9`" in cats["Passages cited by more than one item (split)"]
    assert "`RAAAA2`" in cats["Items citing more than one passage (merged)"]
    assert "time: ___" in page.split("## Review time")[1]
    xr = page.split("## Items whose passages name another chapter")[1]
    assert "`XAAAA8`" in xr and "names 1.1" in xr


def doubt_graph(pj):
    """One doubt of each kind of SYRA.R36, with 3, 0, 1, 2 and 1 dependent items (TC-51 with 1 dependent parameter item: see README.md)."""
    S = lambda ex, sec="2.1": [a(sec, ex)]  # noqa: E731
    items = [
        it("DAAAA2", "decision", S("The port buffer shall be placed inside the controller block."), subtype="design", area="ports"),  # (a)
        it("QAAAA3", "issue", S("The port buffer shall be placed inside the controller block."), iss="ISS-13", concerns=["DAAAA2"]),
        it("QAAAA4", "issue", S("The port buffer shall be placed inside the controller block."), iss="ISS-6", concerns=["QAAAA3"]),
        it("QAAAA5", "issue", S("The port buffer shall be placed inside the controller block."), iss="ISS-8", concerns=["QAAAA3"]),
        it("XAAAA6", "context", S("The buffer holds 64 frames."), subtype="other", area="ports"),  # (c), 1 dependent
        it("RAAAA7", "requirement", S("The router shall provide two frame ports.", "2"), type="functional", **{"derives-from": ["XAAAA6"]}),
        it("RAAAA8", "requirement", [a("A", "Each port shall transfer frames at PORT_RATE.", "requirement-table-row")], type="interface", element="NOPE22"),  # (d)
        it("RAAAA9", "requirement", S("Each port shall transfer frames at the rate PORT_RATE."), type="functional", **{"derives-from": ["RAAAA8"]}),
        it("RAABA2", "requirement", [a("A", "The router shall provide two frame ports.", "requirement-table-row")], type="functional", **{"derives-from": ["RAAAA9"]}),
        it("PAAAA3", "parameter", [a("A", "PORT_RATE | 1 Gbit/s", "parameters-index-row")], value="1 Gbit/s"),  # (e)
        it("DAABA4", "decision", [a("A", "Is a third port needed?", "open-issue-row")], subtype="design", uses=["PAAAA3"]),
        it("QAABA5", "issue", S("Stub: content pending.", "2.2"), iss="ISS-14"),
    ]
    wo = [{"version": "1.0", "section": p["section"], "exact": p["text"]} for p in pj.passages()
          if p["n"] in (pj.n("2 Ports"), pj.n("2.1 Port speed"), pj.n("2.2 Debug"), pj.n("The clock of the ports"), pj.n("RQ-4"))]
    corr = [{"stage": "placement", "key": "x6", "id": "XAAAA6", "fields": {"text": ["The buffer has 64 frames.", "The buffer holds 64 frames."]}, "kept": True}]
    earlier = [{"id": f"E-{k}", "text": f"Earlier requirement {k}."} for k in range(1, 5)]
    cmp_ = {"pairs": [{"old": "E-1", "new": [], "difference": "missing"}, {"old": "E-2", "new": ["DAAAA2"], "difference": "other-kind"},
                      {"old": "E-3", "new": ["RAAAA7"], "difference": "partial", "note": "Agent: one of two."},
                      {"old": "E-4", "new": ["RAAAA9"], "difference": "same"}],
            "new_only": ["RAABA2", {"new": "PAAAA3", "note": "Agent: no earlier parameter."}]}
    calls = {"calls/corrections.yaml": corr, "calls/comparison.result.yaml": cmp_, "inputs/earlier-set.yaml": earlier}
    return {"chapter": "2", "items": items, "without_item": wo}, calls


def test_tc_51_doubts_ranked(pj):
    g, calls = doubt_graph(pj)
    _, page, qs = review(pj, g, calls=calls, run={"seed": 3, "issues": {}})
    three = page.split("## 3.")[1].split("## 4.")[0]
    order = re.findall(r"^(.+); (\d+) dependent items\.$", three, re.M)
    assert order == [('A source "shall" placed as a decision', "3"), ("An element the product tree does not name", "2"),
                     ("A change a corrective call made", "1"), ("A parameter used only by decisions", "1"), ("A table row with no item", "0")]
    assert "`XAAAA6`" in three and 'text: "The buffer has 64 frames." -> "The buffer holds 64 frames."' in three
    five = page.split("## 5.")[1].split("## 6.")[0].split("Doubts of the comparison:")[1]
    assert re.findall(r"earlier requirement `(E-\d)` \(([a-z-]+)\)", five) == [("E-1", "missing"), ("E-2", "other-kind"), ("E-3", "partial")]
    assert "Items with no earlier requirement: `RAABA2`, `PAAAA3` (Agent: no earlier parameter.)." in page


def test_tc_52_sampled_section(pj):
    g, _ = doubt_graph(pj)
    _, page, _ = review(pj, g, run={"seed": 11, "issues": {}})
    run = json.loads((pj.rundir() / "run.json").read_text())
    s = run["sampled_section"]
    assert f"Section {s}, drawn with the seed 11" in page
    _, page2, _ = review(pj, g, run={"seed": 11, "issues": {}})
    assert json.loads((pj.rundir() / "run.json").read_text())["sampled_section"] == s and page2 == page
    secs = {p["section"] for p in pj.chapter_passages()}
    pk = {"passages": pj.chapter_passages()}
    drawn = {V.sample_section({"packet": pk, "n": "2", "seed": seed}) for seed in (11, 12, 13, 99, 1000, 2024)}
    assert drawn <= secs and len(drawn) >= 2
    assert V.sample_section({"packet": pk, "n": "2", "seed": 12}) == V.sample_section({"packet": pk, "n": "2", "seed": 12})


def test_tc_53_questions(pj):
    g, calls = doubt_graph(pj)
    _, page, qs = review(pj, g, calls=calls, run={"seed": 3, "issues": {"item:q3": "ISS-13", "item:q5": "ISS-14"}})
    ids = [q["id"] for q in qs]
    assert ids[0] == "Q0" and ids == [f"Q{k}" for k in range(len(qs))]
    q0 = qs[0]
    assert [(o["letter"], o["effect"]) for o in q0["options"]] == [("y", "approve"), ("n", "none")]
    cats = [q["category"] for q in qs[1:]]
    assert cats == ["shall-decision", "element", "corrective-change", "parameter", "row-without-item",
                    "comparison-missing", "comparison-other-kind", "comparison-partial", "new-issue", "new-issue"]
    for q in qs:
        assert q["options"] and all({"letter", "text", "effect"} <= set(o) for o in q["options"])
        assert q["recommendation"].endswith("(the result of the calls)")
        assert f"**{q['id']}.**" in page
    assert {q.get("issue") for q in qs if q.get("category") == "new-issue"} == {"ISS-13", "ISS-14"}
    shall = qs[1]
    assert shall["items"] == ["DAAAA2"] and [o["effect"] for o in shall["options"]] == ["keep", "amend DAAAA2", "issue"]
