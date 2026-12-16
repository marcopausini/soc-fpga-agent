"""pdf2md convert: PDF -> derived folder (specification PDS.R1 to PDS.R11).
Text, headings, figures and tables from Docling in page batches; for a PDF without a tag structure, the tables
from OpenDataLoader where its table matches Docling's on the same page (decision D10)."""
import base64, datetime, json, os, pathlib, re, shutil, subprocess, sys, tempfile

import pdfplumber

from . import DEFAULT_CONFIG
from .common import environment, flat, inside, iou, sha256_file, sha256_text, table_markdown, to_topleft

SKIP_LABELS = {"page_header", "page_footer"}


def pdf_facts(pdf_path):
    with pdfplumber.open(pdf_path) as pdf:
        heights = [float(p.height) for p in pdf.pages]
        texts = [bool((p.extract_text() or "").strip()) for p in pdf.pages]
        tagged = "StructTreeRoot" in pdf.doc.catalog
    return heights, texts, tagged


def run_docling(pdf_path, n_pages, config, work):
    cfg = work / "config.json"
    cfg.write_text(json.dumps(config))
    env = dict(os.environ, OMP_NUM_THREADS=str(config["threads"]), MKL_NUM_THREADS=str(config["threads"]), TOKENIZERS_PARALLELISM="false")
    docs = []
    for first in range(1, n_pages + 1, config["batch_pages"]):
        last = min(n_pages, first + config["batch_pages"] - 1)
        out = work / f"docling-{first:04d}.json"
        r = subprocess.run([sys.executable, "-m", "pdf2md.docling_worker", str(pdf_path), str(first), str(last), str(out), str(cfg)],
                           env=env, cwd=pathlib.Path(__file__).resolve().parent.parent, capture_output=True, text=True)
        if r.returncode != 0:
            raise RuntimeError(f"Docling failed on pages {first}-{last}:\n{r.stderr[-2000:]}")
        docs.append(json.load(open(out)))
    return docs


def resolve(doc, ref):
    _, kind, idx = ref["$ref"].split("/")
    return kind, doc[kind][int(idx)]


def prov_pages(item):
    pages = [p["page_no"] for p in item.get("prov", [])]
    return (min(pages), max(pages)) if pages else (None, None)


def prov_box(item, heights):
    p = item["prov"][0]
    b = p["bbox"]
    if b.get("coord_origin") == "TOPLEFT":
        return [round(b["l"], 2), round(b["t"], 2), round(b["r"], 2), round(b["b"], 2)]
    return to_topleft((b["l"], b["t"], b["r"], b["b"]), heights[p["page_no"] - 1])


def docling_table(t):
    d = t["data"]
    cells = [{"r": c["start_row_offset_idx"], "c": c["start_col_offset_idx"],
              "rs": max(1, c["end_row_offset_idx"] - c["start_row_offset_idx"]),
              "cs": max(1, c["end_col_offset_idx"] - c["start_col_offset_idx"]), "text": (c["text"] or "").strip()}
             for c in d["table_cells"]]
    seen, uniq = set(), []
    for c in sorted(cells, key=lambda c: (c["r"], c["c"])):
        if (c["r"], c["c"]) not in seen:
            seen.add((c["r"], c["c"]))
            uniq.append(c)
    return {"rows": d["num_rows"], "cols": d["num_cols"], "cells": uniq}


def text_md(label, item, pdf_name):
    t = (item.get("text") or "").strip()
    if label == "title":
        return "# " + t
    if label == "section_header":
        return "#" * min(6, item.get("level", 1) + 1) + " " + t
    if label == "list_item":  # an enumerated item keeps its number (1., a), …): it is text of the page
        m = (item.get("marker") or "").strip()
        return (m + " " + t) if item.get("enumerated") and m else "- " + t
    if label == "code":
        return "```\n" + t + "\n```"
    return t


def region_text(pdf_path, page, box, heights):
    import pypdfium2
    pg = pypdfium2.PdfDocument(str(pdf_path))[page - 1]
    h = heights[page - 1]
    t = pg.get_textpage().get_text_bounded(left=box[0], bottom=h - box[3], right=box[2], top=h - box[1])
    return "\n".join(l.strip() for l in t.replace("\r", "").splitlines() if l.strip())


