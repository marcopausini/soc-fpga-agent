"""modelio: reading and writing of the graph files of the model (ADA-05: one file per level and thread).

Provenance: the trial's `model_io.py` (WI-033 I1a), ported; changed: the WI-029 format (level on each item) is no
longer read, the revised format only (the header states `level`, `status`, and the `thread`); `write_level_files`
added (assembly writes one file per level).

Revised format (SYR process 4.2, 4.6; architecture definition 7): each graph file states once, in its header, the
level (`system`, `pl` or `ps`), the status of its set of items and, where it has one, the source version and hash; an
item carries no `level` and carries `status` only where it differs from its file's. One file per level; the files of
a model are read together (one logical model, architecture definition 2).


  load(path)              the file as written (raw)
  normalize(doc)          a copy whose items each carry their effective `level` and `status`; header fields kept
  load_model(paths)       the files read and normalized, joined into one graph: {"items": [...], "files": [...]}
  is_revised(doc)         the file states its level in its header
  split_by_level(items, header)   items of one graph -> {level: revised-format document}, for a writer

SYR input form (WI-033 I1b): the files syr_input.py writes from the output of SYR (`requirements.yaml`,
`issues.yaml`, `parameters.yaml`, `passages.yaml`): a header (`source`, `level` system, `status`) and, in place of
`items`, the grouping of SYR 4.6: `areas` (each with its stated rows, each row with its tree of children, and the
proposals of the area's units), `issues` (the findings), `parameters`, `passages` (records, not items). They are read
into items in memory, nothing converted on disk:
  stated row   -> requirement, basis stated: id, sid, area, text, value, apply, source; type, verification and element
                  where the reconcile replies of its units agree; uses: the parameter identifiers they give
  tree node    -> requirement, basis child: id (the path identifier of the pilot output kept), sid and area of its
                  row, when, text, reworded, reason, source; derives-from: the node above it, or its row (SYR 4.4:
                  the place in the tree, made a link in memory only)
  proposal     -> requirement, basis proposed: id, area, text, type, verification, uses, element, source, status
  finding      -> issue: id, subtype, area, text (its question), concerns, source; its answer kept as `answer`
  parameter    -> parameter: id, text (its name), value per variant ({"all": value}), unit, source
  passage      -> no item; load_model returns the records under "passages"
"""
import copy
from pathlib import Path

import yaml

LEVELS = ("system", "pl", "ps")


def load(path):
    return yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}


def is_revised(doc):
    return isinstance(doc, dict) and "level" in doc


SYR_INPUT_KEYS = ("areas", "issues", "parameters", "passages")


def is_syr_input(doc):
    """The file is an input of the system level read from SYR (syr_input.py): grouped, with no `items`."""
    return isinstance(doc, dict) and "items" not in doc and any(k in doc for k in SYR_INPUT_KEYS)


def items_of(doc):
    if is_syr_input(doc):
        return syr_input_items(doc)
    return [i for i in (doc or {}).get("items") or [] if isinstance(i, dict)]


ROLE_SPELLING = {"parameter-index-row": "parameters-index-row"}  # the WI-025 pilot output's spelling (SYR 4.2)


def _anchors(src):
    out = []
    for s in src or []:
        if isinstance(s, dict):
            s = dict(s)
            s["role"] = ROLE_SPELLING.get(s.get("role"), s.get("role"))
            out.append(s)
    return out


def _agreed(entries, key):
    vals = [e.get(key) for e in entries if e.get(key) not in (None, "", [])]
    return vals[0] if vals and all(v == vals[0] for v in vals) else None


def _put(it, **kw):
    it.update({k: v for k, v in kw.items() if v not in (None, "", [], {})})
    return it


