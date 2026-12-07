#!/usr/bin/env python3
"""statements: list the statements of an HTML source document (SYR pass 1).

Usage: statements.py <source.html> <out-dir> [--prefix STM]

One row per paragraph, list item, table row, definition pair, heading, caption, preformatted block, and per run
of text that sits directly in a block outside those (a call-out, a title block). Text verbatim, whitespace
collapsed; table cells joined with " | "; a nested item is its own row and the outer row keeps its own text.
Skipped: head, script, style, inline SVG, navigation, form controls, deleted text.
A prose row (paragraph, list item, standalone text, definition) that holds several sentences is split into one
row per sentence, each a verbatim span; the sentences, joined by one space, are the original text. Table rows,
headings, captions and preformatted blocks stay whole.
Location `§<section> #<n>`: <section> is the number of the nearest numbered heading above ("0" before the first),
<n> the row count in that section. Identifier `<prefix>-<section>-<n>`, a sentence of a split row
`<prefix>-<section>-<n>.<k>`.
Output: <out-dir>/<chapter>.md, one table per chapter (first number of the section), columns
ID | Text | Type | Reason. ID and Text are written by this tool only. Type and Reason are kept on a rerun for
every row whose ID and Text are unchanged. Deterministic: the same input gives the same bytes.
Refuses (exit 1, nothing written) a row tag left unclosed: it would misplace a statement with no sign.

Adapted from `scripts/reqs/reqslib/extract.py` of the previous agent (soc-fpga-agent-v0, commit 6333f41):
parser, row rules and location kept; the bare-text refusal replaced by a row; store, counter and
new-version alignment not carried.
"""
import html.parser
import re
import sys
from pathlib import Path

SKIP_TAGS = {"head", "script", "style", "svg", "nav", "select", "button", "textarea", "del", "template", "noscript"}
ITEM_TAGS = {"p", "li", "tr", "dt", "dd", "h1", "h2", "h3", "h4", "h5", "h6", "caption", "figcaption", "pre"}
HEADINGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
VOID = {"br", "img", "input", "meta", "link", "hr", "col", "source", "wbr", "area", "base", "embed", "param", "track"}
INLINE = {"a", "abbr", "b", "code", "em", "i", "kbd", "mark", "small", "span", "strong", "sub", "sup", "u", "var"}
NUMBERED = re.compile(r"^(?:Appendix\s+([A-Z])|([A-Z](?:\.\d+)+)|(\d+(?:\.\d+)*))\.?(?=\s|$)")


PROSE = {"p", "li", "text", "dl"}
NO_END = ("e.g.", "i.e.", "vs.", "etc.", "Fig.", "No.", "Rev.", "Ref.", "Sec.", "approx.", "max.", "min.", "cf.", "incl.", "excl.")
_SENT = re.compile(r"(?<=[.!?])[\")\]\u201d]*\s+(?=[\"(\[\u201c]?[A-Z0-9])")


def sentences(text):
    """Verbatim sentences of a prose text; ' '.join(result) == text."""
    out, start = [], 0
    for m in _SENT.finditer(text):
        head = text[start:m.start() + len(m.group().rstrip())].rstrip()
        if head.endswith(NO_END) or re.search(r"(?:^|\s)\d+\.$", head):
            continue
        out.append(head)
        start = m.end()
    out.append(text[start:])
    return out


class Refused(Exception):
    pass


