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
