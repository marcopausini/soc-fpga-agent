"""ADE17 (ADA.R68): `archdef compare` on the fixture. The command line of part 1 (ADA.R16): `archdef check` run alone
on the fixture, `generate` byte-identical for the same inputs (ADA.R6), the commands of part 2 refused."""
import re
import shutil

import pytest

from archdef import cli
from archdef.common import load_yaml
from conftest import FIX

REL = "architecture/widget/compare/comparison.md"


def table(text, heading):
    part = text.split(f"## {heading}", 1)[1].split("\n## ", 1)[0]
    return [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in part.splitlines()
            if ln.startswith("| ") and not ln.startswith("| Piece") and not ln.startswith("|---")]


def test_compare_lists_pieces_not_placed_and_decisions_not_reused(project, capsys):
    (project / "architecture/widget/compare/judgements.md").write_text("Written by the session.\n")
    assert cli.main(["compare", "--project", str(project)]) == 0
    text = (project / REL).read_text()
    pieces = load_yaml(project / "architecture/widget/placement/pieces.yaml")["pieces"]
    not_placed = {p["id"]: p for p in pieces if p["outcome"] != "placed"}
    rows = table(text, "Pieces not placed")
    assert {r[0] for r in rows} == set(not_placed)
    for r in rows:
        assert r[4] == not_placed[r[0]]["reason"], "listed with its reason"
        assert r[5] == "", "no judgement generated"
    dec = table(text, "Existing decisions not reused")
    assert {r[0] for r in dec} == {"P04", "P05", "P39"}
    assert all(r[4] and r[5] == "" for r in dec)
    assert (project / "architecture/widget/compare/judgements.md").read_text() == "Written by the session.\n"


def test_compare_in_the_fixture_is_the_generated_one(project):
    assert cli.main(["compare", "--project", str(project)]) == 0
    assert (project / REL).read_bytes() == (FIX / REL).read_bytes()


def graph_args(root):
    g = root / "syr/graph"
    return [str(g / "widget-system.yaml"), str(g / "widget-pl.yaml"), str(g / "widget-ps.yaml"),
            "--inputs", str(root / "architecture/widget/inputs/requirements.yaml"),
            "--tree", str(root / "syr/product-tree.yaml"), "--additions", str(g / "widget-tree.yaml"),
            "--regs", str(root), "--spec", str(root / "spec/gain/spec.yaml"), str(root / "spec/tone/spec.yaml"),
            "--plm-schema", str(root / "plm/spec.schema.json"), "--views", str(root / "architecture/widget/views"),
            "--doubts", str(root / "architecture/widget/gate/g1-doubts.yaml"),
            "--statements", str(root / "architecture/widget/ledgers/design-statements.yaml"),
            "--pieces", str(root / "architecture/widget/placement/pieces.yaml"),
            "--applied", str(root / "architecture/widget/ledgers/applied-g1.yaml")]


def test_check_runs_alone_on_the_fixture_files(capsys):
    assert cli.main(["check", *graph_args(FIX)]) == 0
    out = capsys.readouterr().out
    assert not re.search(r"^(FAIL|SKIP) ", out, re.M)
    assert "HELD derivation: PLRAAF" in out


def test_check_with_the_project_configuration(capsys):
    assert cli.main(["check", "--project", str(FIX)]) == 0
    assert not re.search(r"^(FAIL|SKIP) ", capsys.readouterr().out, re.M)


def test_check_exit_2_on_a_failure(project, capsys):
    p = project / "syr/graph/widget-pl.yaml"
    p.write_text(p.read_text().replace("  allocated-to: [TONEPL]\n  derives-from: [CHDAAB]\n", "  derives-from: [CHDAAB]\n"))
    assert cli.main(["check", *graph_args(project)]) == 2
    assert "FAIL allocation: PLRAAG" in capsys.readouterr().out


def test_check_exit_1_on_an_unreadable_input(tmp_path, capsys):
    assert cli.main(["check", str(tmp_path / "missing.yaml")]) == 1


def test_generate_byte_identical_and_equal_to_the_fixture(project, tmp_path, capsys):
    out1, out2 = tmp_path / "o1", tmp_path / "o2"
    assert cli.main(["generate", "--project", str(project), "--out", str(out1)]) == 0
    assert cli.main(["generate", "--project", str(project), "--out", str(out2)]) == 0
    files = sorted(p.relative_to(out1) for p in out1.rglob("*") if p.is_file())
    assert files and files == sorted(p.relative_to(out2) for p in out2.rglob("*") if p.is_file())
    for f in files:
        assert (out1 / f).read_bytes() == (out2 / f).read_bytes(), f
        assert (out1 / f).read_bytes() == (FIX / f).read_bytes(), f"the fixture holds the generated {f}"


@pytest.mark.parametrize("cmd", ["gate", "answers"])
def test_gate_and_answers_name_an_unknown_gate(cmd, capsys, tmp_path):
    assert cli.main([cmd, "G9", "--project", str(tmp_path)]) == 1


def test_placed_specification_read_from_existing_layout(tmp_path):
    """ADA.R65 with §2.4 `existing` ("the layout of module specifications"): the compare stage finds the existing
    design's `spec.yaml` at `existing.layout` when it is configured, else under `<existing.copy>/spec/<key>/`."""
    from archdef.levels import placed_spec_path
    assert placed_spec_path(tmp_path, {"copy": "existing", "layout": "pl/{module}/spec.yaml"}, "m1") == \
        tmp_path / "pl" / "m1" / "spec.yaml"
    assert placed_spec_path(tmp_path, {"copy": "existing"}, "m1") == tmp_path / "existing" / "spec" / "m1" / "spec.yaml"
