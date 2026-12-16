"""Checks of the graph files, the issues list and rulings, and the passage index (specification §3.3), on the graph
files the import writes from the made-up project, each test seeding its bad input.

Test cases: TC-3, TC-6, TC-8 (with SYRA.R63), TC-10, TC-91, TC-92, TC-93, TC-94, TC-95, TC-96 (the check's part; the
review page is I2d's), TC-97, TC-98, TC-99, TC-100, TC-101 (the graph part, with SYRA.R70; the areas part is in
`test_checks_areas.py`), TC-164, TC-168 (`graph.id`, `graph.tree-ref`); and `syr check graph` on the files the import
wrote (every check OK, exit 0)."""
import pytest

from support_i2b import add_issue_row, edit, fails, import_project, lines, row, rows_by_sid, run_checks
from syr.common import dump_yaml

IO, NONE, POWER, PARAMS, ISSUES = ("syr/graph/io.yaml", "syr/graph/none.yaml", "syr/graph/power.yaml",
                                   "syr/graph/parameters.yaml", "syr/graph/issues.yaml")


@pytest.fixture
def pj(project, monkeypatch):
    return import_project(project, monkeypatch)


def ids(pj):
    return {s: r["id"] for s, (_, r) in rows_by_sid(pj).items()}


def cell_anchor(exact, section="3.2", role="requirement-table-row"):
    return [{"section": section, "exact": exact, "role": role}]


def test_check_graph_on_the_import_passes(pj, capsys):
    """`syr check graph` on the files the import wrote: every check OK, the information checks INFO, exit 0."""
    capsys.readouterr()
    assert pj.syr("check", "graph") == 0
    out = capsys.readouterr().out
    for c in ("graph.schema", "graph.vocabulary", "graph.link-kind", "graph.direction", "graph.dangling", "graph.cycle",
              "graph.quote", "graph.import", "graph.verbatim", "graph.condition", "graph.number", "graph.rationale",
              "graph.tree-ref", "graph.id", "issues.number", "passages.schema"):
        assert f"OK {c}" in out, c
    assert "FAIL" not in out and "HELD" not in out
    assert "INFO graph.tbx: 1 items" in out and "INFO graph.ears: stated:" in out


def test_tc_3_vocabulary(pj):
    """TC-3 (`graph.vocabulary`, SYRA.R8): status `candidate`; type `design constraint`; an area not in the functional-area
    file: one failure each."""
    edit(pj, IO, lambda g: row(g, "DUT-IF-01").__setitem__("status", "candidate"))
    edit(pj, IO, lambda g: row(g, "DUT-IF-02").__setitem__("type", "design constraint"))
    edit(pj, ISSUES, lambda g: g["issues"][0].__setitem__("area", "radio"))
    f, _ = run_checks(pj, "graph", ["graph.vocabulary"])
    got = fails(f)
    i = ids(pj)
    assert len(got) == 3
    assert any(i["DUT-IF-01"] in x and "'candidate'" in x for x in got)
    assert any(i["DUT-IF-02"] in x and "'design constraint'" in x for x in got)
    assert any("'radio' is not an area" in x for x in got)


def test_tc_6_dangling(pj):
    """TC-6 (`graph.dangling`): a `uses` target that is no item of the graph files fails."""
    edit(pj, IO, lambda g: row(g, "DUT-IF-01").__setitem__("uses", ["NOSUCH"]))
    f, _ = run_checks(pj, "graph", ["graph.dangling"])
    assert fails(f) == [f"FAIL graph.dangling: {ids(pj)['DUT-IF-01']} uses NOSUCH: no item of the graph files"]


def test_tc_8_quote(pj):
    """TC-8 (`graph.quote`, SYRA.R63): a quote with one character changed; a quote present only in another section: one
    failure each. Anchors of version 1 under the configured version 2, in which one quote changed and one vanished:
    the two items listed."""
    def seed(g):
        row(g, "DUT-IF-01")["source"][0]["exact"] = row(g, "DUT-IF-01")["text"].replace("10 µs", "11 µs")
        row(g, "DUT-IF-02")["source"].append({"section": "2.1", "exact": "Each serial port runs at P_BAUD.", "role": "text"})
    edit(pj, IO, seed)
    f, _ = run_checks(pj, "graph", ["graph.quote"])
    i = ids(pj)
    got = fails(f)
    assert len(got) == 2
    assert any(x.startswith(f"FAIL graph.quote: {i['DUT-IF-01']}: ") and "not in a record of section 3.2 of version 2" in x
               for x in got)
    assert any(x.startswith(f"FAIL graph.quote: {i['DUT-IF-02']}: 'Each serial port") for x in got)


