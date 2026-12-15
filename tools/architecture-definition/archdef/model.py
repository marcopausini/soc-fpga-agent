"""The model of a thread, joined in memory (AD §2 "one logical model"; specification §2.3).

The model is the input form of the system level (the `*.yaml` of the layout's `inputs` folder, what the input adapter
writes from the output of SYR), the graph files of the levels (the layout's `graph_system`, `graph_pl`, `graph_ps`; one
level per file, stated once in the header, decision ADA-05), the approved product-tree file and the thread's
product-tree additions (`<thread>-tree.yaml`). Nothing is converted on disk.

  load_graph_file(path)     a level file as written
  graph_items(doc)          its items, each with the level of the header and the status of the header where it
                            states none (AD §7)
  input_items(doc)          the items of a file of the input form (below), in file order
  Model.load(graphs, inputs, tree, additions)
                            the model: items (with `_file`), by id, passages, the joined product tree
  split_by_level(items, ...)
                            items of one graph -> {level: level file}, for a writer

Input form -> items (the trial's reading of the SYR input form, kept):
  stated row  -> requirement, basis stated; its `type`, `verification`, `uses`, `element` as written
  tree node   -> requirement, basis child (reworded-child where `reworded`); derives-from the node above it, or its
                 row (SYR 4.4: the place in the tree, a link in memory only)
  proposal    -> requirement, basis proposed, with its status
  finding     -> issue: its question as text, its answer kept as `answer` (an answered issue holds nothing)
  parameter   -> parameter: its name as text, its value per variant (`{all: value}` for one value)
  passage     -> no item: a record of the passage index (`Model.passages`)

The `allocated` section of the system file gives items of SYR their `allocated-to` links (AD §7: this process writes
on an item of SYR only its allocation, under the item's identifier).

Provenance: `trial/model_io.py` (normalize, syr_input_items, load_model, split_by_level), changed: the WI-029 one-file
format is not read (the graph files are level files only, ADA-05); the input form has no `reconciled` entries (the
input adapter writes their agreed fields on the row); `allocated` and `used` sections added; the product tree joined
with its additions (`tree.py`).
"""
import copy

from archdef.common import LEVELS, item_hash, load_yaml
from archdef.tree import Tree


def load_graph_file(path):
    return load_yaml(path) or {}


def is_input(doc):
    return isinstance(doc, dict) and "items" not in doc and any(k in doc for k in ("areas", "issues", "parameters", "passages"))


def _put(it, **kw):
    it.update({k: v for k, v in kw.items() if v not in (None, "", [], {})})
    return it


def input_items(doc):
    """The items of a file of the input form, in file order (see the module notes)."""
    out = []

    def nodes(ns, parent, row, area):
        for n in ns or []:
            if not isinstance(n, dict):
                continue
            out.append(_put({"id": n.get("id"), "kind": "requirement",
                             "basis": "reworded-child" if n.get("reworded") else "child"},
                            sid=row.get("sid"), area=area, when=n.get("when"), text=n.get("text"),
                            reworded=n.get("reworded"), reason=n.get("reason"), source=copy.deepcopy(n.get("source")),
                            status=n.get("status"), element=n.get("element"), note=n.get("note"),
                            **{"derives-from": [parent]}))
            nodes(n.get("children"), n.get("id"), row, area)

    for a in doc.get("areas") or []:
        area = a.get("area")
        for r in a.get("rows") or []:
            out.append(_put({"id": r.get("id"), "kind": "requirement", "basis": "stated"}, sid=r.get("sid"), area=area,
                            text=r.get("text"), value=r.get("value"), apply=r.get("apply"),
                            source=copy.deepcopy(r.get("source")), type=r.get("type"),
                            verification={"method": r["verification"]} if r.get("verification") else None,
                            uses=list(r.get("uses") or []), element=r.get("element"), status=r.get("status"),
                            note=r.get("note")))
            nodes(r.get("tree"), r.get("id"), r, area)
        for pr in a.get("proposals") or []:
            out.append(_put({"id": pr.get("id"), "kind": "requirement", "basis": "proposed"}, area=area,
                            text=pr.get("text"), type=pr.get("type"),
                            verification={"method": pr["verification"]} if pr.get("verification") else None,
                            uses=list(pr.get("uses") or []), source=copy.deepcopy(pr.get("source")),
                            answer=pr.get("answer"), status=pr.get("status"), note=pr.get("note")))
    for f in doc.get("issues") or []:
        out.append(_put({"id": f.get("id"), "kind": "issue"}, iss=f.get("iss"), subtype=f.get("subtype"),
                        text=f.get("question"), concerns=list(f.get("concerns") or []),
                        source=copy.deepcopy(f.get("source")), answer=f.get("answer"), status=f.get("status"),
                        note=f.get("note")))
    for pm in doc.get("parameters") or []:
        v = pm.get("value")
        out.append(_put({"id": pm.get("id"), "kind": "parameter"}, text=pm.get("name"),
                        value=copy.deepcopy(v) if isinstance(v, dict) else {"all": str(v)}, unit=pm.get("unit"),
                        source=copy.deepcopy(pm.get("source")), status=pm.get("status"), note=pm.get("note")))
    return out


