"""Checks of the product-tree file, an input (specification §3.3, D-6 a): `tree.schema`, `tree.id`, `tree.soi`,
`tree.parent`, `tree.ends`, `tree.owner`, `tree.document`, `tree.source`, `tree.lists`, `tree.level`,
`tree.delegation`.

The file checked is `ctx.tree_file` (a path of the project tree, or a path on disk), the configured `tree` by
default. SYRA.R204: every check other than `tree.id` reads only the approved items (no `status`, or
`status: approved`); `tree.schema` gives the count of the others as information. `tree.lists` runs where `lists` is
configured.

Readings of this build (named in the report of I2b):
- `tree.source`: an HTML quote is looked up in the passages of its section and of its subsections (the pilot's
  reading of "its section"); an issue source in the issues file the document names, with the configured columns of
  that file where the configuration lists it;
- `tree.lists`: "on its page" is checked against the documents of form `pdf` of the product-tree file (the guide);
  an entry passes when its name is on its page of one of them; with no such document, the page is not checked.

Provenance: the product-tree checks of `checks.py` at tag `wi-019-final`, carried to the runner of this build;
SYRA.R204 added.
"""
import re
from pathlib import Path

from syr import forms as F
from syr import passages as P
from syr.checks import Finding, check
from syr.checks import pdftext
from syr.common import collapse, load_yaml, sha256_bytes

RULES = {
    "tree.schema": "The product-tree file has the form of its schema.",
    "tree.id": "Every identifier of the product-tree file is used once.",
    "tree.soi": "Exactly one element is the system of interest, and it has no parent.",
    "tree.parent": "Every other element has a parent that is an element; no cycle; every chain reaches the system of interest.",
    "tree.ends": "Every interface has two ends that are items of the tree, different, and not both external.",
    "tree.owner": "An owner only on a developed element, with the value SYA.",
    "tree.document": "Every document exists and its SHA-256 matches (a document of form `issues` grows by design: existence only; `tree.source` checks its quotes).",
    "tree.source": "Every source is found: an HTML quote in a passage of its section, a PDF phrase on its page, an issue number known, closed and its quote in its answer.",
    "tree.lists": "Every guide-list entry is on its page and is covered by an item or excluded with a reason.",
    "tree.level": "Every element other than the system of interest is at the first level (its parent is the system of interest); no interface ends inside an element (process.md §3 rule 2).",
    "tree.delegation": "An interface is delegated only where one of its ends is the system of interest, and only to elements of the first level.",
}


def _read(ctx, rel):
    """(bytes or None, path on disk or None) of a path of the project tree (through the store) or on disk."""
    st = ctx.store
    try:
        if st.exists(rel):
            return st.read_bytes(rel), st.path(rel)
    except Exception:  # noqa: BLE001 - a path outside the project tree
        pass
    p = Path(rel)
    if p.is_absolute() and p.is_file():
        return p.read_bytes(), p
    return None, None


class TreeView:
    def __init__(self, ctx):
        self.ctx = ctx
        self.rel = getattr(ctx, "tree_file", None) or ctx.cfg["tree"]
        raw, _ = _read(ctx, self.rel)
        self.missing = raw is None
        self.error = None
        self.data = None
        if raw is not None:
            try:
                self.data = load_yaml(raw.decode("utf-8"), text=True)
            except Exception as e:  # noqa: BLE001
                self.error = str(e).splitlines()[0][:160]
        d = self.data if isinstance(self.data, dict) else {}
        self.all_items = [i for i in d.get("items") or [] if isinstance(i, dict)]
        self.items = [i for i in self.all_items if i.get("status") in (None, "approved")]  # SYRA.R204
        self.others = len(self.all_items) - len(self.items)
        self.by_id = {}
        for it in self.items:
            self.by_id.setdefault(it.get("id"), it)


def view(ctx):
    if "_tree_view" not in ctx.__dict__:
        ctx.__dict__["_tree_view"] = TreeView(ctx)
    return ctx.__dict__["_tree_view"]


@check("tree.schema", "tree")
def tree_schema(ctx):
    v = view(ctx)
    if v.missing:
        return [Finding("tree.schema", f"{v.rel} does not exist")]
    if v.error:
        return [Finding("tree.schema", f"{v.rel} does not parse: {v.error}")]
    data = dict(v.data) if isinstance(v.data, dict) else v.data
    if isinstance(data, dict):
        data["items"] = v.items
    out = []
    for where, msg in F.schema_errors(data, "product-tree"):
        item = None
        parts = where.split(".")
        if len(parts) > 1 and parts[0] == "items" and parts[1].isdigit() and int(parts[1]) < len(v.items):
            item = v.items[int(parts[1])].get("id")
        out.append(Finding("tree.schema", f"{where}{' (' + str(item) + ')' if item else ''}: {msg[:200]}", item=item))
    if v.others:
        out.append(Finding("tree.schema", f"{v.others} items of the product-tree file are not approved and not read "
                                          "(SYRA.R204)", info=True))
    return out