def test_tc_8_new_source_version(pj):
    """TC-8, SYRA.R63: anchors of version 1 (the header's) under the configured version 2: the quote that changed and the
    one that vanished listed; a quote found again not listed."""
    def seed(g):
        g["header"]["source"]["version"] = "1"
        row(g, "DUT-IF-02")["source"].append({"section": "2.2", "exact": "The ports are disabled while the supply voltage is low.",
                                              "role": "text"})
        row(g, "DUT-IF-03")["source"].append({"section": "4.1", "exact": "The supply is monitored.", "role": "text"})
    edit(pj, IO, seed)
    f, _ = run_checks(pj, "graph", ["graph.quote"])
    i = ids(pj)
    assert sorted(fails(f)) == sorted([
        f"FAIL graph.quote: {i['DUT-IF-02']}: quote of version 1 changed in version 2 (section 2.2): "
        "'The ports are disabled while the supply voltage is low.'",
        f"FAIL graph.quote: {i['DUT-IF-03']}: quote of version 1 vanished in version 2 (section 4.1): 'The supply is monitored.'"])


def test_tc_10_tc_168_tree_ref_and_id(pj):
    """TC-10 (`graph.tree-ref`): an `element` not in the product tree fails. TC-168 (SYRA.R204): an `element` naming the
    draft element fails `graph.tree-ref`; a graph identifier equal to the draft element's fails `graph.id`."""
    def seed(g):
        row(g, "DUT-IF-01").update({"type": "interface", "element": "NOSUCH"})
        row(g, "DUT-IF-02").update({"type": "interface", "element": "DRAFTE"})
        row(g, "DUT-IF-06").update({"type": "interface", "element": "IFHOST"})
        row(g, "DUT-IF-03")["id"] = "DRAFTE"
    edit(pj, IO, seed)
    f, _ = run_checks(pj, "graph", ["graph.tree-ref", "graph.id"])
    i = ids(pj)
    assert sorted(fails(f, "graph.tree-ref")) == sorted([
        f"FAIL graph.tree-ref: {i['DUT-IF-01']} element 'NOSUCH' is not an identifier of an approved item of the product-tree file",
        f"FAIL graph.tree-ref: {i['DUT-IF-02']} element 'DRAFTE' is not an identifier of an approved item of the product-tree file"])
    assert fails(f, "graph.id") == ["FAIL graph.id: identifier DRAFTE held 2 times: syr/graph/io.yaml, syr/tree/product-tree.yaml"]


def test_tc_91_schema(pj):
    """TC-91 (`graph.schema`, SYRA.R103, SYRA.R191): one `FAIL graph.schema` per seed."""
    i = ids(pj)
    anc = cell_anchor("The DUT shall provide two serial ports")

    def io(g):
        g["proposals"] = [{"text": "The DUT shall report errors.", "source": cell_anchor("The DUT has a host link and two serial ports.",
                                                                                          "2", "text"), "unit": "2"},  # no id
                          {"id": "PRPNOU", "text": "The DUT shall report errors.",
                           "source": cell_anchor("The DUT has a host link and two serial ports.", "2", "text")}]  # no unit
        row(g, "DUT-IF-01").pop("sid")  # a stated requirement without sid
        r2 = row(g, "DUT-IF-02")
        r2["subrequirements"] = [{"id": "CHILA2"},  # a child without text and when
                      {"id": "CHILB2", "text": "The DUT shall provide two serial ports", "source": anc,
                       "reworded": "The DUT shall provide two serial ports."}]  # reworded without reason
        r2["reworded_subrequirements"] = [{"id": "RWDCA2", "text": "The DUT shall hold the settings.", "source": anc}]  # no issue
        row(g, "DUT-IF-03").update({"type": "functional", "element": "IFHOST"})  # element on a functional requirement
        row(g, "DUT-IF-06")["source"][0]["version"] = "2"  # the source version repeated on an item
    edit(pj, IO, io)
    edit(pj, PARAMS, lambda g: (g["parameters"][0].pop("value"), g["parameters"][1].__setitem__("type", "functional")))
    edit(pj, ISSUES, lambda g: g["issues"][0].pop("mark"))
    f, _ = run_checks(pj, "graph", ["graph.schema"])
    got = fails(f)
    p = {x["name"]: x["id"] for x in pj.yaml(PARAMS)["parameters"]}
    iss0 = pj.yaml(ISSUES)["issues"][0]["id"]
    expect = {
        "proposals.0:": "'id'", "PRPNOU": "unit", "rows.0 (": "'sid'", "CHILA2": "text", "CHILB2": "reason",
        "RWDCA2": "issue", i["DUT-IF-03"]: "element", i["DUT-IF-06"]: "version", p["P_VMIN"]: "value",
        p["P_BAUD"]: "type", iss0: "mark"}
    assert len(got) == len(expect), "\n".join(got)
    for key, word in expect.items():
        hit = [x for x in got if key in x and (word is None or word in x)]
        assert len(hit) == 1, (key, got)


