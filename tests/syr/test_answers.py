"""Answers of a gate (specification §3.5), on the made-up state of `i2d_state`, in a project run on branch `run` of
the made-up repository unless a test names `--out`.

Test cases: TC-131 (SYRA.R179, SYRA.R180, SYRA.R149, SYRA.R150), TC-163 (SYRA.R179, SYRA.R180), TC-132 (SYRA.R185,
SYRA.R145, SYRA.R208), TC-55 (SYRA.R41), TC-133 (SYRA.R69, SYRA.R148), TC-134 (SYRA.R44, SYRA.R65, SYRA.R147,
SYRA.R185), TC-135 (SYRA.R68), TC-59 (SYRA.R46, SYRA.R74), TC-167 (SYRA.R209, SYRA.R208, with the carried questions of
SYRA.R210), the answers part of TC-120 (the old nodes `superseded` after `Q0y`), of TC-140 (SYRA.R213) and of TC-136
(SYRA.R218).
"""
import pytest

import i2d_state as st
from syr import answers as answers_mod
from syr.common import Refused, dump_yaml, load_yaml, sha256_file


@pytest.fixture
def state(project, monkeypatch):
    st.only_checks(monkeypatch)
    return st.install(project)


def questions(project, gate, out=None):
    root = out if out is not None else project.root
    return load_yaml(root / f"syr/review/{gate}.yaml")["questions"]


def qid(project, gate, out=None, **match):
    """The id of the first question whose fields match (`category`, `issue`, `item` for its first item)."""
    for q in questions(project, gate, out):
        if all((q.get("items") or [None])[0] == v if k == "item" else q.get(k) == v for k, v in match.items()):
            return q["id"]
    raise KeyError(match)


def edit_graph(project, name, fn, commit=True):
    d = st.graph(project, name)
    fn(d)
    project.write(f"syr/graph/{name}.yaml", dump_yaml(d))
    if commit:
        project.commit_all(f"edit {name}")


def item(project, name, ident):
    return st.find(st.graph(project, name), ident)


def issue_rows(project):
    from syr.issues import split_cells
    out = {}
    for line in project.read("syr/issues.md").splitlines():
        if line.startswith("| ISS-"):
            c = split_cells(line)
            out[c[0]] = c
    return out


def changed(project):
    return sorted(x[3:] for x in project.git("status", "--porcelain").splitlines())


# ---------------------------------------------------------------------- TC-131, TC-163


def test_tc_131_refusals_record_and_repeat(state):
    """TC-131: `Q99`, option `z`, two answers to `Q1`, `time: ten`: refused, no file changed; a valid file with
    `time: 12`: the review time and the file's SHA-256 in `run.json` of `answers/<gate>/`; the same file again
    refused, exit 1."""
    st.write_gate(state, st.items_record())
    head = state.head()
    for text in ("Q99a\n", "Q1z\n", "Q1a Q1b\n", "Q1a\ntime: ten\n", "Q1a\nQ1: a ruling as well\n", "Q1a, approve all\n"):
        assert st.answer(state, "items-2.1", text) == 1, text
        assert changed(state) == ["syr/answers/items-2.1.md"] and state.head() == head
    text = "# Answers of items-2.1\n\nQ1a Q2a, Q3a\nQ0y\ntime: 12\n"
    assert st.answer(state, "items-2.1", text) == 0
    rec = st.run_json(state, "answers/items-2.1")["applied"]
    assert len(rec) == 1 and rec[0]["time"] == 12
    assert rec[0]["sha256"] == sha256_file(state.path("syr/answers/items-2.1.md"))
    summary = (state.calls / "answers/items-2.1/summary.md").read_text()
    assert "time: 12 minutes" in summary
    head = state.head()
    assert st.answer(state, "items-2.1", text) == 1  # SYRA.R149
    assert state.head() == head and changed(state) == []


def test_tc_131_failure_inside_the_file_writes_nothing(state, monkeypatch):
    """TC-131, SYRA.R150: a valid file whose third answer meets an injected failure changes no file."""
    st.write_gate(state, st.items_record())
    real, n = answers_mod.Apply.choose, []

    def choose(self, q, letter):
        n.append(q["id"])
        if len(n) == 3:
            raise Refused("injected failure")
        return real(self, q, letter)

    monkeypatch.setattr(answers_mod.Apply, "choose", choose)
    head = state.head()
    q15 = qid(state, "items-2.1", issue="ISS-15")
    assert st.answer(state, "items-2.1", f"Q1a Q2b Q3c {q15}a\nQ0y\n") == 1
    assert state.head() == head and changed(state) == ["syr/answers/items-2.1.md"]
    assert not (state.calls / "answers/items-2.1/run.json").is_file() or \
        not st.run_json(state, "answers/items-2.1").get("applied")


