"""The model of a thread, read from its files (specification §2): product tree and its additions, graph files of the
levels, passage records, the design-statement ledger.

Graph files are read in each of the forms that the files of a thread hold:
- the item form of architecture definition §6, §7: a header (`level`, `status`, `source`) stated once and `items`;
  an item carries `level` and `status` only where they differ from its file's (a file without a header `level`
  states the level on each item, absent meaning system);
- the graph file of `SYR` (SYR §4.6), as the `syr` agent writes it: `header` (source, level, status, area), then
  `rows` (stated requirements with the `tree` of their children), `proposals`, `issues` or `parameters`;
- the same grouping without `header`, under `areas` (each area with its `rows` and `proposals`), with `issues`,
  `parameters` and `passages`, the form of the trial's input files.
A stated row is a requirement of basis `stated`; a node of its tree a requirement of basis `child` that derives from
the node above it, its reading made by script from the `when` and `text` of the nodes above it and its own (SYR
§4.6; a node with `reworded` reads as its rewording); a proposal a requirement of basis `proposed`; a finding an
issue; a parameter a parameter item.

Instances (specification §2): an instance element is an element linked `instance-of` to the type element of its
module, with its name and role (P-6 d). Only for a model that holds the instances of a module in the field
`instances` of the module element (P-6 a), each listed instance is read as an instance of that module, a member of
an instance set that names a module key as the instance of that module with the set's name, and each such instance
and member is marked as read from the field `instances`.
"""
import re
from collections import defaultdict
from pathlib import Path

LEVELS = ("system", "pl", "ps")
LIST_LINKS = ("derives-from", "realizes", "uses", "held", "assumptions", "supersedes", "superseded_by",
              "allocated-to", "governs", "element", "concerns", "scope", "instance-of")
# links along which an item depends on the item it names (spread, specification §4.2; EXP.R20)
DEP_LINKS = ("derives-from", "realizes", "uses", "held", "assumptions", "supersedes", "allocated-to", "governs",
             "element", "instance-of")
TREE_KINDS = ("element", "external", "interface")
ANSWERED = ("closed", "answered", "resolved", "approved", "rejected", "withdrawn")
ID_LINE = re.compile(r"^\s*-?\s*id:\s*['\"]?([^'\"\s#]+)['\"]?\s*$")
KEY_LINE = re.compile(r"^\s{0,4}['\"]?([A-Za-z0-9][A-Za-z0-9_./-]*)['\"]?:\s*$")


def as_list(v):
    if v is None or v == "":
        return []
    return list(v) if isinstance(v, (list, tuple)) else [v]


def words(t, n):
    w = " ".join(str(t or "").split()).split(" ")
    return " ".join(w[:n]) + ("…" if len(w) > n else "")


def clip(t, n):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def id_lines(text):
    out = {}
    for n, ln in enumerate(text.splitlines(), 1):
        m = ID_LINE.match(ln)
        if m and m.group(1) not in out:
            out[m.group(1)] = n
    return out


