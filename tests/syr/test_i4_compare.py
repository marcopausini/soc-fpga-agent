"""`syr areas-compare --reference <file>` (specification SYRA.R161; evaluation §5: SYRE.R20, SYRE.R22, SYRE.R25).

Test case: TC-152, on a made-up reference and three made-up runs (`fixtures/i4/compare/`), each measure computed by
hand from the fixture source below, before the comparison is run.

The live rows of the fixture source and their cited sections: DUT-IF-01 (2.1), DUT-IF-02 (2.1, 2.2), DUT-IF-03 (2.2,
4.1), DUT-DBG-04 (1.2, a stub), DUT-PWR-05 (4.1), DUT-IF-06 (2.1a, taken as 2.1), DUT-GEN-08 (1, 3.1); the stub is 1.2,
the table sections 3.1, 3.2, 3.3. Reference: ctl {1.1, 1.2} on DEVCTL; io {2, 2.1, 2.2} on IFHOST, EXTHST; pwr {4,
4.1, 4.2} on DEVPWR, EXTPSU; every other section none.

- Run 1: a1 {1.1, 4.2} on DEVCTL, a2 {2, 2.1, 2.2} on IFHOST, a3 {3.1, 4, 4.1} on EXTPSU, DEVPWR. Pairs a1-ctl, a2-io,
  a3-pwr: 3 one to one. (c) 10 sections compared (0, 1, 1.1, 2, 2.1, 2.2, 3, 4, 4.1, 4.2), 4.2 (a1, pwr) not paired:
  share 9/10 = 0.9. (d) DBG-04: none against ctl; GEN-08: a3 (its first cited section with an area is 3.1), through
  pwr, against none: 2 rows, chapter 1.
- Run 2: b1 {2, 2.1} and b2 {2.2} both pair with io (a split, main partner b1), b3-ctl, b4-pwr: 2 one to one; b5
  {3.1} on SYSDUT unmatched. (c) 10/10 = 1.0. (d) GEN-08: b5, unmatched, against none: 1 row, chapter 1.
- Run 3: c1 {1.1, 1.2, 2.1, 2.2} on DEVCTL, IFHOST pairs with ctl and io, two sections each (a merge, a tie, ctl
  taken), c3-pwr: 1 one to one. (c) section 2 none against io, reported apart; 9/9 = 1.0. (d) IF-01, IF-02, IF-03,
  IF-06: c1, through ctl, against io: 4 rows, chapter 2.
- Spread: one to one 3 - 1 = 2; split 1; merge 1; unmatched 1; share 0.1; rows 4 - 1 = 3; tokens 1500 - 1000 = 500.
  From the reference (3 one to one, share 1, 0 rows), only run 3's 4 rows exceed the spread.
- The runs disagree, through main partners, on 1.2 (none, ctl, ctl), 2 (io, io, none), 2.1 and 2.2 (io, io, ctl),
  3.1 (pwr, unmatched b5, none), 4.2 (ctl, pwr, pwr): the rows citing them are IF-01, IF-02, IF-03, DBG-04, IF-06,
  GEN-08.
"""
import shutil

import yaml

from i4_support import FIX, new_project


def place(project, out):
    for k in (1, 2, 3):
        d = out / "syr" / "areas" / "compare" / str(k)
        d.mkdir(parents=True)
        shutil.copyfile(FIX / "compare" / f"run-{k}.yaml", d / "proposal.yaml")
        u = project.calls / "areas" / str(k) / "calls"
        u.mkdir(parents=True)
        shutil.copyfile(FIX / "compare" / f"usage-{k}.jsonl", u / "usage.jsonl")