def test_tc_163_misses(state):
    """TC-163: at the gate of the last unit of a chapter, `misses: 2` with two misses: the count and the misses in
    `run.json` and the summary; `misses: 3` with two listed, `misses: two`, and `misses: 0` at a gate without a
    sampled section: refused, no file changed."""
    st.write_gate(state, {"gate": "items-2.2", "unit": "2.2", "packet_rows": [st.IF03], "chapter": "2"})
    st.write_gate(state, st.items_record())
    head = state.head()
    assert st.answer(state, "items-2.2", "Q0n\nmisses: 3\n- the reset value\n- the idle level\n") == 1
    assert st.answer(state, "items-2.2", "Q0n\nmisses: two\n- the reset value\n- the idle level\n") == 1
    assert st.answer(state, "items-2.1", "Q0n\nmisses: 0\n") == 1
    assert state.head() == head
    state.path("syr/answers/items-2.1.md").unlink()
    assert st.answer(state, "items-2.2", "Q0n\nmisses: 2\n- the reset value\n- the idle level\ntime: 7\n") == 0
    rec = st.run_json(state, "answers/items-2.2")["applied"][0]
    assert rec["misses_count"] == 2 and rec["misses"] == ["the reset value", "the idle level"]
    summary = (state.calls / "answers/items-2.2/summary.md").read_text()
    assert "misses named at the sampled section: 2" in summary and "miss: the idle level" in summary


# ---------------------------------------------------------------------- TC-132, TC-55, TC-133


def test_tc_132_effects_and_q0(state):
    """TC-132 (SYRA.R185, SYRA.R145, SYRA.R208): `approve` and `resplit` on two splits, `close`, `reworded` and `open` on
    three findings, then `Q0y`; a proposals gate with a `reject` and `Q0y`; another items gate with `Q0n`."""
    texts = {r: item(state, "io", r)["text"] for r in (st.IF01, st.IF02, st.IF03, st.IF06)}
    st.write_gate(state, st.items_record())
    g = "items-2.1"
    q = {k: qid(state, g, **m) for k, m in (("if01", {"item": st.IF01, "category": "split"}),
                                            ("if02", {"item": st.IF02, "category": "split"}),
                                            ("if06", {"item": st.IF06, "category": "split"}),
                                            ("i14", {"issue": "ISS-14"}), ("i15", {"issue": "ISS-15"}),
                                            ("i16", {"issue": "ISS-16"}))}
    text = f"{q['if01']}a {q['if02']}b {q['if06']}a\n{q['i15']}a {q['i14']}a {q['i16']}b\nQ0y\ntime: 9\n"
    assert st.answer(state, g, text) == 0
    io = st.graph(state, "io")
    if02 = st.find(io, st.IF02)
    assert if02["tree"][0]["status"] == "rejected" and "status" not in if02  # the row stays draft
    assert "syr split --rows DUT-IF-02" in (state.calls / f"answers/{g}/summary.md").read_text()
    assert st.find(io, st.IF01)["status"] == "approved" and "status" not in st.find(io, st.N01)  # its tree with it
    assert st.find(io, st.IF06)["status"] == "approved"
    rows = issue_rows(state)
    assert rows["ISS-15"][4:6] == ["closed", "The row governs"]
    assert rows["ISS-16"][4:6] == ["open", "Ask the author"]
    assert rows["ISS-14"][4:6] == ["closed", "The baud rate only"]
    node = st.find(io, st.N02B)
    (rc,) = node["reworded_children"]
    assert rc["text"] == "The DUT shall hold the baud rate of each serial port after reset."
    assert rc["issue"] == "ISS-14" and rc["status"] == "approved"
    assert rc["source"] == [{"section": "3.2", "exact": "hold their settings after reset", "role": "requirement-table-row"}]
    assert "reworded" not in st.find(st.graph(state, "issues"), "ISAAA2")  # SYRA.R132: held until approved
    assert {r: st.find(io, r)["text"] for r in texts} == texts  # every stated text unchanged
    # a proposals gate
    st.write_gate(state, st.proposals_record())
    pa = qid(state, "proposals-2.1", item=st.PROP_A)
    pb = qid(state, "proposals-2.1", item=st.PROP_B)
    assert st.answer(state, "proposals-2.1", f"{pa}b {pb}a Q0y\n") == 0
    io = st.graph(state, "io")
    assert st.find(io, st.PROP_A)["status"] == "rejected" and st.find(io, st.PROP_B)["status"] == "approved"
    # another items gate with Q0n
    st.write_gate(state, {"gate": "items-2.2", "unit": "2.2", "packet_rows": [st.IF03]})
    before = state.read("syr/graph/io.yaml")
    assert st.answer(state, "items-2.2", "Q1a Q0n\n") == 0
    assert state.read("syr/graph/io.yaml") == before


