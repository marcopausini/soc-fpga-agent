"""`syr reconcile` (specification §3.2.4) on the made-up project of part I2c, with recorded made-up replies.

Test cases: TC-121, TC-122, TC-123, TC-124, TC-126 whole; TC-125 (SYRA.R129: the unit added, the second mark a new
issue, one issue for the two units of a row; the review page of SYRA.R197 is `syr.review`, part I2d, and the answered
finding of the earlier-findings file comes from the import, SYRA.R219: made up here as an issue item already
answered); TC-117 (SYRA.R131); TC-27 (the reply that moves a row to an area whose file the list does not name);
TC-111 (on the reconcile call; the failures on no item and on a passage from a check made up for the test);
TC-109 (on the handler of `syr reconcile`); TC-110 (the reconcile dry run before any split); TC-166 (SYRA.R215 and the
second run with a ruling; the lock of SYRA.R214 is the foundation's, `syr answers` part I2d); TC-168 (the request,
the information and the drawn identifiers; `facts`, `tree.*`, `graph.id` and `graph.tree-ref` are other parts');
TC-169 (the lettered section; the area `none` of SYRA.R211 is the import's)."""
import datetime
import json
import re

import pytest
import yaml

from i2c_project import fake, fields_for, imported, issues, nodes, request, row, split_all
from syr import checks as C
from syr.adapter import Backends
from syr.checks import Finding
from syr.checks.calls import RULES
from syr.packet import Project

IF01, IF02, IF03, PWR05, GEN08, IF06, DBG04 = "765HSU", "S829ZV", "6FR5ID", "CE6U43", "SJB6AG", "7OUVF4", "GLZAYU"


def part(req, name):
    """The text of one input of a request."""
    m = re.search(rf'<input name="{re.escape(name)}">\n(.*?)</input>', req, re.S)
    return m.group(1) if m else None


def ready(project, tmp_path):
    imported(project)
    out = tmp_path / "out"
    split_all(project, out)
    return out


def in_out(project, out, rel, fn):
    """Change a file as the `--out` folder holds it (read from the project where the folder does not)."""
    dst = out / rel
    src = dst if dst.exists() else project.path(rel)
    text = src.read_text(encoding="utf-8") if src.exists() else ""
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(fn(text), encoding="utf-8")


def add_yaml(project, out, rel, fn):
    def edit(text):
        d = yaml.safe_load(text) or {}
        fn(d)
        return yaml.safe_dump(d, sort_keys=False, allow_unicode=True)
    in_out(project, out, rel, edit)


def add_issue_row(project, out, line):
    in_out(project, out, "syr/issues.md", lambda t: t + line + "\n")


def reconcile(project, out, section, reply, *more, rc=0):
    reps = [reply, *more]
    assert project.syr("reconcile", section, out=out, backends=fake({f"reconcile-{section}": reps[:1],
                                                                     f"reconcile-{section}-corrective": reps[1:]})) == rc
    return project.store(out)


def finding(key, concerns, mark, exact, ref="RH5BF4", **kw):
    return {"key": key, "concerns": concerns, "mark": mark, "quotes": [{"ref": ref, "exact": exact}],
            "question": f"Question {key}?", "options": [{"key": "a", "text": "Keep the row.", "effect": "close"},
                                                         {"key": "b", "text": "Ask the author.", "effect": "open"}],
            "recommendation": "a", "reason": "Made up.", **kw}


def unit_yaml(project, kind, section):
    return yaml.safe_load((project.calls / kind / section / "unit.yaml").read_text(encoding="utf-8"))


# ------------------------------------------------------------------ units and requests


