"""`syr import` (specification §3.2.2) and the passage extraction (§3.2.1, SYRA.R62), on the made-up project.

Test cases: TC-70 (SYRA.R62), TC-112 (SYRA.R107, SYRA.R108), TC-113 (SYRA.R109 to SYRA.R111, SYRA.R116), TC-114
(SYRA.R193, SYRA.R113), TC-115 (the part of SYRA.R114; SYRA.R170 is §3.9's, I2d's), TC-117 (the part of SYRA.R211;
SYRA.R131 is the reconcile call's, I2c's), TC-169 (the import's part of SYRA.R205 and SYRA.R211; the units are the
reconcile's), TC-165 (the wiring of `--reserve-history`, and `graph.id` passing after it); the dry run of the import
(SYRA.R31); a project run of the import (one commit, SYRA.R213); a second import (readings of the report of I2b).

The function of §3.9 that the import calls is I2d's (`syr.earlier`); these tests put a stand-in for its SYRA.R170 in
its place (`support_i2b.stand_in_earlier`), or none."""
import json

import pytest
import yaml

from support_i2b import no_earlier, rows_by_sid, run_checks, stand_in_earlier
from syr.common import sha256_bytes
from syr.passages import parse_html

SRC = "sources/spec.html"


def set_source(project, html):
    """Write the source and its SHA-256 in the configuration (SYRA.R6) and in the product tree's document."""
    project.write(SRC, html)
    sha = sha256_bytes(html.encode("utf-8"))
    project.edit_config(lambda c: c["source"].__setitem__("sha256", sha))
    t = project.yaml("syr/tree/product-tree.yaml")
    t["documents"]["spec"]["sha256"] = sha
    project.write_yaml("syr/tree/product-tree.yaml", t)


def add_row(project, row_html):
    html = project.read(SRC).replace("</table>\n<h2>3.3 Open issues</h2>", row_html + "\n</table>\n<h2>3.3 Open issues</h2>")
    set_source(project, html)


def summary(project):
    return (project.calls / "import" / "summary.md").read_text(encoding="utf-8")


@pytest.fixture
def imported(project, monkeypatch, capsys):
    """The project after `syr import` in a project run (branch `run`), with the stand-in of §3.9."""
    stand_in_earlier(monkeypatch)
    code = project.syr("import")
    out = capsys.readouterr().out
    assert code == 0, out
    project.out_text = out
    return project


# ------------------------------------------------------------------------------------------------ SYRA.R62

def test_tc_70_unclosed_element_refused(project, monkeypatch, capsys):
    """TC-70 (SYRA.R62): a source whose chapter 2 holds an unclosed paragraph element: exit 1 before any call or write,
    the element named."""
    no_earlier(monkeypatch)
    set_source(project, project.read(SRC).replace("<p>Each serial port runs at P_BAUD.</p>", "<p>Each serial port runs at P_BAUD."))
    before = project.read("syr/stated/passages.yaml")
    assert project.syr("import") == 1
    err = capsys.readouterr().err
    assert "SYRA.R62" in err and "<p> of line" in err
    assert project.read("syr/stated/passages.yaml") == before
    assert not project.path("syr/graph/io.yaml").exists()
    assert not (project.calls / "import").exists()
    with pytest.raises(Exception, match="SYRA.R62"):
        parse_html(project.read(SRC).encode("utf-8"))


# ------------------------------------------------------------------------------------------------ passage index