def test_tc_55_reject_changes_only_the_status(state):
    """TC-55 (SYRA.R41): `Q<k>b`, a rejection of a proposal: status `rejected`; no other field changed."""
    st.write_gate(state, st.proposals_record())
    before = dict(item(state, "io", st.PROP_A))
    others = {n: state.read(f"syr/graph/{n}.yaml") for n in ("control", "power", "none", "parameters", "issues")}
    assert st.answer(state, "proposals-2.1", f"{qid(state, 'proposals-2.1', item=st.PROP_A)}b\n") == 0
    after = item(state, "io", st.PROP_A)
    assert after.pop("status") == "rejected" and after == before
    assert {n: state.read(f"syr/graph/{n}.yaml") for n in others} == others


def test_tc_133_ruling_then_q0(state):
    """TC-133 (SYRA.R69, SYRA.R148), TC-59 first part (SYRA.R46): `Q2: <text>` and `Q0y` in one file: the ruling in
    `rulings.yaml` with every field; no item changed for it, listed as recorded, not applied; `Q0` applied after it."""
    st.write_gate(state, st.items_record())
    ruling = "The settings are the baud rate and the parity; keep the split."
    q2 = qid(state, "items-2.1", item=st.IF02, category="split")
    assert st.answer(state, "items-2.1", f"Q0y\n{q2}: {ruling}\n") == 0
    (r,) = load_yaml(state.path("syr/rulings.yaml"))["rulings"]
    assert set(r) == {"id", "gate", "question", "items", "answer", "date", "applied"}
    assert (r["id"], r["gate"], r["question"], r["items"], r["answer"]) == ("R1", "items-2.1", q2, [st.IF02], ruling)
    assert r["applied"].startswith("recorded, not applied to items")
    io = st.graph(state, "io")
    assert st.find(io, st.IF02)["status"] == "approved"  # Q0 after the ruling: its row in the gate's set
    assert "reworded_children" not in st.find(io, st.N02B)
    summary = (state.calls / "answers/items-2.1/summary.md").read_text()
    assert f"## Rulings recorded, not applied to items\n\n- {q2}: {ruling}" in summary


# ---------------------------------------------------------------------- TC-134, TC-135, TC-59


def test_tc_134_reject_approved_proposal(state):
    """TC-134 (SYRA.R44): `reject` on an approved proposal through a question that is no issue: not applied, reported;
    through an issue that concerns it: applied."""
    edit_graph(state, "io", lambda d: d["proposals"][0].update({"status": "approved"}))
    st.write_gate(state, st.proposals_record())
    pa = qid(state, "proposals-2.1", item=st.PROP_A)
    assert st.answer(state, "proposals-2.1", f"{pa}b\n") == 0
    assert item(state, "io", st.PROP_A)["status"] == "approved"
    summary = (state.calls / "answers/proposals-2.1/summary.md").read_text()
    assert f"{pa} b (reject): `{st.PROP_A}` is approved and the question is no issue that concerns it (SYRA.R44)" in summary
    # through an issue that concerns it
    edit_graph(state, "issues", lambda d: d["issues"][2].update({"concerns": [st.PROP_A]}), commit=False)
    qs = load_yaml(state.path("syr/review/proposals-2.1.yaml"))
    next(q for q in qs["questions"] if q["id"] == pa)["issue"] = "ISS-16"
    state.write("syr/review/proposals-2.1.yaml", dump_yaml(qs))
    state.commit_all("the proposal's question is an issue")
    assert st.answer(state, "proposals-2.1", f"{pa}b\ntime: 1\n") == 0
    assert item(state, "io", st.PROP_A)["status"] == "rejected"


