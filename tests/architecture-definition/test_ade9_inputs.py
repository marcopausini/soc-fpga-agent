"""ADE9: the input adapter (ADA.R12 to ADA.R15): the fixture SYR output in both forms, project-run gating, and no part
but the adapter opening a SYR file."""
import re
import sys

import yaml

from archdef.cli import main
from archdef.common import load_yaml

PILOT = {"reader": "pilot", "files": {"tree": "syr/pilot/tree.yaml", "stated": "syr/pilot/stated.yaml",
                                      "passages": "syr/pilot/passages.yaml", "units": "syr/pilot/units",
                                      "answers": "syr/pilot/answers.md", "review": "syr/pilot/review.md"}}
FORM = "architecture/widget/inputs/requirements.yaml"
MANIFEST = "architecture/widget/inputs/manifest.yaml"
ID6 = re.compile(r"^[A-Z2-9]{6}$")


def set_reader(project, syr):
    p = project / "architecture/config.yaml"
    d = yaml.safe_load(p.read_text())
    d["syr"] = syr
    p.write_text(yaml.safe_dump(d, sort_keys=False))


def walk(nodes):
    for n in nodes or []:
        yield n
        yield from walk(n.get("children"))


def pilot_form(project, tmp_path, name="out"):
    set_reader(project, PILOT)
    out = tmp_path / name
    assert main(["inputs", "--project", str(project), "--out", str(out)]) == 0
    return load_yaml(out / FORM), load_yaml(out / MANIFEST), out


def test_pilot_reads_the_real_pilot_form(project, tmp_path, capsys):
    """The pilot output as WI-025 wrote it: nodes by path and without anchors, per-unit `P<n>` and `F<n>`, findings
    with marks, rows and quotes by sid, proposals by passage and exact (CA-3)."""
    assert main(["inputs", "--project", str(project), "--evaluation"]) == 0
    a = load_yaml(project / FORM)
    b, man, _ = pilot_form(project, tmp_path)
    line = capsys.readouterr().out
    assert "reader pilot:" in line and "identifiers drawn" in line and "anchors written" in line
    m = man["map"]
    # identifiers drawn for every node, proposal and finding, the map kept in the manifest
    assert {"TW-01/1", "TW-06/1.1", "TW-06/2", "3/P1", "3/P2", "3/P3", "4/P1", "3/F1", "4/F1", "4/F2"} <= set(m)
    assert all(ID6.match(v) for v in m.values()) and len(set(m.values())) == len(m)
    assert m["3/P1"] != m["4/P1"] and m["3/F1"] != m["4/F1"]
    # the rows: the same records as the syr-agent form's
    def rows(form):
        return {r["id"]: (r["sid"], r["text"], r.get("type"), r.get("verification"), r.get("uses"))
                for ar in form["areas"] for r in ar["rows"]}
    assert rows(a) == rows(b)
    by = {r["sid"]: r for ar in b["areas"] for r in ar["rows"]}
    assert by["TW-01"]["uses"] == ["PARAAA"]                  # a name cut at its comma joined, read as identifier
    for r in by.values():
        assert r["source"][0]["passage"]
        for n in walk(r.get("tree")):
            assert ID6.match(n["id"]) and n["source"] and all(s["passage"] for s in n["source"])
    t6 = {n["id"]: n for n in walk(by["TW-06"]["tree"])}
    assert [s["exact"] for s in t6[m["TW-06/2"]]["source"]] == ["report", "to the host"]
    assert [n["text"] for n in walk(by["TW-02"]["tree"])] == ["scale the left", "the right channel by their gains"]
    # proposals: status by the review page, type spelt, uses as identifiers, element dropped
    props = {p["text"]: p for ar in b["areas"] for p in ar.get("proposals") or []}
    exp = {p["text"]: p["status"] for ar in a["areas"] for p in ar.get("proposals") or []}
    assert {t: props[t]["status"] for t in exp} == exp        # approved, withheld (draft), option d (draft)
    p41 = props["The card shall start with the gains of its last configuration."]
    assert p41["status"] == "rejected" and p41["type"] == "design-constraint" and p41["uses"] == ["PARAAB"]
    assert all(p["source"][0]["passage"] for p in props.values()) and not any("element" in p for p in props.values())
    # findings: subtype by mark, concerns as identifiers, quotes anchored, answer by the rule, no null row
    iss = {i["question"]: i for i in b["issues"]}
    for i in a["issues"]:
        j = iss[i["question"]]
        assert (j["subtype"], j["concerns"], j["answer"]["text"]) == (i["subtype"], i["concerns"], i["answer"]["text"])
        assert "row" not in j["answer"] and all(s["passage"] for s in j["source"])
    f2 = iss["Is each channel's level reported on its own?"]
    assert f2["concerns"] == [m["TW-06/1"], "REQAAG"] and f2["subtype"] == "gap"
    assert [s["passage"] for s in iss["Are the gains kept, or reset to their defaults, after a restart?"]["source"]] \
        == ["PSGAAM", "PSGAAH"]
    # a finding's rewording, when its recommendation is taken, kept as its note
    assert any(i.get("note", "").endswith("while the sample link is lost.") and i["answer"]["option"] == "a"
               for i in b["issues"])
    # the counts of the summary
    s = man["summary"]
    assert s["identifiers"] == len(m) and s["anchors written"] > 0
    assert s["fields dropped"]["proposal.element"] == 1 and s["fields dropped"]["finding.reason"] == 3
    assert s["values normalised"]["type 'design constraint' -> 'design-constraint'"] == 1
    assert s["values normalised"]["role 'parameter-index-row' -> 'parameters-index-row'"] == 2
    assert any("3/P2: withheld" in x for x in s["reported"])
    assert all(len(v) == 64 for v in man["read"].values()) and man["reader"] == "pilot"