def test_tc_121_units_and_packets(project, tmp_path, capsys):
    out = ready(project, tmp_path)
    capsys.readouterr()
    assert project.syr("reconcile", "--all", "--dry-run", out=out, backends=fake({})) == 0
    text = capsys.readouterr().out
    assert "section 3.3 skipped: its passages other than its heading are all rows of the configured tables, and no live " \
           "row cites or names it (SYRA.R124)" in text
    d = project.calls / "reconcile"
    assert not (d / "3.3").exists() and (d / "3.1" / "dry-run" / "reconcile-3.1.request.md").is_file()  # the cited one run
    pk = lambda s: part((d / s / "dry-run" / f"reconcile-{s}.request.md").read_text(encoding="utf-8"), "packet.md")  # noqa: E731
    p2 = pk("2")
    assert "[HCHRKJ]" in p2 and "[VZLCQ4]" not in p2 and "[H8EGYG]" not in p2  # the parent: its own passages only
    p21 = pk("2.1")
    own = p21.split("## Stated rows")[0]
    assert [x for x in re.findall(r"^\[(\w+)\]", own, re.M)] == ["VZLCQ4", "RH5BF4", "H8S9J5", "TNK96Z", "RHJSXR"]
    assert re.findall(r"^### \[(\w+)\]", p21, re.M) == [IF01, IF02, IF06]  # rows citing §2.1 (IF-06 by §2.1a)
    other = p21.split("## Passages of other sections in scope")[1]
    assert "[U5WNLL]" in other  # names §2.1 and its configuration item P_CLKDIV
    assert "[XCOMID]" in other  # names its row DUT-IF-01
    from syr.callrun import packet_passages
    m = Project(project.store(out))
    assert {p["id"] for p in packet_passages(m, m.unit("2.1"))} == set(re.findall(r"\[(\w+)\] \(", p21)) | {"GTBFVM", "KZXC2K", "L9T9U3"}
    p31 = pk("3.1")
    assert f"### [{GEN08}]" in p31  # names §3.1
    assert "[8XQDUC]" in p31.split("## Passages of other sections in scope")[1]  # a passage naming §3.1


def test_tc_122_refused_without_trees(project, tmp_path, capsys):
    imported(project)
    out = tmp_path / "out"
    assert project.syr("split", "--rows", "DUT-IF-01", out=out, backends=fake({"split-DUT-IF-01": [
        {"rows": [{"row": "DUT-IF-01", "tree": [{"key": "1", "text": "the DUT shall answer"}]}]}]})) == 0
    capsys.readouterr()
    assert project.syr("reconcile", "2.1", out=out, backends=fake({})) == 1
    o = capsys.readouterr()
    assert re.search(r"unit 2\.1: the row .*DUT-IF-06 has no tree \(SYRA\.R125\)", o.err)
    assert not (project.calls / "reconcile" / "2.1" / "calls").exists()


def test_tc_122_request(project, tmp_path, capsys):
    out = ready(project, tmp_path)
    add_yaml(project, out, "syr/rulings.yaml", lambda d: d.update(rulings=[
        {"id": "R1", "gate": "items-2.1", "question": "Q1", "items": [IF01], "answer": "Measured at the pin.",
         "date": "2026-01-10", "applied": "recorded"},
        {"id": "R2", "gate": "items-4.1", "question": "Q1", "items": [PWR05], "answer": "Other unit's ruling.",
         "date": "2026-01-10", "applied": "recorded"}]))
    add_yaml(project, out, "syr/graph/issues.yaml", lambda d: d["issues"].append(
        {"id": "ISSA20", "iss": "ISS-20", "subtype": "gap", "mark": "ambiguous", "concerns": [IF01], "area": "io", "unit": "2.1"}))
    add_issue_row(project, out, "| ISS-20 | Is the answer time measured at the pin? | review | project authority | open | |")
    rows = fields_for(project.store(out), "2.1")
    reconcile(project, out, "2.1", {"rows": rows})
    req = request(project.calls, "reconcile/2.1", "reconcile-2.1")
    st = project.store(out)
    names = re.findall(r'<input name="([^"]+)">', req)
    assert names == ["codebook.md", "vocabularies.md", "live-rows.md", "product-tree.md", "areas.md", "section-map.md",
                     "packet.md", "trees.md", "unit-issues.md"]  # the fixed part, then the live rows, then the unit's
    assert "Section 2.1: area io." in part(req, "section-map.md")
    assert all(f"] {s}:" in part(req, "live-rows.md") for s in ("DUT-IF-03", "DUT-PWR-05", "DUT-GEN-08"))
    assert "[IFHOST] interface: Host link" in part(req, "product-tree.md")
    tr = part(req, "trees.md")
    for n in nodes(row(st, "DUT-IF-01")) + nodes(row(st, "DUT-IF-02")):
        assert f"[{n['id']}]" in tr
    assert 'when: "When the host link is enabled"' in tr
    assert 'reworded: "The DUT shall hold the settings of the serial ports after reset."' in tr
    assert "reading: When the host link is enabled the DUT shall answer each host request within 10 µs" in tr
    ui = part(req, "unit-issues.md")
    assert "ISS-20" in ui and "Measured at the pin." in ui
    assert "Other unit's ruling." not in ui and "ISS-14" not in ui