def test_graph_schema_status_repeated(pj):
    """`graph.schema`: a status on an item equal to the one it inherits repeats a header field (method §4.2, SYRA-19)."""
    edit(pj, IO, lambda g: row(g, "DUT-IF-01").__setitem__("status", "draft"))
    f, _ = run_checks(pj, "graph", ["graph.schema"])
    assert fails(f) == [f"FAIL graph.schema: syr/graph/io.yaml: {ids(pj)['DUT-IF-01']} status 'draft' repeats the status it inherits"]


def test_tc_92_link_kind_and_direction(pj):
    """TC-92: `uses` from a requirement to an issue fails `graph.link-kind`; `concerns` from a requirement to an issue
    fails `graph.direction` only (of the two link checks; the schema has no `concerns` on a requirement, so
    `graph.schema` fails it too)."""
    iss = pj.yaml(ISSUES)["issues"][0]["id"]
    edit(pj, IO, lambda g: (row(g, "DUT-IF-01").__setitem__("uses", [iss]), row(g, "DUT-IF-02").__setitem__("concerns", [iss])))
    f, _ = run_checks(pj, "graph", ["graph.link-kind", "graph.direction"])
    i = ids(pj)
    assert fails(f, "graph.link-kind") == [
        f"FAIL graph.link-kind: {i['DUT-IF-01']} (stated requirement) uses {iss} (issue item): uses does not run between these kinds"]
    assert fails(f, "graph.direction") == [
        f"FAIL graph.direction: {i['DUT-IF-02']} (stated requirement) concerns {iss} (issue item): reversed"]


def test_tc_93_cycle(pj):
    """TC-93 (`graph.cycle`): two items that replace each other."""
    i = ids(pj)
    edit(pj, IO, lambda g: (row(g, "DUT-IF-01").__setitem__("replaces", [i["DUT-IF-02"]]),
                            row(g, "DUT-IF-02").__setitem__("replaces", [i["DUT-IF-01"]])))
    f, _ = run_checks(pj, "graph", ["graph.cycle"])
    assert len(fails(f)) == 1 and i["DUT-IF-01"] in fails(f)[0] and i["DUT-IF-02"] in fails(f)[0]


def test_tc_94_import(pj):
    """TC-94 (`graph.import`): a stated `text` with one character changed; a `value` changed; a live row of the source
    missing; the withdrawn row with status `draft`: one failure each."""
    i = ids(pj)
    edit(pj, IO, lambda g: (row(g, "DUT-IF-01").__setitem__("text", row(g, "DUT-IF-01")["text"].replace("10", "12")),
                            row(g, "DUT-IF-02").__setitem__("value", "3"),
                            row(g, "DUT-IF-07").pop("status")))
    edit(pj, "syr/graph/control.yaml", lambda g: g.__setitem__("rows", [r for r in g["rows"] if r["sid"] != "DUT-DBG-04"]))
    f, _ = run_checks(pj, "graph", ["graph.import"])
    got = fails(f)
    assert len(got) == 4, got
    assert any(i["DUT-IF-01"] in x and "stated text changed since the import" in x for x in got)
    assert any(i["DUT-IF-02"] in x and "value '3' is not its cell '2'" in x for x in got)
    assert any("live row DUT-DBG-04 of section 3.2 not imported" in x for x in got)
    assert any(i["DUT-IF-07"] in x and "not rejected" in x for x in got)


