"""Tests of pdf2md on PDFs generated here (no project or vendor content: the repository is public).
Run: cd .claude/skills/pdf-sources/scripts/pdf2md && uv run --group test pytest -q tests"""
import json, pathlib, re, shutil

import pytest
from reportlab.graphics.shapes import Drawing, Line, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from pdf2md.check import check
from pdf2md.convert import convert

STYLES = getSampleStyleSheet()
GRID = TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.black), ("FONTSIZE", (0, 0), (-1, -1), 9)])


def _header_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.drawString(72, A4[1] - 40, "Example Widget Data Sheet")
    canvas.drawString(72, 30, f"Page {doc.page}")
    canvas.restoreState()


def _blank_last(canvas, doc):
    if doc.page < 4:
        _header_footer(canvas, doc)


def make_pdf(path):
    story = [Paragraph("1 Overview", STYLES["Heading1"]),
             Paragraph("The example widget converts a reference clock into four output clocks. "
                       "Each output has its own divider and its own enable bit.", STYLES["BodyText"]),
             Spacer(1, 12),
             Paragraph("2 Pin functions", STYLES["Heading1"]),
             Table([["Pin", "Name", "Type", "Description"],
                    ["1", "REFIN", "Input", "Reference clock input"],
                    ["2", "OUT0", "Output", "Output clock 0"],
                    ["3", "OUT1", "Output", "Output clock 1"],
                    ["4", "GND", "Power", "Ground"]], style=GRID),
             PageBreak(),
             Paragraph("3 Block diagram", STYLES["Heading1"])]
    d = Drawing(300, 120)
    d.add(Rect(10, 40, 80, 40, strokeColor=colors.black, fillColor=None))
    d.add(Rect(200, 40, 80, 40, strokeColor=colors.black, fillColor=None))
    d.add(Line(90, 60, 200, 60))
    d.add(String(30, 57, "PLL", fontSize=10))
    d.add(String(215, 57, "Divider", fontSize=10))
    story += [d, Paragraph("Figure 1. Block diagram of the example widget", STYLES["Italic"]), Spacer(1, 12),
              Paragraph("4 Electrical characteristics", STYLES["Heading1"]),
              Table([["Parameter", "Min", "Typ", "Max", "Unit"]] + [[f"Output frequency {i}", "1", str(10 + i), "100", "MHz"] for i in range(30)], style=GRID),
              PageBreak(), Spacer(1, 1)]
    SimpleDocTemplate(str(path), pagesize=A4, title="Example widget").build(story, onFirstPage=_header_footer, onLaterPages=_blank_last)


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("project")
    (root / "sources").mkdir()
    make_pdf(root / "sources" / "widget.pdf")
    out = convert(root / "sources" / "widget.pdf", root / "derived", {"rules": ["electrical"]})
    return root, out


def test_every_block_has_its_page(project):
    root, out = project
    md = (out / "widget.md").read_text()
    blocks = json.loads((out / "widget.blocks.json").read_text())
    comments = re.findall(r"^<!-- b:(\d{4}) p:(\d+)(?:-(\d+))? -->$", md, re.M)
    assert [c[0] for c in comments] == [b["id"] for b in blocks]                       # PDS.R1, PDS.R3
    assert [int(c[0]) for c in comments] == sorted(int(c[0]) for c in comments)
    man = json.loads((out / "manifest.json").read_text())
    pages = {p for b in blocks for p in range(b["page"][0], b["page"][1] + 1)}
    assert pages == set(range(1, man["source"]["pages"] + 1))                          # PDS.R4


def test_figures_and_blank_page(project):
    root, out = project
    blocks = json.loads((out / "widget.blocks.json").read_text())
    figs = [b for b in blocks if b["kind"] == "figure"]
    assert figs and all((out / b["image"]).exists() for b in figs)                      # PDS.R7
    man = json.loads((out / "manifest.json").read_text())
    last = man["source"]["pages"]
    assert any(b["kind"] == "figure" and b["page"][0] == last for b in blocks)          # PDS.R4, page without text
    md = (out / "widget.md").read_text()
    for b in figs:                                                                      # PDS.R8: link and one line
        body = md.split(f"<!-- b:{b['id']} ")[1].split("\n<!-- b:")[0].strip().splitlines()[1:]
        assert len(body) == 2 and body[0].startswith("![")