def test_tc_112_passage_index_adopted(imported):
    """TC-112 (SYRA.R107, SYRA.R108): one record per passage; each unchanged passage keeps its identifier, the two
    equal passages in document order; the edited and the added passage get new identifiers; the summary lists the
    edited, added and removed records."""
    old = yaml.safe_load(imported.git("show", "main:syr/stated/passages.yaml"))["passages"]
    new = imported.yaml("syr/stated/passages.yaml")
    ps = parse_html(imported.read(SRC).encode("utf-8"))
    recs = new["passages"]
    assert new["source"] == {"version": "2", "sha256": imported.config["source"]["sha256"]}
    assert [(r["n"], r["section"], r["block"], r["text"]) for r in recs] == [(p["n"], p["section"], p["tag"], p["text"]) for p in ps]
    assert all(r["anchor"] == {"prefix": "", "exact": r["text"]} for r in recs)
    old_by = {}
    for r in old:
        old_by.setdefault((r["section"], r["text"]), []).append(r["id"])
    edited = "The ports are disabled while the supply is low."
    added = "The DUT should draw little current."
    for r in recs:
        if r["text"] in (edited, added):
            assert r["id"] not in {o["id"] for o in old}
        else:
            assert r["id"] == old_by[(r["section"], r["text"])][0] or r["text"] == "The value is reserved."
    eq_old = old_by[("4.2", "The value is reserved.")]
    assert [r["id"] for r in recs if r["text"] == "The value is reserved."] == eq_old and len(eq_old) == 2
    assert len({r["id"] for r in recs}) == len(recs)
    s = summary(imported)
    assert f"'{edited}'" in s and f"'{added}'" in s  # the edited and the added passage
    assert "'The ports are disabled while the supply voltage is low.'" in s  # the edited record of the old index
    assert "'The supply is monitored.'" in s  # the removed record


# ------------------------------------------------------------------------------------------------ rows, parameters

def test_tc_113_rows_parameters_headers(imported):
    """TC-113 (SYRA.R109, SYRA.R110, SYRA.R111, SYRA.R116)."""
    rows = rows_by_sid(imported)
    live = ["DUT-IF-01", "DUT-IF-02", "DUT-IF-03", "DUT-DBG-04", "DUT-PWR-05", "DUT-IF-06", "DUT-GEN-08"]
    assert set(rows) == set(live) | {"DUT-IF-07"}
    _, r1 = rows["DUT-IF-01"]
    assert r1["text"] == "When the host link is enabled, the DUT shall answer each host request within 10 µs."
    assert (r1["value"], r1["apply"], r1["source_cell"]) == ("10 µs", "Immediate", "§2.1")
    assert r1["source"] == [{"section": "3.2", "exact": r1["text"], "prefix": "DUT-IF-01 | ",
                             "suffix": " | 10 µs | Immediate | §2.1 | ", "role": "requirement-table-row"}]
    assert rows["DUT-IF-02"][1]["source_cell"] == "§2.1, §2.2; OI-3"
    assert rows["DUT-PWR-05"][1]["tbx"] == {"markers": ["TBD"]}
    assert all("tbx" not in r for s, (_, r) in rows.items() if s != "DUT-PWR-05")
    for s in live:
        assert "status" not in rows[s][1] and "note" not in rows[s][1]
    wd = rows["DUT-IF-07"][1]
    assert wd["status"] == "rejected" and wd["text"] == "The DUT shall support a third serial port."
    assert "agent" in wd["note"].lower() and '"Withdrawn in version 2"' in wd["note"]

    params = imported.yaml("syr/graph/parameters.yaml")["parameters"]
    assert [p["name"] for p in params] == ["P_VMIN", "P_BAUD", "P_CLKDIV"]
    baud = params[1]
    assert {k: baud[k] for k in ("value", "unit", "resolution", "apply", "notes", "source_cell")} == {
        "value": "9600 (variant A); 115200 (variant B)", "unit": "Bd", "resolution": "—", "apply": "Reset",
        "notes": "Two variants", "source_cell": "§2.2"}
    assert params[2]["unit"] == "—" and params[2]["notes"] == "—"
    assert baud["source"][0]["role"] == "parameters-index-row" and baud["source"][0]["exact"] == "P_BAUD"

    cfg = imported.config
    for rel in [*cfg["graph"]["areas"].values(), cfg["graph"]["parameters"], cfg["graph"]["issues"]]:
        text = imported.read(rel)
        g = yaml.safe_load(text)
        assert g["header"]["status"] == "draft" and g["header"]["level"] == "system"
        assert g["header"]["source"] == {"version": "2", "sha256": cfg["source"]["sha256"]}
        assert text.count("sha256:") == 1 and text.count("version:") == 1, rel
    assert yaml.safe_load(imported.read("syr/graph/io.yaml"))["header"]["area"] == {"id": "io", "name": "Host and serial interfaces"}
    assert yaml.safe_load(imported.read("syr/graph/none.yaml"))["header"]["area"]["id"] == "none"