def walk_docling(doc, heights, items, exclusions, pdf_path):
    """Items in Docling's reading order; page headers, page footers and text inside figures go to the exclusions."""
    caption_refs = set()
    for coll in ("tables", "pictures"):
        for x in doc[coll]:
            caption_refs.update(c["$ref"] for c in x.get("captions", []))

    def captions(x):
        return " ".join((resolve(doc, c)[1].get("text") or "").strip() for c in x.get("captions", [])).strip()

    footnote_refs = set()
    for coll in ("tables", "pictures"):
        for x in doc[coll]:
            footnote_refs.update(c["$ref"] for c in x.get("footnotes", []))

    def footnotes(x):
        """The footnotes Docling holds under a table or a figure, as text blocks after it."""
        for c in x.get("footnotes", []):
            _, y = resolve(doc, c)
            t = (y.get("text") or "").strip()
            if t and y.get("prov"):
                first, last = prov_pages(y)
                items.append({"kind": "footnote", "page": [first, last], "bbox": prov_box(y, heights), "md": t})

    def figure_text(x):
        for c in x.get("children", []):
            if c["$ref"] in caption_refs or c["$ref"] in footnote_refs:
                continue
            kind, y = resolve(doc, c)
            if y.get("prov"):
                exclusions.append({"kind": "text inside figure", "page": y["prov"][0]["page_no"], "bbox": prov_box(y, heights)})
            figure_text(y)

    def visit(ref):
        kind, x = resolve(doc, ref)
        if kind == "groups":
            for c in x.get("children", []):
                visit(c)
            return
        if ref["$ref"] in caption_refs or ref["$ref"] in footnote_refs:
            return
        if not x.get("prov"):
            for c in x.get("children", []):
                visit(c)
            return
        first, last = prov_pages(x)
        box = prov_box(x, heights)
        label = x.get("label")
        if kind == "texts":
            if label in SKIP_LABELS:
                exclusions.append({"kind": label.replace("_", " "), "page": first, "bbox": box})
                return
            md = text_md(label, x, pdf_path.name)
            if md.strip():
                it = {"kind": "heading" if label in ("title", "section_header") else label, "page": [first, last], "bbox": box, "md": md}
                if it["kind"] == "heading":
                    it["text"] = (x.get("text") or "").strip()
                    it["level"] = 0 if label == "title" else x.get("level", 1)
                items.append(it)
        elif kind == "tables":
            cap = captions(x)
            if cap:
                items.append({"kind": "caption", "page": [first, first], "bbox": box, "md": cap})
            model = docling_table(x)
            if any(c["text"] for c in model["cells"]):
                items.append({"kind": "table", "page": [first, last], "bbox": box, "table": model, "source": "docling"})
            else:  # a table without cell text (a table of contents): the text of its region, from Docling's PDF backend
                items.append({"kind": "text", "page": [first, last], "bbox": box, "md": region_text(pdf_path, first, box, heights)})
            footnotes(x)
        elif kind == "pictures":
            uri = (x.get("image") or {}).get("uri", "")
            png = base64.b64decode(uri.split(",", 1)[1]) if uri.startswith("data:image/png;base64,") else None
            items.append({"kind": "figure", "page": [first, last], "bbox": box, "caption": captions(x), "png": png})
            exclusions.append({"kind": "text inside figure", "page": first, "bbox": box})
            figure_text(x)
            footnotes(x)
        for c in x.get("children", []) if kind == "texts" else []:
            visit(c)

    for c in doc["body"].get("children", []):
        visit(c)
    for c in doc.get("furniture", {}).get("children", []):
        kind, x = resolve(doc, c)
        if kind == "texts" and x.get("prov"):
            exclusions.append({"kind": (x.get("label") or "furniture").replace("_", " "), "page": x["prov"][0]["page_no"], "bbox": prov_box(x, heights)})