def test_tc_110_reconcile_dry_run_before_any_split(project, tmp_path):
    imported(project)
    out = tmp_path / "out"
    assert project.syr("reconcile", "--all", "--dry-run", out=out, backends=fake({})) == 0
    d = project.calls / "reconcile" / "2.1" / "dry-run"
    req = (d / "reconcile-2.1.request.md").read_text(encoding="utf-8")
    tr = part(req, "trees.md")
    assert "When the host link is enabled, the DUT shall answer each host request within 10 µs." in tr  # the cell
    s = json.loads((d / "sizes.json").read_text(encoding="utf-8"))["reconcile-2.1"]
    est = s["estimate"]["trees.md"]
    cells = sum(len(r["text"]) for r in (row(project.store(out), x) for x in ("DUT-IF-01", "DUT-IF-02", "DUT-IF-06")))
    assert est["value"] == round(len(tr) - cells + cells * 3.4)
    assert "estimate" in json.dumps(est) and "tree_factor" in json.dumps(est)
    assert s["output_tokens"]["value"] == 3000 and "estimate" in s["output_tokens"]
    assert not list((project.calls / "reconcile").rglob("usage.jsonl"))
    assert not (out / "syr").exists() or not list((out / "syr").rglob("*.yaml"))
    assert project.syr("reconcile", "2.1", "--dry-run", out=out, backends=fake({})) == 1  # not --all: SYRA.R125


# ------------------------------------------------------------------ writing a reply


def test_tc_124_one_finding_of_each_mark(project, tmp_path):
    out = ready(project, tmp_path)
    st = project.store(out)
    n_if01 = nodes(row(st, "DUT-IF-01"))
    marks = {"contradiction": "contradiction", "condition-added": "contradiction", "value-added": "contradiction",
             "packed": "gap", "ambiguous": "gap", "tbx": "gap", "assumption": "assumption"}
    fs = []
    for i, mark in enumerate(marks, 1):
        extra = {"reworded": "When the host link is enabled, the DUT shall answer each host request."} if mark == "packed" else {}
        fs.append(finding(f"f{i}", [IF01 if i % 2 else n_if01[0]["id"]], mark, "within 10 µs", **extra))
    st = reconcile(project, out, "2.1", {"findings": fs, "rows": fields_for(st, "2.1")})
    its = [i for i in issues(st) if i.get("unit") == "2.1"]
    assert [i["mark"] for i in its] == list(marks)
    assert [i["subtype"] for i in its] == list(marks.values())
    for i, f in zip(its, fs):
        assert i["concerns"] == f["concerns"] and i["area"] == "io"
        assert i["source"][0]["section"] == "2.1" and i["source"][0]["exact"] == "within 10 µs"
    packed = its[3]
    assert packed["reworded"] == fs[3]["reworded"]
    io = (out / "syr/graph/io.yaml").read_text(encoding="utf-8")
    assert fs[3]["reworded"] not in io
    md = (out / "syr/issues.md").read_text(encoding="utf-8")
    for i in its:
        assert re.search(rf"^\| {i['iss']} \| Question f\d\? \| call reconcile-2.1 \| project authority \| open \|", md, re.M)
    rec = unit_yaml(project, "reconcile", "2.1")
    assert [f["issue"] for f in rec["findings"]] == [i["iss"] for i in its]
    assert rec["findings"][0]["options"][0] == {"key": "a", "text": "Keep the row.", "effect": "close"}
    page = (out / "syr/review/items-2.1.md").read_text(encoding="utf-8")  # the gate's page, by `syr.review`
    assert all(f"Question f{k}?" in page for k in range(1, 8))


