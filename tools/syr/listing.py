"""A2 listing: the statements of one HTML source as records, through tools/statements/statements.py.

Identifiers and Text are those of statements.py (unchanged); this module adds the structure the records need
(kind, cells, table, header row, headings, figures) and the listing checks SYR.R16 and SYR.R17.
"""
import collections
import html
import html.parser
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "statements"))
import statements as S  # noqa: E402

NOT_LISTED = sorted(S.SKIP_TAGS - {"svg"})  # named classes of text not listed (SYR.R16); svg text is in figures


class _P(S._Parser):
    def __init__(self):
        super().__init__()
        self.meta = []
        self.table = 0

    def _pad(self):
        while len(self.meta) < len(self.rows):
            self.meta.append({})

    def handle_starttag(self, tag, attrs):
        if not self.skip:
            if tag == "table":
                self.table += 1
            if tag == "svg":
                self.rows.append(["figure", []])
                self.meta.append({"fig": "svg"})
                self.bare = None
            elif tag == "img":
                self.rows.append(["figure", []])
                self.meta.append({"fig": "img", "alt": dict(attrs).get("alt") or ""})
                self.bare = None
        n = len(self.rows)
        super().handle_starttag(tag, attrs)
        self._pad()
        if not self.skip and len(self.rows) > n and self.rows[-1][0] == "tr":
            self.meta[-1] = {"table": self.table, "cells": []}
        if not self.skip and tag in ("td", "th") and self.stack and self.rows[self.stack[-1]][0] == "tr":
            self.meta[self.stack[-1]]["cells"].append([])

    def handle_data(self, data):
        if not self.skip and self.stack:
            k = self.stack[-1]
            if self.rows[k][0] == "tr" and self.meta[k].get("cells"):
                self.meta[k]["cells"][-1].append(data)
        super().handle_data(data)
        self._pad()