def odl_tables(pdf_path, heights, work):
    """OpenDataLoader tables without the tag structure, split by the page of their cells: [(page, bbox, table)]."""
    import opendataloader_pdf
    out = work / "odl"
    out.mkdir()
    opendataloader_pdf.convert(input_path=str(pdf_path), output_dir=str(out), format="json", use_struct_tree=False,
                               image_output="off", quiet=True)
    data = json.load(open(next(out.glob("*.json"))))

    def text(x):
        t = x.get("content") if isinstance(x.get("content"), str) else ""
        kids = x.get("kids", []) + x.get("list items", [])  # a cell may hold a list: its items are its text
        return " ".join(s for s in [t.strip()] + [text(k) for k in kids] if s).strip()

    parts = []

    def walk(x):
        if isinstance(x, list):
            for v in x:
                walk(v)
            return
        if not isinstance(x, dict):
            return
        if x.get("type") == "table":
            per = {}
            for r in x.get("rows", []):
                for c in r.get("cells", []):
                    per.setdefault(c.get("page number", x["page number"]), []).append(c)
            for pg, cells in sorted(per.items()):
                rows = sorted({c["row number"] for c in cells})
                r0 = {r: i for i, r in enumerate(rows)}
                cols = max(c["column number"] + c.get("column span", 1) - 1 for c in cells)
                model = {"rows": len(rows), "cols": cols,
                         "cells": [{"r": r0[c["row number"]], "c": c["column number"] - 1, "rs": max(1, min(c.get("row span", 1), len(rows) - r0[c["row number"]])),
                                    "cs": c.get("column span", 1), "text": text(c)} for c in cells]}
                bb = [c["bounding box"] for c in cells]
                box = to_topleft((min(b[0] for b in bb), max(b[3] for b in bb), max(b[2] for b in bb), min(b[1] for b in bb)), heights[pg - 1])
                parts.append((pg, box, model))
            return
        for k in ("kids", "list items"):
            walk(x.get(k, []))

    walk(data.get("kids", []))
    return parts


def gap_text(pdf_path, heights, items, exclusions):
    """Text-layer runs outside every block and every exclusion of their page: regions the layout model did not detect.
    Read with pypdfium2 (Docling's PDF backend), not with pdfplumber, the library of the check. Returns new text items."""
    import pypdfium2
    pdf = pypdfium2.PdfDocument(str(pdf_path))
    boxes, out = {}, []
    for it in items:
        for p in range(it["page"][0], it["page"][1] + 1):
            boxes.setdefault(p, []).append(it["bbox"])
    for e in exclusions:
        boxes.setdefault(e["page"], []).append(e["bbox"])
    def item_text(it):
        if it["kind"] == "table":
            return " ".join(c["text"] for c in it["table"]["cells"])
        return it.get("md") or it.get("caption") or ""

    page_text = {}
    for it in items:
        for p in range(it["page"][0], it["page"][1] + 1):
            page_text[p] = page_text.get(p, "") + " " + item_text(it)

    def already_there(txt, p):
        """Most three-word sequences of the region already in the page's blocks: a repeat (a caption, a label), not a gap."""
        w = txt.split()
        f = flat(page_text.get(p, ""))
        grams = [flat("".join(w[i:i + 3])) for i in range(max(1, len(w) - 2))]
        return sum(1 for g in grams if g and g in f) >= 0.8 * len(grams)

    for p in range(1, len(heights) + 1):
        h, tp = heights[p - 1], pdf[p - 1].get_textpage()
        runs = []
        for i in range(tp.count_rects()):
            l, b, r, t = tp.get_rect(i)
            box = [round(l, 2), round(h - t, 2), round(r, 2), round(h - b, 2)]
            cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
            if any(inside(cx, cy, bb, pad=2) for bb in boxes.get(p, [])):
                continue
            txt = " ".join(tp.get_text_bounded(left=l, bottom=b, right=r, top=t).replace("\r", " ").split())
            if txt:
                runs.append((box, txt))
        runs.sort(key=lambda x: (round(x[0][1]), x[0][0]))
        group = []
        for box, txt in runs + [(None, None)]:
            if group and (box is None or box[1] - group[-1][0][3] > 1.5 * (group[-1][0][3] - group[-1][0][1])):
                bb = [min(g[0][0] for g in group), min(g[0][1] for g in group), max(g[0][2] for g in group), max(g[0][3] for g in group)]
                # the region read whole, in the PDF backend's order (runs joined one by one scramble sub- and superscripts)
                raw = tp.get_text_bounded(left=bb[0] - 1, bottom=h - bb[3] - 1, right=bb[2] + 1, top=h - bb[1] + 1)
                txt = "\n".join(" ".join(l.split()) for l in raw.replace("\r", "").splitlines() if l.strip())
                if txt and not already_there(txt, p):
                    out.append({"kind": "text", "page": [p, p], "bbox": bb, "md": txt, "gap": True})
                group = []
            if box is not None:
                group.append((box, txt))
    return out