def test_tc_152_areas_compare(project, tmp_path, capsys):
    out = tmp_path / "out"
    place(project, out)
    capsys.readouterr()
    assert project.syr("areas-compare", "--reference", FIX / "compare" / "reference.yaml", out=out) == 0
    printed = capsys.readouterr().out
    rep = yaml.safe_load((project.calls / "areas-compare" / "comparison.yaml").read_text(encoding="utf-8"))
    assert printed == (project.calls / "areas-compare" / "comparison.md").read_text(encoding="utf-8")
    r1, r2, r3 = (rep["runs"][k] for k in ("1", "2", "3"))
    assert r1["numeric"] == {"a_failures": 0, "b_one_to_one": 3, "b_split": 0, "b_merge": 0, "b_unmatched": 0,
                             "c_share": 0.9, "d_rows": 2, "e_tokens": 1000}
    assert r2["numeric"] == {"a_failures": 0, "b_one_to_one": 2, "b_split": 1, "b_merge": 0, "b_unmatched": 1,
                             "c_share": 1.0, "d_rows": 1, "e_tokens": 1200}
    assert r3["numeric"] == {"a_failures": 0, "b_one_to_one": 1, "b_split": 0, "b_merge": 1, "b_unmatched": 0,
                             "c_share": 1.0, "d_rows": 4, "e_tokens": 1500}
    # (b): the pairing found through basis and sections, though no identifier or name matches
    assert r1["b"]["one_to_one"] == ["a1 - ctl", "a2 - io", "a3 - pwr"]
    assert r2["b"]["split"] == ["reference io split into b1, b2"] and r2["b"]["unmatched"] == ["run area b5"]
    assert r3["b"]["merge"] == ["run area c1 merges ctl, io"]
    assert r3["b"]["main_partner_ties"] == ["area c1: main partner tie between ctl, io (2 sections each); ctl taken"]
    assert r2["b"]["main_partner_ties"] == []  # io: b1 shares 2 sections, b2 1
    # (c): the stub and the table sections reported apart; each disagreement listed
    assert r1["c"]["disagreements"] == ["section 4.2: run a1, reference pwr"]
    for r in (r1, r2, r3):
        assert [x.split(":")[0] for x in r["c"]["apart"] if "(stub)" in x or "(table section)" in x] == \
            ["section 1.2", "section 3.1", "section 3.2", "section 3.3"]
    assert "section 3.1: run a3, reference none (table section)" in r1["c"]["apart"]
    assert "section 1.2: run none, reference ctl (stub)" in r1["c"]["apart"]
    assert "section 2: run none, reference io (none in one map)" in r3["c"]["apart"]
    # (d): per chapter, each row listed
    assert r1["d"]["per_chapter"] == {"1": 2} and r2["d"]["per_chapter"] == {"1": 1} and r3["d"]["per_chapter"] == {"2": 4}
    assert r2["d"]["listed"] == ["DUT-GEN-08: run b5 (through its main partner: unmatched b5), reference none, chapter 1"]
    assert [x.split(":")[0] for x in r3["d"]["listed"]] == ["DUT-IF-01", "DUT-IF-02", "DUT-IF-03", "DUT-IF-06"]
    # (e)
    assert r3["e"]["calls"] == [{"name": "areas", "attempt": 1, "tokens": 1000},
                                {"name": "areas-corrective", "attempt": 1, "tokens": 500}]
    # spread (SYRE.R22)
    assert rep["spread"] == {"a_failures": 0, "b_one_to_one": 2, "b_split": 1, "b_merge": 1, "b_unmatched": 1,
                             "c_share": 0.1, "d_rows": 3, "e_tokens": 500}
    assert rep["exceeds_spread"] == {"1": [], "2": [], "3": ["d_rows"]}
    assert rep["runs_disagree"]["sections"] == ["1.2", "2", "2.1", "2.2", "3.1", "4.2"]
    assert rep["runs_disagree"]["rows_citing"] == [
        "DUT-IF-01: cites 2.1", "DUT-IF-02: cites 2.1, 2.2", "DUT-IF-03: cites 2.2", "DUT-DBG-04: cites 1.2",
        "DUT-IF-06: cites 2.1", "DUT-GEN-08: cites 3.1"]
    assert not (out / "syr" / "areas-compare").exists()  # no project file written


def test_areas_compare_without_runs(project, capsys):
    assert project.syr("areas-compare", "--reference", "syr/areas/areas.yaml") == 1
    assert "no run of iteration 0" in capsys.readouterr().err


def test_areas_compare_refused_without_areas_file(project, tmp_path, capsys):
    """SYRA.R102 names `syr areas`, `syr answers functional-area-gate` and `syr config --check` only: with no file at the
    configured `areas` path, `syr areas-compare` is refused by SYRA.R6 (in TC-162 the file is there, written by
    SYRA.R220 in each copy, before the comparison)."""
    new_project(project)
    out = tmp_path / "out"
    place(project, out)
    assert project.syr("areas-compare", "--reference", FIX / "compare" / "reference.yaml", out=out) == 1
    assert "field `areas`" in capsys.readouterr().err