def test_pilot_identifiers_kept_from_the_manifest(project, tmp_path, capsys):
    b, man, out = pilot_form(project, tmp_path)
    before = (out / FORM).read_bytes()
    assert main(["inputs", "--project", str(project), "--out", str(out)]) == 0
    assert (out / FORM).read_bytes() == before
    assert "0 identifiers drawn" in capsys.readouterr().out
    c, _, _ = pilot_form(project, tmp_path, "other")             # a fresh folder draws the same sequence
    assert c == b


def test_the_adapter_writes_the_fixture_form(project):
    before = (project / FORM).read_text()
    assert main(["inputs", "--project", str(project), "--evaluation"]) == 0
    assert (project / FORM).read_text() == before


def test_project_run_stops_on_a_draft_item(project, capsys):
    before = (project / FORM).read_text()
    assert main(["inputs", "--project", str(project)]) == 1
    err = capsys.readouterr().err
    assert "REQAAF (row TW-06): draft" in err and "ADA.R15" in err
    assert (project / FORM).read_text() == before


def test_pilot_refused_in_a_project_run(project, capsys):
    set_reader(project, PILOT)
    assert main(["inputs", "--project", str(project)]) == 1
    assert "evaluation mode only" in capsys.readouterr().err


OPENED = []


def _hook(event, args):
    if event == "open" and OPENED and OPENED[0] == "on":
        OPENED.append((str(args[0]), sys._getframe(2).f_globals.get("__name__")))


sys.addaudithook(_hook)


def test_no_part_but_the_adapter_opens_a_syr_file(project):
    OPENED[:] = ["on"]
    try:
        assert main(["check", "--project", str(project)]) in (0, 2)
        assert main(["generate", "--project", str(project)]) == 0
    finally:
        opened = OPENED[1:]
        OPENED[:] = []
    syr_out = [p for p, _ in opened if "/syr/out/" in p or "/syr/pilot/" in p]
    assert syr_out == [], syr_out