def test_tc_125_equal_findings(project, tmp_path):
    out = ready(project, tmp_path)
    st = project.store(out)
    child = nodes(row(st, "DUT-IF-02"))[1]["id"]
    # an answered finding, already an issue item: packed on a sentence child of DUT-IF-02, its quote Q
    add_yaml(project, out, "syr/graph/issues.yaml", lambda d: d["issues"].append(
        {"id": "ISSA21", "iss": "ISS-21", "subtype": "gap", "mark": "packed", "concerns": [child], "area": "io",
         "unit": "2.2", "source": [{"section": "3.2", "exact": "shall hold their settings after reset",
                                    "role": "requirement-table-row"}]}))
    add_issue_row(project, out, "| ISS-21 | Is the hold packed? | earlier findings | project authority | answered | Split it. |")
    top = nodes(row(st, "DUT-IF-02"))[0]["id"]
    fs = [finding("f1", [top], "packed", "hold their settings", ref="KZXC2K"),
          finding("f2", [top], "ambiguous", "hold their settings", ref="KZXC2K")]
    st = reconcile(project, out, "2.1", {"findings": fs, "rows": fields_for(st, "2.1")})
    i21 = next(i for i in issues(st) if i["iss"] == "ISS-21")
    assert i21["unit"] == "2.2, 2.1"  # no new issue: the unit added
    new = [i for i in issues(st) if i.get("unit") == "2.1"]
    assert [i["mark"] for i in new] == ["ambiguous"]  # the other mark: a new issue
    rec = unit_yaml(project, "reconcile", "2.1")
    assert rec["repeats"][0]["issue"] == "ISS-21" and rec["repeats"][0]["answered"] is True
    # the same finding from the two units of a row citing two sections: one issue with both units
    f3 = finding("f3", [IF02], "assumption", "provide two serial ports", ref="KZXC2K")
    assert project.syr("reconcile", "2.1", "--from", "reconcile", out=out, backends=fake({"reconcile-2.1": [
        {"findings": [f3], "rows": fields_for(st, "2.1")}]})) == 0
    st = reconcile(project, out, "2.2", {"findings": [f3], "rows": fields_for(project.store(out), "2.2")})
    a = [i for i in issues(st) if i.get("mark") == "assumption"]
    assert len(a) == 1 and a[0]["unit"] == "2.1, 2.2"