def test_tc_114_open_issues_and_stub(imported):
    """TC-114 (SYRA.R193, SYRA.R113): an issue item for each open row naming a row's `sid` (OI-1), a section a live row
    cites (OI-2), whose number a live row's source cell names (OI-3), a section in which live rows lie (OI-4),
    concerning those rows; the row naming only a parameter's name (OI-5) a flag; the open row naming nothing (OI-6)
    listed; nothing for the closed row (OI-7); one issue item of mark `stub` anchored on the stub passage, with the area
    of its section; each numbered and appended to the issues list with its raiser, the default owner and `open`."""
    rows = {s: r["id"] for s, (_, r) in rows_by_sid(imported).items()}
    items = imported.yaml("syr/graph/issues.yaml")["issues"]
    by_q = {i["source"][0]["exact"]: i for i in items}
    oi1 = by_q["Is the response time of DUT-IF-01 measured at the pin?"]
    assert oi1["concerns"] == [rows["DUT-IF-01"]] and oi1["source"][0]["role"] == "open-issue-row"
    assert by_q["Which baud rates do the serial ports support?"]["concerns"] == [rows["DUT-IF-02"], rows["DUT-IF-03"]]
    assert by_q["Is the reset state of the ports fixed?"]["concerns"] == [rows["DUT-IF-02"]]
    live = ["DUT-IF-01", "DUT-IF-02", "DUT-IF-03", "DUT-DBG-04", "DUT-PWR-05", "DUT-IF-06", "DUT-GEN-08"]
    assert by_q["Is the requirement table complete?"]["concerns"] == [rows[s] for s in live]
    for q in ("Is P_VMIN final?", "Is a second document planned?", "Is the status pin active high?"):
        assert q not in by_q
    s = summary(imported)
    assert "open-issue row OI-5 names only the name of a parameter: flagged" in s
    assert "open-issue row OI-6 names no stated requirement" in s and "OI-7" not in s
    stub = [i for i in items if i["mark"] == "stub"]
    assert len(stub) == 1 and stub[0]["subtype"] == "gap" and stub[0]["area"] == "control"
    assert stub[0]["source"][0]["exact"] == "Stub: content to be added." and stub[0]["source"][0]["section"] == "1.2"
    assert all(i["mark"] in ("check", "stub") for i in items) and len(items) == 5
    nums = [i["iss"] for i in items]
    assert nums == ["ISS-14", "ISS-15", "ISS-16", "ISS-17", "ISS-18"]  # ISS-13 is held on the base branch (SYRA.R221)
    md = imported.read("syr/issues.md")
    for n in nums:
        line = next(ln for ln in md.splitlines() if ln.startswith(f"| {n} |"))
        owner = {"stub": "source authority"}.get(next(i["mark"] for i in items if i["iss"] == n))
        owner = owner or ("source authority" if "open-issue row" in line else "project authority")  # SYR-28, by kind
        assert "| syr import:" in line and f"| {owner} | open |" in line


def test_tc_115_adopted_identifiers(imported):
    """TC-115, the part of SYRA.R114: each stated requirement the identifier of the adopted item of the same `sid`, each
    parameter that of the adopted parameter of the same quote; the other identifiers of the adopted file (its
    `sentence-child` items) in `reserved.yaml`. The removal of the file (SYRA.R170) is §3.9's."""
    old = yaml.safe_load(imported.git("show", "main:syr/stated/graph.yaml"))["items"]
    rows = rows_by_sid(imported)
    for it in old:
        if it.get("basis") == "stated":
            assert rows[it["sid"]][1]["id"] == it["id"]
    params = {p["name"]: p["id"] for p in imported.yaml("syr/graph/parameters.yaml")["parameters"]}
    for it in old:
        if it["kind"] == "parameter":
            assert params[it["name"]] == it["id"]
    res = {r["id"]: r for r in imported.yaml("syr/stated/reserved.yaml")["reserved"]}
    children = [it["id"] for it in old if it.get("basis") == "sentence-child"]
    assert len(children) == 2 and all(res[c]["file"] == "syr/stated/graph.yaml" for c in children)
    assert not set(res) & {r["id"] for _, r in rows.values()}
    assert rows["DUT-IF-07"][1]["id"] not in {it["id"] for it in old}  # a row the adopted file lacks: a new identifier


# ------------------------------------------------------------------------------------------------ areas

