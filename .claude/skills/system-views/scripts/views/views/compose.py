"""Composition of the layers into one self-contained page (specification §3 rules 4 to 6).

The skeleton (layer 1) gives the blocks and lines of the block-diagram views; a later layer attaches its items to
anchors of the skeleton or of an earlier layer. Geometry and short names come from the optional presentation file
`<project>/.projections/presentation.yaml` (aliases, tags, views); a view it does not place is laid out
automatically.
"""
import copy
import json
import os
from collections import defaultdict
from pathlib import Path

import yaml

from views import geometry as G
from views.layers import Stop, read_all

ASSETS = Path(__file__).resolve().parent / "assets"
PRESENTATION = ".projections/presentation.yaml"
CAT_NAMES = {"data": "Data", "signal": "Signal", "clock": "Clock", "control": "Control", "energy": "Energy",
             "material": "Material"}


def anchors(layers):
    """Errors of composition: an identifier defined twice, an anchor that resolves to nothing (rule 4)."""
    errors, known = [], {}
    for p, ly in layers:
        for it in ly.get("items", []):
            i = it.get("id")
            if i in known:
                errors.append(f"{p.name}: {i} already defined by {known[i]}")
            for a in it.get("anchors", []):
                if a not in known:
                    errors.append(f"{p.name}: {i} attaches to {a}, which no earlier layer defines")
        for it in ly.get("items", []):
            known.setdefault(it.get("id"), p.name)
    return errors


def drawing_tree(skeleton):
    """The items as drawn: an interface of the system of interest is drawn to the first element it is delegated
    to; its true ends stay in `ends_true` for the details panel."""
    items = copy.deepcopy(skeleton["items"])
    soi = next((i["id"] for i in items if i.get("kind") == "element" and i.get("soi")), None)
    for it in items:
        if it.get("kind") == "interface" and it.get("delegated_to") and soi in it.get("ends", []):
            it["ends_true"] = list(it["ends"])
            it["ends"] = [it["delegated_to"][0] if e == soi else e for e in it["ends"]]
    return {"items": items}


def coverage(m, views):
    """Every block placed once; every interface drawn once as a line in the view that holds both ends; no line
    across a block (carried from WI-020)."""
    placed, drawn, crossing = defaultdict(list), defaultdict(list), []
    for v, d in views.items():
        for n in d["nodes"]:
            if not n["ghost"]:
                placed[n["id"]].append(v)
        boxes = {n["id"]: (n["x"], n["y"], n["w"], n["h"]) for n in d["nodes"]}
        for e in d["edges"]:
            if e["kind"] == "internal":
                drawn[e["id"]].append(v)
            for (x1, y1), (x2, y2) in zip(e["pts"], e["pts"][1:]):
                seg = (min(x1, x2), min(y1, y2), abs(x2 - x1) or 0.1, abs(y2 - y1) or 0.1)
                for k, r in boxes.items():
                    if k not in (e["a"], e["b"]) and G.overlaps(seg, (r[0] + 1, r[1] + 1, r[2] - 2, r[3] - 2)):
                        crossing.append(f"{v}: {e['id']} crosses {k}")
    lost = [n for n in m.nodes if len(placed[n]) != 1]
    undrawn = [f["id"] for f in m.ifaces if len(drawn[f["id"]]) != 1]
    return lost, undrawn, crossing


