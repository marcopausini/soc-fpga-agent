"""Views and review page (specification §3.4), on the made-up state of `i2d_state`.

Test cases: TC-128 (SYRA.R137), TC-129 (SYRA.R210, SYRA.R142), TC-52 (SYRA.R38), TC-130 (SYRA.R139, SYRA.R140,
SYRA.R192), the page part of TC-125 (SYRA.R197), the review part of TC-137 (SYRA.R98) and of TC-140 (the page written
again in a commit of its own, SYRA.R213). The checks of §3.3 are another part's: these tests register stand-ins.
"""
import re

import pytest

import i2d_state as st
from syr import review
from syr.checks import Finding
from syr.common import dump_yaml, load_yaml
from syr.runstate import Run


@pytest.fixture
def state(project, monkeypatch):
    st.only_checks(monkeypatch)
    return st.install(project)


def headings(text):
    return [line for line in text.splitlines() if line.startswith("## ")]


def page(project, gate, out=None):
    root = out if out is not None else project.root
    return (root / f"syr/review/{gate}.md").read_text(encoding="utf-8"), load_yaml(root / f"syr/review/{gate}.yaml")


def edit_graph(project, name, fn):
    d = st.graph(project, name)
    fn(d)
    project.write(f"syr/graph/{name}.yaml", dump_yaml(d))


def test_i2d_state_forms(state):
    """The made-up graph files pass their schemas, as the other parts write them (§2.4)."""
    from syr import forms
    s = state.store()
    for name in st.GRAPH:
        rel = f"syr/graph/{name}.yaml"
        assert forms.schema_errors(s.read_yaml(rel), forms.graph_schema_name(s.cfg, rel)) == [], rel


def test_tc_128_views(state, monkeypatch):
    """TC-128 (SYRA.R137): open issues first with their items, held items, assumptions; then by area, type and
    derivation, each child by its reading; then parameters, proposals and the `ext-ref` documents."""
    st.only_checks(monkeypatch, graph_verbatim=lambda ctx: [Finding("graph.verbatim", "not in its cell", item=st.N02B)])
    s = state.store()
    review.write_views(s)
    s.flush()
    v = state.read("syr/views.md")
    order = ["## Open issues", "## Held items", "## Assumptions", "## Items by functional area", "## Items by type",
             "## Items by derivation", "## Parameters", "## Proposals", "## External documents"]
    assert headings(v) == order
    opened = v.split("## Open issues")[1].split("## Held items")[0]
    assert [m for m in re.findall(r"### (ISS-\d+)", opened)] == ["ISS-14", "ISS-15", "ISS-16", "ISS-17"]
    assert f"`{st.IF06}` DUT-IF-06" in opened.split("### ISS-15")[1].split("### ISS-16")[0]
    held = v.split("## Held items")[1].split("## Assumptions")[0]
    assert f"`{st.N02B}`" in held and "held by ISS-14" in held  # an item an open issue concerns
    assert "ISS-17: concerns `765HSU`" in v.split("## Assumptions")[1].split("## Items by")[0]
    deriv = v.split("## Items by derivation")[1].split("## Parameters")[0]
    assert f"`{st.N02B}` (child, draft): Management shall hold the settings of each serial port after reset." in deriv
    assert f"`{st.N02A}` (child, draft): The DUT shall provide two serial ports" in deriv  # reading: path's texts
    assert f"`{st.N01}` (child, draft): When the host link is enabled, the DUT shall" in deriv
    assert "P_VMIN: 3.0 V" in v.split("## Parameters")[1]
    assert f"`{st.PROP_B}`" in v.split("## Proposals")[1]
    assert "- Host link guide: `S829ZV` (Host link guide §4)" in v.split("## External documents")[1]


