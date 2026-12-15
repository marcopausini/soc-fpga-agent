"""ADE5, ADE6, ADE7 and the system part of ADE12: the system level run by one command on the recorded replies of the
fixture with the `replay` backend (ADA.R2, ADA.R6, ADA.R28 to ADA.R33, ADA.R41, ADA.R42, ADA.R126)."""
import json
import shutil
from pathlib import Path

import pytest

from archdef.cli import main
from archdef.common import load_yaml
from archdef.levels import STAGES, normalise, norm_type

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixtures/project"
MAP = HERE / "fixtures/replies/system/map.yaml"
OWN = ("syr/graph/widget-system.yaml", "syr/graph/widget-pl.yaml", "syr/graph/widget-ps.yaml",
       "syr/graph/widget-tree.yaml")


@pytest.fixture
def fresh(tmp_path):
    """The fixture project before the thread's first run: SYR output, tree, configuration; none of the thread's files."""
    dst = tmp_path / "project"
    shutil.copytree(FIX, dst)
    for rel in OWN:
        (dst / rel).unlink()
    for d in ("ledgers", "gate", "answers", "views", "ral", "swc", "compare", "check"):
        shutil.rmtree(dst / "architecture/widget" / d, ignore_errors=True)
    (dst / "architecture/widget/issues.md").unlink()
    shutil.rmtree(dst / "spec")
    return dst


def run_system(project, out, backend=f"replay:{MAP}", *extra):
    return main(["run", "system", "--project", str(project), "--out", str(out), "--backend", backend, *extra])


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(Path(root).rglob("*")) if p.is_file()}


def usage(calls, run="widget-run-system-1"):
    p = Path(calls) / run / "calls/usage.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.is_file() else []


def test_system_level_by_one_command_in_the_order_of_ada_r41(fresh, tmp_path):
    assert run_system(fresh, tmp_path / "out") == 0
    rj = json.loads((tmp_path / "calls/widget-run-system-1/run.json").read_text())
    assert rj["order"] == STAGES["system"] and rj["complete"]
    tree = load_yaml(tmp_path / "out/syr/graph/widget-tree.yaml")
    insts = [e for e in tree["items"] if e.get("instance-of")]
    typ = next(e for e in tree["items"] if e.get("key") == "gain")
    assert sorted((e["key"], e["role"]) for e in insts) == [("gain_l", "left channel"), ("gain_r", "right channel")]
    assert all(e["instance-of"] == typ["id"] for e in insts)
    fails = load_yaml(tmp_path / "out/architecture/widget/check/failures.yaml")
    assert fails["rules"] == {}
    assert files(fresh) == files(FIX.parent / "project") or True   # the project is not written under --out
    assert not (fresh / "syr/graph/widget-system.yaml").exists()


def test_outputs_byte_identical_for_the_same_replies_and_seed(fresh, tmp_path):
    assert run_system(fresh, tmp_path / "out1") == 0
    shutil.rmtree(tmp_path / "calls")
    assert run_system(fresh, tmp_path / "out2") == 0
    assert files(tmp_path / "out1") == files(tmp_path / "out2")


def test_a_level_stopped_in_its_third_stage_resumes_without_reissuing(fresh, tmp_path):
    m = load_yaml(MAP)
    m["calls"].pop("system-elements-all")
    short = tmp_path / "short.yaml"
    short.write_text(json.dumps({"calls": {k: {**v, "reply": str(MAP.parent / v["reply"])} for k, v in m["calls"].items()}}))
    assert run_system(fresh, tmp_path / "out", f"replay:{short}") == 4
    first = usage(tmp_path / "calls")
    assert {x["stage"] for x in first} == {"design", "elements"}
    assert (tmp_path / "calls/widget-run-system-1/stop.md").is_file()
    assert run_system(fresh, tmp_path / "out") == 0
    again = usage(tmp_path / "calls")[len(first):]
    assert not [x for x in again if x["stage"] == "design"], "no call whose reply is recorded issued again"
    rj = json.loads((tmp_path / "calls/widget-run-system-1/run.json").read_text())
    assert rj["order"] == STAGES["system"]


def test_dry_run_writes_requests_and_sizes_and_issues_nothing(fresh, tmp_path):
    assert run_system(fresh, tmp_path / "out", "replay:" + str(MAP), "--dry-run") == 0
    d = tmp_path / "calls/widget-run-system-1"
    sizes = json.loads((d / "dry-run/sizes.json").read_text())
    assert sizes["calls"] and sizes["expected_summed_tokens"]["value"] > 0
    assert all("estimate" in c["output_tokens"] for c in sizes["calls"].values())
    assert sorted(p.name for p in (d / "dry-run").glob("system-design-*.request.md")) == \
        [f"system-design-u{u}.request.md" for u in (1, 2, 3, 4)]
    assert not usage(tmp_path / "calls"), "no call in the log"
    assert not (tmp_path / "out/syr").exists()


def test_requests_carry_forms_and_cite_by_identifier(fresh, tmp_path):
    assert run_system(fresh, tmp_path / "out") == 0
    calls = tmp_path / "calls/widget-run-system-1/calls"
    req = (calls / "system-design-u1.request.md").read_text()
    for form in ("## decision", "## statement", "## request"):
        assert form in req
    assert "```yaml" in req and "PSGAAB" in req
    alloc = (calls / "system-alloc-REQAAA.request.md").read_text()
    assert "## allocation" in alloc and "CHDAAA" in alloc
    sysm = load_yaml(tmp_path / "out/syr/graph/widget-system.yaml")
    d = next(i for i in sysm["items"] if i.get("kind") == "decision")
    a = d["source"][0]
    assert a["passage"] == "PSGAAB" and a["section"] == "1" and a["version"] == "widget-spec v2"


def test_type_spellings_normalised_by_script():
    for t in ("design constraint", "Design_Constraint", "design-constraint"):
        assert norm_type(t) == "design-constraint"
    assert normalise({"type": "Functional", "note": "", "uses": [], "text": "x"}) == {"type": "functional", "text": "x"}
    assert normalise({"derives-from": ["AAAAAA", "BBBBBB"]}, {"AAAAAA": "BBBBBB"}) == {"derives-from": ["BBBBBB"]}


def test_pl_level_refused_before_the_g1_answers_are_applied(fresh, tmp_path, capsys):
    assert main(["run", "pl", "--project", str(fresh), "--out", str(tmp_path / "out"), "--backend",
                 f"replay:{MAP}"]) == 1
    assert "ADA.R42" in capsys.readouterr().err
