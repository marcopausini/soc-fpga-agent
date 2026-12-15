"""ADA.R4, ADA.R16, §2.3: in an evaluation run (`--out` distinct from `--project`) a command reads what an earlier
command wrote under `--out`; the configuration and the inputs still come from `--project`."""
import re

from archdef import cli
from archdef.assembly import IssueNumbers
from archdef.common import load_yaml
from test_ade10_placement import fresh, place  # noqa: F401  (fixture)

PIECES = "architecture/widget/placement/pieces.yaml"


def placed(fresh, tmp_path):  # noqa: F811
    out = tmp_path / "out"
    assert place(fresh, out) == 0
    (fresh / PIECES).unlink()           # the selection lies under --out now: the project holds none
    return out


def test_compare_reads_the_placement_under_out(fresh, tmp_path):  # noqa: F811
    out = placed(fresh, tmp_path)
    assert cli.main(["compare", "--project", str(fresh), "--out", str(out)]) == 0
    text = (out / "architecture/widget/compare/comparison.md").read_text()
    rows = {p["id"]: p for p in load_yaml(out / PIECES)["pieces"] if p["outcome"] != "placed"}
    assert rows and all(i in text for i in rows)
    assert not (fresh / "architecture/widget/compare").exists()


def test_check_reads_the_ledgers_and_graphs_under_out(fresh, tmp_path, capsys):  # noqa: F811
    out = placed(fresh, tmp_path)
    cli.main(["check", "--project", str(fresh), "--out", str(out), "--only", "selection-coverage"])
    text = capsys.readouterr().out
    assert not re.search(r"^SKIP selection-coverage", text, re.M)
    assert re.search(r"selection-coverage", text)


def test_issue_numbers_read_the_issues_list_under_out(fresh, tmp_path):  # noqa: F811
    out = tmp_path / "out"
    (out / "architecture/widget").mkdir(parents=True)
    (out / "architecture/widget/issues.md").write_text("| ISS-77 | q | x | y | open | |\n")
    cfg = load_yaml(fresh / "architecture/config.yaml")
    assert 77 in IssueNumbers(fresh, cfg, branch_texts=[], out=out).used
    assert 77 not in IssueNumbers(fresh, cfg, branch_texts=[]).used