def test_tc_129_items_page(state, monkeypatch):
    """TC-129 (SYRA.R210, SYRA.R142): items 1 to 7 in order; the sampled section on the last unit's page only; each
    case of item 5 in its category; the answered finding with its answer; the question of SYRA.R131; a row whose first
    cited section is another unit's not on this page, but on that unit's; a row citing no section of the map, held
    first by this unit's packet, on this page; the review-time field."""
    edit_graph(state, "none", lambda d: (d["rows"][0].update({"source_cell": "§9", "tree": [
        {"id": "NHHHA2", "text": d["rows"][0]["text"],
         "source": [{"section": "3.2", "exact": d["rows"][0]["text"], "role": "requirement-table-row"}]}]})))
    state.commit_all("a row citing no section of the map")
    rec = st.items_record(first_rows=[st.GEN08], answered=[{"issue": "ISS-6", "mark": "packed",
                                                            "quotes": [{"section": "2.2", "exact": "two serial ports"}]}],
                          areas=[{"row": st.IF03, "area": "power"}])
    st.write_gate(state, rec)
    text, qs = page(state, "items-2.1")
    assert headings(text) == ["## 1. What a check holds", "## 2. Counts of items by basis and type",
                              "## 3. Splits not yet answered", "## 4. Findings", "## 5. What could have gone wrong",
                              "## 7. Items by functional area", "## Answered before",
                              "## Questions on areas and earlier issues", "## Approval of the gate", "## Review time"]
    assert "time: ___ minutes" in text
    splits = [q["items"][0] for q in qs["questions"] if q["category"] == "split"]
    assert splits == [st.IF01, st.IF02, st.IF06, st.GEN08]  # IF03 cites 2.2 first; IF06 cites 2.1a (SYRA.R205)
    wrong = text.split("## 5.")[1].split("## 7.")[0]
    assert "element `DRAFTE` is no approved item of the product tree" in wrong  # SYRA.R204: a draft element
    answered = text.split("## Answered before")[1].split("## Questions on areas")[0]
    assert "### ISS-6: Is a spare port planned?" in answered and "the earlier answer: No spare port." in answered
    assert not any(q.get("issue") == "ISS-6" for q in qs["questions"])  # SYRA.R197: no question
    area_q = next(q for q in qs["questions"] if q["category"] == "area")
    assert [o["effect"] for o in area_q["options"]] == ["area power", "keep"] and area_q["recommendation"] == "b"
    assert area_q["source"] == "script"
    # the unit 2.2: its page shows the split of IF03 and not that of IF02
    st.write_gate(state, {"gate": "items-2.2", "unit": "2.2", "packet_rows": [st.IF02, st.IF03], "findings": [],
                          "chapter": "2"})
    text2, qs2 = page(state, "items-2.2")
    assert [q["items"][0] for q in qs2["questions"] if q["category"] == "split"] == [st.IF03]
    assert "## 6. Sampled section" in headings(text2)  # the last unit of chapter 2 only
    assert headings(text2).index("## 6. Sampled section") == headings(text2).index("## 5. What could have gone wrong") + 1


def test_tc_129_proposals_page_item_5(state):
    """TC-129 (SYRA.R142): a passage quoted by two proposals (split), a proposal quoting two passages (merged), a note
    naming no product-tree item; the proposals page holds no split."""
    edit_graph(state, "io", lambda d: d["proposals"][0].update({"note": "Allocated to the fan controller."}))
    state.commit_all("a note naming a subject the tree does not hold")
    st.write_gate(state, st.proposals_record())
    text, qs = page(state, "proposals-2.1")
    assert "## 3. Splits not yet answered" not in text and "## 4. Proposals" in text
    assert [q["category"] for q in qs["questions"]] == ["proposal", "proposal", "approval"]
    wrong = text.split("## 5.")[1].split("## 7.")[0]
    split = wrong.split("(split)")[1].split("(merged)")[0]
    merged = wrong.split("(merged)")[1]
    assert re.search(r"passage `TNK96Z`: quoted by Q\d, Q\d", split)
    assert re.search(r"Q\d: quotes passages `RHJSXR`, `TNK96Z`", merged)
    assert f"`{st.PROP_A}`: note \"Allocated to the fan controller.\" names no item of the product tree" in wrong
    assert f"`{st.IF01}`: note" not in wrong  # "Allocated to the control logic." names an item of the tree


def test_tc_52_sampled_section(state, tmp_path):
    """TC-52 (SYRA.R38): the same seed draws the same section; every section drawn is of the chapter and holds a
    passage; the seed on the page and in `run.json`."""
    s = state.store()
    a, b = review.draw_sample(s, "2", 7), review.draw_sample(s, "2", 7)
    assert a == b
    holding = {"2", "2.1", "2.2"}
    for seed in (7, 8, 11, 12, 13):
        d = review.draw_sample(s, "2", seed)
        assert d["section"] in holding and d["chapter"] == "2"
    assert len({review.draw_sample(s, "2", seed)["section"] for seed in range(20)}) > 1
    run = Run(s.cfg.calls_dir, "reconcile/2.2", ["reconcile", "2.2"], s.cfg, "project")
    st.write_gate(state, {"gate": "items-2.2", "unit": "2.2", "packet_rows": [st.IF03], "chapter": "2"}, run=run)
    text, _ = page(state, "items-2.2")
    sample = st.run_json(state, "reconcile/2.2")["sample"]
    assert sample == {"chapter": "2", "section": a["section"], "seed": 7}
    assert f"Section {a['section']}, drawn from the sections of chapter 2 that hold a passage, with seed 7" in text


