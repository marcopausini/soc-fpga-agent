"""Layer models (specification §2, §3 rule 2): one JSON file per activity, built from its work products only.

A layer is written to `<project>/.projections/layers/<nn>-<name>.json`. Layer 1, the skeleton, is built from the
system context and product tree file of `SYR`; its anchors are the identifiers of that file.
"""
import json
import subprocess
from pathlib import Path

import yaml

LAYER_DIR = ".projections/layers"


class Stop(Exception):
    """An error that stops the command, with its message."""


def revision(project, rel):
    """'blob <hash>' of the file's content (Git blob hash, stable across squash merges), with a mark when the file
    differs from its last commit."""
    git = ["git", "-C", str(project)]
    blob = subprocess.run(git + ["hash-object", "--", rel], capture_output=True, text=True).stdout.strip()[:10]
    dirty = subprocess.run(git + ["status", "--porcelain", "--", rel], capture_output=True, text=True).stdout.strip()
    return f"blob {blob}" + (" (uncommitted)" if dirty else "")


def config(project):
    p = Path(project) / "syr/config.yaml"
    if not p.is_file():
        raise Stop(f"{p} does not exist")
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def context_layer(project):
    """Layer 1, the skeleton: the approved items of the system context and product tree file, with its documents
    and exclusions. Nothing is added that the file does not hold."""
    project = Path(project)
    rel = config(project).get("tree")
    if not rel:
        raise Stop("syr/config.yaml names no `tree`")
    path = project / rel
    if not path.is_file():
        raise Stop(f"{rel} does not exist")
    tree = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = [i for i in tree.get("items") or [] if i.get("status") in (None, "approved")]
    return {
        "layer": 1,
        "name": "System context",
        "process": "SYR",
        "activity": "System context definition",
        "built_from": {rel: revision(project, rel)},
        "views": [{"id": "context", "name": "Context view"}, {"id": "first-level", "name": "First-level white-box view"}],
        "items": items,
        "documents": tree.get("documents") or {},
        "exclusions": tree.get("exclusions") or [],
    }


def areas_layer(project):
    """Layer 2: the functional areas of the area file, each anchored to its basis (items of the product tree), and
    the section map of the source, as the file states them."""
    project = Path(project)
    rel = config(project).get("areas")
    if not rel:
        raise Stop("syr/config.yaml names no `areas`")
    path = project / rel
    if not path.is_file():
        raise Stop(f"{rel} does not exist")
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    items = [{"id": a["id"], "kind": "area", "name": a.get("name", a["id"]), "subject": a.get("subject", ""),
              "anchors": list(a.get("basis") or [])} for a in data.get("areas") or []]
    sections = [{"section": str(k), "area": (v or {}).get("area", "none"), "note": (v or {}).get("note", "")}
                for k, v in (data.get("sections") or {}).items()]
    return {
        "layer": 2,
        "name": "Functional areas",
        "process": "SYR",
        "activity": "Functional-area grouping",
        "built_from": {rel: revision(project, rel)},
        "views": [{"id": "areas", "name": "Areas over the context and white-box views"},
                  {"id": "section-map", "name": "Section map"}],
        "items": items,
        "sections": sections,
    }


def _yaml(project, rel):
    path = Path(project) / rel
    if not path.is_file():
        raise Stop(f"{rel} does not exist")
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def requirements_layer(project):
    """Layer 3: the stated requirements, parameters and issue items of the requirement graph, as the import wrote
    them; each row and issue item anchored to its functional area (none: no anchor)."""
    project = Path(project)
    g = config(project).get("graph") or {}
    if not g.get("areas"):
        raise Stop("syr/config.yaml names no `graph.areas`")
    built, items = {}, []
    for area, rel in g["areas"].items():
        data = _yaml(project, rel)
        built[rel] = revision(project, rel)
        for r in data.get("rows") or []:
            items.append({"id": r["id"], "kind": "requirement", "name": r.get("sid", r["id"]), "area": area,
                          "anchors": [] if area == "none" else [area],
                          "status": r.get("status") or (data.get("header") or {}).get("status", ""),
                          "text": r.get("text", ""), "value": r.get("value", ""), "apply": r.get("apply", ""),
                          "source_cell": r.get("source_cell", ""),
                          "sections": [str(s.get("section", "")) for s in r.get("source") or []]})
    if g.get("parameters"):
        rel = g["parameters"]
        built[rel] = revision(project, rel)
        for q in _yaml(project, rel).get("parameters") or []:
            items.append({"id": q["id"], "kind": "parameter", "name": q.get("name", q["id"]), "anchors": [],
                          "value": q.get("value", ""), "unit": q.get("unit", ""), "apply": q.get("apply", ""),
                          "notes": q.get("notes", ""), "source_cell": q.get("source_cell", ""),
                          "sections": [str(s.get("section", "")) for s in q.get("source") or []]})
    if g.get("issues"):
        rel = g["issues"]
        built[rel] = revision(project, rel)
        for q in _yaml(project, rel).get("issues") or []:
            area = q.get("area", "none")
            items.append({"id": q["id"], "kind": "issue-item", "name": q.get("iss", q["id"]), "area": area,
                          "anchors": [] if area == "none" else [area], "subtype": q.get("subtype", ""),
                          "mark": q.get("mark", ""), "text": " ".join(s.get("exact", "") for s in q.get("source") or []),
                          "sections": [str(s.get("section", "")) for s in q.get("source") or []]})
    return {
        "layer": 3,
        "name": "Stated requirements",
        "process": "SYR",
        "activity": "Import",
        "built_from": built,
        "views": [{"id": "area-requirements", "name": "Stated requirements of each functional area"},
                  {"id": "parameters", "name": "Parameters"}],
        "items": items,
    }