def _norm(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def _attrs(s):
    return dict(re.findall(r'([\w:-]+)="([^"]*)"', s))


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def svg_parts(s):
    """Labels in source order and geometry; a label is covered where a filled rectangle drawn after it holds its anchor."""
    texts, lines, rects = [], [], []
    for m in re.finditer(r"<text\b([^>]*)>(.*?)</text>", s, flags=re.S | re.I):
        t = _norm(m.group(2))
        if t:
            a = _attrs(m.group(1))
            texts.append({"label": t, "x": a.get("x"), "y": a.get("y"), "anchor": a.get("text-anchor"), "_at": m.start()})
    for m in re.finditer(r"<(line|polyline|path)\b([^>]*)/?>", s, flags=re.I):
        a = _attrs(m.group(2))
        g = {"el": m.group(1)}
        for k in ("x1", "y1", "x2", "y2", "points", "d", "marker-end", "marker-start", "stroke-dasharray"):
            if k in a:
                g[k] = a[k]
        lines.append(g)
    for m in re.finditer(r"<rect\b([^>]*)/?>", s, flags=re.I):
        a = _attrs(m.group(1))
        r = {k: a[k] for k in ("x", "y", "width", "height", "fill", "stroke-dasharray") if k in a}
        r["_at"] = m.start()
        rects.append(r)
    covered = []
    for t in texts:
        x, y = _num(t["x"]), _num(t["y"])
        if x is None or y is None:
            continue
        for r in rects:
            rx, ry, rw, rh = (_num(r.get(k)) for k in ("x", "y", "width", "height"))
            if None in (rx, ry, rw, rh) or r["_at"] < t["_at"] or r.get("fill", "black").lower() in ("none", "transparent"):
                continue
            if rx <= x <= rx + rw and ry <= y <= ry + rh:
                covered.append(t["label"])
                break
    for t in texts:
        del t["_at"]
    for r in rects:
        del r["_at"]
    return [t["label"] for t in texts], {"texts": texts, "lines": lines, "rects": rects}, covered


def list_source(raw, src_id, prefix):
    """bytes -> list of statement records (dicts), in source order. Raises S.Refused."""
    h = raw.decode("utf-8")
    p = _P()
    p.feed(h)
    p.close()
    if p.faults:
        raise S.Refused("source not listable:\n  " + "\n  ".join(p.faults))
    svgs = [m.group(0) for m in re.finditer(r"<svg\b.*?</svg>", h, flags=re.S | re.I)]
    rows, isvg = [], 0
    for (tag, parts), meta in zip(p.rows, p.meta):
        if tag == "figure":
            if meta["fig"] == "svg":
                labels, geom, covered = svg_parts(svgs[isvg])
                isvg += 1
                f = {"labels": labels, "alt": "", "geometry": geom}
                if covered:
                    f["covered"] = covered
                rows.append(("figure", " ; ".join(labels), f))
            else:
                rows.append(("figure", meta.get("alt", ""), {"labels": [], "alt": meta.get("alt", ""), "raster": True,
                                                              "note": "raster image: its content is not listed"}))
            continue
        text = re.sub(r"\s+", " ", "".join(parts)).strip()
        if not text:
            continue
        if tag == "dd" and rows and rows[-1][0] == "dt":
            rows[-1] = ("dl", f"{rows[-1][1]}: {text}", {"term": rows[-1][1], "definition": text})
            continue
        m = {}
        if tag == "tr":
            m = {"table": meta.get("table"), "cells": [re.sub(r"\s+", " ", "".join(c)).strip() for c in meta.get("cells", [])]}
        rows.append((tag, text, m))
    items, section, count, figcount, heads, first_row = [], "0", {}, {}, {}, {}
    for tag, text, meta in rows:
        if tag == "figure":
            figcount[section] = figcount.get(section, 0) + 1
            items.append({"id": f"{prefix}-{section}-F{figcount[section]}", "source": src_id, "kind": "figure",
                          "section": section, "text": text, "headings": [heads[k] for k in sorted(heads)], **meta})
            continue
        if tag in S.HEADINGS:
            mm = S.NUMBERED.match(text)
            if mm:
                section = next(g for g in mm.groups() if g)
            heads = {k: v for k, v in heads.items() if k < int(tag[1])}
        count[section] = count.get(section, 0) + 1
        parts = S.sentences(text) if tag in S.PROSE else [text]
        for k, part in enumerate(parts, 1):
            n = f"{count[section]}.{k}" if len(parts) > 1 else str(count[section])
            it = {"id": f"{prefix}-{section}-{n}", "source": src_id, "kind": "heading" if tag in S.HEADINGS else tag,
                  "section": section, "text": part, "headings": [heads[x] for x in sorted(heads)]}
            if tag == "tr":
                t = meta["table"]
                it["table"] = t
                it["cells"] = meta["cells"]
                it["header_row"] = first_row.setdefault(t, it["id"]) if t in first_row else None
                first_row.setdefault(t, it["id"])
            if tag == "dl":  # the pieces as shown: the term and its definition, without the joining ": "
                it["cells"] = [meta["term"], part[len(meta["term"]) + 2:]] if k == 1 else [part]
            items.append(it)
        if tag in S.HEADINGS:
            heads[int(tag[1])] = items[-1]["id"]
    for i, it in enumerate(items):
        if it["kind"] == "figure":
            for j in range(i + 1, min(i + 4, len(items))):
                if items[j]["kind"] in ("figcaption", "caption") or items[j]["text"].startswith("Figure "):
                    it["caption"] = items[j]["id"]
                    break
    for n, it in enumerate(items, 1):
        it["place"] = n
    return items


class _Visible(html.parser.HTMLParser):
    """Independent walk: every text a reader is shown, block boundaries as spaces; the named classes apart."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.skip, self.dropped = [], None, collections.Counter()

    def handle_starttag(self, tag, attrs):
        if tag in S.VOID:
            self.out.append(" ")
            return
        if self.skip:
            if tag == self.skip[0]:
                self.skip[1] += 1
            return
        if tag in NOT_LISTED:
            self.skip = [tag, 1]
            return
        if tag not in S.INLINE:
            self.out.append(" ")

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[0]:
                self.skip[1] -= 1
                if not self.skip[1]:
                    self.skip = None
            return
        if tag not in S.INLINE and tag not in S.VOID:
            self.out.append(" ")

    def handle_data(self, d):
        if self.skip:
            if d.strip():
                self.dropped[self.skip[0]] += 1
            return
        self.out.append(d)


def visible_text(raw):
    v = _Visible()
    v.feed(raw.decode("utf-8"))
    v.close()
    return re.sub(r"\s+", " ", "".join(v.out)).strip(), dict(v.dropped)


def _pieces(st):
    if st["kind"] == "figure":
        return list(st.get("labels") or [])
    if st["kind"] in ("tr", "dl"):
        return list(st.get("cells") or [])
    return [st["text"]]


def _found_in_order(piece, flat):
    """The piece is the source's characters in order, in contiguous runs (a nested item taken out between them)."""
    pos, at = 0, 0
    first = flat.find(piece)
    if first >= 0:
        return True
    while pos < len(piece):
        k = 1
        j = flat.find(piece[pos:pos + 1], at)
        if j < 0:
            return False
        while pos + k < len(piece):
            j2 = flat.find(piece[pos:pos + k + 1], at)
            if j2 < 0:
                break
            j, k = j2, k + 1
        pos, at = pos + k, j + k
    return True


def listing_checks(raw, items):
    """SYR.R16 and SYR.R17 for one source: {check: [failures]}."""
    text, dropped = visible_text(raw)
    fails = {"SYR.R16 every text in exactly one statement": [], "SYR.R17 every Text verbatim in the source": []}
    flat = re.sub(r"\s", "", text)
    have = collections.Counter(flat)
    got = collections.Counter()
    for st in items:
        for piece in _pieces(st):
            got.update(re.sub(r"\s", "", piece))
            if piece and not _found_in_order(re.sub(r"\s", "", piece), flat):
                fails["SYR.R17 every Text verbatim in the source"].append(f"{st['id']}: {piece[:60]!r}")
    if have != got:
        missing, extra = have - got, got - have
        fails["SYR.R16 every text in exactly one statement"].append(
            f"characters shown but in no statement: {sum(missing.values())}; listed more than once or not shown: {sum(extra.values())}")
    return fails, dropped
