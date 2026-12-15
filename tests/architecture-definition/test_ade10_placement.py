"""ADE10: placement of the fixture's existing design on recorded replies (ADA.R34 to ADA.R39, ADA.R115, ADA.R117)."""
import shutil

from archdef.checks import run as CR
from archdef.cli import check_inputs, config, main
from archdef.common import load_yaml
import pytest

from test_ade5_6_7_12_levels import FIX, HERE

MAP = HERE / "fixtures/replies/place/map.yaml"
PL = "out/architecture/widget/placement"


@pytest.fixture
def fresh(tmp_path):
    """The fixture project with its containers (the tree additions) and its selection, before placement."""
    dst = tmp_path / "project"
    shutil.copytree(FIX, dst)
    for lv in ("system", "pl", "ps"):
        (dst / f"syr/graph/widget-{lv}.yaml").unlink()
    for d in ("ledgers", "gate", "answers", "views", "ral", "swc", "compare", "check"):
        shutil.rmtree(dst / "architecture/widget" / d, ignore_errors=True)
    (dst / "architecture/widget/issues.md").unlink()
    shutil.rmtree(dst / "spec")
    return dst


def place(project, out, *extra):
    return main(["place", "--project", str(project), "--out", str(out), "--backend", f"replay:{MAP}", *extra])


def items(tmp_path):
    out = {}
    for lv in ("system", "pl", "ps"):
        p = tmp_path / f"out/syr/graph/widget-{lv}.yaml"
        for it in (load_yaml(p) or {}).get("items") or [] if p.is_file() else []:
            out[it["id"]] = {**it, "_lv": lv}
    return out


def test_placement_of_the_fixture(fresh, tmp_path):
    assert place(fresh, tmp_path / "out") == 0
    led = load_yaml(tmp_path / PL / "pieces.yaml")
    rows = {r["id"]: r for r in led["pieces"]}
    assert len(rows) == 40 and all(r.get("outcome") in ("placed", "excluded", "referenced") for r in rows.values())
    # ADA.R35: exclusions and retired grounds by script; register pieces referenced
    for pid in ("P31", "P32", "P33"):
        assert rows[pid]["outcome"] == "excluded" and rows[pid]["by"] == "script"
    assert rows["P30"]["retired"] == "bus version 1" and rows["P30"]["by"] == "script"
    assert rows["P10"]["outcome"] == rows["P13"]["outcome"] == "referenced"
    assert rows["P36"]["outcome"] == "excluded" and rows["P36"]["by"] == "call"
    its = items(tmp_path)
    placed = [r for r in rows.values() if r["outcome"] == "placed"]
    for r in placed:
        for iid in r.get("items") or []:
            it = its[iid]
            assert it.get("status", "draft") == "draft"
            assert {"ref": r["anchor"], "rev": "a1b2c3d", "role": "placed", "piece": r["id"]} in it["source"]
    # ADA.R117: the level of the item from its piece's element; none named: held
    assert its[rows["P12"]["items"][0]]["_lv"] == "pl"
    assert its[rows["P01"]["items"][0]]["_lv"] == "system"
    p28 = rows["P28"]["items"][0]
    holds = [i for i in its.values() if i.get("kind") == "issue" and i["text"].startswith("Placement holds")]
    assert any(p28 in h["concerns"] and "no element named" in h["text"] for h in holds)
    # ADA.R38: one hold per level, element and cause
    keys = [(h["_lv"], h["text"]) for h in holds]
    assert len(keys) == len(set(keys)) == 2
    # ADA.R115: the placed step's undeclared callee a draft method of its module
    tree = load_yaml(tmp_path / "out/syr/graph/widget-tree.yaml")
    meths = [m for f in tree["fields"].values() for m in f.get("methods") or []]
    assert any(m["name"] == "restore" and m["status"] == "draft" for m in meths)
    # ADA.R37: the fixes after placement and the link moves
    d3, r3 = rows["P03"]["items"]
    assert "realizes" not in its[d3]
    r29, a29 = rows["P29"]["items"]
    assert "derives-from" not in its[r29] and its[a29]["concerns"] == [r29]
    a37 = rows["P37"]["items"][1]
    assert its[a37]["concerns"] == ["TONEPL"]
    assert rows["P27"]["outcome"] == "excluded" and rows["P27"]["reason"] == "concerns no item"
    p04, p11 = rows["P04"]["items"][0], rows["P11"]["items"][0]
    assert its[rows["P05"]["items"][0]]["concerns"] == [p11] and p04 != p11
    assert all(i.get("iss") for i in its.values() if i.get("kind") == "issue")
    nums = [i["iss"] for i in its.values() if i.get("kind") == "issue"]
    assert len(nums) == len(set(nums))
    # Coverage of the selection: passes; a piece removed from the outcomes fails it
    cfg = config(fresh)
    assert not CR.run(check_inputs(fresh, cfg, tmp_path / "out"), only={"selection-coverage"})["fail"]["selection-coverage"]
    inp = check_inputs(fresh, cfg, tmp_path / "out")
    inp.pieces["pieces"][5].pop("outcome")
    assert CR.run(inp, only={"selection-coverage"})["fail"]["selection-coverage"]


def test_the_same_sample_for_the_same_seed(fresh, tmp_path):
    assert place(fresh, tmp_path / "out1") == 0
    shutil.rmtree(tmp_path / "calls")
    assert place(fresh, tmp_path / "out2") == 0
    s1, s2 = (load_yaml(tmp_path / f"out{n}/architecture/widget/placement/sample.yaml") for n in (1, 2))
    assert s1 == s2 and len(s1["pieces"]) == 30 and all(p["anchor"] for p in s1["pieces"])


def test_the_brief_lists_every_kind_and_asks_the_level(fresh, tmp_path):
    assert place(fresh, tmp_path / "out", "--dry-run") == 0
    req = next((tmp_path / "calls").glob("widget-place-1/dry-run/place-batch-1.request.md")).read_text()
    for k in ("requirement", "parameter", "decision", "context", "issue", "scenario"):
        assert k in req
    assert "level" in req


def test_a_placed_item_passes_the_check_schema(fresh, tmp_path):
    """CA-3 defect 1: a placed item's anchor in the graph schema's form `{ref, rev, role}` (placed-anchor)."""
    assert place(fresh, tmp_path / "out") == 0
    its = items(tmp_path)
    placed = [i for i in its.values() if any(s.get("role") == "placed" for s in i.get("source") or [])]
    assert placed
    res = CR.run(check_inputs(fresh, config(fresh), tmp_path / "out"), only={"schema"})
    bad = [f for f in res["fail"]["schema"] if "/source/" in str(f)]
    assert not bad, bad
