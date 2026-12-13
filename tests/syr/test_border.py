"""Test cases TC-61 to TC-65 (evaluation §3): border builds and their comparison (§3.6, evaluation §5)."""
from conftest import U


def good_border(pj, **over):
    r1 = {"items": [
        {"key": "soi", "kind": "element", "name": "Router", "soi": True, "origin": "developed",
         "sources": [{"doc": "main", "section": "1", "quote": "The router forwards frames between two ports."}]},
        {"key": "host", "kind": "external", "name": "Host", "sources": [{"doc": "guide", "page": 3, "quote": "Host connector"}]},
        {"key": "ctrl", "kind": "element", "name": "Controller", "origin": "given", "parent": "soi", "parts": True,
         "constraint": "fitted on the board", "note": "Agent: a made-up note.",
         "sources": [{"doc": "guide", "page": 2, "quote": "Controller main", "block": "0004"}]},
        {"key": "link", "kind": "interface", "name": "Host link", "ends": ["soi", "host"],
         "sources": [{"doc": "issues", "issue": "ISS-2", "quote": "duplex"}]}],
        "coverage": [{"entry": 1, "covered_by": ["ctrl"]}, {"entry": 3, "exclude": "not part of the system"},
                     {"entry": 4, "covered_by": ["link"]}],
        "questions": ["Is the fan fitted?"]}
    r2 = {"items": [{"key": "osc", "kind": "element", "name": "Oscillator", "origin": "given", "parent": "ctrl",
                     "sources": [{"doc": "guide", "page": 2, "quote": "The oscillator provides the reference clock."}]}],
          "coverage": [{"entry": 2, "covered_by": ["osc"]}]}
    m = {"border-1": {"replies": [{"yaml": r1, "usage": U}]}, "border-2": {"replies": [{"yaml": r2, "usage": U}]}}
    for k, v in over.items():
        m[k.replace("_", "-")] = {"replies": v}
    return m


# ---------------------------------------------------------------------- helpers
import json  # noqa: E402
import shutil  # noqa: E402

import yaml  # noqa: E402
from conftest import forbid  # noqa: E402

from syr.adapter import Backends  # noqa: E402


def build(pj, form, k=1, replies=None, out=None):
    return pj.syr("border", "--form", form, "--build", k, backends=Backends("fake", replies if replies is not None else good_border(pj), forbid), out=out)


def bdir(pj, form, k=1, out=None):
    return (out or pj.root) / "syr" / "border" / "compare" / f"{form}-{k}"


def req(pj, form, name, k=1):
    return (bdir(pj, form, k) / "calls" / f"{name}.request.md").read_text()


def log(pj, form, k=1):
    return [json.loads(x) for x in (bdir(pj, form, k) / "calls" / "usage.jsonl").read_text().splitlines() if x.strip()]


# ---------------------------------------------------------------------- TC-61 to TC-64
def test_tc_61_selection_and_outline(pj):
    for form in ("pdf", "markdown"):
        assert build(pj, form) == 0
        d = bdir(pj, form) / "inputs"
        text = (d / "guide-text.md").read_text()
        assert "Controller main" in text or "| Controller | main |" in text
        assert "Host connector" in text and "The board carries the router." not in text  # pages 2 and 3 only
        if form == "pdf":
            assert "=== page 2" in text and "=== page 3" in text and "=== page 1" not in text
        else:
            assert "<!-- b:0003 p:2 -->" in text and "<!-- b:0008 p:3 -->" in text and "b:0001" not in text and "b:0002" not in text
        outline = (d / "guide-outline.txt").read_text()
        assert "\t2\t2 Key components" in outline and "\t3\t3 External interfaces" in outline and "\t1\t1 Overview" in outline
        assert '<input name="guide-outline.txt">' in req(pj, form, "border-2") and "2 Key components" in req(pj, form, "border-2")
        assert '<input name="guide-outline.txt">' not in req(pj, form, "border-1") and '<input name="guide-text.md">' not in req(pj, form, "border-1")


def test_tc_62_pin_mismatch(pj, capsys):
    p = pj.path("derived/guide/guide.md")
    p.write_text(p.read_text().replace("reference clock", "reference clocks"))
    assert build(pj, "markdown", replies={}) == 1
    assert "differs from its pin" in capsys.readouterr().err
    assert not (bdir(pj, "markdown") / "calls" / "usage.jsonl").exists()


