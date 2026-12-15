"""CA-16 of WI-033: the lead's decisions on the CA-15 questions, within the rules as they stand.

- QA, AD §5 "Outcome at a level" (taken up, "kept with its identifier"), ADA.R118: an outcome `taken-up` that names an
  item other than the piece's own is refused; the piece keeps no outcome and goes to the `takeup` stage.

Made-up fixtures only.
"""
from test_ade_ca9_request_check import bare_merger


def _placed():
    return {"id": "PLCAAA", "kind": "requirement", "text": "p", "level": "pl", "source": [{"role": "placed", "ref": "x"}]}


def test_a_piece_taken_up_as_another_item_is_refused_and_left_without_an_outcome():
    placed_it = _placed()
    new = {"id": "REQAAN", "kind": "requirement", "text": "n", "level": "pl", "derives-from": ["SYSAAA"]}
    mg = bare_merger({"pl": [placed_it, new]}, {"P01": {"id": "P01", "items": ["PLCAAA"]}}, "pl")
    mg.merge("pl-derive-gain", {"outcomes": [{"piece": "P01", "outcome": "taken-up", "item": "REQAAN"}]}, "derive")
    assert mg.outcomes["outcomes"] == []                          # no outcome: the takeup stage gets the piece
    assert any("P01" in r and "REQAAN" in r and "taken up" in r for r in mg.refused), mg.refused
    assert placed_it.get("status") is None                        # the placed item is not changed


def test_a_piece_taken_up_as_its_own_item_keeps_its_outcome():
    placed_it = _placed()
    mg = bare_merger({"pl": [placed_it]}, {"P01": {"id": "P01", "items": ["PLCAAA"]}}, "pl")
    mg.merge("pl-derive-gain", {"outcomes": [{"piece": "P01", "outcome": "taken-up", "item": "PLCAAA"}]}, "derive")
    assert [o["piece"] for o in mg.outcomes["outcomes"]] == ["P01"] and mg.refused == []