def test_tc_95_verbatim(pj):
    """TC-95 (`graph.verbatim`): a `when` not in its cell; a `text` with one character changed fail; a `text` that is a part
    of the cell passes."""
    anc = cell_anchor("the DUT shall answer each host request within 10 µs")
    edit(pj, IO, lambda g: row(g, "DUT-IF-01").__setitem__("subrequirements", [
        {"id": "NODEA2", "when": "When the host link is disabled", "text": "the DUT shall answer each host request within 10 µs",
         "source": anc},
        {"id": "NODEB2", "text": "the DUT shall answer each host request within 11 µs", "source": anc},
        {"id": "NODEC2", "text": "the DUT shall answer each host request", "source": anc}]))
    f, _ = run_checks(pj, "graph", ["graph.verbatim"])
    got = fails(f)
    assert len(got) == 2
    assert got[0].startswith("FAIL graph.verbatim: NODEA2 when 'When the host link is disabled'")
    assert got[1].startswith("FAIL graph.verbatim: NODEB2 text")


def test_tc_96_condition_and_number(pj):
    """TC-96 (`graph.condition`, `graph.number`): a `reworded` text quoting a sentence that opens with "When" and lacks
    it; a proposal with a number its quoted sentence and row lack; a reworded child with an identifier they lack;
    three failures; a proposal that lacks a number of its quoted sentence: `INFO`, on the proposal (the review page
    shows it beside the proposal: I2d's)."""
    cell = "When the host link is enabled, the DUT shall answer each host request within 10 µs."
    text = "the DUT shall answer each host request within 10 µs"
    para = cell_anchor("The DUT shall answer each host request within 10 µs when the host link is enabled.", "2.1", "text")

    def seed(g):
        row(g, "DUT-IF-01")["subrequirements"] = [{"id": "NODEA2", "when": "When the host link is enabled", "text": text,
                                        "source": cell_anchor(text), "reworded": "The DUT shall answer each host request within 10 µs.",
                                        "reason": "the condition is the parent's"}]
        row(g, "DUT-IF-03")["reworded_subrequirements"] = [{
            "id": "RWDAA2", "issue": "ISS-7",
            "text": "While the supply is below P_VMIN, the DUT shall keep the serial ports disabled for P_VMAX.",
            "source": cell_anchor("While the supply is below P_VMIN, the DUT shall keep the serial ports disabled.")}]
        g["proposals"] = [
            {"id": "PRPAA2", "text": "When the host link is enabled, the DUT shall answer each host request within 10 µs or 20 µs.",
             "source": para, "unit": "2.1"},
            {"id": "PRPAB2", "text": "When the host link is enabled, the DUT shall answer each host request.", "source": para,
             "unit": "2.1"}]
    edit(pj, IO, seed)
    f, _ = run_checks(pj, "graph", ["graph.condition", "graph.number"])
    got = fails(f)
    assert len(got) == 3, got
    assert got[0].startswith("FAIL graph.condition: NODEA2 reworded lacks the condition clause 'When the host link is enabled'")
    assert "FAIL graph.number: RWDAA2 text holds P_VMAX, which neither the quoted sentence nor its row or table line holds" in got
    assert "FAIL graph.number: PRPAA2 text holds 20, which neither the quoted sentence nor its row or table line holds" in got
    info = lines(f, "graph.number", "INFO")
    assert info == ["INFO graph.number: PRPAB2 text lacks 10 of the quoted sentence"]
    assert [x.item for x in f if x.info] == ["PRPAB2"]


def test_tc_97_rationale(pj):
    """TC-97 (`graph.rationale`): a `rationale` that is not a part of any ruling's answer fails; one that is passes."""
    pj.write_yaml("syr/rulings.yaml", {"rulings": [{"id": "R1", "gate": "items-2.1", "question": "Q1", "items": [],
                                                    "answer": "The response time is measured at the pin of the DUT.",
                                                    "date": "2026-12-14", "applied": "recorded"}]})
    text = "the DUT shall answer each host request within 10 µs"
    edit(pj, IO, lambda g: row(g, "DUT-IF-01").__setitem__("subrequirements", [
        {"id": "NODEA2", "text": text, "source": cell_anchor(text), "rationale": "measured at the pin"},
        {"id": "NODEB2", "text": text, "source": cell_anchor(text), "rationale": "measured at the connector"}]))
    f, _ = run_checks(pj, "graph", ["graph.rationale"])
    assert fails(f) == ["FAIL graph.rationale: NODEB2 rationale 'measured at the connector' is not a part of the answer of a ruling"]