@check("tree.id", "tree")
def tree_id(ctx):
    v, seen, out = view(ctx), {}, []
    for it in v.all_items:  # every item (SYRA.R204)
        i = it.get("id")
        seen[i] = seen.get(i, 0) + 1
    for i, n in seen.items():
        if n > 1:
            out.append(Finding("tree.id", f"{i} used {n} times", item=str(i)))
    return out


@check("tree.soi", "tree")
def tree_soi(ctx):
    v, out = view(ctx), []
    els = {i: it for i, it in v.by_id.items() if it.get("kind") == "element"}
    sois = [i for i, it in els.items() if it.get("soi")]
    if len(sois) != 1:
        out.append(Finding("tree.soi", f"{len(sois)} elements are the system of interest, expected 1"))
    for i in sois:
        if "parent" in els[i]:
            out.append(Finding("tree.soi", f"{i}: the system of interest has a parent", item=str(i)))
    return out


@check("tree.parent", "tree")
def tree_parent(ctx):
    v, out = view(ctx), []
    by_id = v.by_id
    els = {i: it for i, it in by_id.items() if it.get("kind") == "element"}
    broken, cycles = set(), set()
    for i, it in els.items():
        if it.get("soi"):
            continue
        if "parent" not in it:
            out.append(Finding("tree.parent", f"{i}: no parent; the chain does not reach the system of interest", item=str(i)))
            broken.add(i)
            continue
        p = it["parent"]
        if p not in by_id:
            out.append(Finding("tree.parent", f"{i}: parent {p} missing", item=str(i)))
            broken.add(i)
        elif p not in els:
            out.append(Finding("tree.parent", f"{i}: parent {p} is not an element", item=str(i)))
            broken.add(i)
    for i, it in els.items():
        if it.get("soi") or i in broken:
            continue
        seen, cur = [i], it
        while True:
            p = cur.get("parent")
            if cur.get("soi") or p is None or p in broken or p not in els:
                break
            if p in seen:
                cyc = frozenset(seen[seen.index(p):])
                if cyc not in cycles:
                    cycles.add(cyc)
                    out.append(Finding("tree.parent", f"cycle of parents: {' -> '.join(seen[seen.index(p):] + [p])}", item=str(p)))
                break
            seen.append(p)
            cur = els[p]
    return out


@check("tree.ends", "tree")
def tree_ends(ctx):
    v, out = view(ctx), []
    by_id = v.by_id
    for i, it in by_id.items():
        if it.get("kind") != "interface":
            continue
        ends = it.get("ends") or []
        if len(ends) != 2 or any(e not in by_id or by_id[e].get("kind") == "interface" for e in ends):
            out.append(Finding("tree.ends", f"{i}: an end missing ({', '.join(map(str, ends)) or 'none'})", item=str(i)))
        elif ends[0] == ends[1]:
            out.append(Finding("tree.ends", f"{i}: both ends are {ends[0]}", item=str(i)))
        elif all(by_id[e].get("kind") == "external" for e in ends):
            out.append(Finding("tree.ends", f"{i}: both ends are external", item=str(i)))
    return out


@check("tree.owner", "tree")
def tree_owner(ctx):
    v, out = view(ctx), []
    for i, it in v.by_id.items():
        if "owner" not in it:
            continue
        bad = []
        if not (it.get("kind") == "element" and it.get("origin") == "developed"):
            bad.append("an owner on an item that is not a developed element (interim, finding M4)")
        if it["owner"] != "SYA":
            bad.append(f"owner {it['owner']!r} is not SYA (interim, finding M7)")
        if bad:
            out.append(Finding("tree.owner", f"{i}: " + "; ".join(bad), item=str(i)))
    return out


def documents(ctx):
    """{key: (form, bytes, path on disk, file)} of the documents that exist with their SHA-256, and the findings of
    `tree.document`."""
    if "_tree_docs" in ctx.__dict__:
        return ctx.__dict__["_tree_docs"]
    v = view(ctx)
    docs, out = {}, []
    d = v.data if isinstance(v.data, dict) else {}
    for key, doc in (d.get("documents") or {}).items():
        if not isinstance(doc, dict):
            continue
        raw, path = _read(ctx, str(doc.get("file")))
        if raw is None:
            out.append(Finding("tree.document", f"{key}: {doc.get('file')} missing"))
        elif doc.get("form") != "issues" and sha256_bytes(raw) != doc.get("sha256"):
            out.append(Finding("tree.document", f"{key}: SHA-256 of {doc.get('file')} differs"))
        else:
            docs[key] = (doc.get("form"), raw, path, str(doc.get("file")))
    ctx.__dict__["_tree_docs"] = (docs, out)
    return docs, out


@check("tree.document", "tree")
def tree_document(ctx):
    return documents(ctx)[1]


