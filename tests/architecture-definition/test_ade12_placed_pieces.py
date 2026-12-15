"""ADE11 (ADA.R40 outcomes `same` and `another`), ADE12 (ADA.R118 outcome per placed piece, the decision with no
options held; ADA.R119 the placed choice kept with a doubt) and ADE40 (system part: the interaction allocated to its
interface) on the system level run after the placement of the fixture's existing design, on recorded replies.

The replies that name a placed item are written by the test from the placement ledger (the identifiers are drawn by
the placement, not fixed in a file); the calls whose reply holds nothing are listed in `placed-defaults.txt`."""
import json
import shutil

import pytest
import yaml

from archdef.common import load_yaml
from test_ade5_6_7_12_levels import FIX, HERE, MAP, run_system
from test_ade10_placement import place

R = HERE / "fixtures/replies/system"
LEDGER = "architecture/widget/placement/pieces.yaml"


@pytest.fixture
def placed(tmp_path):
    dst = tmp_path / "project"
    shutil.copytree(FIX, dst)
    for lv in ("system", "pl", "ps"):
        (dst / f"syr/graph/widget-{lv}.yaml").unlink()
    for d in ("ledgers", "gate", "answers", "views", "ral", "swc", "compare", "check"):
        shutil.rmtree(dst / "architecture/widget" / d, ignore_errors=True)
    (dst / "architecture/widget/issues.md").unlink()
    shutil.rmtree(dst / "spec")
    assert place(dst, tmp_path / "out") == 0
    led = load_yaml(tmp_path / "out" / LEDGER)
    return dst, {p["id"]: p for p in led["pieces"]}


def write_map(tmp_path, replies):
    """The map of the system level: the recorded replies of the fixture, the generated ones, the empty ones."""
    m = load_yaml(MAP)["calls"]
    calls = {k: {**v, "reply": str(R / v["reply"])} for k, v in m.items()}
    use = {"input_tokens": 1000, "output_tokens": 100}
    for n in (R / "placed-defaults.txt").read_text().split():
        calls[n] = {"reply": str(R / "empty.yaml"), "usage": use}
    for n, body in replies.items():
        f = tmp_path / "gen" / f"{n}.yaml"
        f.parent.mkdir(exist_ok=True)
        f.write_text(yaml.safe_dump(body))
        calls[n] = {"reply": str(f), "usage": use}
    mp = tmp_path / "placed-map.yaml"
    mp.write_text(yaml.safe_dump({"calls": calls}))
    return mp


def items_of(out, lv):
    p = out / f"syr/graph/widget-{lv}.yaml"
    return {i["id"]: i for i in (load_yaml(p) or {}).get("items") or []} if p.is_file() else {}


def all_items(out):
    return {k: v for lv in ("system", "pl", "ps") for k, v in items_of(out, lv).items()}


def scen_pieces(pieces):
    return [p for p in pieces.values() if p["anchor"].endswith("#scenario")]


def replies_of(pieces):
    ops = scen_pieces(pieces)
    same, another = (next(p for p in ops if p["level"] == lv) for lv in ("ps", "pl"))
    dec = pieces["P03"]["items"][0]
    sysplaced = [p for p in pieces.values() if p["outcome"] == "placed" and p.get("level") == "system"]
    return {
        "system-opscen-all": {
            "items": [{"key": "s1", "kind": "context", "subtype": "operational-scenario",
                       "text": "The host starts a tone and waits until it is stable.", "status": "draft"}],
            "outcomes": [{"piece": same["id"], "outcome": "same", "item": "key:s1"},
                         {"piece": another["id"], "outcome": "another"}]},
        "system-oldec-all": {"items": [{"id": dec, "choice": "The processor software.",
                                        "rationale": "The load is low enough."}]},
        "system-takeup-all": {"outcomes": [{"piece": p["id"], "outcome": "taken-up", "item": p["items"][0]}
                                           for p in sysplaced]},
    }


def test_placed_operational_scenarios_same_and_another(placed, tmp_path):
    """ADE11: the one equal to a system scenario replaced, the other moved to `system` as a draft with a doubt."""
    project, pieces = placed
    mp = write_map(tmp_path, replies_of(pieces))
    assert run_system(project, tmp_path / "out", f"replay:{mp}") == 0
    its = all_items(tmp_path / "out")
    same = next(p for p in scen_pieces(pieces) if p["level"] == "ps")
    other = next(p for p in scen_pieces(pieces) if p["level"] == "pl")
    sysop = next(i for i in its.values() if i.get("replaces") == [same["items"][0]])
    assert (sysop["subtype"], sysop.get("level", "system")) == ("operational-scenario", "system")
    assert {"ref": same["anchor"], "rev": "a1b2c3d", "role": "placed", "piece": same["id"]} in sysop["source"]
    assert its[same["items"][0]]["status"] == "superseded"
    moved = items_of(tmp_path / "out", "system")[other["items"][0]]
    assert moved.get("status", "draft") == "draft" and other["items"][0] not in items_of(tmp_path / "out", "pl")
    doubts = load_yaml(tmp_path / "out/architecture/widget/gate/g1-doubts.yaml")["raised"]
    assert [d for d in doubts if d["items"] == [other["items"][0]] and d["cause"].startswith("operational scenario")]


def test_a_changed_choice_of_a_placed_decision_is_kept_with_a_doubt(placed, tmp_path):
    """ADE12, ADA.R119."""
    project, pieces = placed
    dec = pieces["P03"]["items"][0]
    before = all_items(tmp_path / "out")[dec]["choice"]
    mp = write_map(tmp_path, replies_of(pieces))
    assert run_system(project, tmp_path / "out", f"replay:{mp}") == 0
    after = items_of(tmp_path / "out", "system")[dec]
    assert after["choice"] == before and after["rationale"] == "The load is low enough."
    d = [x for x in load_yaml(tmp_path / "out/architecture/widget/gate/g1-doubts.yaml")["raised"]
         if x["items"] == [dec] and x["cause"] == "placed choice changed"]
    assert len(d) == 1 and d[0]["recommendation"] == "b" and "The processor software." in d[0]["options"][1]["text"]


def test_every_placed_piece_of_the_level_has_one_outcome_in_the_ledger(placed, tmp_path):
    """ADE12, ADA.R118: one row per placed piece of level system; the decision with no options held by the check."""
    project, pieces = placed
    mp = write_map(tmp_path, replies_of(pieces))
    assert run_system(project, tmp_path / "out", f"replay:{mp}") == 0
    rows = load_yaml(tmp_path / "out/architecture/widget/ledgers/placed-outcomes.yaml")["outcomes"]
    want = sorted(p["id"] for p in pieces.values() if p["outcome"] == "placed" and p.get("level") == "system")
    got = sorted(r["piece"] for r in rows if r["stage"] == "takeup")
    assert got == want and len(got) == len(set(got))
    dec = pieces["P03"]["items"][0]
    fails = load_yaml(tmp_path / "out/architecture/widget/check/failures.yaml")["rules"]["decision-options"]
    held = json.dumps(fails)
    assert dec in held and "placed" in fails
    p05 = pieces["P05"]                                    # the one with no options, held at the placement
    assert p05["outcome"] == "placed" and "no options" in p05["note"]
    gap = all_items(tmp_path / "out")[p05["items"][0]]
    assert (gap["kind"], gap.get("subtype")) == ("issue", "gap")
