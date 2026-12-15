"""ADE12 (PL and PS parts), ADE11 (ADA.R111 part) and ADE20 (lock part): the PL and PS levels on recorded replies after
the G1 answers applied in evaluation mode with a stand-in's approval row (ADA.R41 to ADA.R44, ADA.R111, ADA.R120)."""
import json
import shutil
import threading

import yaml

from archdef import config as CF, levels as LV
from archdef.cli import main
from archdef.common import load_yaml, sha256_text
from archdef.levels import STAGES
from archdef.store import Store
from test_ade5_6_7_12_levels import HERE, fresh, run_system  # noqa: F401  (fixture)

R = HERE / "fixtures/replies"


def g1_applied(project, out):
    """The G1 answers as `archdef answers G1` leaves them in evaluation mode: the stand-in's approval row and the
    snapshot of the system level (ADA.R42, ADA.R43)."""
    cfg = CF.Config(project, CF.load(project), out)
    store = Store(project, cfg, out)
    snap = LV.take_snapshot(cfg, store, out.parent / "snapshot-g1")
    store.write("architecture/widget/ledgers/applied-g1.yaml", yaml.safe_dump({
        "gate": "g1", "answers": "architecture/widget/answers/g1.md",
        "approval": {"by": "stand-in", "row": "approval", "text": "Approved as a set (stand-in)."}, "rows": [],
        "snapshot": snap}))
    return snap


def run(level, project, out):
    return main(["run", level, "--project", str(project), "--out", str(out), "--backend",
                 f"replay:{R / level / 'map.yaml'}"])


def ready(fresh, tmp_path):
    assert run_system(fresh, tmp_path / "out") == 0
    return g1_applied(fresh, tmp_path / "out")


def test_pl_and_ps_levels_by_one_command_each(fresh, tmp_path, capsys):
    snap = ready(fresh, tmp_path)
    sys_before = (tmp_path / "out/syr/graph/widget-system.yaml").read_bytes()
    assert run("pl", fresh, tmp_path / "out") == 0
    assert run("ps", fresh, tmp_path / "out") == 0
    for lv in ("pl", "ps"):
        rj = json.loads((tmp_path / f"calls/widget-run-{lv}-1/run.json").read_text())
        assert rj["order"] == STAGES[lv] and rj["complete"]
        assert rj["snapshot"]["files"] == snap["files"]                       # ADA.R43: hashes recorded
    assert (tmp_path / "out/syr/graph/widget-system.yaml").read_bytes() == sys_before   # read from the snapshot
    tree = load_yaml(tmp_path / "out/syr/graph/widget-tree.yaml")
    tone = next(e for e in tree["items"] if e.get("key") == "tone")
    f = tree["fields"][tone["id"]]
    assert [m["name"] for m in f["methods"]] == ["set_step"]                # ADA.R44: methods from the PS level only
    assert "note" not in f
    summ = (tmp_path / "calls/widget-run-pl-1/summary.md").read_text()
    assert "field methods of the PL module" in summ
    assert "operational scenario at level pl not written (ADA.R111)" in summ
    loss = load_yaml(tmp_path / "out/architecture/widget/compare/losses.yaml")["modules"]["gain"]   # ADA.R65
    assert loss["claimed_not_fixed"] == ["/parameters[FIFO_DEPTH]/value"]
    pl = load_yaml(tmp_path / "out/syr/graph/widget-pl.yaml")
    assert not [i for i in pl["items"] if i.get("subtype") == "operational-scenario"]
    assert {i.get("basis") for i in pl["items"] if i.get("kind") == "requirement"} == {"derived"}
    # the recorded replies leave nothing held: the `spec.yaml` of each module passes `spec-schema`, the views have content
    assert load_yaml(tmp_path / "out/architecture/widget/check/failures.yaml")["rules"] == {}


def test_a_changed_snapshot_refuses_the_level(fresh, tmp_path, capsys):
    snap = ready(fresh, tmp_path)
    p = tmp_path / "snapshot-g1/widget-system.yaml"
    p.write_text(p.read_text() + "\n# changed\n")
    assert run("pl", fresh, tmp_path / "out") == 1
    assert "ADA.R43" in capsys.readouterr().err


def test_both_orders_give_the_same_tree_and_the_locks_never_overlap(fresh, tmp_path):
    ready(fresh, tmp_path)
    base = tmp_path / "out"
    trees = []
    for n, order in enumerate((("pl", "ps"), ("ps", "pl"))):
        out = tmp_path / f"o{n}"
        shutil.copytree(base, out)
        shutil.rmtree(tmp_path / "calls", ignore_errors=True)
        for lv in order:
            assert run(lv, fresh, out) == 0
        trees.append(load_yaml(out / "syr/graph/widget-tree.yaml"))
    assert trees[0] == trees[1]
    # both levels at once (ADA.R120): the spans from `assemble` to the end never overlap
    out = tmp_path / "both"
    shutil.copytree(base, out)
    shutil.rmtree(tmp_path / "calls", ignore_errors=True)
    rc = {}
    ts = [threading.Thread(target=lambda lv=lv: rc.__setitem__(lv, run(lv, fresh, out))) for lv in ("pl", "ps")]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert rc == {"pl": 0, "ps": 0}
    spans = sorted((s["acquired"], s["released"]) for lv in ("pl", "ps") for s in
                   json.loads((tmp_path / f"calls/widget-run-{lv}-1/run.json").read_text())["lock"])
    assert len(spans) == 2 and spans[0][1] <= spans[1][0]
    assert load_yaml(out / "syr/graph/widget-tree.yaml") == trees[0]
    nums = [i["iss"] for lv in ("pl", "ps") if (out / f"syr/graph/widget-{lv}.yaml").is_file()
            for i in load_yaml(out / f"syr/graph/widget-{lv}.yaml")["items"] if i.get("kind") == "issue"]
    assert len(nums) == len(set(nums))
