"""Checks of a functional-area list and section map (specification §3.3) on the made-up project's areas file and on a
proposal given with `syr check areas --file`, each test seeding its bad input.

Test cases: TC-20, TC-21, TC-101 (the areas part: an area failure on section `<n>` held by an open row of the run's
`issues.md` naming `section <n>`, SYRA.R162)."""
from support_i2b import fails, lines, run_checks

AREAS = "syr/areas/areas.yaml"


def area_fails(project, names=None, **extra):
    f, _ = run_checks(project, "areas", names, **extra)
    return fails(f)


def test_fixture_areas_pass(project, capsys):
    """The made-up areas file: every check OK; exit 0."""
    capsys.readouterr()
    assert project.syr("check", "areas") == 0
    out = capsys.readouterr().out
    assert out.split() and all(f"OK {c}" in out for c in ("areas.mapped", "areas.used", "areas.basis", "areas.name"))


def test_tc_20_mapped_and_used(project):
    """TC-20 (`areas.mapped`, `areas.used`): a section key twice; an unmapped section; an unknown section; `none` without
    a note; an area used by no section: one failure each."""
    text = project.read(AREAS)
    text = text.replace("  '1.2':\n    area: control\n", "  '1.2':\n    area: control\n  '1.1':\n    area: io\n")  # twice
    text = text.replace("  '4.2':\n    area: power\n", "")  # unmapped
    text = text.replace("  '3.3':\n    area: none\n    note: table chapter\n", "  '3.3':\n    area: none\n")  # no note
    text += "  '9.9':\n    area: io\n"  # unknown
    text = text.replace("sections:\n", "- id: spare\n  name: Spare\n  subject: nothing\n  basis:\n  - DEVCTL\nsections:\n")
    project.write(AREAS, text)
    assert area_fails(project, ["areas.mapped", "areas.used"]) == [
        "FAIL areas.mapped: section 1.1 mapped twice (line 35)",
        "FAIL areas.mapped: section 4.2 not mapped",
        "FAIL areas.mapped: section 3.3: area none without a note",
        "FAIL areas.mapped: section 9.9 is not a section of the source",
        "FAIL areas.used: area 'spare' used by no section"]


def test_tc_21_basis_and_name(project):
    """TC-21 (`areas.basis`, `areas.name`): an area with an empty basis; a basis identifier not in the tree; areas named
    `Performance`, `Programmable logic`, `Clock_chips`: one failure each."""
    d = project.yaml(AREAS)
    a = {x["id"]: x for x in d["areas"]}
    a["control"]["basis"] = []
    a["io"]["basis"].append("NOSUCH")
    a["power"]["name"] = "Performance"
    d["areas"] += [{"id": "plogic", "name": "Programmable logic", "subject": "the fabric", "basis": ["DEVCTL"]},
                   {"id": "clocks", "name": "Clock_chips", "subject": "the clocks", "basis": ["DEVCTL"]}]
    d["sections"]["1.2"]["area"] = "plogic"
    d["sections"]["4.2"]["area"] = "clocks"
    project.write_yaml(AREAS, d)
    assert area_fails(project, ["areas.basis", "areas.name"]) == [
        "FAIL areas.basis: area 'control': empty basis",
        "FAIL areas.basis: area 'io': basis NOSUCH is not in the product tree",
        "FAIL areas.name: area 'power': name 'Performance' is the requirement type 'performance'",
        "FAIL areas.name: area 'plogic': name 'Programmable logic' is the discipline word 'programmable logic' (interim, finding M5)",
        "FAIL areas.name: area 'clocks': name 'Clock_chips' is the discipline word 'clock chips' (interim, finding M5)"]


def test_tc_101_area_failure_held_by_the_runs_issues(project, capsys):
    """TC-101, the areas part (SYRA.R217, SYRA.R162): `syr check areas --file` on a proposal of a run whose section 4.2 is
    not mapped and whose section 4.1 has no note for `none`; the run's `issues.md` beside the proposal has an open row
    naming `section 4.2`: that failure `HELD` with the issue, not counted; the other fails; exit 2. With the row
    closed, both fail."""
    d = project.yaml(AREAS)
    del d["sections"]["4.2"]
    d["sections"]["4.1"] = {"area": "none"}
    run = "syr/runs/iter0"
    project.write_yaml(f"{run}/areas.yaml", d)
    head = ("| ID | Question or finding | Raised by | Owner | Status | Answer |\n|---|---|---|---|---|---|\n")
    project.write(f"{run}/issues.md", head + "| ISS-40 | Where does `section 4.2` go? | areas call | architect | open | |\n")
    capsys.readouterr()
    assert project.syr("check", "areas", "--file", project.path(f"{run}/areas.yaml")) == 2
    out = capsys.readouterr().out
    assert "HELD areas.mapped: section 4.2 not mapped (ISS-40)" in out
    assert "FAIL areas.mapped: section 4.1: area none without a note" in out
    assert "FAIL areas.mapped: section 4.2" not in out

    f, _ = run_checks(project, "areas", ["areas.mapped"], areas_file=f"{run}/areas.yaml")
    assert lines(f, kind="HELD") == []  # without the run's issues.md given to the book, the row is not read

    project.write(f"{run}/issues.md", head + "| ISS-40 | Where does `section 4.2` go? | areas call | architect | closed | Power. |\n")
    assert project.syr("check", "areas", "--file", project.path(f"{run}/areas.yaml")) == 2
    out = capsys.readouterr().out
    assert "FAIL areas.mapped: section 4.2 not mapped" in out and "HELD" not in out