def test_tc_126_fields(project, tmp_path):
    out = ready(project, tmp_path)
    add_yaml(project, out, "syr/rulings.yaml", lambda d: d.update(rulings=[  # the ruling the rationale quotes
        {"id": "R1", "gate": "items-2.1", "question": "Q1", "items": [IF01], "answer": "Measured at the pin.",
         "date": "2026-01-10", "applied": "recorded"}]))
    st = project.store(out)
    n = nodes(row(st, "DUT-IF-01"))
    rows = fields_for(st, "2.1", **{
        IF01: {"type": "interface", "verification": "test", "uses": ["DRD9MQ"], "element": "IFHOST", "ext-ref": [{"doc": "STD-1", "section": "4"}],
               "note": "Measured at the pin.", "anchors": [{"ref": "RH5BF4", "exact": "when the host link is enabled"},
                                                           {"ref": "H8S9J5", "exact": "sets the link rate"}]},
        n[1]["id"]: {"type": "performance", "verification": "test", "rationale": "Measured at the pin."}})
    st = reconcile(project, out, "2.1", {"rows": rows})
    r = row(st, "DUT-IF-01")
    assert (r["type"], r["verification"], r["uses"], r["element"], r["ext-ref"], r["note"]) == (
        "interface", "test", ["DRD9MQ"], "IFHOST", [{"doc": "STD-1", "section": "4"}], "Measured at the pin.")
    assert nodes(r)[1]["rationale"] == "Measured at the pin." and nodes(r)[1]["type"] == "performance"
    assert [(a["section"], a["exact"], a["role"]) for a in r["source"][1:]] == [
        ("2.1", "when the host link is enabled", "text"), ("2.1", "sets the link rate", "text")]
    # tbx_issue on the TBD row (unit 4.1): the issue of the call's finding
    fs = [finding("f1", [PWR05], "tbx", "draw at most TBD mA", ref="7IALA6")]
    rows = fields_for(st, "4.1", **{PWR05: {"tbx_issue": "f1"}})
    st = reconcile(project, out, "4.1", {"findings": fs, "rows": rows})
    num = next(i["iss"] for i in issues(st) if i.get("unit") == "4.1")
    assert row(st, "DUT-PWR-05")["tbx"]["issue"] == num


def test_tc_117_area_of_a_row_citing_two_areas(project, tmp_path):
    out = ready(project, tmp_path)
    st = project.store(out)
    # DUT-IF-03 cites §2.2 (io) and §4.1 (power): the unit 2.2 sets its area
    st = reconcile(project, out, "2.2", {"rows": fields_for(st, "2.2", **{IF03: {"area": "power"}})})
    assert row(st, "DUT-IF-03")["sid"] == "DUT-IF-03"
    pw = yaml.safe_load((out / "syr/graph/power.yaml").read_text(encoding="utf-8"))
    io = yaml.safe_load((out / "syr/graph/io.yaml").read_text(encoding="utf-8"))
    assert [r["sid"] for r in pw["rows"]] == ["DUT-IF-03", "DUT-PWR-05"]  # moved, in source order
    assert "DUT-IF-03" not in [r["sid"] for r in io["rows"]]
    st = reconcile(project, out, "4.1", {"rows": fields_for(st, "4.1", **{IF03: {"area": "control"}})})
    assert row(st, "DUT-IF-03") in pw["rows"] or "DUT-IF-03" in [
        r["sid"] for r in yaml.safe_load((out / "syr/graph/power.yaml").read_text(encoding="utf-8"))["rows"]]
    q = unit_yaml(project, "reconcile", "4.1")["area_questions"][0]
    assert q["row"] == IF03 and [o["text"] for o in q["options"]] == ["area control", "keep"]
    assert q["recommendation"] == "b"


def test_tc_27_area_file_not_in_the_list(project, tmp_path, capsys):
    out = ready(project, tmp_path)
    before = {p: p.read_bytes() for p in (out / "syr").rglob("*") if p.is_file()}
    capsys.readouterr()
    rows = fields_for(project.store(out), "2.1", **{IF02: {"area": "nowhere"}})
    reconcile(project, out, "2.1", {"rows": rows}, rc=1)
    assert "syr/graph/nowhere.yaml" in capsys.readouterr().err
    assert {p: p.read_bytes() for p in (out / "syr").rglob("*") if p.is_file()} == before


# ------------------------------------------------------------------ SYRA.R127, SYRA.R133, SYRA.R173