def test_tc_63_build(pj):
    tree0, issues0 = pj.read("syr/border/product-tree.yaml"), pj.read("syr/issues.md")
    r2 = {"items": [{"key": "osc", "kind": "element", "name": "Oscillator", "origin": "given", "parent": "nowhere",
                     "sources": [{"doc": "guide", "page": 2, "quote": "The oscillator provides the reference clock."}]}],
          "coverage": [{"entry": 2, "covered_by": ["osc"]}]}
    rep = good_border(pj, border_2=[{"yaml": r2, "usage": U}], border_fix=[{"yaml": {"items": []}, "usage": U}])
    assert build(pj, "pdf", replies=rep) == 0
    assert [c["name"] for c in log(pj, "pdf")] == ["border-1", "border-2", "border-fix"]
    one, two = req(pj, "pdf", "border-1"), req(pj, "pdf", "border-2")
    for r in (one, two):
        assert '<input name="documents.yaml">' in r and '<input name="guide-entries.yaml">' in r
        assert "sha256:" in r and "form: pdf" in r and "entry: 4" in r
    for name in ("main-passages.yaml", "issues-closed.yaml", "sheet-text.md", "sheet-outline.txt", "note-text.md", "note-outline.txt"):
        assert f'<input name="{name}">' in one and f'<input name="{name}">' not in two
    assert "The status register reports the link state." in one and "First issue of the note." not in one  # selected pages only
    assert "The board supplier." in one and "Is the buffer size fixed?" not in one  # closed issues only
    for name in ("tree-for-border-2.yaml", "guide-text.md", "guide-outline.txt"):
        assert f'<input name="{name}">' in two and f'<input name="{name}">' not in one
    t2 = yaml.safe_load((bdir(pj, "pdf") / "inputs" / "tree-for-border-2.yaml").read_text())
    assert {i["name"] for i in t2} == {"Router", "Host", "Controller", "Host link"}
    assert not any(k in i for i in t2 for k in ("sources", "constraint", "note"))
    rows = [ln for ln in (bdir(pj, "pdf") / "issues.md").read_text().splitlines() if ln.startswith("| ISS-")]
    assert len(rows) == 1 and rows[0].startswith("| ISS-13 |") and "tree.parent" in rows[0]
    assert "(ISS-13) tree.parent still fails after the corrective call" in (bdir(pj, "pdf") / "questions.md").read_text()
    v = (bdir(pj, "pdf") / "views" / "border.md").read_text()
    assert v.index("Exclusions") < v.index("Zoom 0") < v.index("Zoom 1") < v.index("Zoom 2") and "page 1" in v
    assert pj.read("syr/border/product-tree.yaml") == tree0 and pj.read("syr/issues.md") == issues0


def test_tc_64_same_prompts(pj):
    assert build(pj, "pdf") == 0 and build(pj, "markdown") == 0
    for name in ("border-1", "border-2"):
        a = next(c for c in log(pj, "pdf") if c["name"] == name)
        b = next(c for c in log(pj, "markdown") if c["name"] == name)
        assert (a["sha256"]["system"], a["sha256"]["task"], a["model"], a["effort"]) == (b["sha256"]["system"], b["sha256"]["task"], b["model"], b["effort"])
        assert a["model"] == "test-model" and a["effort"] == "low"


# ---------------------------------------------------------------------- TC-65
FOUND = {"doc": "guide", "page": 2, "quote": "Controller main"}
NOT_FOUND = {"doc": "guide", "page": 3, "quote": "Controller main"}
TABLE = {"doc": "guide", "page": 2, "quote": "Oscillator | clock"}  # a table cell of the derived copy; not the PDF's text


def made_build(pj, root, form, k, cites, covered, tokens):
    d = root / "syr" / "border" / "compare" / f"{form}-{k}"
    (d / "calls").mkdir(parents=True)
    tree = {"documents": pj.tree["documents"], "items": [
        {"id": f"E{n}AAAA", "kind": "element", "name": f"Part {n}", "origin": "given", "sources": [s]} for n, s in enumerate(cites)]}
    lists = {"entries": [{"list": "key-components", "name": "Controller", "page": 2, **({"covered_by": ["E0AAAA"]} if covered >= 1 else {})},
                         {"list": "key-components", "name": "Fan", "page": 2, **({"covered_by": ["E1AAAA"]} if covered >= 2 else {})}]}
    (d / "product-tree.yaml").write_text(yaml.safe_dump(tree))
    (d / "guide-lists.yaml").write_text(yaml.safe_dump(lists))
    (d / "calls" / "usage.jsonl").write_text("".join(json.dumps({"name": n, "summed": t}) + "\n" for n, t in (("border-1", tokens - 10), ("border-2", 10))))


