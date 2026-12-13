"""Fixtures of level L1 (evaluation §3): a made-up project written by the tests. No project content: the source,
issues, product tree, areas, guide and data sheets below are invented for the tests (SYRA.R57).

Run: cd tools/syr && uv run pytest ../../tests/syr -q
"""
import copy
import hashlib
import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from syr import cli
from syr import passages as P
from syr.adapter import Backends
from syr.common import dump_yaml, sha256_text

HTML = """<!DOCTYPE html>
<html><head><title>Example Router Specification</title><style>p { margin: 0 }</style></head>
<body>
<nav>Contents</nav>
<p>Front matter of the example document.</p>
<h1 id="ch1">1 Overview</h1>
<p>The router forwards frames between two ports.</p>
<h2 id="ch1-1">1.1 Clock</h2>
<p>The router shall accept a reference clock of 25 MHz.</p>
<p>The reference clock is assumed to be stable at power-up.</p>
<h1 id="ch2">2 Ports</h1>
<p>The router shall provide two frame ports.</p>
<h2 id="ch2-1">2.1 Port speed</h2>
<p>Each port shall transfer frames at the rate PORT_RATE.</p>
<p>The port buffer shall be placed inside the controller block.</p>
<ul><li>The buffer holds 64 frames.</li></ul>
<p>The clock of the ports is given in §1.1.</p>
<h2 id="ch2-2">2.2 Debug</h2>
<p>Stub: content pending.</p>
<h1 id="appA">Appendix A Tables</h1>
<table><tr><th>Req ID</th><th>Requirement</th><th>Source</th></tr>
<tr><td>RQ-1</td><td>The router shall provide two frame ports.</td><td>§2</td></tr>
<tr><td>RQ-2</td><td>Each port shall transfer frames at PORT_RATE.</td><td>§2.1</td></tr>
<tr><td>RQ-3</td><td>The router shall accept a 25 MHz reference clock.</td><td>§1.1</td></tr>
<tr><td>RQ-4</td><td>The router shall report errors.</td><td>§2.9</td></tr>
<tr><td>RQ-5</td><td>The router shall be documented.</td><td>none</td></tr>
</table>
<table><tr><th>Parameter</th><th>Value</th><th>Section</th></tr>
<tr><td>PORT_RATE</td><td>1 Gbit/s</td><td>§2.1</td></tr></table>
<table><tr><th>OI ID</th><th>Question</th><th>Section</th></tr>
<tr><td>OI-1</td><td>Is a third port needed?</td><td>§2</td></tr></table>
</body></html>
"""

EARLIER_ISSUES = """# Earlier issues

| ID | Question | Statements | Owner | Status | Answer |
|---|---|---|---|---|---|
| ISS-1 | Which frame format? | §1 | architect | closed | The frame format is fixed. |
| ISS-2 | Is the host link duplex? | §1 | architect | closed | The host link is duplex. |
| ISS-3 | Which reference clock? | §1.1 | architect | closed | The reference clock is 25 MHz. |
| ISS-4 | Who owns the oscillator? | §1.1 | architect | closed | The board supplier. |
| ISS-5 | Is the buffer size fixed? | RQ-2 §2.1 | architect | open | |
"""

NEW_ISSUES = """# Issues of the runs

| ID | Question or finding | Raised by | Owner | Status | Answer |
|---|---|---|---|---|---|
| ISS-6 | Is a spare port planned? | border-1 | architect | closed | No spare port. |
| ISS-7 | How many ports, see §2? | border-1 | architect | open | |
| ISS-8 | Is the debug port used? | border-1 | architect | closed | Not in this release. |
| ISS-9 | Placeholder finding | border-1 | architect | closed | Settled. |
| ISS-10 | Placeholder finding | border-1 | architect | closed | Settled. |
| ISS-11 | Placeholder finding | border-1 | architect | closed | Settled. |
| ISS-12 | Placeholder finding | border-1 | architect | closed | Settled. |
"""