def test_tc_117_tc_169_area_of_a_row(project, monkeypatch, capsys):
    """TC-117, the part of SYRA.R211; TC-169, the import's part of SYRA.R205 and SYRA.R211: the area by script for a row
    citing one section; provisional and listed for a row citing two sections of one area, of two areas, or two
    sections mapped to `none`; a lettered section the map lacks taken as its section, listed as information; a row
    citing no section of the map (`9.9a`): `none`, provisional, listed, with an issue item of mark `check` concerning
    the row."""
    stand_in_earlier(monkeypatch)
    add_row(project, "<tr><td>DUT-IF-09</td><td>The DUT shall count link errors.</td><td>—</td><td>—</td><td>§9.9a</td>"
                     "<td>Live</td></tr>")
    assert project.syr("import") == 0, capsys.readouterr().out
    rows = rows_by_sid(project)
    assert rows["DUT-IF-01"][0] == "syr/graph/io.yaml"
    assert rows["DUT-IF-02"][0] == "syr/graph/io.yaml"  # 2.1, 2.2: one area
    assert rows["DUT-IF-03"][0] == "syr/graph/io.yaml"  # 2.2 io, 4.1 power: the first that has one
    assert rows["DUT-GEN-08"][0] == "syr/graph/none.yaml"  # 1, 3.1: both none
    assert rows["DUT-IF-06"][0] == "syr/graph/io.yaml"  # 2.1a taken as 2.1
    assert rows["DUT-IF-09"][0] == "syr/graph/none.yaml"
    s = summary(project)
    assert "row DUT-IF-01: area" not in s
    for sid in ("DUT-IF-02", "DUT-IF-03", "DUT-GEN-08", "DUT-IF-09"):
        assert f"row {sid}: area " in s and "provisional" in s.split(f"row {sid}: area ")[1].splitlines()[0]
    assert "row DUT-IF-06: cited section 2.1a is not in the section map; taken as section 2.1 (SYRA.R205)" in s
    assert "cites no section of the section map" in s.split("row DUT-IF-09: area ")[1].splitlines()[0]
    items = project.yaml("syr/graph/issues.yaml")["issues"]
    rid = rows["DUT-IF-09"][1]["id"]
    chk = [i for i in items if i["concerns"] == [rid]]
    assert len(chk) == 1 and chk[0]["mark"] == "check" and chk[0]["subtype"] == "gap"
    line = next(ln for ln in project.read("syr/issues.md").splitlines() if ln.startswith(f"| {chk[0]['iss']} |"))
    assert "DUT-IF-09" in line and "functional area" in line and "| open |" in line
    assert not [i for i in items if rows["DUT-GEN-08"][1]["id"] in i["concerns"] and i["mark"] == "check"
                and len(i["concerns"]) == 1]


# ------------------------------------------------------------------------------------------------ the run

def test_import_project_run_one_commit(imported):
    """SYRA.R213: the import is one driver event, committed with the paths it wrote; its checks pass on the files
    once the import ends (the stand-in of §3.9 having removed `earlier.replace`)."""
    log = imported.git("log", "--format=%s", "-2").splitlines()
    assert log[0] == "[SYR] import: import"
    paths = imported.git("show", "--name-only", "--format=", "HEAD").split()
    cfg = imported.config
    for rel in ["syr/stated/passages.yaml", "syr/stated/reserved.yaml", "syr/issues.md",
                *cfg["graph"]["areas"].values(), cfg["graph"]["parameters"], cfg["graph"]["issues"]]:
        assert rel in paths, rel
    assert "syr/stated/graph.yaml" in paths and not imported.path("syr/stated/graph.yaml").exists()
    for c in ("graph.import", "graph.schema", "graph.quote", "graph.id"):
        assert f"OK {c}" in imported.out_text
    assert imported.git("status", "--porcelain").strip() == ""


def test_import_dry_run(project, monkeypatch, capsys):
    """SYRA.R31: the import makes no call: the dry run runs every step, writes no project file and no commit, and writes
    `dry-run/sizes.json` (no call) and the counts to the summary."""
    stand_in_earlier(monkeypatch)
    head = project.head()
    before = project.git("status", "--porcelain")
    assert project.syr("import", "--dry-run") == 0
    assert project.head() == head and project.git("status", "--porcelain") == before
    assert not project.path("syr/graph/io.yaml").exists()
    rd = project.calls / "import"
    assert json.loads((rd / "dry-run" / "sizes.json").read_text()) == {}
    assert not (rd / "calls" / "usage.jsonl").exists()
    s = summary(project)
    assert "passages: 54" in s and "rows: 8" in s