CAPTION = re.compile(r"^\s*(Figure|Table)\s+\d+(\.\d+)*\s*[.:]\s*\S")


def grid_captions(pdf_path, heights, items):
    """PDS.R8: a figure box that holds caption lines of the text layer ("Figure 15. …"), as when several figures of a page
    are detected as one, gets those captions in its caption line when its caption lacks them."""
    for it in items:
        if it["kind"] != "figure" or it.get("whole_page"):
            continue
        lines = region_text(pdf_path, it["page"][0], it["bbox"], heights).splitlines()
        # two captions side by side are one text line: split at each "Figure n." or "Table n." after the first
        caps = [c.strip() for l in lines if CAPTION.match(l) for c in re.split(r"(?=\b(?:Figure|Table)\s+\d+(?:\.\d+)*\s*[.:]\s)", l) if c.strip()]
        new = [c for c in caps if flat(c) not in flat(it["caption"] or "")]
        if new:
            it["caption"] = "; ".join(([it["caption"]] if it["caption"] else []) + new)


def place(items, extra):
    """Insert each gap item before the first block of its page that starts below it (Docling's order kept otherwise)."""
    for g in extra:
        p, top = g["page"][0], g["bbox"][1]
        at = next((i for i, it in enumerate(items) if it["page"][0] > p or (it["page"][0] == p and it["page"][1] == p and it["bbox"][1] > top)), len(items))
        items.insert(at, g)


