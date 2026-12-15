"""CA-13 of WI-033: readings of the gate rules as they stand, decided by the lead session.

- AD §9 step 2, ADA.R70: the consolidation call "merges the open issues that ask one question ... into one"; as doubts
  are "merged into one, with the items of all" (AD §9 step 1), the kept issue takes the `concerns` and `check` of the
  issues merged into it, so that the failures they held stay held (ADA.R60).
- ADA.R69: the gate checks each doubt "the items it changes unchanged since it was raised": the merger records with a
  raised doubt its premise, the hash of each item it changes as the merge leaves it, tree elements included, and the
  gate reads tree elements when it checks the premise.

Made-up fixtures only.
"""
from archdef.common import load_yaml
from test_ade18_gate import gated  # noqa: F401  (fixture)
from test_ade5_6_7_12_levels import fresh  # noqa: F401  (fixture)


# ---------------------------------------------------------------------------------------------- AD §9 step 2

def test_the_kept_issue_of_a_merge_takes_the_concerns_and_check_of_the_merged(gated):
    assert gated["rc"] == 0
    keep, gone = gated["oreq"][0], gated["oreq"][1]
    items = {i["id"]: i for i in load_yaml(gated["out"] / "syr/graph/widget-system.yaml")["items"]}
    merged, kept = items[gone], items[keep]
    assert merged["answer"]["text"].startswith(f"Merged into the issue {keep}")
    assert set(merged.get("concerns") or []) <= set(kept.get("concerns") or [])
    assert set(merged.get("check") or []) <= set(kept.get("check") or [])


# ---------------------------------------------------------------------------------------------- ADA.R69

def test_a_raised_doubt_carries_its_premise_and_a_changed_tree_element_makes_it_stale(fresh, tmp_path):
    from archdef import calls as K, config as CF, gate as G, levels as LV
    from archdef.store import Store
    from test_ade5_6_7_12_levels import run_system
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    cfg = CF.Config(fresh, CF.load(fresh), out)
    store = Store(fresh, cfg, out)
    rf = K.RunFolder(tmp_path / "calls", "widget", "run-x", 7)
    mg = LV.Merger(cfg, store, rf, "system", False)
    m = mg.paths.model()
    item = sorted(i["id"] for i in m.own() if i.get("kind") != "issue")[0]          # an item of the system file
    el = cfg["thread"]["pl"]                                                     # an element of the product tree
    mg.merge("system-x-1", {"doubts": [{"question": "Is the made-up item right?", "items": [item, el],
                                        "options": [{"name": "a", "text": "Yes."}, {"name": "b", "text": "No."}],
                                        "recommendation": "a", "reason": "Made up."}]}, "x")
    mg.write()
    raised = load_yaml(out / "architecture/widget/gate/g1-doubts.yaml")["raised"]
    d = next(x for x in raised if x["question"] == "Is the made-up item right?")
    assert set(d["premise"]) == {item, el}
    m = mg.paths.model()
    assert G.Gate.stale(None, m, G.Gate.norm(d)) is None                        # nothing changed since
    mg = LV.Merger(cfg, store, rf, "system", False)                             # the tree element changed
    mg.tree.setdefault("fields", {}).setdefault(el, {})["note"] = "A made-up change."
    mg.write()
    assert el in (G.Gate.stale(None, mg.paths.model(), G.Gate.norm(d)) or "")


def test_a_level_records_the_premise_of_its_own_doubts_only(fresh, tmp_path):
    """The PL and PS levels share the doubts file of G2 and run at the same time (ADA.R120); the tree changes of a PS
    call stage wait in the PS run folder until its `assemble`. A PL write records no premise for a doubt the PS level
    raised: the PS level records it on its own state."""
    from archdef import calls as K, config as CF, levels as LV
    from archdef.store import Store
    from test_ade11_12_pl_ps import ready
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    cfg = CF.Config(fresh, CF.load(fresh), out)
    store = Store(fresh, cfg, out)
    rf = K.RunFolder(tmp_path / "calls", "widget", "run-x", 7)
    el = cfg["thread"]["pl"]
    doubt = {"question": "Is the made-up element right?", "items": [el],
             "options": [{"name": "a", "text": "Yes."}, {"name": "b", "text": "No."}],
             "recommendation": "a", "reason": "Made up."}
    mg = LV.Merger(cfg, store, rf, "ps", False)
    mg.defer = True                                                       # a PS call stage
    mg.merge("ps-x-1", {"doubts": [doubt]}, "x")
    mg.write()
    mg = LV.Merger(cfg, store, rf, "pl", False)                           # a PL write meanwhile
    mg.merge("pl-x-1", {"doubts": [dict(doubt, question="Is the made-up element right for the PL?")]}, "x")
    mg.write()
    raised = {d["question"]: d for d in load_yaml(out / "architecture/widget/gate/g2-doubts.yaml")["raised"]}
    assert "premise" not in raised["Is the made-up element right?"]
    assert set(raised["Is the made-up element right for the PL?"]["premise"]) == {el}


# ---------------------------------------------------------------------------------------------- ADA.R109

def test_the_full_form_is_filled_by_entries_and_a_cluster_crossing_the_bound_goes_whole_to_the_consent_list():
    """ADA.R109 (reading decided by the lead session, CA-12 Q7): the doubts answered one by one are counted as doubts,
    a cluster its members (CA-13 Q2), and the page shows a cluster as one entry in the form of its lead. The gate fills
    the full form by entries in rank order, up to the bound of doubts; the first entry that would cross it, a cluster
    whole, and every entry after it go on the consent list (EXP §4.3: "the first by rank")."""
    import types
    from archdef import gate as G
    from archdef.model import Model
    ds = [{"number": n, "changes": [], "cause": "agent's note"} for n in range(1, 9)]
    for d in ds[3:6]:
        d["cluster"] = "C1"                                     # doubts 4, 5, 6: one entry at rank 4
    stub = types.SimpleNamespace(g={"full_form": 5})
    live = G.Gate.rank(stub, Model(), ds)
    assert [d["number"] for d in live] == list(range(1, 9))
    assert [d["number"] for d in live if d["form"] == "full"] == [1, 2, 3]
    stub.g["full_form"] = 6                                     # the cluster fits: answered one by one with its lead
    assert [d["number"] for d in G.Gate.rank(stub, Model(), ds) if d["form"] == "full"] == [1, 2, 3, 4, 5, 6]
