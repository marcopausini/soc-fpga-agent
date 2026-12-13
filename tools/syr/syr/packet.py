"""Chapter packet (specification §3.2, stage `packet`): the chapter's passages; the rows of the configured tables
citing a section of the chapter, each with the sections it cites; rows citing a missing section or none; stub
sections; cross-references to other chapters; rows of the issues files citing the chapter.

Provenance: the table, citation, stub and cross-reference logic of the WI-016 trial tool `packet.py`, with the
patterns read from the configuration (SYRA.R5) and the stub marked by its first body passage (§2.3 `stub_pattern`).
"""
import re
from functools import lru_cache

from syr import passages as P
from syr.common import in_section, sort_key, sha256_file
from syr.common import load_yaml
from syr.issues import IssueBook, cites

ROLE = {"requirement": "requirement-table-row", "parameter": "parameters-index-row", "open-issue": "open-issue-row"}


@lru_cache(maxsize=8)
def _parse(path, sha):
    return P.parse_html(open(path, "rb").read(), cells=True)


def source_passages(cfg, ws):
    path = ws.project / cfg["source"]["file"]
    return _parse(str(path), sha256_file(path))


def cite_res(cfg):
    return [re.compile(p) for p in cfg["cite_patterns"]]


def section_set(passages):
    return {p["section"] for p in passages if p["tag"] in P.HEADINGS and p["section"] != "0"}


def table_rows(passages, tables):
    by_table = {}
    for p in passages:
        if p["tag"] == "tr":
            by_table.setdefault(p["table"], []).append(p)
    heading_of, last = {}, ""
    for p in passages:
        if p["tag"] in P.HEADINGS:
            last = p["text"]
        heading_of[p["n"]] = last
    rows = []
    for t, trs in sorted(by_table.items()):
        header = trs[0]
        for kind, spec in tables.items():
            hc = header["cells"]
            ic = next((i for i, c in enumerate(hc) if re.search(spec["id"], c, re.I)), None)
            cc = next((i for i, c in enumerate(hc) if re.search(spec["cite"], c, re.I)), None)
            if ic is None or cc is None:
                continue
            if spec.get("heading") and not re.search(spec["heading"], heading_of[header["n"]], re.I):
                continue
            for r in trs[1:]:
                c = r["cells"]
                rows.append({"kind": kind, "role": ROLE[kind], "table": t, "n": r["n"], "section": r["section"],
                             "id": c[ic] if ic < len(c) else "", "text": r["text"],
                             "cite_text": c[cc] if cc < len(c) else ""})
            break
    return rows


def stub_sections(passages, stub_re):
    """{section: first body passage} of each section whose first body passage opens with the stub marker."""
    first = {}
    for p in passages:
        if p["tag"] not in P.HEADINGS and p["section"] != "0" and p["section"] not in first:
            first[p["section"]] = p
    return {s: p for s, p in sorted(first.items(), key=lambda x: sort_key(x[0])) if stub_re.match(p["text"])}


def area_of(section, smap):
    s = str(section)
    while True:
        if s in smap:
            return smap[s]
        if "." not in s:
            return None
        s = s.rsplit(".", 1)[0]