AREAS = """areas:
  - id: timing
    name: Timing
    subject: the reference clock
    basis: [OSCAAA]
  - id: ports
    name: Frame ports
    subject: the frame ports
    basis: [PORTAA]
sections:
  "0": {area: none, note: front matter}
  "1": {area: none, note: chapter header}
  "1.1": {area: timing}
  "2": {area: ports}
  "2.1": {area: ports}
  "2.2": {area: ports}
  "A": {area: none, note: table chapter}
"""

GUIDE_PAGES = [  # (outline title, lines)
    ("1 Overview", ["1 Overview", "The board carries the router."]),
    ("2 Key components", ["2 Key components", "Component Note", "Controller main", "Oscillator clock", "Fan cooling",
                          "The oscillator provides the refer-", "ence clock."]),
    ("3 External interfaces", ["3 External interfaces", "Host connector", "The host connector carries the frame link."]),
]
SHEET_PAGES = [("1 Features", ["1 Features", "The controller has four channels."]),
               ("2 Registers", ["2 Registers", "The status register reports the link state."])]
NOTE_PAGES = [("1 Note", ["1 Note", "The host runs the management software."]),
              ("2 History", ["2 History", "First issue of the note."])]

GUIDE_MD = """<!-- b:0001 p:1 -->
# 1 Overview

<!-- b:0002 p:1 -->
The board carries the router.

<!-- b:0003 p:2 -->
# 2 Key components

<!-- b:0004 p:2 -->
| Component | Note |
|---|---|
| Controller | main |
| Oscillator | clock |
| Fan | cooling |

<!-- b:0005 p:2 -->
The oscillator provides the reference clock.

<!-- b:0006 p:3 -->
# 3 External interfaces

<!-- b:0007 p:3 -->
Host connector

<!-- b:0008 p:3 -->
The host connector carries the frame link.
"""
SHEET_MD = """<!-- b:0001 p:1 -->
# 1 Features

<!-- b:0002 p:1 -->
The controller has four channels.

<!-- b:0003 p:2 -->
# 2 Registers

<!-- b:0004 p:2 -->
The status register reports the link state.
"""
NOTE_MD = """<!-- b:0001 p:1 -->
# 1 Note

<!-- b:0002 p:1 -->
The host runs the management software.

<!-- b:0003 p:2 -->
# 2 History

<!-- b:0004 p:2 -->
First issue of the note.
"""


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def make_pdf(path, pages):
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4, invariant=1)
    for n, (title, lines) in enumerate(pages, 1):
        c.bookmarkPage(f"p{n}")
        c.addOutlineEntry(title, f"p{n}", level=0)
        y = 780
        for ln in lines:
            c.drawString(72, y, ln)
            y -= 16
        c.showPage()
    c.save()


def write_copy(root, stem, md, pdf):
    folder = root / "derived" / stem
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{stem}.md").write_text(md, encoding="utf-8")
    man = {"source": {"file": f"{stem}.pdf", "sha256": sha(pdf), "pages": md.count("<!-- b:") and len(set(re.findall(r"p:(\d+)", md)))},
           "markdown_sha256": sha256_text(md)}
    (folder / "manifest.json").write_text(json.dumps(man, indent=1) + "\n", encoding="utf-8")
    return man["markdown_sha256"]