def graph_items(doc):
    """The items of a level file, each with its effective level and status (AD §7)."""
    out = []
    for it in (doc or {}).get("items") or []:
        if not isinstance(it, dict):
            continue
        it = copy.deepcopy(it)
        it.setdefault("level", doc.get("level") or "system")
        if doc.get("status"):
            it.setdefault("status", doc["status"])
        out.append(it)
    return out


class Model:
    """The model of one thread: items of the input form and the level files, the passage records, the product tree."""

    def __init__(self):
        self.items = []
        self.by = {}
        self.passages = []
        self.files = []        # [(path, raw document, form)] form: graph or input
        self.tree = Tree()
        self.allocation_declared = False
        self.used = {}         # target id -> hash when used (AD §10)

    @classmethod
    def load(cls, graphs=(), inputs=(), tree=None, additions=()):
        m = cls()
        for p in inputs:
            m.add_input(str(p), load_yaml(p) or {})
        for p in graphs:
            m.add_graph(str(p), load_graph_file(p))
        m.tree = Tree.load(tree, additions)
        m.finish()
        return m

    @classmethod
    def from_docs(cls, graphs=(), inputs=(), tree=None, additions=()):
        """The model from documents in memory: graphs and inputs as [(name, document)], tree and additions as
        documents (the tests, the seeded faults)."""
        m = cls()
        for name, d in inputs:
            m.add_input(name, d)
        for name, d in graphs:
            m.add_graph(name, d)
        m.tree = Tree(tree, list(additions))
        m.finish()
        return m

    def add_input(self, name, doc):
        self.files.append((name, doc, "input"))
        for it in input_items(doc):
            it.setdefault("level", "system")
            if doc.get("status"):
                it.setdefault("status", doc["status"])
            it["_file"] = name
            it["_syr"] = True
            self.items.append(it)
        self.passages += [p for p in doc.get("passages") or [] if isinstance(p, dict)]

    def add_graph(self, name, doc):
        self.files.append((name, doc, "graph"))
        for it in graph_items(doc):
            it["_file"] = name
            self.items.append(it)
        if doc.get("allocation") == "declared":
            self.allocation_declared = True
        self.used.update(doc.get("used") or {})

    def finish(self):
        self.by = {}
        for it in self.items:
            self.by.setdefault(it.get("id"), it)
        for name, doc, form in self.files:
            if form != "graph":
                continue
            for a in doc.get("allocated") or []:
                it = self.by.get(a.get("id"))
                if it is not None:
                    it["allocated-to"] = list(a.get("allocated-to") or [])
        self.passage_by = {p.get("id"): p for p in self.passages}

    # ---- reading helpers
    def of_kind(self, *kinds):
        return [i for i in self.items if i.get("kind") in kinds]

    PREMISE_SKIP = ("held",)

    def premise_hash(self, iid):
        """ADA.R69: the hash a raised doubt records of an item it changes, and the gate compares (`item_hash` of the
        item as the model holds it, a product-tree element with the fields added to it); without the keys of the
        reading (`_`) and `held`, which each assembly derives again from the open issues (CA-13). None if absent."""
        it = self.by.get(iid) or self.tree.by.get(iid)
        if it is None:
            return None
        return item_hash({k: v for k, v in it.items() if not k.startswith("_") and k not in self.PREMISE_SKIP})

    def own(self):
        """The items this process writes: those of the level files (not the items of SYR)."""
        return [i for i in self.items if not i.get("_syr")]

    def children(self, rid):
        """The children of a stated requirement or node: the items of SYR whose derives-from is it."""
        return [i for i in self.items if i.get("_syr") and i.get("basis") in ("child", "reworded-child")
                and rid in (i.get("derives-from") or [])]

    def leaves(self, rid):
        kids = self.children(rid)
        if not kids:
            return [self.by[rid]] if rid in self.by else []
        out = []
        for k in kids:
            out += self.leaves(k["id"])
        return out

    def open_issues(self):
        """The open issues: no answer in an answers file, status neither rejected nor superseded (ADA.R51)."""
        return [i for i in self.items if i.get("kind") == "issue" and not i.get("answer")
                and i.get("status") not in ("rejected", "superseded")]

    def reaches_system(self, iid, seen=None):
        """True when an item at level pl or ps reaches an item at level system through derives-from (AD §7 `basis`;
        AD §8 "Specification marks")."""
        seen = seen if seen is not None else set()
        if iid in seen:
            return False
        seen.add(iid)
        it = self.by.get(iid)
        if it is None:
            return False
        for t in it.get("derives-from") or []:
            x = self.by.get(t)
            if x is None:
                continue
            if (x.get("level") or "system") == "system":
                return True
            if self.reaches_system(t, seen):
                return True
        return False


def split_by_level(items, thread, status="draft", header=None):
    """Items of one graph (each with its level) -> {level: level file}: the header states the level and the status of
    the set; an item keeps `status` only where it differs (AD §7)."""
    out = {}
    for it in items:
        lv = it.get("level") or "system"
        d = out.setdefault(lv, {"thread": thread, "level": lv, "status": status, **dict(header or {}), "items": []})
        it = {k: v for k, v in it.items() if k != "level" and not k.startswith("_")}
        if it.get("status") == status:
            it.pop("status")
        d["items"].append(it)
    return {lv: out[lv] for lv in LEVELS if lv in out}