def test_tc_134_supersede(state):
    """TC-134 (SYRA.R65, SYRA.R147, SYRA.R185): `supersede A` on a finding concerning A and B, A baselined: not applied,
    reported as needing a change request; A approved, B draft: `replaces` on B naming A, A unchanged; then, B approved
    at a later gate: A `superseded`."""
    edit_graph(state, "io", lambda d: st.find(d, st.IF06).update({"status": "baselined"}))
    st.write_gate(state, st.items_record())
    q15 = qid(state, "items-2.1", issue="ISS-15")
    assert st.answer(state, "items-2.1", f"{q15}b Q0n\n") == 0
    assert "replaces" not in item(state, "io", st.IF01) and issue_rows(state)["ISS-15"][4] == "open"
    summary = (state.calls / "answers/items-2.1/summary.md").read_text()
    assert f"`{st.IF06}` is baselined; the change needs a change request" in summary


def test_tc_134_supersede_once_approved(state):
    edit_graph(state, "io", lambda d: st.find(d, st.IF06).update({"status": "approved"}))
    st.write_gate(state, st.items_record())
    q15 = qid(state, "items-2.1", issue="ISS-15")
    assert st.answer(state, "items-2.1", f"{q15}b Q0n\n") == 0
    if01 = item(state, "io", st.IF01)
    assert if01["replaces"] == [st.IF06] and item(state, "io", st.IF06)["status"] == "approved"
    assert issue_rows(state)["ISS-15"][4:6] == ["closed", f"{st.IF06} replaced by {st.IF01}"]
    # B approved at the next items gate, where the split of its row is carried
    st.write_gate(state, {"gate": "items-2.2", "unit": "2.2", "packet_rows": [st.IF03]})
    carried = qid(state, "items-2.2", item=st.IF01, category="split")
    assert st.answer(state, "items-2.2", f"{carried}a Q0y\n") == 0
    assert item(state, "io", st.IF01)["status"] == "approved"
    assert item(state, "io", st.IF06)["status"] == "superseded"


def test_tc_135_issue_effect(state):
    """TC-135 (SYRA.R68): an option with effect `issue`: an issue item that concerns the question's items, its row
    appended (SYRA.R221: ISS-13 is on the base branch only, ISS-17 the last here)."""
    st.write_gate(state, st.items_record())
    q1 = qid(state, "items-2.1", item=st.IF01, category="split")
    assert st.answer(state, "items-2.1", f"{q1}c\n") == 0
    row = issue_rows(state)["ISS-18"]
    assert row[1:5] == ["Split of row DUT-IF-01 (765HSU)", f"items-2.1 {q1}", "project authority", "open"]
    it = next(i for i in st.graph(state, "issues")["issues"] if i["iss"] == "ISS-18")
    assert it["concerns"] == [st.IF01] and it["mark"] == "check" and it["subtype"] == "gap" and it["area"] == "io"


def test_tc_59_answers_to_issues(state):
    """TC-59 (SYRA.R46): an answer to an issue of the file new issues go to: its row `closed`, the answer verbatim; an
    answer to an issue that has a row only in another issues file: a row with its number and question in the file new
    issues go to, `closed`, the other file unchanged."""
    earlier = state.read("syr/reference/earlier-issues.md")
    st.write_gate(state, st.items_record(closes=[{"issue": "ISS-4", "reason": "The pin is the measuring point."}]))
    q4 = qid(state, "items-2.1", issue="ISS-4")
    q16 = qid(state, "items-2.1", issue="ISS-16")
    assert st.answer(state, "items-2.1", f"{q4}a\n{q16}: Disabled, and held in reset during power-up.\n") == 0
    rows = issue_rows(state)
    assert rows["ISS-4"][1] == "Is the minimum supply measured at the pin?"
    assert rows["ISS-4"][4:6] == ["closed", "Closed: The pin is the measuring point."]
    assert rows["ISS-16"][4:6] == ["closed", "Disabled, and held in reset during power-up."]
    assert state.read("syr/reference/earlier-issues.md") == earlier
    (r,) = load_yaml(state.path("syr/rulings.yaml"))["rulings"]
    assert r["question"] == q16 and r["items"] == [st.IF03] and "ISS-16 closed" in r["applied"]