def _issue_row(ctx, rel, raw, num):
    from syr.issues import IssueFile
    conf = next((c for c in ctx.cfg["issues"]["files"] if c["path"] == rel), {"path": rel, "columns": {}})
    rx = re.compile(ctx.cfg["issues"]["number_pattern"].strip("^$"))
    f = IssueFile(rel, raw.decode("utf-8"), conf, rx)
    return f.get(str(num))


@check("tree.source", "tree")
def tree_source(ctx):
    v, out = view(ctx), []
    docs, _ = documents(ctx)
    d = v.data if isinstance(v.data, dict) else {}
    known = d.get("documents") or {}
    html = {}
    for i, it in v.by_id.items():
        for s in it.get("sources") or []:
            if not isinstance(s, dict):
                continue
            where = f"{i} source {s.get('doc')}"
            if s.get("doc") not in known:
                out.append(Finding("tree.source", f"{where}: unknown document", item=str(i)))
                continue
            if s["doc"] not in docs:
                continue  # tree.document reports it
            form, raw, path, rel = docs[s["doc"]]
            q = s.get("quote", "")
            if form == "html":
                if s["doc"] not in html:
                    html[s["doc"]] = P.parse_html(raw)
                if "section" not in s or not P.find(html[s["doc"]], str(s["section"]), q):
                    out.append(Finding("tree.source", f"{where}: quote not in a passage of section {s.get('section')}", item=str(i)))
            elif form == "pdf":
                if "page" not in s or path is None or not pdftext.on_page(path, s["page"], q):
                    out.append(Finding("tree.source", f"{where}: phrase not on page {s.get('page')}", item=str(i)))
            else:
                row = _issue_row(ctx, rel, raw, s.get("issue")) if s.get("issue") else None
                if row is None:
                    out.append(Finding("tree.source", f"{where}: issue {s.get('issue')} unknown", item=str(i)))
                elif row["status"] != "closed":
                    out.append(Finding("tree.source", f"{where}: issue {s['issue']} is not closed", item=str(i)))
                elif collapse(q) not in collapse(row["answer"]):
                    out.append(Finding("tree.source", f"{where}: quote not in the answer of {s['issue']}", item=str(i)))
    return out


@check("tree.lists", "tree")
def tree_lists(ctx):
    cfg = ctx.cfg
    if not cfg.get("lists"):
        return []
    v, out = view(ctx), []
    raw, _ = _read(ctx, cfg["lists"])
    if raw is None:
        return [Finding("tree.lists", f"{cfg['lists']} does not exist")]
    lists = load_yaml(raw.decode("utf-8"), text=True) or {}
    d = v.data if isinstance(v.data, dict) else {}
    excl = {(x.get("list"), x.get("name")) for x in d.get("exclusions") or [] if isinstance(x, dict)
            and str(x.get("reason", "")).strip()}
    docs, _ = documents(ctx)
    guides = [path for form, raw_, path, rel in docs.values() if form == "pdf" and path is not None]
    for e in lists.get("entries") or []:
        if not isinstance(e, dict):
            continue
        name = f"{e.get('list')}: {e.get('name')!r}"
        if guides and not any(pdftext.on_page(g, e.get("page", 0), str(e.get("name", ""))) for g in guides):
            out.append(Finding("tree.lists", f"{name} not on page {e.get('page')} of the guide"))
        cov = [c for c in e.get("covered_by") or [] if c in v.by_id]
        if not cov and (e.get("list"), e.get("name")) not in excl:
            out.append(Finding("tree.lists", f"{name} neither covered by an item nor excluded with a reason"))
    return out


def _soi(by_id):
    return next((i for i, it in by_id.items() if it.get("kind") == "element" and it.get("soi")), None)


@check("tree.level", "tree")
def tree_level(ctx):
    """process.md §3 rule 2: the system context holds the first level only."""
    v, out = view(ctx), []
    soi = _soi(v.by_id)
    if soi is None:
        return out
    for i, it in v.by_id.items():
        if it.get("kind") == "element" and not it.get("soi") and it.get("parent") not in (None, soi):
            out.append(Finding("tree.level", f"{i}: element below the first level (parent {it.get('parent')})", item=str(i)))
    return out


@check("tree.delegation", "tree")
def tree_delegation(ctx):
    """A boundary interface (an end is the system of interest) may name the first-level elements it is delegated to
    (UML 2.5.1 delegation connector; `soc-fpga-terms`, "Delegation")."""
    v, out = view(ctx), []
    soi = _soi(v.by_id)
    for i, it in v.by_id.items():
        if it.get("kind") != "interface" or "delegated_to" not in it:
            continue
        if soi not in (it.get("ends") or []):
            out.append(Finding("tree.delegation", f"{i}: delegated, but no end is the system of interest", item=str(i)))
        for d in it.get("delegated_to") or []:
            t = v.by_id.get(d)
            if t is None or t.get("kind") != "element" or t.get("parent") != soi:
                out.append(Finding("tree.delegation", f"{i}: delegated to {d}, not an element of the first level", item=str(i)))
    return out