class _Parser(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows = []      # [tag, [parts]] in start order
        self.stack = []     # indices of open rows
        self.skip = None    # [tag, depth] of the open skip zone
        self.bare = None    # index of the open bare-text row
        self.faults = []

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
        if tag in ("td", "th") and self.stack and self.rows[self.stack[-1]][0] == "tr":
            parts = self.rows[self.stack[-1]][1]
            if "".join(parts).strip():
                parts.append(" | ")
        if tag in ITEM_TAGS:
            self.rows.append([tag, []])
            self.stack.append(len(self.rows) - 1)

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
        if tag in ITEM_TAGS:
            for k in range(len(self.stack) - 1, -1, -1):
                if self.rows[self.stack[k]][0] == tag:
                    for j in self.stack[k + 1:]:
                        self.faults.append(f"<{self.rows[j][0]}> not closed before </{tag}>")
                    del self.stack[k:]
                    break

    def handle_data(self, data):
        if self.skip:
            return
        if self.stack:
            self.rows[self.stack[-1]][1].append(data)
        elif data.strip() or self.bare is not None:
            if self.bare is None:
                self.rows.append(["text", []])
                self.bare = len(self.rows) - 1
            self.rows[self.bare][1].append(data)

    def close(self):
        super().close()
        for j in self.stack:
            self.faults.append(f"<{self.rows[j][0]}> not closed at the end of the document")


def parse_html(raw):
    """bytes -> [(section, 'n' or 'n.k', text)] in document order."""
    p = _Parser()
    p.feed(raw.decode("utf-8"))
    p.close()
    if p.faults:
        raise Refused("source not listable:\n  " + "\n  ".join(p.faults))
    rows = []
    for tag, parts in p.rows:
        text = re.sub(r"\s+", " ", "".join(parts)).strip()
        if not text:
            continue
        if tag == "dd" and rows and rows[-1][0] == "dt":
            rows[-1] = ("dl", f"{rows[-1][1]}: {text}")
            continue
        rows.append((tag, text))
    items, section, count = [], "0", {}
    for tag, text in rows:
        if tag in HEADINGS:
            m = NUMBERED.match(text)
            if m:
                section = next(g for g in m.groups() if g)
        count[section] = count.get(section, 0) + 1
        parts = sentences(text) if tag in PROSE else [text]
        assert " ".join(parts) == text
        for k, part in enumerate(parts, 1):
            items.append((section, f"{count[section]}.{k}" if len(parts) > 1 else str(count[section]), part))
    return items


def _cell(text):
    return text.replace("\\", "\\\\").replace("|", "\\|")


def _uncell(text):
    return re.sub(r"\\(.)", r"\1", text)


def _read_kept(path):
    """{id: (text, type, reason)} of an existing chapter file."""
    kept = {}
    if path.is_file():
        for line in path.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)]
            if len(cells) == 6 and re.fullmatch(r"[A-Z]+-[\w.]+-\d+(?:\.\d+)?", cells[1]):
                kept[cells[1]] = (_uncell(cells[2]), cells[3], cells[4])
    return kept


def main(argv):
    if len(argv) < 3:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    src, out = Path(argv[1]), Path(argv[2])
    prefix = argv[argv.index("--prefix") + 1] if "--prefix" in argv else "STM"
    try:
        items = parse_html(src.read_bytes())
    except Refused as e:
        print(e, file=sys.stderr)
        return 1
    chapters = {}
    for section, n, text in items:
        chapters.setdefault(section.split(".")[0], []).append((f"{prefix}-{section}-{n}", f"§{section} #{n}", text))
    out.mkdir(parents=True, exist_ok=True)
    total = carried = 0
    for ch, rows in chapters.items():
        path = out / (f"{int(ch):02d}.md" if ch.isdigit() else f"{ch}.md")
        kept = _read_kept(path)
        title = next((t for _, _, t in rows if NUMBERED.match(t)), "Front matter")
        lines = [f"# Statements: {title}", "",
                 f"Source: `{src.name}`. ID and Text are written by `statements.py` and never edited; "
                 "Type and Reason are written by SYR pass 2.", "",
                 "| ID | Text | Type | Reason |", "|---|---|---|---|"]
        for sid, _, text in rows:
            typ, why = "", ""
            if sid in kept and kept[sid][0] == text:
                typ, why = kept[sid][1], kept[sid][2]
                carried += bool(typ)
            lines.append(f"| {sid} | {_cell(text)} | {typ} | {why} |")
            total += 1
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{src.name}: {total} statements in {len(chapters)} chapters; {carried} classes kept")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