def syr_input_items(doc):
    """The items of a file of the SYR input form (see the module notes), in file order."""
    out = []

    def nodes(ns, parent, row, area):
        for n in ns or []:
            if not isinstance(n, dict):
                continue
            out.append(_put({"id": n.get("id"), "kind": "requirement", "basis": "child"}, sid=row.get("sid"),
                            area=area, when=n.get("when"), text=n.get("text"), reworded=n.get("reworded"),
                            reason=n.get("reason"), source=_anchors(n.get("source")), status=n.get("status"),
                            element=n.get("element"), note=n.get("note"), **{"derives-from": [parent]}))
            nodes(n.get("children"), n.get("id"), row, area)

    for a in doc.get("areas") or []:
        area = a.get("area")
        for r in a.get("rows") or []:
            rec = [e for e in r.get("reconciled") or [] if isinstance(e, dict)]
            uses = list(dict.fromkeys(u for e in rec for u in e.get("uses_ids") or []))
            ver = _agreed(rec, "verification")
            out.append(_put({"id": r.get("id"), "kind": "requirement", "basis": "stated"}, sid=r.get("sid"),
                            area=area, text=r.get("text"), value=r.get("value"), apply=r.get("apply"),
                            source=_anchors(r.get("source")), type=_agreed(rec, "type"),
                            verification={"method": ver} if ver else None, uses=uses,
                            element=r.get("element") or _agreed(rec, "element"), status=r.get("status"),
                            note=r.get("note")))
            nodes(r.get("tree"), r.get("id"), r, area)
        for pr in a.get("proposals") or []:
            out.append(_put({"id": pr.get("id"), "kind": "requirement", "basis": "proposed"}, area=area,
                            text=pr.get("text"), type=pr.get("type"),
                            verification={"method": pr["verification"]} if pr.get("verification") else None,
                            uses=list(pr.get("uses_ids") or []), element=pr.get("element"),
                            source=_anchors(pr.get("source")), status=pr.get("status"), note=pr.get("note")))
    for f in doc.get("issues") or []:
        out.append(_put({"id": f.get("id"), "kind": "issue"}, iss=f.get("iss"), subtype=f.get("subtype"),
                        area=f.get("area"), text=f.get("question"), concerns=list(f.get("concerns") or []),
                        source=_anchors(f.get("source")), answer=f.get("answer"), status=f.get("status"),
                        note=f.get("note")))
    for pm in doc.get("parameters") or []:
        v = pm.get("value")
        out.append(_put({"id": pm.get("id"), "kind": "parameter"}, text=pm.get("name"),
                        value=v if isinstance(v, dict) else {"all": str(v)}, unit=pm.get("unit"),
                        source=_anchors(pm.get("source")), status=pm.get("status"), note=pm.get("note")))
    return out


def normalize(doc):
    """A copy of one graph file whose items carry their effective level and status."""
    doc = doc or {}
    out = {k: v for k, v in doc.items() if k != "items"}
    items = []
    for it in items_of(doc):
        it = copy.deepcopy(it)
        if is_revised(doc) or is_syr_input(doc):
            it.setdefault("level", doc["level"])
            if "status" in doc:
                it.setdefault("status", doc["status"])
        items.append(it)
    out["items"] = items
    return out


def load_model(paths):
    """The graph files read and joined into one graph. allocation_pass holds when any file declares it; chapter and
    slice come from the first file that names them."""
    docs = [(str(p), load(p)) for p in paths]
    out = {"items": [], "files": []}
    for p, d in docs:
        n = normalize(d)
        out["items"] += n["items"]
        out["files"].append({"path": p, "level": d.get("level"), "status": d.get("status"),
                             "revised": is_revised(d), "items": len(n["items"])})
        for k in ("chapter", "slice"):
            if k in d and k not in out:
                out[k] = d[k]
        if d.get("allocation_pass"):
            out["allocation_pass"] = True
        if d.get("without_item"):
            out.setdefault("without_item", []).extend(d["without_item"])
        if is_syr_input(d) and d.get("passages"):
            out.setdefault("passages", []).extend(p for p in d["passages"] if isinstance(p, dict))
    return out


def split_by_level(items, header=None, status="draft"):
    """Items of one graph (each with its level, absent meaning system) -> {level: document in the revised format}.
    The file states the level and the status of its set; an item keeps `status` only where it differs."""
    header = dict(header or {})
    out = {}
    for it in items:
        lv = it.get("level") or "system"
        d = out.setdefault(lv, dict(header, level=lv, status=status, items=[]))
        it = {k: v for k, v in it.items() if k != "level"}
        if it.get("status") == status:
            it.pop("status")
        d["items"].append(it)
    return {lv: out[lv] for lv in LEVELS if lv in out}


def dump(doc):
    return yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120)


def write_level_files(items, header, pattern, writer, status="draft"):
    """Write the items, split by level, as `pattern` with `{level}` (for example `syr/graph/<thread>-{level}.yaml`),
    through `writer` (archdef.common.Writer). Returns the paths written."""
    out = []
    for lv, doc in split_by_level(items, header, status).items():
        out.append(writer.write(pattern.format(level=lv), dump(doc)))
    return out