# ---------------------------------------------------------------------- TC-167, TC-120, TC-140, TC-136


def test_tc_167_unanswered_questions(state):
    """TC-167 (SYRA.R209, SYRA.R208; SYRA.R210): an items gate answered `Q0y` with one split question and one finding
    question unanswered; the page written again by `syr review` and the page of the next items gate; a proposals gate
    answered `Q0y` with a proposal question unanswered, then the next proposals gate answering it `approve` with
    `Q0y`."""
    st.write_gate(state, st.items_record())
    g = "items-2.1"
    s1, s2, s6 = (qid(state, g, item=r, category="split") for r in (st.IF01, st.IF02, st.IF06))
    q14, q15, q16 = (qid(state, g, issue=f"ISS-{n}") for n in (14, 15, 16))
    assert st.answer(state, g, f"{s1}a {s2}a {q14}b {q16}a Q0y\n") == 0  # s6 and q15 unanswered
    io = st.graph(state, "io")
    assert "status" not in st.find(io, st.IF06) and "status" not in st.find(io, st.N06)  # draft, with its tree
    assert st.find(io, st.IF01)["status"] == "approved"  # the row of the unanswered finding among them
    assert issue_rows(state)["ISS-15"][4] == "open"
    summary = (state.calls / f"answers/{g}/summary.md").read_text()
    left = summary.split("## Left unanswered")[1].split("##")[0]
    assert f"- {s6}: Split of row DUT-IF-06" in left and f"- {q15}: Is the response time" in left
    # the page written again
    assert state.syr("review", g) == 0
    text = state.read(f"syr/review/{g}.md")
    tail = text.split("### Questions still unanswered")[1].split("## 5.")[0]
    assert f"first gate `{g}` ({s6})" in tail and f"first gate `{g}` ({q15})" in tail
    assert "No split to answer." in text.split("## 3.")[1].split("## 4.")[0]
    # the next items gate carries both, after its findings; the proposals gate neither
    st.write_gate(state, {"gate": "items-2.2", "unit": "2.2", "packet_rows": [st.IF03],
                          "findings": [{"issue": "ISS-17", "question": "Is the link rate set by the divider only?",
                                        "options": [{"key": "a", "text": "Yes", "effect": "close"}],
                                        "recommendation": "a", "reason": "The text says so."}]})
    nxt = state.read("syr/review/items-2.2.md")
    body = nxt.split("## 4. Findings")[1].split("## 5.")[0]
    assert body.index("finding ISS-17") < body.index("### Questions still unanswered")
    assert f"first gate `{g}` ({s6})" in body and f"first gate `{g}` ({q15})" in body
    st.write_gate(state, st.proposals_record())
    prop = state.read("syr/review/proposals-2.1.md")
    assert "first gate `items-2.1`" not in prop
    pa = qid(state, "proposals-2.1", item=st.PROP_A)
    pb = qid(state, "proposals-2.1", item=st.PROP_B)
    assert st.answer(state, "proposals-2.1", f"{pb}a Q0y\n") == 0
    assert "status" not in item(state, "io", st.PROP_A) and item(state, "io", st.PROP_B)["status"] == "approved"
    st.write_gate(state, {"gate": "proposals-2.2", "unit": "2.2", "packet_rows": [st.IF03], "proposals": []})
    carried = qid(state, "proposals-2.2", item=st.PROP_A)
    assert "first gate `proposals-2.1`" in state.read("syr/review/proposals-2.2.md")
    assert "first gate `items-2.1`" not in state.read("syr/review/proposals-2.2.md")
    assert st.answer(state, "proposals-2.2", f"{carried}a Q0y\n") == 0
    assert item(state, "io", st.PROP_A)["status"] == "approved"
    del pa


