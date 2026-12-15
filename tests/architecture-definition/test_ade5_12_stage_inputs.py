"""ADE5 and ADE12 (corrective action CA-5 of WI-033, under AEP.R11): the inputs of every call stage of the three levels
(ADA.R29, ADA.R41) and the split of a batched stage by the reply bound (ADA.R23), on the fixture after its placement,
each level run by one command on the `fake` backend, which ignores the inputs; the requests the issuer wrote are read
back.

Each request holds a non-empty `items.yaml`, but that of a `design` unit whose passages no item cites (unit 1 of the
fixture), which works on its passages alone, and that of the `struct` call of a module no live item names (the module
`gain` of the fixture: the holds of the system level's checks that named it are held at once in the PL file and lifted
when the PL level starts, ADA.R59 as amended by CA-14 of WI-033), which works on its element of the product tree (also the call of an instance of the module `tone`); at the system level, where the source is the passage records of the
thread, a non-empty `passages.yaml`; at every level the passages its items cite; a unit that works on a list of items
or pieces names them in `work`, and each of them is in exactly one call of its stage."""
import re
from pathlib import Path

import pytest
import yaml

from archdef.common import load_yaml
from archdef.levels import STAGES, SCRIPT
from test_ade5_6_7_12_levels import run_system
from test_ade11_12_pl_ps import g1_applied
from test_ade12_placed_pieces import placed, replies_of, write_map  # noqa: F401  (fixture)
from archdef import calls as K
from archdef.cli import main

HERE = Path(__file__).resolve().parent
R = HERE / "fixtures/replies"
CALL_STAGES = {lv: [s for s in STAGES[lv] if s not in SCRIPT and s not in ("proposals", "compare")]
               for lv in STAGES}
SOURCE = {"design", "elements", "alloc", "opscen", "scen", "oldec", "takeup"}   # system stages that cite passages


class Scripted(dict):
    """The calls of a `fake` script, with an empty reply for a call it does not name (the placed pieces give the
    fixture calls its recorded replies do not name: a flow drawn by the placement, the corrective call of a rule);
    a part of a split call (`<name>.p1`) is looked up under its name before the split, as the `fake` backend does."""
    EMPTY = {"replies": [{"yaml": {}}] * 2}

    def get(self, k, default=None):
        return super().get(k) or (None if "." in k else self.EMPTY)


@pytest.fixture(autouse=True)
def empty_by_default(monkeypatch):
    orig = K.Backends.from_option.__func__

    def from_option(cls, option, spawn=None):
        b = orig(cls, option, spawn)
        b.map = Scripted(b.map)
        return b
    monkeypatch.setattr(K.Backends, "from_option", classmethod(from_option))


def cited_passages(it):
    """The passages an item cites: its source anchors and the evidence `passage:<id>` of its options."""
    out = [a["passage"] for a in it.get("source") or [] if isinstance(a, dict) and a.get("passage")]
    return out + re.findall(r"passage:([A-Z2-9]{6})", str(it.get("options") or ""))


def fake_of(replay, tmp_path, name):
    """A `fake` script from a replay map: each call's recorded reply, twice (a retry)."""
    m = load_yaml(replay)["calls"]
    calls = {}
    for k, v in m.items():
        p = Path(v["reply"])
        body = load_yaml(p if p.is_absolute() else Path(replay).parent / p) or {}
        calls[k] = {"replies": [{"yaml": body, "usage": v.get("usage")}] * 2}
    f = tmp_path / f"{name}.fake.yaml"
    f.write_text(yaml.safe_dump({"calls": calls}))
    return f


def bound(project, reply):
    p = project / "architecture/config.yaml"
    cfg = load_yaml(p)
    cfg["bounds"]["reply"].update(reply)
    p.write_text(yaml.safe_dump(cfg, sort_keys=False))


def requests(calls, run):
    """{call name: {input name: parsed YAML}} of the requests the issuer wrote in the run folder."""
    out = {}
    for f in sorted((calls / run / "calls").glob("*.request.md")):
        blocks = re.findall(r'<input name="([^"]+)">\n(.*?)\n</input>', f.read_text(encoding="utf-8"), re.S)
        out[f.name[:-len(".request.md")]] = {n: yaml.safe_load(t) for n, t in blocks}
    return out


def of_stage(reqs, level, stage):
    return {n: r for n, r in reqs.items() if n.split(".")[0].startswith(f"{level}-{stage}-")}


def of_level(pieces, out, level):
    """The placed pieces of a level: the ledger's level, else that of the piece's first item (ADA.R117)."""
    where = {i["id"]: lv for lv in STAGES for i in (load_yaml(out / f"syr/graph/widget-{lv}.yaml") or {}).get("items")
             or []} if out else {}
    return {p["id"] for p in pieces.values() if p["outcome"] == "placed"
            and (p.get("level") or where.get(p["items"][0])) == level}


