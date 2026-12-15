"""CA-15 of WI-033: harness defects the assessment of the L2 outputs led to, where the specification settles them.

- AD §5 "Outcome at a level": a reuse candidate taken up is "kept with its identifier" (a requirement `derives-from` an
  item of the level above); one that becomes another item of the level is "merged into an item of the level". The
  outcome form of the requests said `taken-up` named "its own item, completed or changed, or a new one".
Made-up fixtures only.
"""
from archdef.levels import forms_text


def test_the_outcome_form_keeps_the_identifier_of_a_piece_taken_up():
    text = forms_text(["outcome"])
    assert "or a new one" not in text
    assert "kept with its identifier" in text
    assert "a new item of the level, is `merged`" in text

