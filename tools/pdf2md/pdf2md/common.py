"""Shared helpers: fingerprints of the environment, text normalisation, boxes, table model and its Markdown."""
import hashlib, html, importlib.metadata, json, os, pathlib, re, subprocess, unicodedata

from . import VERSION


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def config_hash(config):
    return sha256_text(json.dumps(config, sort_keys=True))


def java_version():
    try:
        out = subprocess.run(["java", "-version"], capture_output=True, text=True, timeout=30)
        lines = [l.strip() for l in (out.stderr or out.stdout).splitlines() if l.strip() and not re.match(r"(NOTE: )?Picked up ", l)]
        return lines[0]  # the version line; a notice such as "Picked up JAVA_TOOL_OPTIONS" is not the runtime
    except (OSError, subprocess.SubprocessError, IndexError):
        return None


def model_revisions():
    """Revisions of the Docling models in the Hugging Face cache, read from refs/main of each docling-project repository."""
    hub = pathlib.Path(os.environ.get("HF_HUB_CACHE") or pathlib.Path(os.environ.get("HF_HOME", pathlib.Path.home() / ".cache/huggingface")) / "hub")
    revs = {}
    for d in sorted(hub.glob("models--docling-project--*")):
        ref = d / "refs" / "main"
        if ref.exists():
            revs[d.name.removeprefix("models--").replace("--", "/")] = ref.read_text().strip()
    return revs


def environment(config, untagged):
    """Everything the derived folder depends on besides the PDF (PDS.R11, PDS.R19)."""
    v = lambda p: importlib.metadata.version(p)
    conv = {"docling": v("docling"), "docling-core": v("docling-core"), "docling-ibm-models": v("docling-ibm-models"), "pypdfium2": v("pypdfium2")}
    if untagged and config["untagged_tables"] == "opendataloader":
        conv["opendataloader-pdf"] = v("opendataloader-pdf")
    return {
        "tool": VERSION,
        "converters": conv,
        "runtimes": {"java": java_version()} if "opendataloader-pdf" in conv else {},
        "check_library": {"pdfplumber": v("pdfplumber")},
        "config": config,
        "config_sha256": config_hash(config),
        "model_revisions": model_revisions(),
    }


def norm(s):
    s = unicodedata.normalize("NFKC", s or "")
    return re.sub(r"[–−—‐‑]", "-", s)


def flat(s):
    return re.sub(r"\s+", "", norm(s)).lower()


def words(s):
    """Words of two characters or more, stripped of surrounding punctuation, case folded (PDS.R13)."""
    out = []
    for t in re.sub(r"\.{4,}", " ", norm(s)).split():  # a dot leader, four dots or more (contents, revision history), separates words; "1...4" stays one word
        w = re.sub(r"^\W+|\W+$", "", t).lower()
        if len(w) >= 2:
            out.append(w)
    return out


def row_sig(cells):
    """A row as the sequence of its non-empty cells, whitespace ignored, repeated neighbours once (PDS.R16, A2)."""
    out = []
    for c in cells:
        c = flat(c)
        if c and (not out or out[-1] != c):
            out.append(c)
    return tuple(out)


def to_topleft(bbox, page_height):
    """Docling or OpenDataLoader box in PDF points, bottom-left origin -> (x0, top, x1, bottom), top-left origin."""
    l, t, r, b = bbox
    return [round(l, 2), round(page_height - t, 2), round(r, 2), round(page_height - b, 2)]


def iou(a, b):
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0, x1 - x0) * max(0, y1 - y0)
    area = lambda q: max(0, q[2] - q[0]) * max(0, q[3] - q[1])
    u = area(a) + area(b) - inter
    return inter / u if u else 0.0


def inside(x, y, box, pad=1.0):
    return box[0] - pad <= x <= box[2] + pad and box[1] - pad <= y <= box[3] + pad


# Table model: {"rows": n, "cols": m, "cells": [{"r", "c", "rs", "cs", "text"}]}

def grid(table):
    """Rows of cell texts; a spanned cell is kept in its first row and column only, the covered positions empty."""
    g = [["" for _ in range(table["cols"])] for _ in range(table["rows"])]
    for c in table["cells"]:
        if c["r"] < table["rows"] and c["c"] < table["cols"]:
            g[c["r"]][c["c"]] = c["text"]
    return g


def coverage_holes(table):
    """Positions of the grid that no cell covers (ragged rows, PDS.R17)."""
    cov = [[False] * table["cols"] for _ in range(table["rows"])]
    for c in table["cells"]:
        for r in range(c["r"], min(table["rows"], c["r"] + c["rs"])):
            for k in range(c["c"], min(table["cols"], c["c"] + c["cs"])):
                cov[r][k] = True
    return [(r, k) for r in range(table["rows"]) for k in range(table["cols"]) if not cov[r][k]]


def _cell_md(t):
    return re.sub(r"\s+", " ", (t or "")).strip().replace("|", "\\|")


def table_markdown(table):
    """PDS.R5: a pipe table without spanned cells, an HTML table with rowspan and colspan otherwise."""
    if table["rows"] == 0 or table["cols"] == 0:
        return ""
    if all(c["rs"] == 1 and c["cs"] == 1 for c in table["cells"]):
        g = grid(table)
        lines = ["| " + " | ".join(_cell_md(x) for x in g[0]) + " |", "|" + "---|" * table["cols"]]
        lines += ["| " + " | ".join(_cell_md(x) for x in r) + " |" for r in g[1:]]
        return "\n".join(lines)
    by_row = {}
    for c in sorted(table["cells"], key=lambda c: (c["r"], c["c"])):
        by_row.setdefault(c["r"], []).append(c)
    out = ["<table>"]
    for r in range(table["rows"]):
        tds = []
        for c in by_row.get(r, []):
            attr = (f' rowspan="{c["rs"]}"' if c["rs"] > 1 else "") + (f' colspan="{c["cs"]}"' if c["cs"] > 1 else "")
            tds.append(f"<td{attr}>{html.escape(re.sub(chr(10), ' ', c['text'] or '').strip())}</td>")
        out.append("<tr>" + "".join(tds) + "</tr>")
    out.append("</table>")
    return "\n".join(out)