def test_headers_and_footers_excluded(project):
    root, out = project
    man = json.loads((out / "manifest.json").read_text())
    md = (out / "widget.md").read_text()
    assert "Example Widget Data Sheet" not in md                                         # running header left out
    assert {"page header", "page footer"} & {e["kind"] for e in man["excluded"]}          # and logged with its page


def test_check_reports_full_coverage(project):
    root, out = project
    r = check(out)
    assert r["coverage_100"], r                                                          # PDS.R14
    assert not [f for f in r["findings"] if f.startswith(("PDS.R19", "PDS.R20", "PDS.R12"))], r["findings"]


def test_second_conversion_is_byte_identical(project, tmp_path):
    root, out = project
    again = convert(root / "sources" / "widget.pdf", tmp_path / "derived", {"rules": ["electrical"]})
    for name in ("widget.md", "widget.blocks.json"):
        assert (out / name).read_bytes() == (again / name).read_bytes()                  # PDS.R11
    for f in (out / "figures").iterdir():
        assert f.read_bytes() == (again / "figures" / f.name).read_bytes()
    a, b = (json.loads((d / "manifest.json").read_text()) for d in (out, again))
    a.pop("date"), b.pop("date")
    assert a == b


def test_hand_edit_and_stale_source_are_reported(project, tmp_path):
    root, out = project
    copy = tmp_path / "project"
    shutil.copytree(root, copy)
    folder = copy / "derived" / "widget"
    md = folder / "widget.md"
    md.write_text(md.read_text().replace("Reference clock input", "Reference clock in"))
    assert any(f.startswith("PDS.R20") for f in check(folder)["findings"])               # PDS.R20
    pdf = copy / "sources" / "widget.pdf"
    pdf.write_bytes(pdf.read_bytes() + b"\n% changed\n")
    assert any(f.startswith("PDS.R19") for f in check(folder)["findings"])               # PDS.R19


def test_table_check_flags_a_damaged_table(project, tmp_path):
    root, out = project
    copy = tmp_path / "project"
    shutil.copytree(root, copy)
    folder = copy / "derived" / "widget"
    blocks = json.loads((folder / "widget.blocks.json").read_text())
    t = next(b for b in blocks if b["kind"] == "table")
    first = [c for c in t["table"]["cells"] if c["r"] == 1]
    first[0]["text"], first[1]["text"] = first[0]["text"] + " " + first[1]["text"], ""   # merge two cells of a row
    (folder / "widget.blocks.json").write_text(json.dumps(blocks))
    r = check(folder)
    assert any(s["block"] == t["id"] for s in r["suspect_tables"]), r["suspect_tables"]  # PDS.R16, PDS.R17


def test_gap_text_and_place(tmp_path):
    """Text outside every block and exclusion is recovered from the text layer and placed by its position."""
    from reportlab.pdfgen import canvas as rl_canvas
    from pdf2md.convert import gap_text, place
    pdf = tmp_path / "gap.pdf"
    c = rl_canvas.Canvas(str(pdf), pagesize=A4)
    c.setFont("Helvetica", 10)
    c.drawString(72, A4[1] - 100, "Detected paragraph of the example widget.")
    c.drawString(72, A4[1] - 200, "Divider value N shall be an integer.")
    c.drawString(72, A4[1] - 300, "Last detected paragraph.")
    c.drawString(72, 30, "Footer 1")
    c.save()
    h = [A4[1]]
    items = [{"kind": "text", "page": [1, 1], "bbox": [70, 90, 400, 104], "md": "Detected paragraph of the example widget."},
             {"kind": "text", "page": [1, 1], "bbox": [70, 290, 400, 304], "md": "Last detected paragraph."}]
    excl = [{"kind": "page footer", "page": 1, "bbox": [70, A4[1] - 40, 200, A4[1] - 25]}]
    gaps = gap_text(pdf, h, items, excl)
    assert [g["md"] for g in gaps] == ["Divider value N shall be an integer."]
    place(items, gaps)
    assert [it["md"] for it in items] == ["Detected paragraph of the example widget.", "Divider value N shall be an integer.", "Last detected paragraph."]