def test_tc_130_questions_ranks_recommendations(state, monkeypatch):
    """TC-130 (SYRA.R139, SYRA.R140, SYRA.R192): three splits, one flagged under SYRA.R122, one with an INFO of
    `graph.number` on a reworded node, one with no flag; four findings concerning items with 3, 0, 2 and 2 dependants;
    two proposals."""
    st.only_checks(monkeypatch, graph_verbatim=lambda ctx: [], graph_condition=lambda ctx: [],
                   graph_number=lambda ctx: [Finding("graph.number", "1 ms of the quoted sentence missing", info=True,
                                                     item=st.N06)])

    def io(d):
        rows = {r["id"]: r for r in d["rows"]}
        rows[st.IF01]["tree"][0].update({"reworded": "The DUT shall answer each host request within 10 µs while the "
                                         "host link is enabled.", "reason": "The condition is read as a state."})
        rows[st.IF06]["tree"][0].update({"reworded": "The DUT shall drive the status pin high after power-up.",
                                         "reason": "The cell names the pin once."})
        rows[st.IF03]["tree"][0]["uses"] = [st.IF01]
    edit_graph(state, "io", io)
    edit_graph(state, "control", lambda d: d["rows"][0]["tree"][0].update({"uses": [st.IF06]}))

    def iss(d):
        d["issues"] = [
            {"id": "ISFA22", "iss": "ISS-14", "subtype": "gap", "mark": "packed", "concerns": [st.IF02],
             "source": [{"section": "3.2", "exact": "hold their settings after reset", "role": "requirement-table-row"}]},
            {"id": "ISFB22", "iss": "ISS-15", "subtype": "gap", "mark": "ambiguous", "concerns": [st.PROP_A],
             "source": [{"section": "1.1", "exact": "This document specifies the DUT.", "role": "text"}]},
            {"id": "ISFC22", "iss": "ISS-16", "subtype": "gap", "mark": "ambiguous", "concerns": [st.IF01],
             "source": [{"section": "2.2", "exact": "The ports are disabled", "role": "text"}]},
            {"id": "ISFD22", "iss": "ISS-17", "subtype": "gap", "mark": "ambiguous", "concerns": [st.IF06],
             "source": [{"section": "2.1", "exact": "The link is half duplex.", "role": "text"}]}]
    edit_graph(state, "issues", iss)
    state.commit_all("TC-130 state")
    opts = [{"key": "x", "text": "Close it", "effect": "close"}, {"key": "y", "text": "Keep it open", "effect": "open"}]
    findings = [{"issue": f"ISS-{n}", "question": f"Question {n}?", "options": opts, "recommendation": "y",
                 "reason": f"Reason of the call {n}."} for n in (14, 15, 16, 17)]
    st.write_gate(state, st.items_record(packet_rows=[st.IF01, st.IF02, st.IF06], findings=findings))
    text, qs = page(state, "items-2.1")
    q = {x["id"]: x for x in qs["questions"]}
    splits = [x for x in qs["questions"] if x["category"] == "split"]
    assert [x["items"][0] for x in splits] == [st.IF01, st.IF02, st.IF06]
    for x in qs["questions"]:
        assert x["options"] and x.get("recommendation") and x.get("source") in ("call", "script")
    s1, s2, s3 = splits
    assert s1["recommendation"] == "a" and s1["source"] == "script"
    assert "graph.verbatim passes; graph.condition passes; graph.number passes" in s1["reason"]
    assert "The condition is read as a state." in s1["reason"]
    assert s2["recommendation"] == "c" and "`NBBBC2`" in s2["reason"] and "SYRA.R122" in s2["reason"]
    assert s3["recommendation"] == "c" and "`NFFFA2`: INFO graph.number" in s3["reason"]
    assert [o["effect"] for o in s1["options"]] == ["approve", "resplit", "issue"]
    found = [x for x in qs["questions"] if x["category"] == "finding"]
    assert [x["issue"] for x in found] == ["ISS-14", "ISS-17", "ISS-16", "ISS-15"]  # 3, 2 (§2.1), 2 (§2.2), 0
    deps = re.findall(r"Items that depend on it: (\d+)\.", text)
    assert deps == ["3", "2", "2", "0"]
    for x in found:
        assert x["recommendation"] == "b" and x["source"] == "call" and x["reason"].startswith("Reason of the call")
        assert [(o["letter"], o["effect"]) for o in x["options"]] == [("a", "close"), ("b", "open")]
    assert "written by the call: Reason of the call 14." in text
    assert q["Q0"]["options"] == [{"letter": "y", "text": "Approve the gate's set of items", "effect": "approve"},
                                  {"letter": "n", "text": "Approve none; the items stay draft", "effect": "none"}]
    st.write_gate(state, st.proposals_record())
    _, pq = page(state, "proposals-2.1")
    props = [x for x in pq["questions"] if x["category"] == "proposal"]
    assert [(x["recommendation"], x["source"], x["reason"]) for x in props] == [
        ("a", "call", "Stated only in the text of 2.1."), ("a", "call", "Stated only in the list of 2.1.")]
    assert [o["effect"] for o in props[0]["options"]] == ["approve", "reject", "issue"]