def test_tc_98_id(pj):
    """TC-98 (`graph.id`): an identifier in a graph file and in `reserved.yaml`; an identifier of a graph file that a
    `namespace` file holds only on the base branch; an identifier of a graph file that the product-tree file holds:
    one failure each. A file the run changed on its branch is not read twice (the merge base)."""
    res = pj.yaml("syr/stated/reserved.yaml")["reserved"][0]["id"]
    pj.commit_all("checks")
    pj.git("checkout", "-q", "main")
    arch = pj.yaml("syr/graph/architecture.yaml")
    arch["nodes"].append({"id": "BASEA2", "name": "added on the base branch"})
    pj.write_yaml("syr/graph/architecture.yaml", arch)
    pj.commit_all("base only")
    pj.git("checkout", "-q", "run")
    edit(pj, IO, lambda g: (row(g, "DUT-IF-01").__setitem__("id", res), row(g, "DUT-IF-02").__setitem__("id", "BASEA2"),
                            row(g, "DUT-IF-03").__setitem__("id", "DEVCTL")))
    f, _ = run_checks(pj, "graph", ["graph.id"])
    assert sorted(fails(f)) == sorted([
        f"FAIL graph.id: identifier {res} held 2 times: syr/graph/io.yaml, syr/stated/reserved.yaml",
        "FAIL graph.id: identifier BASEA2 held 2 times: syr/graph/io.yaml, main:syr/graph/architecture.yaml",
        "FAIL graph.id: identifier DEVCTL held 2 times: syr/graph/io.yaml, syr/tree/product-tree.yaml"])


def test_tc_99_information(project, monkeypatch, capsys):
    """TC-99 (`graph.tbx`, `graph.ears`): two rows with TBD, three proposals opening with "While": `INFO` counts 2 and
    "While 3" per basis; exit 0."""
    from test_import import add_row
    add_row(project, "<tr><td>DUT-PWR-10</td><td>The DUT shall start within TBD ms of power-up.</td><td>TBD</td>"
                     "<td>Power-up</td><td>§4.1</td><td>Live</td></tr>")
    import_project(project, monkeypatch)
    q = cell_anchor("The ports are disabled while the supply is low.", "2.2", "text")
    edit(project, IO, lambda g: g.__setitem__("proposals", [
        {"id": f"PRPAA{k}", "text": f"While the supply is low, the DUT shall keep the {w} port disabled.", "source": q, "unit": "2.2"}
        for k, w in ((2, "first"), (3, "second"), (4, "host"))]))
    capsys.readouterr()
    assert project.syr("check", "graph") == 0
    out = capsys.readouterr().out
    assert "INFO graph.tbx: 2 items with a TBD or TBR marker" in out
    assert "INFO graph.ears: proposed: items 3, While 3, When 0, Where 0, If 0" in out
    assert "INFO graph.ears: stated: items 9, While 1, When 1, Where 0, If 0" in out


def test_tc_100_passages_schema(pj):
    """TC-100 (`passages.schema`, SYRA.R191): an identifier twice; a record without `section`: one failure each."""
    def seed(d):
        d["passages"][1]["id"] = d["passages"][0]["id"]
        d["passages"][5].pop("section")
    d = edit(pj, "syr/stated/passages.yaml", seed)
    f, _ = run_checks(pj, "passages")
    got = fails(f)
    assert len(got) == 2
    assert got[0].startswith("FAIL passages.schema: passages.5.section: 'section' is a required property")
    assert got[1] == f"FAIL passages.schema: identifier {d['passages'][0]['id']} given 2 times"


