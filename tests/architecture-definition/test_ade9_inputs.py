"""ADE9: the input adapter (ADA.R12 to ADA.R15): the fixture SYR output in both forms, project-run gating, and no part
but the adapter opening a SYR file."""
import sys

import yaml

from archdef.cli import main
from archdef.common import load_yaml

PILOT = {"reader": "pilot", "files": {"tree": "syr/pilot/tree.yaml", "stated": "syr/pilot/stated.yaml",
                                      "passages": "syr/pilot/passages.yaml", "units": "syr/pilot/units",
                                      "answers": "syr/pilot/answers.md"}}
FORM = "architecture/widget/inputs/requirements.yaml"


def set_reader(project, syr):
    p = project / "architecture/config.yaml"
    d = yaml.safe_load(p.read_text())
    d["syr"] = syr
    p.write_text(yaml.safe_dump(d, sort_keys=False))


def records(form):
    """The records of an input form, the file and row of an answer apart (each form's answers file differs)."""
    for i in form["issues"]:
        i.get("answer", {}).pop("file", None)
        i.get("answer", {}).pop("row", None)
    return form


def test_same_records_from_both_forms(project, tmp_path, capsys):
    assert main(["inputs", "--project", str(project), "--evaluation"]) == 0
    a = load_yaml(project / FORM)
    assert a == load_yaml(project.parent / "project" / FORM)
    set_reader(project, PILOT)
    out = tmp_path / "out"
    assert main(["inputs", "--project", str(project), "--out", str(out)]) == 0
    b = load_yaml(out / FORM)
    assert records(a) == records(b)
    for x in [r for ar in b["areas"] for r in ar["rows"]]:
        assert x["id"] and x["source"] and all(s.get("passage") for s in x["source"])
    man = load_yaml(out / "architecture/widget/inputs/manifest.yaml")
    assert man["reader"] == "pilot" and all(len(v) == 64 for v in man["read"].values())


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