def test_tc_123_earlier_issues_and_the_earlier_graph(project, tmp_path):
    out = ready(project, tmp_path)
    st = project.store(out)
    r31 = {"rows": fields_for(st, "3.1"), "earlier_issues": [{"iss": "ISS-4", "concerns": ["DUT-GEN-08"]}]}
    st = reconcile(project, out, "3.1", r31)
    req = request(project.calls, "reconcile/3.1", "reconcile-3.1")
    ei = part(req, "unit-issues.md").split("## Open issues of the earlier method's graph")[1]
    assert "ISS-4" in ei and "P_VMIN" in ei and "ISS-5" not in ei
    i4 = next(i for i in issues(st) if i["iss"] == "ISS-4")
    assert i4["concerns"] == [GEN08]
    md = (out / "syr/issues.md").read_text(encoding="utf-8")
    assert re.search(rf"^\| ISS-4 \|.*\[Concerns set to {GEN08} by call reconcile-3.1 \(SYRA.R133\)\.\]", md, re.M)
    assert st.exists("syr/graph/3.yaml")  # the chapter's unit 3.2 not yet run
    r32 = {"rows": fields_for(st, "3.2"), "earlier_issues": [{"iss": "ISS-5", "close": True, "reason": "Answered by the row."}]}
    st = reconcile(project, out, "3.2", r32)
    ei = unit_yaml(project, "reconcile", "3.2")["earlier_issues"][0]
    assert ei["iss"] == "ISS-5" and ei["action"] == "close"
    assert [o["text"] for o in ei["question"]["options"]] == ["close", "open"] and ei["question"]["recommendation"] == "a"
    assert not st.exists("syr/graph/3.yaml")  # the last unit of chapter 3: the earlier graph removed
    res = yaml.safe_load((out / "syr/stated/reserved.yaml").read_text(encoding="utf-8"))
    held = {x["id"] if isinstance(x, dict) else x for x in res.get("reserved") or res.get("ids") or []}
    assert {"92VNY4", "7M8857", "4TJN8D", "DVI3VR"} <= held


# ------------------------------------------------------------------ checks, corrective call, SYRA.R216


def test_tc_111_corrective_call(project, tmp_path):
    out = ready(project, tmp_path)
    st = project.store(out)
    rows = fields_for(st, "2.1")
    missing = rows.pop()  # a node without fields
    bad = finding("f1", [IF01], "ambiguous", "a quote not in the passage")
    seen = []

    def corr(call):
        seen.append(call)
        return {"findings": [], "rows": [missing, {**rows[0], "type": "performance"}]}

    reconcile(project, out, "2.1", {"findings": [bad], "rows": rows}, corr)
    assert len(seen) == 1
    msg = (project.calls / "reconcile/2.1/calls/reconcile-2.1-corrective.request.md").read_text(encoding="utf-8")
    assert "f1" in msg and missing["id"] in msg and "is not a part of RH5BF4" in msg
    assert "call.reconcile: " + RULES["call.reconcile"].replace("'", "''") in msg  # the rule, in the YAML of the input
    assert '<input name="packet.md">' in msg  # the inputs of the call
    st = project.store(out)
    assert row(st, "DUT-IF-01")["type"] == "functional"  # SYRA.R22: as before the correction
    its = issues(st)
    guard = [i for i in its if i["mark"] == "check" and i["concerns"] == [IF01]]
    assert guard
    kept = [i for i in its if i["mark"] == "ambiguous"]  # the finding kept, with no anchor for the bad quote
    assert len(kept) == 1 and not kept[0].get("source")
    chk = [i for i in its if i["mark"] == "check" and i["concerns"] == [kept[0]["id"]]]
    assert len(chk) == 1
    assert nodes(row(st, "DUT-IF-06"))[-1]["type"] == "functional"  # the merged reply's node fields
    rec = unit_yaml(project, "reconcile", "2.1")
    assert {c["check"] for c in rec["checks"]} == {"SYRA.R22", "call.reconcile"}
    # a check on these items then reports them held (SYRA.R217): the open issues hold the finding and the row
    from syr.issues import IssueBook
    idx = C.held_index(C.Context(st, IssueBook(st)))
    assert ("item", kept[0]["id"]) in idx and ("item", IF01) in idx
    f = C.hold([Finding("graph.quote", "made up", item=kept[0]["id"])], idx)[0]
    assert f.held_by and f.line().startswith("HELD graph.quote")


