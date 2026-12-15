"""CA-12 of WI-033: the defects of the L2 PL and PS levels and of the G2 gate that the specification settles as harness
defects.

- ADA.R52: the assembly writes an issue in the graph file of its level. At the PL and PS levels the assembly wrote its
  own level file only, so an issue it moved to the other level was lost from its file, and an issue of the other
  level's file moved to its own level was written twice.
- AD §5 "Outcome at a level": the level a reuse candidate belongs to gives it one outcome; the outcome another level
  gives a mixed piece neither replaces it in the ledger of placed outcomes nor resolves the piece for the level.

Made-up fixtures only.
"""
import yaml

from archdef import calls as K, config as CF, levels as LV
from archdef.common import load_yaml
from archdef.store import Store
from test_ade11_12_pl_ps import ready, run
from test_ade5_6_7_12_levels import fresh  # noqa: F401  (fixture)

GRAPH = "syr/graph/widget-{}.yaml"


def tree_module(project, out, key):
    for p in (out / "syr/graph/widget-tree.yaml", project / "syr/product-tree.yaml"):
        for e in (load_yaml(p) or {}).get("items") or [] if p.is_file() else []:
            if e.get("key") == key and e.get("kind") == "element":
                return e["id"]
    raise AssertionError(key)


def ids_in(out, lv):
    return [i["id"] for i in load_yaml(out / GRAPH.format(lv))["items"]]


# ---------------------------------------------------------------------------------------------- ADA.R52

def test_an_issue_of_the_ps_file_moved_to_the_pl_level_is_kept_once(fresh, tmp_path):
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    assert run("ps", fresh, out) == 0
    gain = tree_module(fresh, out, "gain")
    p = out / GRAPH.format("ps")
    doc = load_yaml(p)
    doc["items"].append({"id": "ISSZZZ", "kind": "issue", "subtype": "gap", "iss": "ISS-900",
                         "text": "A made-up issue of the PS level on a PL module.", "concerns": [gain]})
    p.write_text(yaml.safe_dump(doc, sort_keys=False))
    assert run("pl", fresh, out) == 0
    where = [lv for lv in ("pl", "ps") for i in ids_in(out, lv) if i == "ISSZZZ"]
    assert where == ["pl"]                                   # in the file of its level, once


def test_an_issue_the_ps_level_moves_to_the_pl_level_is_not_lost(fresh, tmp_path):
    """The PS level's assembly gives an issue of its file that concerns a PL module the level `pl`: written in the PL
    file, not dropped from both."""
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    assert run("pl", fresh, out) == 0
    gain = tree_module(fresh, out, "gain")
    cfg = CF.Config(fresh, CF.load(fresh), out)
    store = Store(fresh, cfg, out)
    rf = K.RunFolder(tmp_path / "calls", "widget", "run-ps", 7)
    mg = LV.Merger(cfg, store, rf, "ps", False)
    mg.levels["ps"]["items"].append({"id": "ISSZZY", "kind": "issue", "subtype": "gap", "iss": "ISS-901",
                                     "text": "A made-up hold of the PS level on a PL module.", "concerns": [gain]})
    mg.write()
    lv = LV.Level(cfg, store, K.Issuer(rf, cfg, K.Backends.from_option("cli"), "run-ps", "test"), "ps")
    lv.assemble(LV.Merger(cfg, store, rf, "ps", False))
    where = [x for x in ("pl", "ps") for i in ids_in(out, x) if i == "ISSZZY"]
    assert where == ["pl"]


def test_an_issue_of_the_ps_level_on_a_system_element_stays_in_its_file(fresh, tmp_path):
    """A hold that the assembly levels `system` (it concerns the thread's PL element) is kept in the PS file, not
    dropped; the system file and the snapshot unchanged (ADA.R43). Where it belongs is the lead's question (CA-12)."""
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    assert run("ps", fresh, out) == 0                       # the PS file holds other items
    sys_before = (out / GRAPH.format("system")).read_bytes()
    cfg = CF.Config(fresh, CF.load(fresh), out)
    store = Store(fresh, cfg, out)
    rf = K.RunFolder(tmp_path / "calls", "widget", "run-ps", 7)
    mg = LV.Merger(cfg, store, rf, "ps", False)
    mg.levels["ps"]["items"].append({"id": "ISSZZX", "kind": "issue", "subtype": "gap", "iss": "ISS-902",
                                     "text": "A made-up hold of the PS level on the PL.",
                                     "concerns": [cfg["thread"]["pl"]]})
    mg.levels["ps"]["items"].append({"id": "REQZZW", "kind": "requirement", "type": "functional", "basis": "derived",
                                     "text": "The processing system shall do a made-up thing.",
                                     "allocated-to": ["PSPROC"]})   # an item of the PS level: the PS file is written
    mg.write()
    lv = LV.Level(cfg, store, K.Issuer(rf, cfg, K.Backends.from_option("cli"), "run-ps", "test"), "ps")
    lv.assemble(LV.Merger(cfg, store, rf, "ps", False))
    assert "ISSZZX" in ids_in(out, "ps") and "REQZZW" in ids_in(out, "ps")
    assert (out / GRAPH.format("system")).read_bytes() == sys_before


# ---------------------------------------------------------------------------------------------- AD §5

def test_outcomes_of_one_piece_at_two_levels_are_both_kept(fresh, tmp_path):
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    cfg = CF.Config(fresh, CF.load(fresh), out)
    store = Store(fresh, cfg, out)
    rf = K.RunFolder(tmp_path / "calls", "widget", "run-x", 7)
    for lvl, stage, item in (("ps", "takeup", "ITMPSA"), ("pl", "pldec", "ITMPLA"), ("pl", "derive", "ITMPLB")):
        mg = LV.Merger(cfg, store, rf, lvl, False)
        mg.merge(f"{lvl}-{stage}-all", {"outcomes": [{"piece": "p-mixed", "outcome": "taken-up", "item": item}]}, stage)
        mg.write()
    rows = [o for o in load_yaml(out / "architecture/widget/ledgers/placed-outcomes.yaml")["outcomes"]
            if o["piece"] == "p-mixed"]
    assert sorted((o["level"], o["item"]) for o in rows) == [("pl", "ITMPLB"), ("ps", "ITMPSA")]
    iss = K.Issuer(rf, cfg, K.Backends.from_option("cli"), "run-x", "test")
    assert "p-mixed" in LV.Level(cfg, store, iss, "pl").resolved()
    mg = LV.Merger(cfg, store, rf, "ps", False)               # the PS row of a stage other than takeup removed
    mg.outcomes["outcomes"] = [o for o in mg.outcomes["outcomes"] if o.get("level") != "ps"]
    mg.write()
    assert "p-mixed" not in LV.Level(cfg, store, iss, "ps").resolved()   # the PL outcome resolves nothing at PS