def test_tc_101_held(pj):
    """TC-101, the graph part (SYRA.R217, SYRA.R70): a `graph.verbatim` failure on a node concerned by an issue whose
    number is `open`: HELD, not counted; the same number `closed`: fails; a number `open` in the earlier issues file and
    `closed` in the file new issues go to: fails; a failure on a passage that the row of an open issue names as
    `passage <id>`: HELD."""
    anc = cell_anchor("the DUT shall answer each host request within 10 µs")
    edit(pj, IO, lambda g: row(g, "DUT-IF-01").__setitem__("subrequirements", [
        {"id": "NODEA2", "text": "the DUT shall answer each host request within 11 µs", "source": anc},
        {"id": "NODEB2", "text": "the DUT shall answer each host request within 12 µs", "source": anc}]))
    edit(pj, ISSUES, lambda g: g["issues"].extend([
        {"id": "ISSAA2", "iss": "ISS-30", "subtype": "gap", "mark": "check", "concerns": ["NODEA2"]},
        {"id": "ISSAB2", "iss": "ISS-4", "subtype": "gap", "mark": "check", "concerns": ["NODEB2"]}]))
    add_issue_row(pj, "ISS-30", "Is node A verbatim?")
    add_issue_row(pj, "ISS-4", "Is the minimum supply measured at the pin?", status="closed")  # open in the earlier file
    edit(pj, "syr/graph/control.yaml", lambda g: g.__setitem__("rows", []))  # DUT-DBG-04 not imported: a failure on its passage
    pid = next(p["id"] for p in pj.yaml("syr/stated/passages.yaml")["passages"] if p["text"].startswith("DUT-DBG-04 |"))
    add_issue_row(pj, "ISS-31", f"Is row DUT-DBG-04 wanted (`passage {pid}`)?")

    f, rep = run_checks(pj, "graph", ["graph.verbatim", "graph.import"])
    assert lines(f, "graph.verbatim", "HELD") == [
        "HELD graph.verbatim: NODEA2 text 'the DUT shall answer each host request within 11 µs' is not a part of the requirement "
        "cell of DUT-IF-01 (ISS-30)"]
    assert len(fails(f, "graph.verbatim")) == 1 and "NODEB2" in fails(f, "graph.verbatim")[0]  # SYRA.R70: closed in the new file
    assert lines(f, "graph.import", "HELD") == ["HELD graph.import: live row DUT-DBG-04 of section 3.2 not imported (ISS-31)"]
    assert "FAIL graph.import" not in rep

    pj.write("syr/issues.md", pj.read("syr/issues.md").replace("| ISS-30 | Is node A verbatim? | test | project authority | open |",
                                                               "| ISS-30 | Is node A verbatim? | test | project authority | closed |"))
    f, _ = run_checks(pj, "graph", ["graph.verbatim"])
    assert len(fails(f)) == 2 and not lines(f, kind="HELD")


def test_tc_164_issues_number(pj):
    """TC-164 (`issues.number`): an issue number twice in the file new issues go to; two issue items with one `iss`; a
    ruling identifier twice in `rulings.yaml`: one failure each."""
    add_issue_row(pj, "ISS-7", "A second row of ISS-7")
    edit(pj, ISSUES, lambda g: g["issues"][1].__setitem__("iss", g["issues"][0]["iss"]))
    r = {"gate": "items-2.1", "question": "Q1", "items": [], "answer": "a", "date": "2026-12-14", "applied": "recorded"}
    pj.write("syr/rulings.yaml", dump_yaml({"rulings": [dict(r, id="R1"), dict(r, id="R1")]}))
    f, _ = run_checks(pj, "issues")
    got = fails(f)
    assert len(got) == 3
    assert "FAIL issues.number: ISS-7 given 2 times in syr/issues.md" in got
    assert any("on 2 issue items" in x for x in got)
    assert "FAIL issues.number: ruling R1 given 2 times in syr/rulings.yaml" in got


def test_check_graph_failure_exit_2_writes_nothing(pj, capsys):
    """`syr check graph` with a failure no open issue holds: exit 2, the failure in the report; the command writes no
    file. `syr check tree` without its file: refused, exit 1."""
    edit(pj, IO, lambda g: row(g, "DUT-IF-01").__setitem__("status", "candidate"))
    pj.commit_all("seeded")
    capsys.readouterr()
    assert pj.syr("check", "graph") == 2
    assert "FAIL graph.vocabulary:" in capsys.readouterr().out
    assert pj.git("status", "--porcelain", "--untracked-files=all").strip() == ""
    assert pj.syr("check", "tree") == 1