def test_tc_111_failure_on_no_item_of_the_reply(project, tmp_path):
    """A field outside the writer table at the top of the reply: a failure on no item, carried by the corrective call
    under the key `reply`; left after it, an issue item concerning the unit's rows."""
    out = ready(project, tmp_path)
    rows = fields_for(project.store(out), "2.1")
    bad = {"rows": rows, "summary": "Not a field of the reconcile call."}
    reconcile(project, out, "2.1", bad, bad)
    msg = (project.calls / "reconcile/2.1/calls/reconcile-2.1-corrective.request.md").read_text(encoding="utf-8")
    assert "key: reply" in msg and "'summary'" in msg
    chk = [i for i in issues(project.store(out)) if i["mark"] == "check"]
    assert [sorted(i["concerns"]) for i in chk] == [sorted([IF01, IF02, IF06])]


@pytest.mark.parametrize("on", ["row", "passage", "passage-no-row"])
def test_tc_111_failures_on_no_item(project, tmp_path, monkeypatch, on):
    """A failure left on no item of the reply, naming a row; one naming a passage; one in a unit with no live row."""
    out = ready(project, tmp_path)
    section, target = {"row": ("2.1", "row"), "passage": ("2.1", "H8S9J5"), "passage-no-row": ("4.2", "CMZBRA")}[on]

    def made_up(ctx):
        if on == "row":
            return [Finding("graph.number", "A made-up failure on the row", item=IF02)]
        return [Finding("graph.number", "A made-up failure on the passage", passage=target)]

    monkeypatch.setitem(C._REGISTRY, "graph.number", ("graph", made_up))
    st = project.store(out)
    rows = fields_for(st, section)
    assert project.syr("reconcile", section, out=out, backends=fake({f"reconcile-{section}": [{"rows": rows}],
                                                                     f"reconcile-{section}-corrective": [{"rows": []}]})) == 0
    st = project.store(out)
    md = (out / "syr/issues.md").read_text(encoding="utf-8")
    chk = [i for i in issues(st) if i["mark"] == "check"]
    if on == "row":
        assert [i["concerns"] for i in chk] == [[IF02]]
    elif on == "passage":
        assert [sorted(i["concerns"]) for i in chk] == [sorted([IF01, IF02, IF06])]
        assert "`passage H8S9J5`" in md
    else:
        assert chk == [] and "`passage CMZBRA`" in md


# ------------------------------------------------------------------ resume, order, the product tree, sections


def test_tc_109_resume_on_the_handler(project, tmp_path):
    out = ready(project, tmp_path)
    rows = fields_for(project.store(out), "2.1")
    rd = project.calls / "reconcile" / "2.1"
    project.edit_config(lambda c: c["bounds"]["call"].update(reconcile=50))
    assert project.syr("reconcile", "2.1", out=out, backends=fake({"reconcile-2.1": [{"rows": rows}]})) == 3
    assert (rd / "stop.md").is_file() and (rd / "summary.md").is_file()
    assert not (rd / "unit.yaml").exists()
    project.edit_config(lambda c: c["bounds"]["call"].update(reconcile=80000))
    assert project.syr("reconcile", "2.1", out=out, backends=Backends("fake", {})) == 0  # the logged reply: no call
    assert len((rd / "calls" / "usage.jsonl").read_text().splitlines()) == 1
    assert row(project.store(out), "DUT-IF-01")["type"] == "functional"
    assert project.syr("reconcile", "2.1", out=out, backends=Backends("fake", {})) == 0  # done, inputs unchanged
    add_yaml(project, out, "syr/rulings.yaml", lambda d: d.update(rulings=[
        {"id": "R1", "gate": "items-2.1", "question": "Q1", "items": [IF01], "answer": "At the pin.", "date": "2026-01-10",
         "applied": "recorded"}]))
    assert project.syr("reconcile", "2.1", out=out, backends=fake({"reconcile-2.1": [{"rows": rows}]})) == 0
    assert len((rd / "calls" / "usage.jsonl").read_text().splitlines()) == 2  # the changed input: the call again
    assert project.syr("reconcile", "2.1", "--from", "reconcile", out=out,
                       backends=fake({"reconcile-2.1": [{"rows": rows}]})) == 0
    day = rd / datetime.date.today().isoformat()
    assert (day / "calls" / "reconcile-2.1.request.md").is_file()
    assert len((rd / "calls" / "usage.jsonl").read_text().splitlines()) == 3