class Model:
    def __init__(self, inputs, reader):
        self.reader = reader
        self.items = {}            # id -> item (graph items and product-tree items)
        self.order = []
        self.where = {}            # id -> (file, line)
        self.passages = {}         # id -> passage record
        self.dups = []
        self.headers = []          # per graph file: path, level, status, source
        self.documents = {}
        self.from_field = []       # instances read from the field `instances` (specification §2)
        self.outcomes = {}         # passage id -> design-statement outcome
        self.linked = []           # entries that add links to an item of another file
        self._tree(inputs)
        for g in inputs.graphs:
            self._graph(g)
        for p in inputs.passages:
            doc, text = self._read(p, "passages")
            self._passages(doc, p, text)
        if inputs.design_statements:
            doc, _ = self._read(inputs.design_statements, "design_statements")
            for r in doc.get("rows") or doc.get("statements") or doc.get("passages") or []:
                if isinstance(r, dict) and r.get("passage"):
                    self.outcomes[str(r["passage"])] = r
        self._instances()
        self._index()

    # ------------------------------------------------------------------ reading
    def _read(self, path, role):
        text = self.reader.text(path, role)
        import yaml
        return (yaml.safe_load(text) or {}), text

    def _add(self, it, path, lines):
        i = it.get("id")
        if i is None:
            return
        i = str(it["id"])
        it["id"] = i
        for k in LIST_LINKS:
            if k in it:
                it[k] = [str(x) for x in as_list(it[k]) if x not in (None, "")]
        if i in self.items:
            if not it.get("kind") or it.get("kind") == self.items[i].get("kind") and set(it) <= {"id", "kind", "level", "status", *LIST_LINKS}:
                # links written on an item of another file under its identifier (agent specification §2.3: the
                # `allocated-to` links of an item of `SYR`, held in the system file of the thread)
                for k in LIST_LINKS:
                    for t in it.get(k) or []:
                        self.items[i].setdefault(k, [])
                        if t not in self.items[i][k]:
                            self.items[i][k].append(t)
                self.linked.append({"id": i, "file": str(path)})
                return
            self.dups.append({"id": i, "file": str(path), "first": self.where[i][0]})
            return
        self.items[i] = it
        self.order.append(i)
        self.where[i] = (str(path), lines.get(i))

    def _tree(self, inputs):
        doc, text = self._read(inputs.tree, "tree")
        self.documents = doc.get("documents") or {}
        lines = id_lines(text)
        for it in doc.get("items") or []:
            if isinstance(it, dict):
                it = dict(it)
                it.setdefault("level", "system")
                self._add(it, inputs.tree, lines)
        for p in inputs.tree_additions:
            add, atext = self._read(p, "tree_additions")
            alines = id_lines(atext)
            entries = [x for x in add.get("items") or [] if isinstance(x, dict)]
            for k, v in (add.get("modules") or add.get("fields") or {}).items():
                if isinstance(v, dict):
                    entries.append(dict(v, id=k))
            for e in entries:
                i = str(e.get("id"))
                if i in self.items:
                    for k, v in e.items():
                        if k != "id":
                            self.items[i][k] = [str(x) for x in as_list(v)] if k in LIST_LINKS else v
                else:
                    e = dict(e)
                    e.setdefault("level", "system")
                    self._add(e, p, alines)

    def _graph(self, path):
        doc, text = self._read(path, "graphs")
        lines = id_lines(text)
        if not isinstance(doc, dict):
            return
        if "items" in doc:
            hdr = {k: doc.get(k) for k in ("level", "status", "source")}
            self.headers.append(dict(hdr, path=str(path)))
            for it in doc.get("items") or []:
                if not isinstance(it, dict):
                    continue
                it = dict(it)
                it.setdefault("level", hdr["level"] or "system")
                if hdr["status"]:
                    it.setdefault("status", hdr["status"])
                self._add(it, path, lines)
            return
        hdr = doc.get("header") if isinstance(doc.get("header"), dict) else doc
        level = hdr.get("level") or "system"
        status = hdr.get("status")
        self.headers.append({"path": str(path), "level": level, "status": status, "source": hdr.get("source")})
        areas = doc.get("areas") or []
        if ("rows" in doc or "proposals" in doc) and "areas" not in doc:
            a = hdr.get("area") or {}
            areas = [{"area": a.get("id") if isinstance(a, dict) else a,
                      "name": a.get("name") if isinstance(a, dict) else None,
                      "rows": doc.get("rows") or [], "proposals": doc.get("proposals") or []}]

        def put(it):
            it.setdefault("level", level)
            if status:
                it.setdefault("status", status)
            self._add(it, path, lines)

        def nodes(ns, parent, row, area, whens, texts):
            for n in ns or []:
                if not isinstance(n, dict) or not n.get("id"):
                    continue
                w = whens + ([n["when"]] if n.get("when") else [])
                t = texts + ([n["text"]] if n.get("text") else [])
                reading = n.get("reworded") or " ".join(w + t)
                it = {k: v for k, v in n.items() if k not in ("children",)}
                it.update({"kind": "requirement", "basis": n.get("basis") or "child", "sid": row.get("sid"),
                           "area": area, "reading": reading, "derives-from": [parent]})
                put(it)
                nodes(n.get("children"), n["id"], row, area, w, t)

        for a in areas:
            area = a.get("area")
            for r in a.get("rows") or []:
                if not isinstance(r, dict):
                    continue
                it = {k: v for k, v in r.items() if k not in ("tree", "old_tree", "reconciled")}
                it.update({"kind": "requirement", "basis": r.get("basis") or "stated", "area": area})
                if not it.get("type"):
                    rec = [e for e in r.get("reconciled") or [] if isinstance(e, dict)]
                    vals = {e.get("type") for e in rec if e.get("type")}
                    if len(vals) == 1:
                        it["type"] = vals.pop()
                    els = {e.get("element") for e in rec if e.get("element")}
                    if len(els) == 1 and not it.get("element"):
                        it["element"] = els.pop()
                    uses = [u for e in rec for u in e.get("uses_ids") or []]
                    if uses and not it.get("uses"):
                        it["uses"] = list(dict.fromkeys(uses))
                put(it)
                nodes(r.get("tree"), r.get("id"), r, area, [], [])
            for p in a.get("proposals") or []:
                if isinstance(p, dict):
                    it = dict(p)
                    if "uses_ids" in it and "uses" not in it:
                        it["uses"] = it.pop("uses_ids")
                    it.update({"kind": "requirement", "basis": "proposed", "area": area})
                    put(it)
        for f in doc.get("issues") or []:
            if isinstance(f, dict):
                it = dict(f)
                it["kind"] = "issue"
                it["text"] = f.get("text") or f.get("question") or f.get("reworded") or ""
                put(it)
        for pm in doc.get("parameters") or []:
            if isinstance(pm, dict):
                it = dict(pm)
                it["kind"] = "parameter"
                it["text"] = pm.get("text") or pm.get("name") or ""
                put(it)
        if doc.get("passages"):
            self._passages(doc, path, text)

    def _passages(self, doc, path, text):
        lines = id_lines(text)
        for p in doc.get("passages") or []:
            if isinstance(p, dict) and p.get("id"):
                i = str(p["id"])
                if i not in self.passages:
                    self.passages[i] = dict(p, id=i, file=str(path), line=lines.get(i))

    # ------------------------------------------------------------------ instances
    def _instances(self):
        self.inst_of = {}
        self.instances = defaultdict(list)
        for i in self.order:
            it = self.items[i]
            if it.get("kind") == "element" and it.get("instance-of"):
                t = it["instance-of"][0]
                self.inst_of[i] = t
                self.instances[t].append(i)
        self.key = {}
        for i in self.order:
            it = self.items[i]
            if it.get("key"):
                self.key[str(it["key"])] = i
        # fallback (P-6 a): instances listed in the field `instances` of a module element
        for i in list(self.order):
            it = self.items[i]
            if it.get("kind") != "element" or not isinstance(it.get("instances"), list) or self.instances.get(i):
                continue
            for x in it["instances"]:
                if not isinstance(x, dict) or not x.get("name"):
                    continue
                sid = f"{i}#{x['name']}"
                syn = {"id": sid, "kind": "element", "level": it.get("level") or "pl", "parent": it.get("parent"),
                       "name": f"{it.get('name')} {x['name']}", "role": x.get("role") or x.get("note"),
                       "instance-of": [i], "from_field": True, "derives-from": as_list(x.get("derives-from")),
                       "status": it.get("status")}
                self.items[sid] = syn
                self.order.append(sid)
                self.where[sid] = self.where[i]
                self.inst_of[sid] = i
                self.instances[i].append(sid)
                self.from_field.append({"id": sid, "module": i, "name": x["name"], "where": "module"})

    def instance_sets(self, it):
        """The instance sets of an operational scenario or scenario of functions: [{name, members: [{id, from_field}]}]."""
        out = []
        for s in it.get("instances") or []:
            if not isinstance(s, dict):
                continue
            mem = []
            for e in as_list(s.get("elements")):
                e = str(e)
                if e in self.items and not self.instances.get(e):
                    mem.append({"id": e, "from_field": bool(self.items[e].get("from_field"))})
                    continue
                mod = e if e in self.items else self.key.get(e)
                if mod:
                    named = [x for x in self.instances.get(mod, []) if self.items[x].get("from_field")
                             and x.endswith("#" + str(s.get("name")))]
                    if named:
                        mem.append({"id": named[0], "from_field": True, "as": e})
                        self.from_field.append({"id": named[0], "module": mod, "name": s.get("name"),
                                                "where": f"instance set of {it['id']}"})
                    else:
                        mem.append({"id": mod, "from_field": True, "as": e})
                        self.from_field.append({"id": mod, "module": mod, "name": s.get("name"),
                                                "where": f"instance set of {it['id']}"})
                else:
                    mem.append({"id": e, "from_field": False, "unresolved": e not in self.items})
            out.append({"name": s.get("name"), "members": mem})
        return out

    # ------------------------------------------------------------------ indexes
    def _index(self):
        self.iss = {}
        for i in self.order:
            it = self.items[i]
            if it.get("iss"):
                self.iss[str(it["iss"])] = i
        self.children = defaultdict(list)
        for i in self.order:
            it = self.items[i]
            if it.get("kind") in ("element", "external") and it.get("parent"):
                self.children[str(it["parent"])].append(i)
        self.dep = defaultdict(set)
        self.down = defaultdict(lambda: defaultdict(list))   # target -> link -> [sources]
        for i in self.order:
            it = self.items[i]
            for ln in LIST_LINKS:
                for t in it.get(ln) or []:
                    self.down[t][ln].append(i)
                    if ln in DEP_LINKS:
                        self.dep[t].add(i)
            for st in it.get("steps") or []:
                if isinstance(st, dict):
                    for k in ("item", "element", "via", "call"):
                        v = st.get(k)
                        if isinstance(v, str):
                            t = self.resolve(v) or self.resolve(v.split(".")[0])
                            if t:
                                self.dep[t].add(i)
                                self.down[t]["step"].append(i)
            for e in it.get("ends") or []:
                e = str(e)
                self.dep[e].add(i)
                self.down[e]["ends"].append(i)
        self.holders = {}
        for i in self.order:
            h = self._holders(i)
            if h:
                self.holders[i] = h

    def resolve(self, tok):
        """An identifier as written -> the identifier of the item or passage, or None."""
        if tok in self.items or tok in self.passages:
            return tok
        return self.iss.get(tok)

    def is_open_issue(self, i):
        it = self.items.get(i) or {}
        return it.get("kind") == "issue" and not it.get("answer") and str(it.get("status") or "") not in ANSWERED

    def _holders(self, i):
        """EXP.R4: the open issues that concern an item and the draft decisions it rests on (architecture definition
        §1 "Held")."""
        out = [s for s in self.down[i].get("concerns", []) if self.is_open_issue(s)]
        for h in self.items[i].get("held") or []:
            x = self.items.get(h)
            if x and ((x.get("kind") == "decision" and x.get("status") in (None, "draft")) or self.is_open_issue(h)):
                if h not in out:
                    out.append(h)
        return out

    # ------------------------------------------------------------------ naming
    def kind(self, i):
        if i in self.items:
            return self.items[i].get("kind") or "?"
        return "passage" if i in self.passages else "?"

    def level(self, i):
        return (self.items.get(i) or {}).get("level") or "system"

    def status(self, i):
        it = self.items.get(i)
        if it is None:
            return ""
        if it.get("kind") == "issue":
            return "open" if self.is_open_issue(i) else "answered"
        return it.get("status") or "draft"

    def label(self, i, n=80):
        """The readable label of an item (EXP.R5): an element's name, a stated requirement's sid with its opening words,
        a child's reading, a decision's summary, the opening words of another item."""
        if i in self.passages:
            p = self.passages[i]
            return clip(f"§{p.get('section')} “{words(p.get('text'), 10)}”", n)
        it = self.items.get(i)
        if it is None:
            return i
        k = it.get("kind")
        if k in TREE_KINDS:
            return clip(it.get("name") or i, n)
        if k == "requirement":
            if it.get("basis") == "stated" and it.get("sid"):
                return clip(f"{it['sid']} {words(it.get('text'), 8)}", n)
            if it.get("reading"):
                return clip(it["reading"], n)
            return clip(words(it.get("reworded") or it.get("text"), 12), n)
        if k == "decision":
            return clip(it.get("summary") or it.get("question") or it.get("text"), n)
        if k == "parameter":
            return clip(it.get("name") or it.get("text") or i, n)
        return clip(words(it.get("text") or it.get("question") or it.get("name"), 12), n)

    def ident(self, i):
        """The identifier shown after a label: an issue by its number where it has one."""
        it = self.items.get(i) or {}
        return str(it.get("iss") or i) if it.get("kind") == "issue" else i

    def spread(self, ids):
        """The items an answer changes and the items that depend on them through the links (specification §4.2)."""
        seen, todo = set(), [x for x in ids if x in self.items or x in self.passages]
        while todo:
            x = todo.pop()
            if x in seen:
                continue
            seen.add(x)
            todo.extend(self.dep.get(x, ()))
        return seen

    def path(self, i):
        f = self.where.get(i)
        if f:
            return f
        p = self.passages.get(i)
        return (p["file"], p.get("line")) if p else (None, None)

    def file_of(self, i):
        return Path(self.path(i)[0]) if self.path(i)[0] else None
