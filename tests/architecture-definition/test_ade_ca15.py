"""CA-15 of WI-033: harness defects the assessment of the L2 outputs led to, where the specification settles them.

- AD §5 "Outcome at a level": a reuse candidate taken up is "kept with its identifier" (a requirement `derives-from` an
  item of the level above); one that becomes another item of the level is "merged into an item of the level". The
  outcome form of the requests said `taken-up` named "its own item, completed or changed, or a new one".
- ADA.R28 (each request states the form of its reply): the field list of the product tree in the requests showed the
  reset of a clock and the domain of a clock as bare strings, while the schema and the check `clock-ref` take a reset
  as `<element id or key>.<reset name>` declared under that element and a domain as a clock of the model.

Made-up fixtures only.
"""
from archdef.levels import forms_text, tree_fields_text


def test_the_outcome_form_keeps_the_identifier_of_a_piece_taken_up():
    text = forms_text(["outcome"])
    assert "or a new one" not in text
    assert "kept with its identifier" in text
    assert "a new item of the level, is `merged`" in text


def test_the_tree_form_states_the_reference_form_of_a_reset_and_of_a_clock_domain():
    text = tree_fields_text()
    clocks = next(x for x in text.splitlines() if x.startswith("- `clocks`:"))
    assert "reset: string (<element id or key>.<reset name>" in clocks
    assert "domain*: string (<id of a clock" in clocks
    resets = next(x for x in text.splitlines() if x.startswith("- `resets`:"))
    assert "from: string (<element id or key>.<reset name>" in resets