def _walk(nodes, parent):
    for n in nodes or []:
        yield n, parent
        yield from _walk(n.get("subrequirements"), n.get("id"))


def _issue_rows(project, rel):
    """{ISS-n: question text} from the Markdown table of the issues list (first two columns)."""
    out = {}
    path = Path(project) / rel
    for line in path.read_text(encoding="utf-8").splitlines() if path.is_file() else []:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) > 1 and cells[0].startswith("ISS-"):
            out[cells[0]] = cells[1]
    return out


def subrequirements_layer(project):
    """Layer 4: the subrequirements of each stated requirement (verbatim and reworded, nested as the graph holds
    them), each anchored to its row; the passages of a row that are not requirement statements; the issues that
    flag a reworded subrequirement, as the issues list states them."""
    project = Path(project)
    cfg = config(project)
    g = cfg.get("graph") or {}
    if not g.get("areas"):
        raise Stop("syr/config.yaml names no `graph.areas`")
    built, items, notreq, flagged = {}, [], [], set()
    for area, rel in g["areas"].items():
        built[rel] = revision(project, rel)
        for r in _yaml(project, rel).get("rows") or []:
            row = r["id"]
            for n, parent in _walk(r.get("subrequirements"), row):
                items.append({"id": n["id"], "kind": "subrequirement", "name": r.get("sid", row), "anchors": [row],
                              "parent": parent, "when": n.get("when", ""), "text": n.get("text", ""),
                              "note": n.get("note", "")})
                for w in n.get("reworded_subrequirements") or []:
                    r.setdefault("reworded_subrequirements", []).append(w)
            for w in r.get("reworded_subrequirements") or []:
                flagged.add(w.get("issue", ""))
                items.append({"id": w["id"], "kind": "reworded-subrequirement", "name": r.get("sid", row),
                              "anchors": [row], "parent": row, "text": w.get("text", ""), "issue": w.get("issue", ""),
                              "quotes": [{"section": str(q.get("section", "")), "exact": q.get("exact", "")}
                                         for q in w.get("source") or []]})
            for x in r.get("not_requirement") or []:
                notreq.append({"row": row, "exact": x.get("exact", ""), "why": x.get("why", "")})
    issues = {}
    for f in (cfg.get("issues") or {}).get("files") or []:
        if f.get("path") == (cfg.get("issues") or {}).get("new"):
            built[f["path"]] = revision(project, f["path"])
            rows = _issue_rows(project, f["path"])
            issues = {k: rows[k] for k in sorted(flagged) if k in rows}
    return {
        "layer": 4,
        "name": "Subrequirements",
        "process": "SYR",
        "activity": "Statement decomposition and requirement assessment",
        "built_from": built,
        "views": [{"id": "row-subrequirements", "name": "Subrequirements of each stated requirement"}],
        "items": items,
        "not_requirement": notreq,
        "issues": issues,
    }


BUILDERS = {"context": (1, "system-context", context_layer), "areas": (2, "functional-areas", areas_layer),
            "requirements": (3, "stated-requirements", requirements_layer),
            "subrequirements": (4, "subrequirements", subrequirements_layer)}


def layer_path(project, key):
    n, name, _ = BUILDERS[key]
    return Path(project) / LAYER_DIR / f"{n:02d}-{name}.json"


def dumps(layer):
    return json.dumps(layer, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def write(project, key):
    layer = BUILDERS[key][2](project)
    p = layer_path(project, key)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dumps(layer), encoding="utf-8")
    return p, layer


def read_all(project):
    d = Path(project) / LAYER_DIR
    out = []
    for p in sorted(d.glob("*.json")) if d.is_dir() else []:
        out.append((p, json.loads(p.read_text(encoding="utf-8"))))
    return out
