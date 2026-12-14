"""Issues files (specification §2.4): numbering (SYRA.R221), the status of a number (SYRA.R70, SYRA-05), the names of
passages, sections and areas in rows (SYRA.R216, SYRA.R186), the answer written to a row (SYRA.R46), the holding of
the check runner (SYRA.R217).

Test cases: TC-42; TC-101, the foundation's part (SYRA.R70 and the holding of the runner; the checks whose findings
are held are built with the checks)."""
from syr import checks as C
from syr.issues import IssueBook, ref


def test_tc_42_numbering(project):
    """TC-42 (SYRA.R221): issues files up to ISS-12 and ISS-13 in the file new issues go to on the base branch only; a
    new issue item, one with `iss: ISS-0`, an item of earlier issue ISS-5: ISS-14 and ISS-15, their rows appended
    with the raiser, the default owner and `open`; ISS-5 kept."""
    s = project.store()
    book = IssueBook(s)
    assert book.base.get("ISS-13") and not book.new_file.get("ISS-13")
    a = book.number_for(None, "Is the link rate fixed?", "reconcile-2.1")
    b = book.number_for("ISS-0", "Which supply limit holds?", "check graph.quote")
    c = book.number_for("ISS-5", "unused", "unused")
    assert (a, b, c) == ("ISS-14", "ISS-15", "ISS-5")
    s.flush()
    text = project.read("syr/issues.md")
    assert "| ISS-14 | Is the link rate fixed? | reconcile-2.1 | project authority | open | |" in text
    assert "| ISS-15 | Which supply limit holds? | check graph.quote | project authority | open | |" in text
    assert text.index("ISS-12 |") < text.index("ISS-14 |") < text.index("ISS-15 |")
    assert "ISS-5 |" not in text and "ISS-13" not in text


def test_tc_42_base_not_read_under_out(project, tmp_path):
    """SYRA.R221 with SYRA.R183: under `--out` in a folder that is no Git work tree, the base branch is not read; the
    file new issues go to is copied there before its first write (SYRA.R218)."""
    out = tmp_path / "out"
    s = project.store(out=out)
    book = IssueBook(s)
    assert book.new_issue("Is the link rate fixed?", "reconcile-2.1") == "ISS-13"
    s.flush()
    assert "ISS-12" in (out / "syr" / "issues.md").read_text() and "ISS-13" not in project.read("syr/issues.md")


def test_tc_101_status_of_a_number(project):
    """TC-101, SYRA.R70 and SYRA-05: the row of the file new issues go to governs the status of a number that has a
    row in another file too; a number new in the run is open."""
    book = IssueBook(project.store())
    assert book.is_open("ISS-4") and book.is_open("ISS-7") and not book.is_open("ISS-1") and not book.is_open("ISS-99")
    project.write("syr/issues.md", project.read("syr/issues.md") + "| ISS-4 | Is the minimum supply measured at the pin? | earlier | project authority | closed | At the pin. |\n")
    book = IssueBook(project.store())
    assert book.status("ISS-4") == "closed" and not book.is_open("ISS-4")
    n = book.new_issue("new", "test")
    assert book.is_open(n)


def held_ctx(project, rows_extra="", issue_items=()):
    if rows_extra:
        project.write("syr/issues.md", project.read("syr/issues.md") + rows_extra)
    hdr = {"source": {"version": "2", "sha256": "a" * 64}, "level": "system", "status": "draft"}
    project.write_yaml("syr/graph/issues.yaml", {"header": hdr, "issues": list(issue_items)})
    s = project.store()
    return C.Context(s, IssueBook(s))


