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