def test_tc_166_one_call_at_a_time_in_source_order(project, tmp_path):
    out = ready(project, tmp_path)
    log = []
    st0 = project.store(out)
    top2 = nodes(row(st0, "DUT-IF-02"))[0]["id"]

    def answer(call):
        log.append(("start", call.name))
        sec = call.name.split("-", 1)[1]
        st = project.store(out)
        rep = {"rows": fields_for(st, sec)}
        if sec == "2.1":
            rep["findings"] = [finding("f1", [top2], "ambiguous", "two serial ports", ref="KZXC2K")]
        log.append(("end", call.name))
        return rep

    names = ["2.1", "2.2", "4.1"]
    b = fake({f"reconcile-{s}": [answer] for s in names})
    assert project.syr("reconcile", *reversed(names), out=out, backends=b) == 0
    assert [n for e, n in log if e == "start"] == [f"reconcile-{s}" for s in names]  # source order
    assert all(log[i][0] == "start" and log[i + 1][0] == "end" for i in range(0, len(log), 2))  # no two overlap
    num = next(i["iss"] for i in issues(project.store(out)) if i.get("unit") == "2.1")
    assert num in part(request(project.calls, "reconcile/2.2", "reconcile-2.2"), "unit-issues.md")
    add_yaml(project, out, "syr/rulings.yaml", lambda d: d.update(rulings=[
        {"id": "R3", "gate": "items-2.1", "question": "Q1", "items": [IF02], "answer": "Two ports, both held.",
         "date": "2026-01-11", "applied": "recorded"}]))
    log.clear()
    assert project.syr("reconcile", *names, out=out, backends=fake({f"reconcile-{s}": [answer] for s in names})) == 0
    assert [n for e, n in log if e == "start"] == ["reconcile-2.1", "reconcile-2.2"]  # 4.1 holds no ruling: not run again
    for s in ("2.1", "2.2"):
        assert "Two ports, both held." in part(request(project.calls, f"reconcile/{s}", f"reconcile-{s}"), "unit-issues.md")


def test_tc_168_draft_element(project, tmp_path, capsys):
    out = ready(project, tmp_path)
    capsys.readouterr()
    reconcile(project, out, "2.1", {"rows": fields_for(project.store(out), "2.1")})
    assert "1 items of the product-tree file are not approved: not read for the calls (SYRA.R204)" in capsys.readouterr().out
    req = request(project.calls, "reconcile/2.1", "reconcile-2.1")
    assert "DRAFTE" not in req and "Port switch" not in req
    ids = yaml.safe_load((project.calls / "reconcile" / "2.1" / "keymap.yaml").read_text(encoding="utf-8")) \
        if (project.calls / "reconcile" / "2.1" / "keymap.yaml").exists() else {}
    assert "DRAFTE" not in set(map(str, ids.values()))


def test_tc_169_lettered_section_and_one_out_of_the_map(project, tmp_path):
    out = ready(project, tmp_path)
    add_yaml(project, out, "syr/graph/control.yaml", lambda d: d["rows"][0].update(source_cell="§9.9a"))
    m = Project(project.store(out))
    units = m.units()
    _, r6 = m.find_row(IF06)
    assert m.cited(r6) == ["2.1"] and IF06 in m.unit("2.1").row_ids()  # its units those of §2.1
    assert "row DUT-IF-06 cites section 2.1a, which the section map lacks: taken as section 2.1 (SYRA.R205)" in m.infos
    assert all(DBG04 not in u.row_ids() for u in units)  # no unit takes it
    assert "row DUT-DBG-04 cites section 9.9a, which is no section of the map: no unit holds it by that citation" in m.infos