def test_tc_101_holding(project, monkeypatch):
    """TC-101, the runner's part (SYRA.R217): a failure on an item that an issue item with an open number concerns is
    HELD, not counted; with the number closed, or open only in the other file while closed in the file new issues go
    to, it fails; a failure on a section, an area or a passage that the row of an open issue names is HELD."""
    monkeypatch.setattr(C, "_REGISTRY", {})

    @C.check("test.item", "graph")
    def on_item(ctx):
        return [C.Finding("test.item", "not verbatim", item="NODEAA")]

    @C.check("test.names", "areas")
    def on_names(ctx):
        return [C.Finding("test.names", "on a section", section="2.1"), C.Finding("test.names", "on an area", area="io"),
                C.Finding("test.names", "on a passage", passage="PASAA2"), C.Finding("test.names", "information", info=True)]

    item = {"id": "ISSAA2", "iss": "ISS-7", "subtype": "gap", "mark": "check", "concerns": ["NODEAA"]}
    names, f = C.run("graph", held_ctx(project, issue_items=[item]))
    assert C.report(names, f) == "HELD test.item: not verbatim (ISS-7)\n" and C.exit_code(f) == 0
    names, f = C.run("graph", held_ctx(project, issue_items=[{**item, "iss": "ISS-6"}]))  # closed
    assert C.report(names, f) == "FAIL test.item: not verbatim\n" and C.exit_code(f) == 2
    rows = "| ISS-4 | again | earlier | project authority | closed | Answered. |\n"  # open in the other file, closed here
    names, f = C.run("graph", held_ctx(project, rows, issue_items=[{**item, "iss": "ISS-4"}]))
    assert C.exit_code(f) == 2

    rows = (f"| ISS-20 | Which area holds {ref('section', '2.1')} and {ref('area', 'io')}? | check areas.mapped | project authority | open | |\n"
            f"| ISS-21 | Passage {ref('passage', 'PASAA2')} not given to its call | check call.packet | project authority | open | |\n")
    names, f = C.run("areas", held_ctx(project, rows))
    assert C.report(names, f).splitlines() == ["HELD test.names: on a section (ISS-20)", "HELD test.names: on an area (ISS-20)",
                                               "HELD test.names: on a passage (ISS-21)", "INFO test.names: information"]
    assert C.exit_code(f) == 0


def test_runner_ok_and_info(project, monkeypatch):
    """SYRA.R32's output: `OK <check>` for a check with no finding; `INFO` lines; exit 0."""
    monkeypatch.setattr(C, "_REGISTRY", {})
    C.check("test.ok", "graph")(lambda ctx: [])
    C.check("test.info", "graph")(lambda ctx: [C.Finding("test.info", "TBD 2", info=True)])
    names, f = C.run("graph", C.Context(project.store()))
    assert C.report(names, f) == "OK test.ok\nOK test.info\nINFO test.info: TBD 2\n" and C.exit_code(f) == 0
    assert C.registered("tree") == []


def test_answer_written_to_a_row(project):
    """SYRA.R46: an answer to an issue of the file new issues go to closes its row, the answer verbatim; an issue that
    has a row only in another issues file gets a row in the file new issues go to first, the other file unchanged."""
    s = project.store()
    book = IssueBook(s)
    book.close("ISS-7", "Two ports.")
    book.close("ISS-4", "Measured at the pin.")
    s.flush()
    text = project.read("syr/issues.md")
    assert "| ISS-7 | How many ports does the DUT have? | border call | project authority | closed | Two ports. |" in text
    assert "| ISS-4 | Is the minimum supply measured at the pin? | syr/reference/earlier-issues.md | project authority | closed | Measured at the pin. |" in text
    assert "| ISS-4 | Is the minimum supply measured at the pin? | §3.1 | architect | open | |" in project.read("syr/reference/earlier-issues.md")


def test_run_issues_file(project):
    """SYRA.R186, SYRA.R162: a row appended to the run's `issues.md` of iteration 0, created with the columns of §2.4,
    read as an issues file; the project's file unchanged."""
    run_file = "syr/areas/compare/1/issues.md"
    s = project.store()
    book = IssueBook(s, extra=[run_file])
    num = book.format(book.next_free())
    book.append(num, f"Area {ref('area', 'io')} has an empty basis", "check areas.basis", to=run_file)
    s.flush()
    assert num == "ISS-14"
    assert project.read(run_file).startswith("| ID | Question or finding | Raised by | Owner | Status | Answer |\n|---|")
    assert ("area", "io") in IssueBook(project.store(), extra=[run_file]).named()
    assert "ISS-14" not in project.read("syr/issues.md")