def test_tc_130_info_beside_the_question(state, monkeypatch):
    """TC-96's page part, SYRA.R210 item 4: the `INFO` of `graph.number` shown beside the question it bears on."""
    st.only_checks(monkeypatch, graph_number=lambda ctx: [
        Finding("graph.number", "the number 2 of the quoted sentence is missing", info=True, item=st.PROP_A)])
    st.write_gate(state, st.proposals_record())
    text, _ = page(state, "proposals-2.1")
    block = text.split(f"proposal `{st.PROP_A}`")[1].split("###")[0]
    assert "Beside it:" in block and "INFO graph.number: the number 2 of the quoted sentence is missing" in block


def test_tc_137_review_byte_identical(project, tmp_path, monkeypatch):
    """TC-137 (SYRA.R98), the review part: the same state and record give byte-identical pages, questions and views,
    in two projects."""
    from conftest import make_project
    st.only_checks(monkeypatch)
    outs = []
    for k in (1, 2):
        p = make_project(tmp_path / f"p{k}")
        st.install(p)
        st.write_gate(p, st.items_record(chapter="2"))
        outs.append([p.read(r) for r in ("syr/review/items-2.1.md", "syr/review/items-2.1.yaml", "syr/views.md")])
    assert outs[0] == outs[1]


def test_syr_review_writes_again_in_its_own_commit(state):
    """`syr review <gate>` (§3.1) in a process of its own writes the page from the graph files and the gate's record
    alone, byte-identical; in a project run, in a commit of its own with its trailer (TC-140, SYRA.R213)."""
    st.write_gate(state, st.items_record(chapter="2"))
    before = [state.read(r) for r in ("syr/review/items-2.1.md", "syr/review/items-2.1.yaml", "syr/views.md")]
    head = state.head()
    assert state.syr("review", "items-2.1") == 0
    assert [state.read(r) for r in ("syr/review/items-2.1.md", "syr/review/items-2.1.yaml", "syr/views.md")] == before
    log = state.git("log", "--format=%s%n%b", "-1")
    assert state.head() != head and log.startswith("syr review: review items-2.1")
    assert "Syr-Run: " in log and "Syr-Seed: 7" in log and "Syr-Tokens: 0" in log and "review/items-2.1" in log
    assert state.git("show", "--name-only", "--format=", "HEAD").split() == []  # nothing changed: an empty commit
    assert state.git("status", "--porcelain").strip() == ""
    assert state.syr("review", "items-9.9") == 1  # no record of that gate
    assert state.syr("review", "functional-area-gate") == 1


def test_syr_review_under_out(state, tmp_path):
    """Under `--out`, the page is written in the folder and the project is unchanged (SYRA.R218)."""
    out = tmp_path / "out"
    out.mkdir()
    st.write_gate(state, st.items_record(), out=out)
    head = state.head()
    assert state.syr("review", "items-2.1", out=out) == 0
    assert (out / "syr/review/items-2.1.md").is_file() and not state.path("syr/review/items-2.1.md").exists()
    assert state.head() == head and state.git("status", "--porcelain").strip() == ""
