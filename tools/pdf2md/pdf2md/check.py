"""pdf2md check: a derived folder against its PDF (specification PDS.R12 to PDS.R20).
The page count, the text layer and the second table extraction come from pdfplumber, a library other than the converters."""
import collections, html, json, pathlib, re

import pdfplumber

from . import DEFAULT_CONFIG
from .common import environment, flat, grid, coverage_holes, inside, iou, row_sig, sha256_file, sha256_text, words


def load(folder):
    folder = pathlib.Path(folder)
    man = json.load(open(folder / "manifest.json"))
    blocks = json.load(open(folder / f"{folder.name}.blocks.json"))
    md = (folder / f"{folder.name}.md").read_bytes().decode("utf-8")
    return man, blocks, md


def block_texts(md):
    """Block id -> its Markdown body, split on the block comments of PDS.R1."""
    out = {}
    for m in re.finditer(r"<!-- b:(\d{4}) p:[\d-]+ -->\n(.*?)(?=\n\n<!-- b:\d{4} |\Z)", md, re.S):
        out[m.group(1)] = m.group(2)
    return out


def plain(text):
    """Markdown or HTML table text without markup, for word search."""
    text = re.sub(r"</?(?:table|thead|tbody|tr|th|td)\b[^>]*>", " ", text)  # only the tags of PDS.R5 tables: "<" and ">" of the text stay
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\(continues b:\d{4}\)", " ", text)  # words the tool writes are not page text (PDS.R6, PDS.R4 fallback line)
    text = re.sub(r"(?m)^Figure \d+ on page \d+ of \S+\.pdf$", " ", text)
    return html.unescape(text)


def page_words(page, exclusions, crop=None):
    out = []
    for w in page.extract_words():
        cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
        if crop is not None and not inside(cx, cy, crop, pad=2):
            continue
        if crop is None and any(inside(cx, cy, e["bbox"]) for e in exclusions):
            continue
        out += words(w["text"])
    return out


def found_share(ref_words, text):
    f = flat(text)
    need = collections.Counter(ref_words)
    got = sum(min(n, f.count(w)) for w, n in need.items())
    return got / len(ref_words) if ref_words else None, len(ref_words) - got