def test_tc_165_reserve_history_wired(project, monkeypatch, capsys):
    """TC-165 (SYRA.R206), through the command: `syr import --reserve-history` reserves the identifiers of a graph file
    removed in an earlier commit, none that a branch head holds; a second run adds none; `graph.id` passes."""
    stand_in_earlier(monkeypatch)
    project.write_yaml("syr/graph/old.yaml", {"rows": [{"id": "GONEA2"}, {"id": "GONEB3"}]})
    project.commit_all("an earlier file")
    project.git("rm", "-q", "syr/graph/old.yaml")
    project.git("commit", "-q", "-m", "removed")
    project.git("checkout", "-q", "-b", "side")
    project.write_yaml("syr/graph/side.yaml", {"rows": [{"id": "SIDEA2"}]})
    project.commit_all("held on a branch only")
    project.git("checkout", "-q", "run")
    assert project.syr("import", "--reserve-history") == 0, capsys.readouterr().out
    res = [r["id"] for r in project.yaml("syr/stated/reserved.yaml")["reserved"]]
    assert {"GONEA2", "GONEB3"} <= set(res) and "SIDEA2" not in res
    project.edit_config(lambda c: c["adopt"].pop("graph"))  # the adopted graph file is removed (see the report of I2b)
    project.commit_all("configuration without adopt")
    assert project.syr("import", "--reserve-history") == 0, capsys.readouterr().out
    assert [r["id"] for r in project.yaml("syr/stated/reserved.yaml")["reserved"]] == res
    f, rep = run_checks(project, "graph", ["graph.id"])
    assert "OK graph.id" in rep, rep


def test_import_twice(imported, capsys):
    """A second import (readings of the report of I2b): each item keeps its identifier and the fields the import does
    not write (here a tree written by a split), no issue row appended again, the files otherwise the same."""
    imported.edit_config(lambda c: c["adopt"].pop("graph"))  # see test_second_import_with_adopt_removed
    imported.commit_all("configuration without adopt")
    rel, r = rows_by_sid(imported)["DUT-IF-01"]
    g = imported.yaml(rel)
    row = next(x for x in g["rows"] if x["sid"] == "DUT-IF-01")
    row["subrequirements"] = [{"id": "TREEA2", "text": "the DUT shall answer each host request within 10 µs"}]
    imported.write_yaml(rel, g)
    imported.commit_all("a tree")
    before = {p: imported.read(p) for p in ("syr/stated/passages.yaml", "syr/graph/issues.yaml", "syr/issues.md",
                                           "syr/graph/parameters.yaml", "syr/graph/none.yaml")}
    rows0 = {s: x["id"] for s, (_, x) in rows_by_sid(imported).items()}
    assert imported.syr("import") == 0, capsys.readouterr().out
    assert {s: x["id"] for s, (_, x) in rows_by_sid(imported).items()} == rows0
    assert rows_by_sid(imported)["DUT-IF-01"][1]["subrequirements"] == row["subrequirements"]
    for p, text in before.items():
        assert imported.read(p) == text, p


def test_second_import_with_adopt_removed(imported, capsys):
    """SYRA.R6 with SYRA.R108 and SYRA.R114: a second import runs with `adopt.graph` still configured and removed."""
    assert imported.syr("import") == 0, capsys.readouterr().out


def test_import_deterministic(project, monkeypatch, tmp_path):
    """SYRA.R98 for the import: the same inputs and seed give byte-identical files (two runs under `--out`)."""
    stand_in_earlier(monkeypatch)
    outs = []
    for k in (1, 2):
        out = tmp_path / f"out{k}"
        calls = tmp_path / f"calls{k}"
        calls.mkdir()
        project.edit_config(lambda c, calls=calls: c.__setitem__("calls", str(calls)))
        assert project.syr("import", out=out) == 0
        outs.append(out)
    files = sorted(p.relative_to(outs[0]) for p in outs[0].rglob("*") if p.is_file() and p.name != "config.yaml")
    assert files
    for f in files:
        assert (outs[0] / f).read_bytes() == (outs[1] / f).read_bytes(), f