def compose(project, out=None, upto=None):
    """Write the page; return (path, report lines, errors). `upto`: compose the skeleton and the layers up to that
    number only (a layer checked alone, rule 4)."""
    project = Path(project).resolve()
    layers = read_all(project)
    if upto:
        layers = [(p, ly) for p, ly in layers if ly.get("layer", 0) <= upto]
    if not layers or layers[0][1].get("layer") != 1:
        raise Stop("no skeleton: build layer 1 first (views layer context)")
    errors = anchors(layers)
    pres_path = project / PRESENTATION
    pres = yaml.safe_load(pres_path.read_text(encoding="utf-8")) if pres_path.is_file() else {}
    pres = pres or {}
    skel = layers[0][1]
    m = G.Model(drawing_tree(skel), pres)
    errors += G.check_model(m, pres)
    if errors:
        return None, [], errors
    b = G.Builder(m, pres)
    views = {c: b.build(c) for c in m.containers()}
    nodes = [m.items[n] for n in m.nodes]
    counts = {"external": sum(1 for n in nodes if n["kind"] == "external"),
              "element": sum(1 for n in nodes if n["kind"] == "element"),
              "interface": len(m.ifaces),
              "off_the_shelf": sum(1 for n in nodes if n.get("origin") == "off-the-shelf"),
              "developed": sum(1 for n in nodes if n.get("origin") == "developed")}
    out = Path(out) if out else project / ".projections" / f"{page_name(project)}.html"
    rev = next(iter(skel["built_from"].values()), "")
    data = {
        "meta": {"source": next(iter(skel["built_from"]), ""), "revision": rev,
                 "counts": counts,
                 "srcBase": os.path.relpath(project, out.resolve().parent) + "/",
                 "documents": skel.get("documents", {}), "exclusions": skel.get("exclusions", []),
                 "layers": [{"layer": ly["layer"], "name": ly["name"], "process": ly["process"],
                             "activity": ly["activity"], "built_from": ly["built_from"]} for _, ly in layers]},
        "cats": {k: CAT_NAMES[k] for k in G.KINDS if any(m.cat[f["id"]] == k for f in m.ifaces)},
        "items": {i: G.item_out(m, i) for i in m.items},
        "views": views,
        "root": G.CTX,
        "soi": m.soi,
        "contextChildren": m.children[G.CTX],
        "areas": next(({"items": ly["items"], "sections": ly.get("sections", [])}
                       for _, ly in layers if ly.get("layer") == 2), None),
        "requirements": next(({"items": ly["items"]} for _, ly in layers if ly.get("layer") == 3), None),
        "subreqs": next(({"items": ly["items"], "not_requirement": ly.get("not_requirement", []),
                          "issues": ly.get("issues", {})} for _, ly in layers if ly.get("layer") == 4), None),
    }
    css = (ASSETS / "views.css").read_text(encoding="utf-8")
    js = (ASSETS / "views.js").read_text(encoding="utf-8")
    tpl = (ASSETS / "template.html").read_text(encoding="utf-8")
    page = (tpl.replace("/*TITLE*/", page_name(project)).replace("/*CSS*/", css).replace("/*JS*/", js)
            .replace("/*DATA*/", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(page, encoding="utf-8")
    lost, undrawn, crossing = coverage(m, views)
    report = [f"layers: " + ", ".join(f"{ly['layer']} {ly['name']} ({next(iter(ly['built_from'].values()), '')})" for _, ly in layers),
              f"coverage: {len(m.nodes) - len(lost)} of {len(m.nodes)} blocks placed once; "
              f"{len(m.ifaces) - len(undrawn)} of {len(m.ifaces)} interfaces drawn once; {len(crossing)} lines crossing a block"]
    report += [f"COVERAGE block {x} {m.items[x]['name']}" for x in lost]
    report += [f"COVERAGE interface {x} {m.items[x]['name']}" for x in undrawn]
    report += [f"CROSSING {x}" for x in crossing] + [f"WARN {w}" for w in b.warnings]
    report.append(f"written {out} ({out.stat().st_size // 1024} KB): {len(views)} views")
    if out.stat().st_size > 2 * 1024 * 1024:
        errors.append(f"{out.name} is larger than 2 MB")
    return out, report, errors


def page_name(project):
    """`<project>-views`, the project named by its folder without the `soc-fpga-` prefix (for SFU, sfu-views)."""
    n = Path(project).resolve().name
    return (n[len("soc-fpga-"):] if n.startswith("soc-fpga-") else n) + "-views"