def table_flags(rec, page, config, other_rows):
    t = rec["table"]
    g = grid(t)
    flags = []
    region = rec["bbox"]
    ref = page_words(page, [], crop=region)
    text = " ".join(" ".join(r) for r in g)
    share, lost = found_share(ref, text)
    if share is not None and 1 - share > config["table_word_limit"]:
        flags.append(f"PDS.R15 words of the region lost {1 - share:.2f}")
    region_flat = flat(" ".join(w["text"] for w in page.extract_words() if inside((w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2, region, pad=2)))
    cells = [c for r in g for c in r if flat(c)]
    extra = sum(1 for c in cells if not all(flat(x) in region_flat for x in c.split())) / max(1, len(cells))
    if extra > config["table_word_limit"]:
        flags.append(f"PDS.R15 cells not in the region {extra:.2f}")
    mine = [row_sig(r) for r in g if row_sig(r)]
    if other_rows and mine:
        agree = sum(1 for r in mine if r in other_rows) / len(mine)
        if agree < config["row_agreement_limit"]:
            flags.append(f"PDS.R16 rows agreeing with the second extractor {agree:.2f}")
    if coverage_holes(t):
        flags.append("PDS.R17 ragged rows")
    n_cells = max(1, t["rows"] * t["cols"])
    if sum(1 for r in g for c in r if not flat(c)) / n_cells > config["empty_cell_limit"]:
        flags.append("PDS.R17 share of empty cells")
    if any(not any(flat(r[j]) for r in g) for j in range(t["cols"])):
        flags.append("PDS.R17 empty column")
    if g:
        hdr_last = max((j for j, c in enumerate(g[0]) if flat(c)), default=-1)
        hdr_span = max((c["c"] + c["cs"] - 1 for c in t["cells"] if c["r"] == 0), default=-1)
        if any(max((j for j, c in enumerate(r) if flat(c)), default=-1) > max(hdr_last, hdr_span) for r in g[1:]):
            flags.append("PDS.R17 row longer than its header")
    if t["rows"] < 2 or t["cols"] < 2:
        flags.append("PDS.R17 one row or one column")
    if "register" in config["rules"]:
        hdr = [flat(c) for r in g[:3] for c in r]
        if all(str(b) in hdr for b in range(8)):
            for r in g:
                for c in r[1:]:
                    toks = [x for x in re.sub(r"\s*_\s*", "_", c).split() if re.match(r"^[A-Za-z][A-Za-z0-9_\[\]:]*$", x)]
                    if len(toks) > 1:
                        flags.append("PDS.R18 register cell holds two fields")
                        break
                else:
                    continue
                break
    if "electrical" in config["rules"] and g:
        h = [flat(c) for c in g[0]]
        if all(k in h for k in ("min", "typ", "max")):
            im, it, ix = h.index("min"), h.index("typ"), h.index("max")
            num = lambda s: float(s.replace("−", "-").replace("–", "-")) if re.fullmatch(r"\s*[-−–]?\d+(\.\d+)?\s*", s or "") else None
            for r in g[1:]:
                vals = [num(r[i]) for i in (im, it, ix)]
                v = [x for x in vals if x is not None]
                if v != sorted(v):
                    flags.append("PDS.R18 MIN, TYP, MAX out of order")
                    break
    return flags


def check(folder, source=None):
    folder = pathlib.Path(folder)
    man, blocks, md = load(folder)
    config = man["environment"]["config"]
    src = pathlib.Path(source) if source else folder.parent.parent / "sources" / man["source"]["file"]
    report = {"folder": str(folder), "source": str(src), "findings": [], "pages": {}, "suspect_tables": [], "tables_not_compared": 0}
    find = report["findings"]
    # PDS.R20 hand edit, PDS.R19 staleness
    if sha256_text(md) != man["markdown_sha256"]:
        find.append("PDS.R20 edited: the Markdown differs from the manifest")
    if not src.exists():
        find.append(f"source not found: {src}")
        return report
    if sha256_file(src) != man["source"]["sha256"]:
        find.append("PDS.R19 stale: the PDF differs from the manifest")
    # the configuration the tool uses now: its defaults with the rule sets chosen at conversion (PDS.R19)
    current = dict(DEFAULT_CONFIG, rules=config.get("rules", []))
    now = environment(current, "opendataloader-pdf" in man["environment"]["converters"])
    for key in ("tool", "converters", "runtimes", "config_sha256", "model_revisions"):
        if now[key] != man["environment"][key]:
            find.append(f"PDS.R19 stale: {key} differs from the manifest ({man['environment'][key]} -> {now[key]})")
    texts = block_texts(md)
    by_page = collections.defaultdict(list)
    for b in blocks:
        for p in range(b["page"][0], b["page"][1] + 1):
            by_page[p].append(b)
    excl = collections.defaultdict(list)
    for e in man["excluded"]:
        excl[e["page"]].append(e)
    with pdfplumber.open(src) as pdf:
        n = len(pdf.pages)
        if n != man["source"]["pages"]:
            find.append(f"PDS.R12 page count {n} differs from the manifest ({man['source']['pages']})")
        for p in range(1, n + 1):
            page = pdf.pages[p - 1]
            bs = by_page.get(p, [])
            ref = page_words(page, excl[p])
            has_text = bool((page.extract_text() or "").strip())
            if not bs:
                find.append(f"PDS.R12 page {p} holds no block")
                report["pages"][p] = None
                continue
            if not has_text:
                ok = any(b["kind"] == "figure" for b in bs)
                report["pages"][p] = 1.0 if ok else 0.0
                if not ok:
                    find.append(f"PDS.R13 page {p} without text holds no figure block")
                continue
            share, lost = found_share(ref, " ".join(plain(texts.get(b["id"], "")) for b in bs))
            report["pages"][p] = 1.0 if share is None else round(share, 3)
            if share is not None and share < config["coverage_threshold"]:
                find.append(f"PDS.R13 page {p} not covered: {share:.3f} of its words found, {lost} missing")
        # table check, every table (PDS.R15 to PDS.R18)
        tables = [b for b in blocks if b["kind"] == "table"]
        second = {}
        for b in tables:
            p = b["page"][0]
            if p not in second:
                second[p] = [(t.bbox, [row_sig(r) for r in t.extract() if row_sig(r)]) for t in pdf.pages[p - 1].find_tables()]
            # the second extractor's rows of the tables overlapping this one; none overlapping: not compared
            other = [r for box, rows in second[p] if iou(list(box), b["bbox"]) > 0.1 for r in rows]
            if not other:
                report["tables_not_compared"] += 1
            fl = table_flags(b, pdf.pages[p - 1], config, other)
            if b.get("continues") is None:
                prev = next((x for x in reversed(blocks) if int(x["id"]) < int(b["id"])), None)
                if prev and prev["kind"] == "table" and prev["page"][1] == p - 1 and prev["table"]["cols"] == b["table"]["cols"]:
                    fl.append("PDS.R17 continuation without mark")
            if fl:
                report["suspect_tables"].append({"file": man["source"]["file"], "page": p, "block": b["id"], "source": b.get("source"), "rules": fl})
    covered = all(v is not None and v >= config["coverage_threshold"] for v in report["pages"].values())
    report["coverage_100"] = covered and len(report["pages"]) == n
    return report


def format_report(r):
    lines = [f"pdf2md check {r['folder']}", f"source: {r['source']}"]
    if r["pages"]:
        low = {p: v for p, v in r["pages"].items() if v is None or v < 0.98}
        lines.append(f"coverage: {'100 %' if r.get('coverage_100') else 'not 100 %'} ({len(r['pages'])} pages, {len(low)} not covered)")
        lines.append(f"tables: {len(r['suspect_tables'])} suspect; {r['tables_not_compared']} not compared (no table found by the second extractor)")
    for f in r["findings"]:
        lines.append(f"  - {f}")
    for t in r["suspect_tables"]:
        lines.append(f"  - suspect table {t['file']} p.{t['page']} (b:{t['block']}, {t['source']}): {'; '.join(t['rules'])}")
    return "\n".join(lines)
