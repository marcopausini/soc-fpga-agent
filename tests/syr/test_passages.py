"""The passage extraction (`syr.passages`, carried from tag `wi-019-final`, where it was tested through the
pilot's commands) on made-up HTML: the passages and their sections, the table cells, the lookups by section, the
records of the passage index, the sentences of a text. The refusal of an element not closed is TC-70
(`test_import.py`)."""
from syr import passages as P

HTML = b"""<html><body>
<p>Front matter.</p>
<h1>1 Scope</h1>
<p>The DUT is a  made-up
device.</p>
<h2>1.1 Links</h2>
<p id="l1">The host link runs at P_BAUD. The serial ports follow it.</p>
<table><tr><th>ID</th><th>Text</th></tr><tr><td>R-1</td><td>The DUT shall answer.</td></tr></table>
<h1>2 Power</h1>
<ul><li>The supply is low (below P_VMIN. See 4.1).</li></ul>
</body></html>"""


def test_parse_sections_and_cells():
    ps = P.parse_html(HTML, cells=True)
    by = [(p["section"], p["text"]) for p in ps]
    assert ("0", "Front matter.") in by
    assert ("1", "The DUT is a made-up device.") in by  # white space collapsed
    assert ("1.1", "The host link runs at P_BAUD. The serial ports follow it.") in by
    head, row = [p for p in ps if p["tag"] == "tr"]
    assert (head["text"], head["header"], head["table"]) == ("ID | Text", True, 1)
    assert (row["section"], row["text"], row["cells"], row["header"]) == ("1.1", "R-1 | The DUT shall answer.",
                                                                          ["R-1", "The DUT shall answer."], False)
    assert ("2", "li", "The supply is low (below P_VMIN. See 4.1).") in [(p["section"], p["tag"], p["text"]) for p in ps]
    assert [p["n"] for p in ps] == list(range(1, len(ps) + 1))


def test_find_by_section():
    ps = P.parse_html(HTML)
    assert [p["section"] for p in P.find(ps, "1", "The host link")] == ["1.1"]  # a subsection is in its section
    assert P.find_in(ps, "1", "The host link") == []  # `find_in`: the section only
    assert [p["section"] for p in P.find_in(ps, "1.1", "host  link runs")] == ["1.1"]
    assert P.in_section("1.10", "1.1") is False and P.in_section("1.1.2", "1.1") is True


def test_records_and_sentences():
    ps = P.parse_html(HTML)
    r = P.records(ps)[0]
    assert set(r) == {"n", "section", "block", "text", "anchor"} and r["anchor"] == {"prefix": "", "exact": r["text"]}
    assert P.sentences("The host link runs at P_BAUD. The serial ports follow it.") == [
        "The host link runs at P_BAUD.", "The serial ports follow it."]
    assert P.sentences("The supply is low (below P_VMIN. See 4.1). It is checked; then reset.") == [
        "The supply is low (below P_VMIN. See 4.1).", "It is checked; then reset."]