def run_all(project, tmp_path):
    """The system level, the G1 answers applied by the stand-in, the PL and PS levels, on the fake backend."""
    out = tmp_path / "out"
    sysmap = fake_of(write_map(tmp_path, replies_of(project[1])), tmp_path, "system")
    assert run_system(project[0], out, f"fake:{sysmap}") == 0
    g1_applied(project[0], out)
    for lv in ("pl", "ps"):
        fk = fake_of(R / lv / "map.yaml", tmp_path, lv)
        assert main(["run", lv, "--project", str(project[0]), "--out", str(out), "--backend", f"fake:{fk}"]) == 0
    calls = tmp_path / "calls"
    return {lv: requests(calls, f"widget-run-{lv}-1") for lv in ("system", "pl", "ps")}


@pytest.fixture
def ran(placed, tmp_path):
    return run_all(placed, tmp_path), placed[1], tmp_path


def test_every_call_of_every_call_stage_carries_its_items_and_passages(ran):
    reqs, _, _ = ran
    for lv, stages in CALL_STAGES.items():
        for st in stages:
            calls = of_stage(reqs[lv], lv, st)
            assert calls, f"{lv} {st}: no call on the placed fixture"
            for name, r in calls.items():
                its = (r["items.yaml"] or {}).get("items") or []
                pas = {p["id"] for p in (r["passages.yaml"] or {}).get("passages") or []}
                if st == "design" and not its:          # a unit whose passages no item cites: the passages alone
                    assert r["passages.yaml"]["passages"] and name == "system-design-u1", name
                elif st == "struct" and not its:        # a module no live item names: its tree element (CA-14)
                    assert name in ("pl-struct-gain", "pl-struct-tone-WJD873"), name
                    assert (r["product-tree.yaml"] or {}).get("items"), name
                else:
                    assert its, f"{name}: empty items.yaml"
                assert {p for it in its for p in cited_passages(it)} <= pas, f"{name}: a cited passage missing"
                if lv == "system" and st in SOURCE:
                    assert pas, f"{name}: empty passages.yaml"
                assert (r["product-tree.yaml"] or {}).get("items"), f"{name}: no product tree"


def test_each_item_or_piece_of_a_stage_is_in_exactly_one_call(ran):
    reqs, pieces, tmp_path = ran
    seen = {}
    for lv in CALL_STAGES:
        for st in CALL_STAGES[lv]:
            for name, r in of_stage(reqs[lv], lv, st).items():
                for w in (r["unit.yaml"] or {}).get("work") or []:
                    seen.setdefault((lv, st), []).append(w)
    for k, ws in seen.items():
        assert len(ws) == len(set(ws)), f"{k}: {sorted(w for w in ws if ws.count(w) > 1)} in more than one call"
    graph = {i["id"]: i for i in load_yaml(tmp_path / "out/syr/graph/widget-system.yaml")["items"]}
    placed_decs = {i for p in pieces.values() if p["outcome"] == "placed" and p.get("level") == "system"
                   for i in p["items"] if graph.get(i, {}).get("kind") == "decision"}
    assert set(seen[("system", "oldec")]) == placed_decs and placed_decs
    assert set(seen[("system", "takeup")]) == of_level(pieces, tmp_path / "out", "system")
    ops = {p["id"] for p in pieces.values() if p["anchor"].endswith("#scenario")}
    assert set(seen[("system", "opscen")]) == ops                         # the placed ones of the PL and PS levels
    # the derive calls give each placed piece of the PL level to one module or to the PL-wide group
    assert set(seen[("pl", "derive")]) <= of_level(pieces, tmp_path / "out", "pl") and seen[("pl", "derive")]


def test_a_batched_stage_split_by_its_reply_bound(placed, tmp_path):
    """ADA.R23: the placed pieces of the system level over the bound of `takeup` (2 pieces) and the placed decisions
    over that of `oldec` (1 decision) in more calls, each within its bound, each piece or decision in one of them."""
    project, pieces = placed
    bound(project, {"takeup": {"piece": 2}, "oldec": {"decision": 1}})
    out = tmp_path / "out"
    sysmap = fake_of(write_map(tmp_path, replies_of(pieces)), tmp_path, "system")
    assert run_system(project, out, f"fake:{sysmap}") == 0
    reqs = requests(tmp_path / "calls", "widget-run-system-1")
    sysplaced = of_level(pieces, out, "system")
    for st, n, want in (("takeup", 2, sysplaced), ("oldec", 1, None)):
        calls = of_stage(reqs, "system", st)
        works = [r["unit.yaml"]["work"] for r in calls.values()]
        assert len(calls) > 1 and all(c.startswith(f"system-{st}-all.p") for c in calls)
        assert all(0 < len(w) <= n for w in works)
        flat = [x for w in works for x in w]
        assert len(flat) == len(set(flat))
        if want is not None:
            assert set(flat) == want
        for r in calls.values():                         # each part carries the items of its own work only
            ids = {i["id"] for i in r["items.yaml"]["items"]}
            if st == "takeup":
                assert {i for v in r["unit.yaml"]["pieces"] for i in v["items"]} <= ids
            else:
                assert set(r["unit.yaml"]["work"]) <= ids