class Project:
    """A made-up project in a temporary folder, with helpers to edit it and run `syr`."""

    def __init__(self, root):
        self.root = Path(root)
        r = self.root
        (r / "sources").mkdir(parents=True)
        (r / "sources" / "spec.html").write_text(HTML, encoding="utf-8")
        for name, pages in (("guide", GUIDE_PAGES), ("sheet", SHEET_PAGES), ("note", NOTE_PAGES)):
            make_pdf(r / "sources" / f"{name}.pdf", pages)
        (r / "reference").mkdir()
        (r / "reference" / "earlier-issues.md").write_text(EARLIER_ISSUES, encoding="utf-8")
        (r / "syr" / "border").mkdir(parents=True)
        (r / "syr" / "areas").mkdir(parents=True)
        (r / "syr" / "issues.md").write_text(NEW_ISSUES, encoding="utf-8")
        (r / "syr" / "areas" / "areas.yaml").write_text(AREAS, encoding="utf-8")
        pins = {"guide": write_copy(r, "guide", GUIDE_MD, r / "sources" / "guide.pdf"),
                "sheet": write_copy(r, "sheet", SHEET_MD, r / "sources" / "sheet.pdf"),
                "note": write_copy(r, "note", NOTE_MD, r / "sources" / "note.pdf")}
        docs = {"main": {"file": "sources/spec.html", "sha256": sha(r / "sources" / "spec.html"), "form": "html"},
                "guide": {"file": "sources/guide.pdf", "sha256": sha(r / "sources" / "guide.pdf"), "form": "pdf"},
                "sheet": {"file": "sources/sheet.pdf", "sha256": sha(r / "sources" / "sheet.pdf"), "form": "pdf"},
                "note": {"file": "sources/note.pdf", "sha256": sha(r / "sources" / "note.pdf"), "form": "pdf"},
                "issues": {"file": "reference/earlier-issues.md", "sha256": sha(r / "reference" / "earlier-issues.md"), "form": "issues"}}
        self.tree = {
            "documents": {k: docs[k] for k in ("main", "guide", "issues")},
            "items": [
                {"id": "ROUTER", "kind": "element", "name": "Router", "soi": True, "origin": "developed",
                 "sources": [{"doc": "main", "section": "1", "quote": "The router forwards frames between two ports."}]},
                {"id": "HOSTAA", "kind": "external", "name": "Host", "sources": [{"doc": "guide", "page": 3, "quote": "Host connector"}]},
                {"id": "LINKAA", "kind": "interface", "name": "Host link", "ends": ["ROUTER", "HOSTAA"],
                 "sources": [{"doc": "issues", "issue": "ISS-2", "quote": "duplex"}]},
                {"id": "CTRLAA", "kind": "element", "name": "Controller", "origin": "given", "parent": "ROUTER",
                 "sources": [{"doc": "guide", "page": 2, "quote": "Controller main"}]},
                {"id": "OSCAAA", "kind": "element", "name": "Oscillator", "origin": "given", "parent": "ROUTER",
                 "sources": [{"doc": "guide", "page": 2, "quote": "The oscillator provides the reference clock."}]},
                {"id": "PORTAA", "kind": "element", "name": "Frame port", "origin": "developed", "parent": "ROUTER", "owner": "SYA",
                 "sources": [{"doc": "main", "section": "2", "quote": "The router shall provide two frame ports."}]},
            ],
            "exclusions": [{"list": "key-components", "name": "Fan", "reason": "not part of the system"}],
        }
        self.lists = {"entries": [{"list": "key-components", "name": "Controller", "page": 2, "covered_by": ["CTRLAA"]},
                                  {"list": "key-components", "name": "Oscillator", "page": 2, "covered_by": ["OSCAAA"]},
                                  {"list": "key-components", "name": "Fan", "page": 2},
                                  {"list": "external-interfaces", "name": "Host connector", "page": 3, "covered_by": ["LINKAA"]}],
                      "block_diagrams": [{"page": 1, "title": "Board block diagram"}]}
        self.write_yaml("syr/border/product-tree.yaml", self.tree)
        self.write_yaml("syr/border/guide-lists.yaml", self.lists)
        cols_old = {"id": "ID", "question": "Question", "raised_by": "Statements", "owner": "Owner", "status": "Status", "answer": "Answer"}
        cols_new = {"id": "ID", "question": "Question or finding", "raised_by": "Raised by", "owner": "Owner", "status": "Status", "answer": "Answer"}
        self.config = {
            "source": {"file": "sources/spec.html", "version": "1.0", "sha256": sha(r / "sources" / "spec.html"), "form": "html"},
            "tables": {"requirement": {"id": "^Req ID$", "cite": "^Source$"},
                       "parameter": {"id": "^Parameter$", "cite": "^Section$"},
                       "open-issue": {"id": "^OI ID$", "cite": "^Section$"}},
            "cite_patterns": [r"§\s*([A-Z]?\d+(?:\.\d+)*)"],
            "stub_pattern": r"^stub\b",
            "issues": {"files": [{"path": "reference/earlier-issues.md", "columns": cols_old, "cite_column": "^Statements$"},
                                 {"path": "syr/issues.md", "columns": cols_new, "cite_column": "^Question or finding$"}],
                       "new": "syr/issues.md", "owner": "architect", "number_pattern": r"ISS-(\d+)"},
            "tree": "syr/border/product-tree.yaml", "lists": "syr/border/guide-lists.yaml", "areas": "syr/areas/areas.yaml",
            "model": "test-model", "effort": "low",
            "bounds": {"run": {"chapter": 1000000, "answers": 1000000, "border": 1000000},
                       "call": {k: 100000 for k in ("triage", "items", "placement", "corrective", "comparison", "amendment", "border")}},
            "border": {"documents": docs, "guide": "guide",
                       "selection": {"sheet": {"sections": [{"title": "2 Registers", "pages": [2]}], "call": 1},
                                     "note": {"pages": [1], "call": 1},
                                     "guide": {"pages": [2, 3], "call": 2}},
                       "chapters": ["1"],
                       "derived": {"folder": "derived", "revision": "0123abc", "markdown_sha256": pins}},
            "seed": 7,
        }
        self.save_config()

    # ------------------------------------------------------------------ files
    def path(self, rel):
        return self.root / rel

    def read(self, rel):
        return (self.root / rel).read_text(encoding="utf-8")

    def write(self, rel, text):
        p = self.root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        return p

    def write_yaml(self, rel, data):
        return self.write(rel, dump_yaml(data))

    def yaml(self, rel):
        return yaml.safe_load(self.read(rel))

    def save_config(self):
        self.write_yaml("syr/config.yaml", self.config)

    def set_source(self, html, version=None):
        self.write("sources/spec.html", html)
        self.config["source"]["sha256"] = sha(self.root / "sources" / "spec.html")
        self.config["border"]["documents"]["main"]["sha256"] = self.config["source"]["sha256"]
        if version:
            self.config["source"]["version"] = version
        self.save_config()

    # ------------------------------------------------------------------ source
    def passages(self):
        return P.parse_html(self.read("sources/spec.html").encode(), cells=True)

    def n(self, text):
        """Passage number of the passage whose text starts with `text`."""
        hits = [p["n"] for p in self.passages() if p["text"].startswith(text)]
        assert len(hits) == 1, (text, hits)
        return hits[0]

    def chapter_passages(self, ch="2"):
        return [p for p in self.passages() if p["section"] == ch or p["section"].startswith(ch + ".")]

    # ------------------------------------------------------------------ run
    def syr(self, *args, runner=None, backends=None, out=None):
        argv = list(map(str, args)) + ["--project", str(self.root)] + (["--out", str(out)] if out else [])
        return cli.main(argv, runner=runner, backends=backends)

    def run_chapter(self, replies, *extra, out=None, runner=None, chapter="2"):
        return self.syr("chapter", chapter, "--backend", "fake", *extra, backends=Backends("fake", replies, runner or forbid), out=out)

    def rundir(self, chapter="2", out=None):
        return Path(out or self.root) / "syr" / "graph" / chapter

    def usage(self, chapter="2", out=None, folder=None):
        p = Path(folder) if folder else self.rundir(chapter, out) / "calls" / "usage.jsonl"
        if p.is_dir():
            p = p / "calls" / "usage.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.is_file() else []

    def graph(self, chapter="2", out=None):
        return yaml.safe_load((Path(out or self.root) / "syr" / "graph" / f"{chapter}.yaml").read_text())

    def git_init(self):
        for cmd in (["init", "-q"], ["add", "-A"], ["-c", "user.email=t@example.invalid", "-c", "user.name=t", "commit", "-q", "-m", "fixture"]):
            subprocess.run(["git", "-C", str(self.root), *cmd], check=True, capture_output=True)
        return subprocess.run(["git", "-C", str(self.root), "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()


def forbid(*a, **k):
    raise AssertionError(f"a process was started: {a}")


# ---------------------------------------------------------------------- replies of a good run of chapter 2
def good_triage(pj):
    cat = {}
    for p in pj.chapter_passages():
        t = p["text"]
        cat[str(p["n"])] = ("requirement" if "shall provide" in t or "shall transfer" in t else
                            "decision" if t.startswith("The port buffer") else
                            "context" if t.startswith("The buffer holds") else
                            "issue" if t.startswith("Stub") else "information")
    return {"triage": cat, "notes": ["Agent: made-up triage of the test."]}


def good_items(pj):
    n = pj.n
    return {"items": [
        {"key": "c1", "kind": "requirement", "text": "The router shall provide two frame ports.",
         "source": [{"passage": n("The router shall provide two"), "role": "text", "exact": "The router shall provide two frame ports."},
                    {"passage": n("RQ-1"), "role": "requirement-table-row", "exact": "The router shall provide two frame ports."}]},
        {"key": "c2", "kind": "requirement", "text": "Each port shall transfer frames at the rate PORT_RATE.", "verification": {"method": "test"},
         "source": [{"passage": n("Each port shall"), "role": "text", "exact": "Each port shall transfer frames at the rate PORT_RATE."},
                    {"passage": n("RQ-2"), "role": "requirement-table-row", "exact": "Each port shall transfer frames at PORT_RATE."}]},
        {"key": "c3", "kind": "parameter", "text": "PORT_RATE", "value": "1 Gbit/s", "unit": "Gbit/s",
         "source": [{"passage": n("PORT_RATE |"), "role": "parameters-index-row", "exact": "PORT_RATE | 1 Gbit/s"}]},
        {"key": "c4", "kind": "decision", "text": "The port buffer is placed inside the controller block.",
         "source": [{"passage": n("The port buffer"), "role": "text", "exact": "The port buffer shall be placed inside the controller block."}]},
        {"key": "c5", "kind": "context", "text": "The buffer holds 64 frames.",
         "source": [{"passage": n("The buffer holds"), "role": "text", "exact": "The buffer holds 64 frames."}]},
        {"key": "c6", "kind": "issue", "text": "Is a third port needed?",
         "source": [{"passage": n("OI-1"), "role": "open-issue-row", "exact": "Is a third port needed?"}]},
    ], "no_item": [{"passage": n("RQ-4"), "reason": "cites a section the source does not hold"},
                   {"passage": n("Stub:"), "reason": "a stub; the script adds its issue"}]}


def good_placement(pj):
    return {"items": [
        {"key": "r1", "from": ["c1"], "kind": "requirement", "type": "functional", "area": "ports", "text": "The router shall provide two frame ports."},
        {"key": "r2", "from": ["c2"], "kind": "requirement", "type": "performance", "area": "ports",
         "text": "Each port shall transfer frames at the rate PORT_RATE.", "uses": ["p3"]},
        {"key": "p3", "from": ["c3"], "kind": "parameter", "area": "ports", "text": "PORT_RATE", "value": "1 Gbit/s"},
        {"key": "d4", "from": ["c4"], "kind": "decision", "subtype": "allocation", "element": "CTRLAA", "area": "ports",
         "text": "The port buffer is placed inside the controller block."},
        {"key": "x5", "from": ["c5"], "kind": "context", "subtype": "other", "area": "ports", "text": "The buffer holds 64 frames."},
        {"key": "q6", "from": ["c6"], "kind": "issue", "area": "ports", "text": "Is a third port needed?", "concerns": ["r1"]},
    ], "issues_applied": [], "dropped": []}


U = {"input_tokens": 10, "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0, "output_tokens": 90}


def good_replies(pj, **over):
    """A fake script of a good run of chapter 2; `over` replaces the replies of a call (a list)."""
    m = {"triage": {"replies": [{"yaml": good_triage(pj), "usage": U}]},
         "items": {"replies": [{"yaml": good_items(pj), "usage": U}]},
         "placement": {"replies": [{"yaml": good_placement(pj), "usage": U}]}}
    for k, v in over.items():
        m[k.replace("_", "-")] = {"replies": v}
    return m


def base_graph(pj):
    """A chapter graph of chapter 2 that passes every check (identifiers made up for the check tests)."""
    v, n = "1.0", pj.n
    a = lambda sec, ex, role="text": {"version": v, "section": sec, "exact": ex, "role": role}  # noqa: E731
    items = [
        {"id": "RAAAA2", "kind": "requirement", "type": "functional", "area": "ports", "text": "The router shall provide two frame ports.",
         "source": [a("2", "The router shall provide two frame ports."), a("A", "The router shall provide two frame ports.", "requirement-table-row")]},
        {"id": "RAAAA3", "kind": "requirement", "type": "performance", "area": "ports", "text": "Each port shall transfer frames at the rate PORT_RATE.",
         "source": [a("2.1", "Each port shall transfer frames at the rate PORT_RATE."), a("A", "Each port shall transfer frames at PORT_RATE.", "requirement-table-row")],
         "uses": ["PAAAA4"]},
        {"id": "PAAAA4", "kind": "parameter", "area": "ports", "text": "PORT_RATE", "value": "1 Gbit/s",
         "source": [a("A", "PORT_RATE | 1 Gbit/s", "parameters-index-row")]},
        {"id": "DAAAA5", "kind": "decision", "subtype": "allocation", "element": "CTRLAA", "area": "ports",
         "text": "The port buffer is placed inside the controller block.", "source": [a("2.1", "The port buffer shall be placed inside the controller block.")]},
        {"id": "XAAAA6", "kind": "context", "subtype": "other", "area": "ports", "text": "The buffer holds 64 frames.",
         "source": [a("2.1", "The buffer holds 64 frames.")]},
        {"id": "QAAAA7", "kind": "issue", "iss": "ISS-6", "area": "ports", "text": "Is a third port needed?",
         "source": [a("A", "Is a third port needed?", "open-issue-row")], "concerns": ["RAAAA2"]},
        {"id": "QAAAA8", "kind": "issue", "iss": "ISS-8", "area": "ports", "text": "Section 2.2 is a stub: Stub: content pending.",
         "source": [a("2.2", "Stub: content pending.")]},
    ]
    for i in items:
        i["status"], i["level"] = "draft", "system"
    wo = [{"version": v, "section": p["section"], "exact": p["text"]} for p in pj.passages()
          if p["n"] in (n("2 Ports"), n("2.1 Port speed"), n("2.2 Debug"), n("The clock of the ports"), n("RQ-4"))]
    return {"chapter": "2", "items": items, "without_item": wo}


def item(g, iid):
    return next(i for i in g["items"] if i["id"] == iid)


@pytest.fixture
def pj(tmp_path):
    return Project(tmp_path / "project")


@pytest.fixture
def check_graph(pj, capsys):
    """Write a graph of chapter 2 and run `syr check graph 2`: -> (exit status, output lines)."""
    def run(g):
        pj.write_yaml("syr/graph/2.yaml", g)
        capsys.readouterr()
        code = pj.syr("check", "graph", "2")
        return code, capsys.readouterr().out.splitlines()
    return run


def lines_of(lines, prefix):
    return [ln for ln in lines if ln.startswith(prefix)]


def deep(x):
    return copy.deepcopy(x)