def build(cfg, ws, chapter):
    passages = source_passages(cfg, ws)
    crs = cite_res(cfg)
    existing = section_set(passages)
    rows = table_rows(passages, cfg["tables"])
    for r in rows:
        r["cites"] = cites(r.pop("cite_text"), crs)
    stubs = stub_sections(passages, re.compile(cfg["stub_pattern"], re.I))
    in_ch = lambda s: in_section(s, chapter)  # noqa: E731
    ch = [p for p in passages if in_ch(p["section"])]
    keep = ("n", "section", "html_id", "tag", "text")
    out = {
        "source": cfg["source"]["file"], "version": cfg["source"]["version"], "chapter": str(chapter),
        "passages": [{k: p[k] for k in keep} for p in ch],
        "rows": [r for r in rows if any(in_ch(c) for c in r["cites"])],
        "rows_missing_section": [{**r, "missing": [c for c in r["cites"] if c not in existing]} for r in rows
                                 if any(c not in existing and in_ch(c) for c in r["cites"])],
        "rows_no_citation": [r for r in rows if not r["cites"]],
        "stubs": [{"section": s, "n": p["n"], "text": p["text"]} for s, p in stubs.items() if in_ch(s)],
        "cross_references": [],
        "issues": [],
    }
    seen = set()
    for p in ch:
        if p["tag"] == "tr" and next((q for q in passages if q["n"] == p["n"]), {}).get("header"):
            continue
        for s in cites(p["text"], crs):
            if not in_ch(s) and (p["n"], s) not in seen:
                seen.add((p["n"], s))
                out["cross_references"].append({"n": p["n"], "section": p["section"], "target": s,
                                                "exists": s in existing, "target_is_stub": s in stubs})
    book = IssueBook(cfg, ws)
    for f, conf in zip(book.files, cfg["issues"]["files"]):
        for r in f.rows:
            cs = f.cites(r, crs)
            if any(in_ch(s) for s in cs):
                out["issues"].append({"file": conf["path"], "id": r["id"], "status": r["status"],
                                      "question": r["question"], "answer": r["answer"], "cites": cs})
    return out


def packet_md(pk):
    kinds = {}
    for r in pk["rows"]:
        kinds[r["kind"]] = kinds.get(r["kind"], 0) + 1
    L = [f"# Packet of chapter {pk['chapter']}", "", f"Source: `{pk['source']}`, version {pk['version']}", "",
         "| Count | |", "|---|---|", f"| Passages | {len(pk['passages'])} |"]
    for k, v in sorted(kinds.items()):
        L.append(f"| Rows citing the chapter, {k} | {v} |")
    L += [f"| Rows citing a missing section of the chapter | {len(pk['rows_missing_section'])} |",
          f"| Rows citing no section | {len(pk['rows_no_citation'])} |",
          f"| Stub sections | {len(pk['stubs'])} |",
          f"| Cross-references to other chapters | {len(pk['cross_references'])} |",
          f"| Rows of the issues files citing the chapter | {len(pk['issues'])} |"]
    for title, key in (("Rows citing a missing section", "rows_missing_section"), ("Rows citing no section", "rows_no_citation")):
        if pk[key]:
            L += ["", f"## {title}", ""] + [f"- {r['kind']} row `{r['id']}` (passage {r['n']}, section {r['section']}): {r['cites']}" for r in pk[key]]
    if pk["stubs"]:
        L += ["", "## Stub sections", ""] + [f"- {s['section']} (passage {s['n']})" for s in pk["stubs"]]
    if pk["cross_references"]:
        L += ["", "## Cross-references", ""] + [f"- passage {c['n']} (section {c['section']}) names {c['target']}" for c in pk["cross_references"]]
    return "\n".join(L) + "\n"


def units(pk):
    """The passages and rows a chapter graph covers: {n: unit} (graph.coverage, call.candidates)."""
    out = {p["n"]: {"n": p["n"], "section": p["section"], "text": p["text"], "row": None} for p in pk["passages"]}
    for r in pk["rows"]:
        out.setdefault(r["n"], {"n": r["n"], "section": r["section"], "text": r["text"], "row": None})
        out[r["n"]]["row"] = r["id"]
    return out


def areas_data(text):
    from syr.checks import areas_data as ad
    return ad(text)


def graph_context(cfg, ws, chapter, pk, book=None):
    areas = areas_data(ws.read(cfg["areas"]).read_text(encoding="utf-8")) or {}
    tree = load_yaml(ws.read(cfg["tree"])) or {}
    return {"version": cfg["source"]["version"], "passages": source_passages(cfg, ws), "units": units(pk),
            "area_ids": {a.get("id") for a in areas.get("areas") or []},
            "tree_ids": {i.get("id") for i in tree.get("items") or [] if isinstance(i, dict)},
            "book": book or IssueBook(cfg, ws), "chapter": str(chapter)}
