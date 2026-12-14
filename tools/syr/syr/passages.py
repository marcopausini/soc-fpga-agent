"""Passages of an HTML source (specification §3.2.1, method §1 term "Passage") and the quote lookup.

One passage per paragraph, list item, table row (cells joined by " | "), definition pair, heading, caption,
preformatted block, and run of text directly in a block outside those; a nested item is its own passage. Skipped:
head, script, style, inline SVG, navigation, form controls, deleted text. Text verbatim, whitespace collapsed; `n`
the order in the document from 1; `section` the number of the nearest numbered heading above, "0" before the first;
`html_id` the id of the nearest heading above that has one (not written to the passage index). A source with an
element of a passage left unclosed is refused before any call (SYRA.R62, exit 1).

`records()` gives the records of the passage index (§2.4, SYRA.R107): `n`, `section`, `block`, `text`, `anchor`
(`prefix` empty, `exact` the text). `find()` looks a quote up in a section and its subsections (the product-tree
sources, `tree.source`); `find_in()` in the section only (an anchor of a graph file, `graph.quote`).

Provenance: `passages.py` at tag `wi-019-final` (itself the parser of the WI-016 trial tool), the parser kept as it
was; changed: `in_section` defined here (the foundation's `common.py` no longer holds it), `records()` and
`find_in()` added, `sentences()` added for the checks of a quoted sentence (`graph.condition`, `graph.number`).
"""
import html.parser
import re

from syr.common import Refused, collapse