def test_tc_120_old_nodes_superseded_after_q0y(state):
    """TC-120, the answers part (SYRA.R222, SYRA.R147): after `Q0y` on the gate that shows the new tree, the unmatched
    old nodes that the first-level new node `replaces` are `superseded`, with the nodes below them; rejected old nodes
    stay `rejected`."""
    def io(d):
        row = st.find(d, st.IF02)
        row["old_tree"] = [{"id": "OLDAA2", "text": "The DUT shall provide ports", "children": [
            {"id": "OLDAB2", "text": "two serial ports", "status": "draft"}]},
            {"id": "OLDCC2", "text": "and hold them", "status": "rejected"}]
        row["tree"][0]["replaces"] = ["OLDAA2"]
    edit_graph(state, "io", io)
    st.write_gate(state, st.items_record())
    q2 = qid(state, "items-2.1", item=st.IF02, category="split")
    assert st.answer(state, "items-2.1", f"{q2}a Q0y\n") == 0
    row = st.find(st.graph(state, "io"), st.IF02)
    assert row["status"] == "approved"
    (a, c) = row["old_tree"]
    assert a["status"] == "superseded" and c["status"] == "rejected"
    assert a["children"][0].get("status", a["status"]) == "superseded"  # its own `draft` gone: it inherits (SYRA-19)


def test_tc_140_answers_commits(state):
    """TC-140, the answers part (SYRA.R213, SYRA.R165): each applied answers file in the commit of its event, with the
    files the event wrote; a second file holding only `Q0n` and `time:` alone in its commit."""
    st.write_gate(state, st.items_record())
    q15 = qid(state, "items-2.1", issue="ISS-15")
    assert st.answer(state, "items-2.1", f"{q15}a\ntime: 3\n") == 0
    files = state.git("show", "--name-only", "--format=", "HEAD").split()
    assert files == ["syr/answers/items-2.1.md", "syr/issues.md", "syr/views.md"]
    msg = state.git("log", "-1", "--format=%B")
    assert msg.startswith("syr answers: answers items-2.1") and "Syr-Run-Folder:" in msg and "Syr-Seed: 7" in msg
    assert st.answer(state, "items-2.1", "Q0n\ntime: 2\n") == 0
    assert state.git("show", "--name-only", "--format=", "HEAD").split() == ["syr/answers/items-2.1.md"]
    assert changed(state) == []
    events = st.run_json(state, "answers/items-2.1")["events"]
    assert [bool(e["commit"]) for e in events] == [True, True]


def test_tc_136_answers_under_out(state, tmp_path):
    """TC-136, the answers part (SYRA.R218): under `--out`, the answers read and the files written in the folder, the
    project's files copied there before the first write, nothing committed, the project unchanged."""
    out = tmp_path / "out"
    out.mkdir()
    st.write_gate(state, st.items_record(), out=out)
    head = state.head()
    q15 = qid(state, "items-2.1", out=out, issue="ISS-15")
    assert st.answer(state, "items-2.1", f"Q1a {q15}a Q0y\n", out=out) == 0
    assert state.head() == head and changed(state) == []
    assert "| ISS-15 |" in (out / "syr/issues.md").read_text() and "ISS-12" in (out / "syr/issues.md").read_text()
    assert load_yaml(out / "syr/graph/io.yaml")["rows"][0]["status"] == "approved"


def test_functional_area_gate_refused_without_proposal(state):
    assert st.answer(state, "functional-area-gate", "Q0y\n") == 1  # `--build` missing: usage
    assert state.syr("answers", "functional-area-gate", "--build", "1") == 1  # no proposal of build 1 (I4)


def test_resplit_then_new_split_asked_again(state):
    """SYRA.R185 `resplit`, SYRA.R222, SYRA.R210: after `syr split --rows` writes the row's new tree, the page written
    again by `syr review` asks the new split; the old tree's question is not asked again."""
    st.write_gate(state, st.items_record())
    q2 = qid(state, "items-2.1", item=st.IF02, category="split")
    others = " ".join(qid(state, "items-2.1", item=r, category="split") for r in (st.IF01, st.IF06))
    assert st.answer(state, "items-2.1", f"{q2}b {others.replace(' ', 'a ')}a\n") == 0

    def new_tree(d):  # what `syr split --rows DUT-IF-02` writes (I2c): the old nodes kept, a new draft tree
        row = st.find(d, st.IF02)
        row["old_tree"], row["tree"] = row["tree"], [{"id": "NNNNA2", "text": row["text"], "source": row["source"]}]
    edit_graph(state, "io", new_tree)
    assert state.syr("review", "items-2.1") == 0
    splits = [q for q in questions(state, "items-2.1") if q["category"] == "split"]
    assert [q["items"][0] for q in splits] == [st.IF02]
    assert "`NNNNA2`" in state.read("syr/review/items-2.1.md").split("## 3.")[1].split("## 4.")[0]