def test_plain_keeps_comparison_signs():
    """Only the table tags are markup: "<" and ">" of the text (n > 6, f < 10 MHz) are text of the page."""
    from pdf2md.check import plain
    assert plain("n is an integer > 6 (for f < 10 MHz) and m < 3") == "n is an integer > 6 (for f < 10 MHz) and m < 3"
    assert plain('<table><tr><td colspan="2">a &lt; b</td></tr></table>').split() == ["a", "<", "b"]


def test_dot_leaders_separate_words():
    from pdf2md.common import words
    from pdf2md.check import found_share
    ref = words("Glossary......................119")
    assert ref == ["glossary", "119"]
    assert found_share(ref, "Glossary ..... 119") == (1.0, 0)


def test_check_still_reports_lost_words():
    """The check fixes keep losses visible: a word missing between comparison signs or next to a dot leader is reported."""
    from pdf2md.check import found_share, plain
    from pdf2md.common import words
    ref = words("SYSREF < 10 MHz where n is an integer > 6")
    assert found_share(ref, plain("SYSREF < 10 MHz where n is an > 6"))[1] == 1  # "integer" lost
    ref = words("Glossary......................119 Index......121")
    assert found_share(ref, "Glossary ..... 119 Index")[1] == 1  # "121" lost


def test_check_regressions_of_the_reading():
    """Findings of the independent reading: no join across a dot run; ranges stay words; Java notices skipped."""
    import subprocess
    from unittest import mock
    from pdf2md.check import found_share, plain
    from pdf2md.common import java_version, words
    assert found_share(["range", "0x10", "to", "0x1020"], "range 0x10...20 to")[1] == 1
    assert found_share(words("ratio 1…4"), "ratio 14")[1] == 1
    assert words("Glossary......119") == ["glossary", "119"]
    assert "continues" not in plain("(continues b:0012)\n\n| a | b |")
    for notice in ("Picked up JAVA_TOOL_OPTIONS: -Xmx1g", "NOTE: Picked up JDK_JAVA_OPTIONS: -Xmx1g"):
        done = subprocess.CompletedProcess([], 0, stdout="", stderr=notice + '\nopenjdk version "21.0.1" 2025-01-01 LTS\n')
        with mock.patch("subprocess.run", return_value=done):
            assert java_version() == 'openjdk version "21.0.1" 2025-01-01 LTS'


def test_gap_text_skips_repeats(tmp_path):
    """A region whose text a block already holds (a caption outside its block's box) is not added again."""
    from reportlab.pdfgen import canvas as rl_canvas
    from pdf2md.convert import gap_text
    pdf = tmp_path / "rep.pdf"
    c = rl_canvas.Canvas(str(pdf), pagesize=A4)
    c.setFont("Helvetica", 10)
    c.drawString(72, A4[1] - 100, "Table 3: Output divider settings of the example widget")
    c.drawString(72, A4[1] - 200, "The divider must be set before the output is enabled.")
    c.save()
    items = [{"kind": "caption", "page": [1, 1], "bbox": [70, 300, 400, 400], "md": "Table 3: Output divider settings of the example widget"}]
    gaps = gap_text(pdf, [A4[1]], items, [])
    assert [g["md"] for g in gaps] == ["The divider must be set before the output is enabled."]


def test_grid_captions(tmp_path):
    """Captions inside one figure box (several figures detected as one) go into the figure's caption line."""
    from reportlab.pdfgen import canvas as rl_canvas
    from pdf2md.convert import grid_captions
    pdf = tmp_path / "grid.pdf"
    c = rl_canvas.Canvas(str(pdf), pagesize=A4)
    c.setFont("Helvetica", 9)
    c.rect(72, A4[1] - 300, 200, 150)
    c.rect(300, A4[1] - 300, 200, 150)
    c.drawString(80, A4[1] - 320, "Figure 7. Output power across frequency")
    c.drawString(310, A4[1] - 320, "Figure 8. Output power versus temperature")
    c.save()
    items = [{"kind": "figure", "page": [1, 1], "bbox": [60, 140, 520, 330], "caption": ""}]
    grid_captions(pdf, [A4[1]], items)
    assert items[0]["caption"] == "Figure 7. Output power across frequency; Figure 8. Output power versus temperature"
