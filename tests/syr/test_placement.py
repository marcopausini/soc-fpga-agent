"""`syr.placement` (process.md §5 rules 3 and 4): the identifiers file, the list of rows and the move of a row."""
import yaml

from support_i2b import rows_by_sid, stand_in_earlier
from syr import placement as PL


def _imported(project, monkeypatch, capsys):
    stand_in_earlier(monkeypatch)
    assert project.syr("import") == 0, capsys.readouterr().out
    return project


def test_adopt_ids_takes_identifiers_only(project, monkeypatch, capsys):
    p = _imported(project, monkeypatch, capsys)
    out = p.root / "syr/stated/earlier-ids.yaml"
    items = PL.adopt_ids(p.root, out)
    rows = rows_by_sid(p)
    req = {i["sid"]: i["id"] for i in items if i["kind"] == "requirement"}
    assert req == {s: r["id"] for s, (_, r) in rows.items()}
    assert all(set(i) <= {"id", "kind", "basis", "sid", "name", "source"} for i in items)
    assert yaml.safe_load(out.read_text())["items"] == items


def test_list_and_move(project, monkeypatch, capsys):
    p = _imported(project, monkeypatch, capsys)
    listed = {sid: (area, prov) for sid, area, _, prov in PL.rows(p.root)}
    assert set(listed) == set(rows_by_sid(p))
    sid, (area, _) = next(iter(listed.items()))
    other = next(a for a in PL._area_files(p.root) if a != area)
    assert PL.move(p.root, sid, other) == f"{sid}: {area} -> {other}"
    assert {s: a for s, a, _, _ in PL.rows(p.root)}[sid] == other
    assert PL.move(p.root, sid, other) == f"{sid} already in {other}"


def test_decided_reads_answer_column(tmp_path):
    log = tmp_path / "log.md"
    log.write_text("| Row | Now | Proposed | Answer |\n|---|---|---|---|\n| R-1 | a | b | moved (U3) |\n| R-2 | a | a | |\n"
                   "| R-3 | a | b | reason || kept |\n\n| Other | Answer |\n|---|---|\n| X | y |\n")
    assert PL.decided(log) == {"R-1", "R-3"}


def test_unit_holds_the_area_rows_and_passages(project, monkeypatch, capsys):
    from syr import unit as U
    p = _imported(project, monkeypatch, capsys)
    area = next(a for a in PL._area_files(p.root) if a != "none")
    u = U.build(p.root, area)
    assert [r["sid"] for r in u["rows"]] == [s for s, a, _, _ in PL.rows(p.root) if a == area]
    assert u["sections"] and all(U._in(str(x["section"]), u["sections"]) for x in u["own"])
    assert all(not U._in(str(x["section"]), u["sections"]) and x["names"] for x in u["named"])
    md = U.markdown(u)
    assert all(r["text"] in md for r in u["rows"])


def test_new_ids_avoid_the_project(project, monkeypatch, capsys):
    import re
    from syr import unit as U
    p = _imported(project, monkeypatch, capsys)
    held = set()
    for f in (p.root / "syr").rglob("*.yaml"):
        held |= set(re.findall(r"\b[A-Z2-9]{6}\b", f.read_text()))
    got = U.new_ids(p.root, 20, "t")
    assert len(set(got)) == 20 and not set(got) & held and all(re.fullmatch(r"[A-Z2-9]{6}", i) for i in got)