# ---------------------------------------------------------------------- Q0 and numbers across answers files


def test_q0_in_a_later_file(state):
    """SYRA.R208 across the answers files of a gate: the splits answered `approve` by a first file without `Q0`, then
    `Q0y` alone in a second file after `syr review`: the gate's set approved, with the trees."""
    st.write_gate(state, st.items_record())
    g = "items-2.1"
    s1, s2, s6 = (qid(state, g, item=r, category="split") for r in (st.IF01, st.IF02, st.IF06))
    assert st.answer(state, g, f"{s1}a {s2}a {s6}a\n") == 0
    assert "status" not in item(state, "io", st.IF01)
    assert state.syr("review", g) == 0
    q0 = next(q for q in questions(state, g) if q["id"] == "Q0")
    assert set(q0["items"]) >= {st.IF01, st.IF02, st.IF06}
    assert st.answer(state, g, "Q0y\n") == 0
    io = st.graph(state, "io")
    assert all(st.find(io, r)["status"] == "approved" for r in (st.IF01, st.IF02, st.IF06))
    assert "Q0y: the gate's set approved" in (state.calls / f"answers/{g}/summary.md").read_text()


def test_q0n_then_q0y(state):
    """SYRA.R208: `Q0n` with one split answered, then `syr review`, then `Q0y`: the split answered by the first file
    approved; the splits never answered stay draft."""
    st.write_gate(state, st.items_record())
    g = "items-2.1"
    s1 = qid(state, g, item=st.IF01, category="split")
    assert st.answer(state, g, f"{s1}a Q0n\n") == 0
    assert "status" not in item(state, "io", st.IF01)
    assert state.syr("review", g) == 0
    assert st.answer(state, g, "Q0y\n") == 0
    io = st.graph(state, "io")
    assert st.find(io, st.IF01)["status"] == "approved"
    assert "status" not in st.find(io, st.IF02) and "status" not in st.find(io, st.IF06)


def test_numbers_kept_when_the_page_is_written_again(state):
    """SYRA.R149 with SYRA.R210: `syr review` keeps the number of each question left unanswered, so the second-round
    file names other numbers than the first; the first file again is refused (exit 1)."""
    st.write_gate(state, st.items_record())
    g = "items-2.1"
    before = {q["id"]: q for q in questions(state, g)}
    s1, s2 = (qid(state, g, item=r, category="split") for r in (st.IF01, st.IF02))
    first = f"{s1}a Q0y\n"
    assert st.answer(state, g, first) == 0
    assert state.syr("review", g) == 0
    after = {q["id"]: q for q in questions(state, g)}
    assert s1 not in after and after[s2]["items"] == before[s2]["items"]
    assert all(after[k]["doubt"] == before[k]["doubt"] for k in after if k != "Q0")
    assert st.answer(state, g, first) == 1
    assert st.answer(state, g, f"{s2}a Q0y\n") == 0
    assert item(state, "io", st.IF02)["status"] == "approved"


def test_area_effect_to_a_file_not_yet_written(state):
    """Effect `area <id>` (SYRA.R131, SYRA.R185): the row moved to the graph file of the area, written with its header
    where it did not exist; the row's text unchanged."""
    state.path("syr/graph/power.yaml").unlink()
    state.commit_all("no power file yet")
    text = item(state, "io", st.IF03)["text"]
    st.write_gate(state, st.items_record(areas=[{"row": st.IF03, "area": "power"}]))
    qa = qid(state, "items-2.1", category="area")
    assert st.answer(state, "items-2.1", f"{qa}a\n") == 0
    assert st.find(st.graph(state, "io"), st.IF03) is None
    power = st.graph(state, "power")
    assert power["header"]["area"]["id"] == "power" and st.find(power, st.IF03)["text"] == text


def test_open_effect_on_an_earlier_issue(state):
    """Effect `open` on a question of SYRA.R133: the issue stays open, the option's text added to its answer cell."""
    st.write_gate(state, st.items_record(closes=[{"issue": "ISS-17", "reason": "The divider is now stated."}]))
    qc = qid(state, "items-2.1", category="close")
    assert st.answer(state, "items-2.1", f"{qc}b\n") == 0
    row = issue_rows(state)["ISS-17"]
    assert row[4:6] == ["open", "Kept open"]