SKIP_TAGS = {"head", "script", "style", "svg", "nav", "select", "button", "textarea", "del", "template", "noscript"}
ITEM_TAGS = {"p", "li", "tr", "dt", "dd", "h1", "h2", "h3", "h4", "h5", "h6", "caption", "figcaption", "pre"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
VOID = {"br", "img", "input", "meta", "link", "hr", "col", "source", "wbr", "area", "base", "embed", "param", "track"}
INLINE = {"a", "abbr", "b", "code", "em", "i", "kbd", "mark", "small", "span", "strong", "sub", "sup", "u", "var"}
NUMBERED = re.compile(r"^(?:Appendix\s+([A-Z])|([A-Z](?:\.\d+)+)|(\d+(?:\.\d+)*))\.?(?=\s|$)")


class _Parser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []      # [tag, [parts], id, line] in start order
        self.stack = []     # indices of open rows
        self.skip = None    # [tag, depth] of the open skip zone
        self.bare = None    # index of the open bare-text row
        self.faults = []
        self.tables = []    # numbers of the open tables, innermost last
        self.ntables = 0
        self.cells = {}     # row index -> list of (tag, parts) of its cells
        self.cell = None    # [row index, parts] of the open cell
        self.row_table = {}  # row index -> table number

    def handle_starttag(self, tag, attrs):
        if self.skip:
            if tag == self.skip[0] and tag not in VOID:
                self.skip[1] += 1
            return
        if tag in VOID:
            if tag == "br":
                k = self.stack[-1] if self.stack else self.bare
                if k is not None:
                    self.rows[k][1].append(" ")
            return
        if tag in SKIP_TAGS:
            self.skip = [tag, 1]
            return
        if tag not in INLINE:
            self.bare = None
        if tag == "table":
            self.ntables += 1
            self.tables.append(self.ntables)
        if tag in ("td", "th") and self.stack and self.rows[self.stack[-1]][0] == "tr":
            parts = self.rows[self.stack[-1]][1]
            if "".join(parts).strip():
                parts.append(" | ")
            self.cell = [self.stack[-1], []]
            self.cells.setdefault(self.stack[-1], []).append((tag, self.cell[1]))
        if tag in ITEM_TAGS:
            self.rows.append([tag, [], dict(attrs).get("id") or "", self.getpos()[0]])
            self.stack.append(len(self.rows) - 1)
            if tag == "tr" and self.tables:
                self.row_table[len(self.rows) - 1] = self.tables[-1]

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[0]:
                self.skip[1] -= 1
                if self.skip[1] == 0:
                    self.skip = None
            return
        if tag not in INLINE:
            self.bare = None
        if tag in ("td", "th"):
            self.cell = None
        if tag == "table" and self.tables:
            self.tables.pop()
        if tag in ITEM_TAGS:
            for k in range(len(self.stack) - 1, -1, -1):
                if self.rows[self.stack[k]][0] == tag:
                    for j in self.stack[k + 1:]:
                        self.faults.append(f"<{self.rows[j][0]}> of line {self.rows[j][3]} not closed before </{tag}>")
                    del self.stack[k:]
                    break

    def handle_data(self, data):
        if self.skip:
            return
        if self.cell is not None:
            self.cell[1].append(data)
        if self.stack:
            self.rows[self.stack[-1]][1].append(data)
        elif data.strip() or self.bare is not None:
            if self.bare is None:
                self.rows.append(["text", [], "", self.getpos()[0]])
                self.bare = len(self.rows) - 1
            self.rows[self.bare][1].append(data)

    def close(self):
        super().close()
        for j in self.stack:
            self.faults.append(f"<{self.rows[j][0]}> of line {self.rows[j][3]} not closed at the end of the document")


def parse_html(raw, cells=False):
    """bytes -> [dict(n, section, html_id, tag, text)] in document order.

    cells=True adds to every table-row passage: table (number of the table, from 1), cells (text of each cell,
    whitespace collapsed, empty cells kept) and header (the row holds a <th> cell).
    """
    p = _Parser()
    p.feed(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    p.close()
    if p.faults:
        raise Refused("source refused (SYRA.R62): " + "; ".join(p.faults), p.faults)
    rows = []
    for k, (tag, parts, hid, _line) in enumerate(p.rows):
        text = collapse("".join(parts))
        if not text:
            continue
        if tag == "dd" and rows and rows[-1][0] == "dt":
            rows[-1] = ("dl", f"{rows[-1][1]}: {text}", rows[-1][2], None)
            continue
        extra = None
        if cells and tag == "tr":
            cl = p.cells.get(k, [])
            extra = {"table": p.row_table.get(k, 0), "cells": [collapse("".join(c)) for _, c in cl],
                     "header": any(t == "th" for t, _ in cl)}
        rows.append((tag, text, hid, extra))
    out, section, html_id = [], "0", ""
    for tag, text, hid, extra in rows:
        if tag in HEADINGS:
            m = NUMBERED.match(text)
            if m:
                section = next(g for g in m.groups() if g)
            if hid:
                html_id = hid
        row = {"n": len(out) + 1, "section": section, "html_id": html_id, "tag": tag, "text": text}
        if extra:
            row.update(extra)
        out.append(row)
    return out


def find(passages, section, exact):
    """Passages of `section` (or its subsections) whose text holds `exact`, whitespace collapsed."""
    q = collapse(exact)
    return [p for p in passages if in_section(p["section"], section) and q and q in p["text"]]


def in_section(passage_section, section):
    """True when a passage's section is `section` or one of its subsections."""
    passage_section, section = str(passage_section), str(section)
    return passage_section == section or passage_section.startswith(section + ".")


def find_in(passages, section, exact):
    """Passages of `section` only whose text holds `exact`, whitespace collapsed (`graph.quote`)."""
    q = collapse(exact)
    return [p for p in passages if str(p["section"]) == str(section) and q and q in collapse(p["text"])]


def records(passages):
    """The records of the passage index (SYRA.R107), identifiers aside: `n`, `section`, `block`, `text`, `anchor`."""
    return [{"n": p["n"], "section": p["section"], "block": p["tag"], "text": p["text"],
             "anchor": {"prefix": "", "exact": p["text"]}} for p in passages]


def sentences(text):
    """The sentences of a text, each a verbatim part of it: a sentence ends at '.', '!' or '?' followed by white space
    and an upper-case letter, outside parentheses; ';' ends none."""
    out, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")" and depth > 0:
            depth -= 1
        elif ch in ".!?" and depth == 0 and re.match(r"\s+[A-Z]", text[i + 1:i + 3] or ""):
            out.append(text[start:i + 1].strip())
            start = i + 1
    out.append(text[start:].strip())
    return [s for s in out if s]