def compare(pj, tmp_path, case, md_tokens, pdf_tokens):
    """Two builds of each form; the Markdown builds cite [found, found, table cell], the PDF builds [found, not found, table cell]."""
    out = tmp_path / case
    for k in (1, 2):
        made_build(pj, out, "markdown", k, [FOUND, FOUND, TABLE], 2, md_tokens[k - 1])
        made_build(pj, out, "pdf", k, [FOUND, NOT_FOUND, TABLE], 1, pdf_tokens[k - 1])
    assert pj.syr("border-compare", out=out) == 0
    return json.loads((out / "syr/border/compare/comparison.json").read_text()), (out / "syr/border/compare/comparison.md").read_text()


def test_tc_65_compare_and_diff(pj, tmp_path):
    pins = pj.config["border"]["derived"]["markdown_sha256"]
    # case 1: the Markdown form passes; its (e) is lower, the spreads 10
    data, md = compare(pj, tmp_path, "passes", (95, 105), (100, 110))
    m1, p2 = data["builds"]["markdown-1"], data["builds"]["pdf-2"]
    assert (m1["a_found"], m1["a_citations"], round(m1["a"], 3), m1["c"], m1["d"], m1["e"], m1["e_calls"]) == \
        (2, 3, 0.667, 1.0, 1, 95, {"border-1": 85, "border-2": 10})
    assert (p2["a_found"], p2["a_citations"], round(p2["a"], 3), p2["c"], p2["d"], p2["e"]) == (1, 3, 0.333, 0.5, 1, 110)
    b = {tuple(x["builds"]): x for x in data["b_pairs"]}  # (b): the item citing page 3 in the PDF builds matches nothing
    assert b[("markdown-1", "markdown-2")]["matched"] == 3 and b[("pdf-1", "pdf-2")]["matched"] == 3
    assert (b[("markdown-1", "pdf-1")]["matched"], b[("markdown-1", "pdf-1")]["unmatched_first"], b[("markdown-1", "pdf-1")]["unmatched_second"]) == \
        (2, ["element Part 1"], ["element Part 1"])
    assert data["means"]["e"] == {"markdown": 100, "pdf": 105, "spread": 10}
    assert data["recommendation"] == "markdown" and "## Recommendation: the Markdown form" in md
    # case 2: its cost 1.3 times the PDF form's
    d2, md2 = compare(pj, tmp_path, "cost", (125, 135), (95, 105))
    assert d2["means"]["e"]["markdown"] == 130 and d2["recommendation"] == "pdf" and any("over 1.2 times" in r for r in d2["reasons"])
    # case 3: a difference in its disfavour (+10) larger than the spread between builds (2), within the tolerance 1.2
    d3, md3 = compare(pj, tmp_path, "spread", (109, 111), (99, 101))
    assert d3["recommendation"] == "pdf" and d3["means"]["e"]["spread"] == 2
    assert [r[:4] for r in d3["reasons"]] == ["(e) "] and "exceeds the spread between builds" in d3["reasons"][0]
    # the same difference within the spread (20): the Markdown form
    d4, _ = compare(pj, tmp_path, "within", (100, 120), (95, 105))
    assert d4["recommendation"] == "markdown" and d4["reasons"] == []
    for text in (md, md2, md3):
        assert "## Recommendation: the " in text and "Git revision 0123abc" in text and all(f"{k} {v}" in text for k, v in pins.items())
    assert "the PDF form" in md2 and "the PDF form" in md3
    # border-diff (SYRA.R61): a block changed on a selected page (guide p2) and one on another page (guide p1)
    other = tmp_path / "other"
    shutil.copytree(pj.path("derived"), other)
    g = other / "guide" / "guide.md"
    g.write_text(g.read_text().replace("The oscillator provides the reference clock.", "The oscillator gives the clock.")
                 .replace("The board carries the router.", "The board holds the router."))
    assert pj.syr("border-diff", "--derived", other) == 0
    lst = [ln for ln in pj.read("syr/border/compare/border-diff.md").splitlines() if ln.startswith("- ")]
    assert lst == ["- guide b:0005 p:2: text differs"]