def render_page(pdf_path, page, scale=2.0):
    import io
    import pypdfium2
    pdf = pypdfium2.PdfDocument(str(pdf_path))
    img = pdf[page - 1].render(scale=scale).to_pil()
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def convert(pdf_path, derived, config=None):
    pdf_path, derived = pathlib.Path(pdf_path).resolve(), pathlib.Path(derived)
    config = dict(DEFAULT_CONFIG, **(config or {}))
    stem = pdf_path.stem
    heights, has_text, tagged = pdf_facts(pdf_path)
    n = len(heights)
    items, exclusions, odl_unmatched = [], [], []
    with tempfile.TemporaryDirectory(prefix="pdf2md-") as tmp:
        work = pathlib.Path(tmp)
        for doc in run_docling(pdf_path, n, config, work):
            walk_docling(doc, heights, items, exclusions, pdf_path)
        from_odl = 0
        if not tagged and config["untagged_tables"] == "opendataloader":
            for pg, box, model in odl_tables(pdf_path, heights, work):
                cands = [it for it in items if it["kind"] == "table" and it["page"][0] == pg and it["source"] == "docling"]
                best = max(cands, key=lambda it: iou(it["bbox"], box), default=None)
                if best is not None and iou(best["bbox"], box) >= config["table_match_iou"]:
                    best.update(table=model, bbox=box, source="opendataloader")
                    from_odl += 1
                else:
                    odl_unmatched.append({"page": pg, "bbox": box})
    # PDS.R4: a page without text in its text layer and without a block gets a figure block of the rendered page
    pages_with_block = {p for it in items for p in range(it["page"][0], it["page"][1] + 1)}
    for p in range(1, n + 1):
        if p not in pages_with_block and not has_text[p - 1]:
            items.append({"kind": "figure", "page": [p, p], "bbox": [0, 0, 0, 0], "caption": "", "png": render_page(pdf_path, p), "whole_page": True})
    items.sort(key=lambda it: it["page"][0])  # stable: Docling's reading order kept within a page
    grid_captions(pdf_path, heights, items)
    place(items, gap_text(pdf_path, heights, items, exclusions))

    out = derived / stem
    if out.exists():
        shutil.rmtree(out)
    (out / "figures").mkdir(parents=True)
    md_parts, records, fig_count = [], [], {}
    prev = None  # the record and columns of the previous block
    for i, it in enumerate(items, 1):
        bid = f"{i:04d}"
        p0, p1 = it["page"]
        prange = f"{p0}" if p0 == p1 else f"{p0}-{p1}"
        rec = {"id": bid, "page": [p0, p1], "kind": it["kind"], "bbox": it["bbox"]}
        if it["kind"] == "figure":
            k = fig_count[p0] = fig_count.get(p0, 0) + 1
            name = f"figures/p{p0:03d}-f{k}.png"
            if it["png"] is None:
                it["png"] = render_page(pdf_path, p0)
            (out / name).write_bytes(it["png"])
            line = it["caption"] or f"Figure {k} on page {p0} of {pdf_path.name}"
            body = f"![Figure {k}, page {p0}]({name})\n{line}"
            rec.update(image=name, caption=it["caption"])
        elif it["kind"] == "table":
            body = table_markdown(it["table"])
            # PDS.R6: a table that opens its page and follows a table of the same columns ending on the page before
            if prev and prev[0]["kind"] == "table" and prev[0]["page"][1] == p0 - 1 and prev[1] == it["table"]["cols"]:
                body = f"(continues b:{prev[0]['id']})\n\n" + body
                rec["continues"] = prev[0]["id"]
            rec.update(table=it["table"], source=it["source"])
        else:
            body = it["md"]
            if it["kind"] == "heading":
                rec.update(text=it["text"], level=it["level"])
            if it.get("gap"):
                rec["source"] = "text layer"
        md_parts.append(f"<!-- b:{bid} p:{prange} -->\n{body}")
        records.append(rec)
        prev = (rec, it["table"]["cols"] if it["kind"] == "table" else None)
    md = ("\n\n".join(md_parts) + "\n").replace("\r\n", "\n").replace("\r", " ")
    (out / f"{stem}.md").write_bytes(md.encode("utf-8"))
    (out / f"{stem}.blocks.json").write_text(json.dumps(records, ensure_ascii=False, sort_keys=True, indent=1) + "\n")
    manifest = {
        "source": {"file": pdf_path.name, "sha256": sha256_file(pdf_path), "pages": n, "tagged": tagged},
        "environment": environment(config, not tagged),
        "date": datetime.date.today().isoformat(),
        "markdown_sha256": sha256_text(md),
        "blocks": len(records),
        "tables": {"docling": sum(1 for r in records if r.get("source") == "docling"),
                   "opendataloader": sum(1 for r in records if r.get("source") == "opendataloader"),
                   "opendataloader_unmatched": odl_unmatched},
        "excluded": sorted(exclusions, key=lambda e: (e["page"], e["kind"], e["bbox"])),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, sort_keys=True, indent=1) + "\n")
    write_index(derived)
    return out


def write_index(derived):
    derived = pathlib.Path(derived)
    lines = ["# Derived copies of the PDF sources", "",
             "Generated by `pdf2md convert`; never edited by hand. Read a source here; cite it as `<file>.pdf p.<page> (b:<id>)`; the PDF wins on conflict.", ""]
    for m in sorted(derived.glob("*/manifest.json")):
        man = json.load(open(m))
        blocks = json.load(open(m.parent / f"{m.parent.name}.blocks.json"))
        lines += [f"## {man['source']['file']}", "",
                  f"Folder [{m.parent.name}/]({m.parent.name}/{m.parent.name}.md) · {man['source']['pages']} pages · state: current when converted on {man['date']}; `pdf2md check` reports staleness · SHA-256 `{man['source']['sha256'][:12]}`", ""]
        for b in blocks:
            if b["kind"] == "heading":
                lines.append(f"{'  ' * max(0, b['level'] - 1)}- {b['text']} — p.{b['page'][0]} (b:{b['id']})")
        lines.append("")
    (derived / "INDEX.md").write_bytes(("\n".join(lines)).replace("\r\n", " ").replace("\r", " ").encode("utf-8"))  # heading text can hold carriage returns
