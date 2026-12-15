"""The levels (specification §3.4, ADA.R2, ADA.R41 to ADA.R45): one driver with the level as a parameter, the stages of
each level in the order of ADA.R41, each a script or a call stage, recorded in `run.json` with the SHA-256 of its
inputs and outputs (ADA.R31).

  STAGES[level]                 the stages of the level, in order
  Level(cfg, store, issuer, level).run(start=None)
                                runs the stages from `start` (`--from`), skipping a stage whose inputs are unchanged and
                                that is recorded finished (resume)

A call stage builds one call per unit of work (`units`), each request carrying its task, the forms of the kinds it
writes with one example (ADA.R28, `prompts/forms.md`), its reply bound (ADA.R21) and its inputs: the passages it cites
by identifier with their text and the items by identifier (ADA.R29). Its replies are normalised by script (ADA.R30)
and merged (`Merger`): new items get identifiers drawn by the seeded drawer, the same key of the same call the same
identifier across reruns (the keymap of the run folder, ADA.R7 with ADA.R6); `key:<k>` references resolved.

The reply form of every call kind (`schemas/reply.schema.json`): `items` (new items of the graph, or an item by `id`
whose fields it changes), `tree` (`items`, `fields`), `allocations`, `outcomes`, `statements`, `requests`, `doubts`.

Readings (named in REUSE.md):
- The unit of work of each call stage (ADA.R41 "one call per unit of work named"; CA-5 of WI-033, AEP.R11): `design`
  one call per unit of the thread and one (`other`) for the passages of the input form from other units; `elements`,
  `opscen`, `components`, `loopdec`, `plan` one call; `hsi` one per PS-PL interface; `alloc` one per stated
  requirement; `scen` one per operational scenario of level system; `derive` one per module and one for the PL-wide
  group (the placed pieces of the PL level that no module's items name, those of modules outside the thread among
  them); `struct` and `drivers` one per module (the modules of the thread that the configuration `thread.modules`
  names, where it names them: a module outside the thread is not the thread's work, ADA.R49); `flows` one per flow of
  level ps; `oldec`, `pldec`, `psdec` (the placed decisions of the level) and `takeup` (the placed pieces of the
  level) one call split into batches by the reply bound of the kind (`bounds.reply.<stage>.decision`, `.piece`;
  ADA.R23), one call where no bound is set. A batched stage with no work issues no call and is recorded finished.
- The inputs of a call (ADA.R29): `unit.yaml` names what it works on by identifier (`work`, and the placed pieces with
  their anchor and items); `items.yaml` the items it works on and those they cite by identifier; `passages.yaml` the
  passages those items cite, and at the system level, for `opscen`, `oldec` and `takeup`, the passage records of the
  thread, the source the placed items are read against (AD §5); a system call whose reply may write a request and
  whose items cite no passage carries the thread's passages (a request cites passages, D-11); `product-tree.yaml` the
  tree, every field written for the elements and interfaces of the unit (the interface and its ends; the module, its
  instances and the interfaces ended at them; at the PS level the PS elements, the PL modules with methods and the
  PS-PL interfaces). Per stage: `design` the items citing the unit's passages; `elements` the stated requirements and
  the decisions and contexts of level system that are not placed; `hsi` the items naming the interface, those of level
  system naming its ends, and the interface requirements of SYR; `opscen` the placed operational scenarios of the PL
  and PS levels without an outcome and the contexts of level system; `derive`, `struct`, `drivers` the items of the
  level and of level system that name the module, its instances or their interfaces (`element`, `allocated-to`,
  `governs`, `concerns`, `realizes`, `satisfies`, a step's element or call), with, at `derive`, those of level system
  naming the PL and the placed pieces of the PL level whose items they are (`plwide`: the placed pieces no module
  took); `components` the PS items (requirements, scenarios, contexts); `loopdec` the PS requirements; `plan` the
  placed flows and operational scenarios of the PS level without an outcome and the operational scenarios and
  scenarios of level system; `takeup` the placed pieces of the level that no other stage gave an outcome (a `rewrite`
  left to it), at the PS level not those `plan` takes. At the PL and PS levels the model of a call stage holds the
  tree changes of the earlier call stages of the run (`tree-pending.yaml`), not yet assembled.
- The doubts that calls write are collected in `gate/<gate>-doubts.yaml` under `raised`, for the gate command.

New: the trial ran one script per level (`sya.py`, `plr.py`, `swr.py`), ADA-02.
"""
import copy
import json
import re
from pathlib import Path

from archdef import assembly as A
from archdef import ids as I
from archdef.calls import Call, reply_schema
from archdef.checks import run as CR
from archdef.common import PKG, Refused, dump_yaml, load_yaml, sha256_text, uniq
from archdef.forms import vocab
from archdef.layout import Layout
from archdef.model import Model, split_by_level

STAGES = {
    "system": ["prepare", "design", "elements", "hsi", "alloc", "opscen", "scen", "oldec", "takeup", "requests",
               "proposals", "assemble", "check", "generate"],
    "pl": ["prepare", "derive", "struct", "pldec", "takeup", "assemble", "check", "spec", "compare", "generate"],
    "ps": ["prepare", "drivers", "components", "loopdec", "psdec", "takeup", "plan", "flows", "assemble", "check",
           "generate"],
}
SCRIPT = {"prepare", "requests", "assemble", "check", "generate", "spec"}
GATE_OF = {"system": "g1", "pl": "g2", "ps": "g2"}
TYPE_SYNONYMS = {"design constraint": "design-constraint", "designconstraint": "design-constraint",
                 "func": "functional", "function": "functional", "perf": "performance", "iface": "interface"}
KEYREF = re.compile(r"^key:(.+)$")


def schema_shape(node, defs, depth=0):
    """A short text of the shape a JSON schema node accepts: `{a*, b}` (`*` required), `[x]`, `a|b`, a type name; a
    string whose description opens with a form (`<...>`) shown with that form, up to its colon (ADA.R28; CA-15)."""
    desc = node.get("description")
    form = desc.split(":")[0].split(" (")[0] if isinstance(desc, str) and desc.startswith("<") else None
    if "$ref" in node:
        ref = node["$ref"].split("/")
        target = defs[ref[2]] if len(ref) == 3 else defs[ref[2]]["properties"][ref[4]]
        if form and not str((target.get("description") or "")).startswith("<"):
            return f"{schema_shape(target, defs, depth)} ({form})"
        return schema_shape(target, defs, depth)
    if "enum" in node:
        return "|".join(str(x) for x in node["enum"])
    for k in ("anyOf", "oneOf"):
        if k in node and all(set(x) == {"required"} for x in node[k]):      # a constraint on an object's fields
            rest = {a: b for a, b in node.items() if a != k}
            return schema_shape(rest, defs, depth) + " (with at least one of: " + \
                ", ".join("+".join(x["required"]) for x in node[k]) + ")"
        if k in node:
            return " or ".join(schema_shape(x, defs, depth) for x in node[k] if x.get("type") != "null")
    if "if" in node:
        return schema_shape(node["then"], defs, depth) + " or " + schema_shape(node["else"], defs, depth)
    t = node.get("type")
    if t == "array":
        return "[" + schema_shape(node.get("items") or {}, defs, depth) + "]"
    if t == "object" or "properties" in node:
        props = node.get("properties") or {}
        if not props:
            return "{<key>: " + schema_shape(node.get("additionalProperties") or {}, defs, depth) + "}" \
                if isinstance(node.get("additionalProperties"), dict) else "mapping"
        if depth >= 3:
            return "{" + ", ".join(props) + "}"
        req = set(node.get("required") or [])
        return "{" + ", ".join(f"{k}{'*' if k in req else ''}: {schema_shape(v, defs, depth + 1)}"
                               for k, v in props.items()) + "}"
    if isinstance(t, list):
        return "|".join(t)
    return (t or "value") + (f" ({form})" if form and t == "string" else "")


def tree_fields_text():
    """CA-9, finding 10: the fields of an element or interface of the product tree, generated from
    `schemas/product-tree.schema.json` (`$defs/fields`), so that the `tree` form cannot drift from the schema that
    refuses an unknown field at every level."""
    from archdef.forms import schema
    defs = schema("product-tree")["$defs"]
    lines = ["Fields of an element or interface (in `tree.items` and in `tree.fields`), generated from the schema of "
             "the product tree; `*` marks a required field, `a|b` the values allowed; no other field is accepted:"]
    item = defs["item"]["properties"]
    for k, v in defs["fields"]["properties"].items():
        what = (item.get(k) or {}).get("description") or ""
        lines.append(f"- `{k}`: {schema_shape(v, defs)}" + (f" ({what.split(' (')[0].rstrip('.')})" if what else ""))
    return "\n".join(lines) + "\n"


def forms_text(kinds):
    """The forms of the kinds named, each with its fields and one example (ADA.R28); the `tree` form with the field
    list of the product-tree schema."""
    text = (PKG / "prompts/forms.md").read_text(encoding="utf-8")
    parts = re.split(r"(?m)^## ", text)
    by = {p.split("\n", 1)[0].strip(): "## " + p for p in parts if p.strip()}
    return "\n".join(by[k].rstrip() + "\n" + (tree_fields_text() if k == "tree" else "") for k in kinds if k in by)


def task_text(kind):
    t = (PKG / f"prompts/{kind}.md").read_text(encoding="utf-8")
    m = re.match(r"<!-- forms: (.*?) -->\n", t)
    kinds = [x.strip() for x in m.group(1).split(",")] if m else []
    return t[m.end():] if m else t, kinds


def norm_type(t):
    """ADA.R30: the spelling of a type to the vocabulary, by script."""
    if not isinstance(t, str):
        return t
    s = re.sub(r"[\s_]+", " ", t.strip().lower())
    s = TYPE_SYNONYMS.get(s, s).replace(" ", "-")
    return s


def subtype_kinds():
    """{subtype: kind} of the vocabularies of subtypes of the graph schema (`vocab-subtype-<kind>`)."""
    from archdef.forms import schema
    return {v: name[len("vocab-subtype-"):] for name, d in schema("graph")["$defs"].items()
            if name.startswith("vocab-subtype-") for v in d.get("enum") or []}


def normalise(item, merged_into=None):
    """ADA.R30: type spelling, empty fields dropped, links to an item merged into another moved to it; a subtype
    written as the kind (`kind: design`) spelt as its kind with that subtype (CA-9, finding 3 c: ADA.R58 lets no call
    change a kind afterwards)."""
    out = {}
    for k, v in item.items():
        if v in (None, "", [], {}):
            continue
        if k == "type":
            v = norm_type(v)
        if isinstance(v, list) and merged_into:
            v = uniq([merged_into.get(x, x) if isinstance(x, str) else x for x in v])
        out[k] = v
    kind = out.get("kind")
    if isinstance(kind, str) and kind not in vocab("vocab-kind"):
        sub = norm_type(kind)
        if sub in subtype_kinds():
            out["kind"] = subtype_kinds()[sub]
            out.setdefault("subtype", sub)
    return out


def snap_files(cfg):
    """The files of the snapshot of G1 (ADA.R43): the system level file and the input form."""
    lay = Layout(cfg)
    return (lay.graph("system"), lay.input_form())


def take_snapshot(cfg, store, folder):
    """ADA.R43: the system level as the G1 answers left it, copied into `folder` (the run folder of `archdef answers
    G1`, outside the project: §2.3 holds no snapshot file) -> {"folder", "files": {name: sha256}}, which the answers
    command records in `ledgers/applied-g1.yaml` under `snapshot`."""
    paths, files = Paths(cfg, store), {}
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for rel in snap_files(cfg):
        p = paths.eff(rel)
        if p is None:
            continue
        text = p.read_text(encoding="utf-8")
        (folder / Path(rel).name).write_text(text, encoding="utf-8")
        files[Path(rel).name] = sha256_text(text)
    return {"folder": str(folder), "files": files}


def snapshot_of(cfg, store):
    """ADA.R43: the snapshot recorded with the G1 answers, each file checked against its hash; Refused otherwise."""
    led = Paths(cfg, store).load(Layout(cfg).applied("g1")) or {}
    snap = led.get("snapshot")
    if not snap:
        raise Refused("no snapshot of the system level recorded with the G1 answers (ADA.R43)")
    for name, sha in snap["files"].items():
        p = Path(snap["folder"]) / name
        if not p.is_file() or sha256_text(p.read_text(encoding="utf-8")) != sha:
            raise Refused(f"the snapshot file {p} differs from its recorded SHA-256 (ADA.R43)")
    return snap


def placed_spec_path(project, ex, key):
    """The existing design's `spec.yaml` of a module: `existing.layout` (§2.4, "the layout of module
    specifications"), a project-relative pattern with `{module}`, else `<existing.copy>/spec/<key>/spec.yaml`."""
    if ex.get("layout"):
        return project / ex["layout"].format(module=key)
    return project / ex["copy"] / "spec" / key / "spec.yaml"


class Paths:
    """The files of the model of the thread, read under `--out` where written there, else in the project. At the PL
    and PS levels the system level and the input form are read from the snapshot of G1 (ADA.R43)."""

    def __init__(self, cfg, store, level="system"):
        self.cfg, self.store = cfg, store
        self.th = cfg.thread
        self.lay = Layout(cfg)
        self.level = level

    def snap(self, rel):
        if self.level == "system" or rel not in snap_files(self.cfg):
            return None
        if not hasattr(self, "_snap"):
            self._snap = snapshot_of(self.cfg, self.store)
        q = Path(self._snap["folder"]) / Path(rel).name
        return q if q.is_file() else None

    def eff(self, rel):
        q = self.snap(rel)
        if q is not None:
            return q
        for base in ([self.store.out] if self.store.out else []) + [self.store.project]:
            if (base / rel).is_file():
                return base / rel
        return None

    def graph(self, level):
        return self.lay.graph(level)

    def model(self, extra=()):
        graphs = [p for p in (self.eff(self.graph(lv)) for lv in ("system", "pl", "ps")) if p]
        inputs = [p for p in [self.eff(self.lay.input_form())] if p]
        adds = [p for p in [self.eff(self.graph("tree"))] if p] + list(extra)
        return Model.load(graphs, inputs, self.store.project / self.cfg["tree"], adds)

    def load(self, rel, default=None):
        p = self.eff(rel)
        return (load_yaml(p) if p else None) or copy.deepcopy(default)


class Merger:
    """Merges replies into the files of the thread (specification §3.5)."""

    def __init__(self, cfg, store, run, level, project_run):
        self.cfg, self.store, self.run, self.level = cfg, store, run, level
        self.paths = Paths(cfg, store, level)
        kp = run.dir / "keymap.json"
        self.keymap = json.loads(kp.read_text()) if kp.is_file() else {}
        ns = set(I.namespace(store.project, cfg, project_run=project_run)) | set(self.keymap.values())
        if store.out is not None and (store.out).is_dir():       # the files written under --out are the agent's own
            for f in sorted(store.out.rglob("*")):
                if f.is_file() and f.suffix in (".yaml", ".md"):
                    ns |= I.ids_in_text(f.read_text(encoding="utf-8"))
        self.drawer = I.Drawer(int(cfg.get("seed") or 0) + sum(map(ord, level)), ns)
        self.levels = {lv: self.paths.load(self.paths.graph(lv), {"thread": cfg.thread, "level": lv, "status": "draft",
                                                                    "items": []}) for lv in ("system", "pl", "ps")}
        self.tree = self.paths.load(self.paths.graph("tree"), {"thread": cfg.thread, "items": []})
        lay = self.paths.lay
        self.outcomes = self.paths.load(lay.ledger("placed-outcomes.yaml"), {"thread": cfg.thread, "outcomes": []})
        self.statements = self.paths.load(lay.ledger("design-statements.yaml"), {"thread": cfg.thread, "rows": []})
        form = self.paths.load(lay.input_form(), {})
        self.passage_by = {p["id"]: p for p in form.get("passages") or []}
        self.version = (form.get("source") or {}).get("version")
        self.raised = self.paths.load(lay.gate_file(GATE_OF[level], "doubts"),
                                      {"gate": GATE_OF[level], "doubts": [], "raised": []})
        self.requests = []
        self.refused = []
        self.defer = False              # PL/PS call stages: tree changes kept in the run folder until `assemble`
        self.delta = {"items": [], "fields": {}}
        self.also_write = set()         # CA-12: the other level's file, where the assembly moved items (ADA.R52)
        self.premise = True             # ADA.R69: the premise of a raised doubt recorded on write (CA-13)

    def pl_module(self, iid):
        from archdef.tree import Tree
        if not hasattr(self, "_tree"):
            self._tree = Tree(load_yaml(self.store.project / self.cfg["tree"]) or {}, [self.tree])
        e = self._tree.by.get(iid)
        return e is not None and self._tree.is_pl_module(e)

    def ident(self, scope, key):
        k = f"{scope}/{key}"
        if k not in self.keymap:
            self.keymap[k] = self.drawer.draw()
        return self.keymap[k]

    def resolve(self, scope, v):
        if isinstance(v, str):
            m = KEYREF.match(v)
            return self.ident(scope, m.group(1)) if m else v
        if isinstance(v, list):
            return [self.resolve(scope, x) for x in v]
        if isinstance(v, dict):
            return {k: self.resolve(scope, x) for k, x in v.items()}
        return v

    def find(self, iid):
        for lv, doc in self.levels.items():
            for it in doc["items"]:
                if it.get("id") == iid:
                    return lv, it
        return None, None

    def anchors(self, it):
        """ADA.R29: the quote anchor of a cited passage written by script from the passage index."""
        if not isinstance(it.get("source"), list):
            return it
        out = []
        for a in it["source"]:
            if isinstance(a, dict) and a.get("passage") in self.passage_by:
                p = self.passage_by[a["passage"]]
                a = {"passage": a["passage"], "version": self.version, "section": str(p.get("section")),
                     "exact": a.get("exact") or p.get("text"), "role": a.get("role") or "text"}
            out.append(a)
        it["source"] = out
        return it

    def merge(self, scope, reply, stage):
        reply = reply or {}
        for raw in reply.get("items") or []:
            it = self.anchors(normalise(self.resolve(scope, raw)))
            # CA-10, ADA.R30: AD §7 `element` "only where SYR writes it ...; this process does not write it", and the
            # graph schema holds none on an item (ADA.R50): a reply's `element` on an item (the trial's field, which
            # the L2 placement replay carried on 1,157 items) is dropped; `allocated-to` and `governs` stay as given
            it.pop("element", None)
            if it.get("id") and it.get("key") and self.find(it["id"])[1] is not None:
                it.pop("key")                       # an existing item named by its id: a change, not a new item
            if it.get("id") and not it.get("key"):
                lv, old = self.find(it["id"])
                if old is None:
                    self.refused.append(f"{scope}: item {it['id']} named by the reply is not in the level files")
                    continue
                for k in ("kind", "type"):                                 # ADA.R58, ADA.R82
                    if k in it and it[k] != old.get(k):
                        self.refused.append(f"{scope}: reply changes the {k} of {it['id']}; kept as it was")
                        it.pop(k)
                if old.get("kind") == "decision" and old.get("choice") and it.get("choice") and \
                        it["choice"] != old["choice"] and is_placed(old) and old.get("status") != "approved":
                    self.raised["raised"].append({                     # ADA.R119: the placed choice kept
                        "question": f"Keep the placed choice of {old.get('text') or old['id']} ({old['id']})?",
                        "items": [old["id"]], "cause": "placed choice changed",
                        "options": [{"name": "a", "text": f"Keep: {old['choice']}"},
                                    {"name": "b", "text": f"Change to: {it['choice']}"}],
                        "recommendation": "b", "reason": it.get("rationale") or "The completion call chose it.",
                        "raised_by": scope})
                    it.pop("choice")
                    it.pop("options", None) if any(o.get("chosen") for o in it.get("options") or []) else None
                old.update({k: v for k, v in it.items() if k != "id"})
                continue
            if self.level != "system" and it.get("kind") == "context" and it.get("subtype") == "operational-scenario":
                self.refused.append(f"{scope}: an operational scenario at level {self.level} not written (ADA.R111)")
                continue
            key = it.pop("key", None) or sha256_text(json.dumps(raw, sort_keys=True))[:8]
            it = {"id": self.ident(scope, key), **it}
            lv = it.pop("level", None) or self.level
            if lv not in self.levels:
                lv = self.level
            if self.find(it["id"])[1] is None:
                self.levels[lv]["items"].append(it)
        t = reply.get("tree") or {}
        for raw in t.get("items") or []:
            it = normalise(self.resolve(scope, raw))
            ref = it.pop("ref", None) or it.get("key") or it.get("name")
            it = {"id": self.ident(scope, ref), **it}
            if not any(x.get("id") == it["id"] for x in self.tree["items"]):
                self.tree["items"].append(it)
                self.delta["items"].append(it)
        for iid, f in (t.get("fields") or {}).items():
            iid = self.resolve(scope, iid)
            f = dict(self.resolve(scope, f))
            if self.pl_module(iid):                                   # ADA.R44: field by field, by level
                drop = [k for k in f if (k == "methods") != (self.level == "ps")] if self.level in ("pl", "ps") else []
                for k in drop:
                    self.refused.append(f"{scope}: field {k} of the PL module {iid} is not the {self.level} level's")
                    f.pop(k)
            if f:
                self.tree.setdefault("fields", {}).setdefault(iid, {}).update(f)
                self.delta["fields"].setdefault(iid, {}).update(f)
        sysdoc = self.levels["system"]
        for a in reply.get("allocations") or []:
            a = self.resolve(scope, a)
            al = sysdoc.setdefault("allocated", [])
            cur = next((x for x in al if x["id"] == a["id"]), None)
            tg = list(a.get("allocated-to") or [])
            if a.get("interaction"):                                    # ADA.R105: to their PS-PL interface
                from archdef.tree import Tree
                try:
                    tg = A.allocate_system(Tree(load_yaml(self.store.project / self.cfg["tree"]) or {}, [self.tree]),
                                           tg, interaction=True)
                except Refused as e:
                    self.refused.append(f"{scope}: allocation of {a['id']}: {e}")
                    continue
            if cur:
                cur["allocated-to"] = tg
            else:
                al.append({"id": a["id"], "allocated-to": tg})
        for o in reply.get("outcomes") or []:
            o = {**self.resolve(scope, o), "level": self.level, "stage": stage}
            if stage == "opscen":
                self.opscen_outcome(scope, o)
            elif o.get("outcome") == "taken-up" and o.get("item") and o["item"] not in self.piece_items(o):
                # AD §5 "Outcome at a level": taken up is "kept with its identifier"; a piece that becomes another
                # item is merged. Refused, the piece keeps no outcome and goes to the `takeup` stage (CA-16, QA)
                self.refused.append(f"{scope}: piece {o.get('piece')} taken up as {o['item']}, not an item of the "
                                    "piece (taken up keeps its identifier, AD §5); no outcome, left to the takeup stage")
                continue
            elif o.get("outcome") == "merged":
                self.merged_outcome(scope, o)
            # AD §5 "Outcome at a level": the level a reuse candidate belongs to gives it one outcome; a mixed piece
            # holds items of several levels, so a row is the outcome of a piece at a level, never replaced by the
            # outcome another level gives the same piece (CA-12)
            self.outcomes["outcomes"] = [x for x in self.outcomes["outcomes"]
                                         if (x.get("piece"), x.get("level")) != (o.get("piece"), o.get("level"))] + [o]
        for s in reply.get("statements") or []:
            s = self.resolve(scope, s)
            row = {"passage": s.get("passage"), "ruling": s.get("ruling"), "outcome": s.get("outcome"),
                   "items": [s["item"]] if s.get("item") else list(s.get("items") or []), "reason": s.get("reason"),
                   "call": scope}
            row = {k: v for k, v in row.items() if v not in (None, [], "")}
            k = ("passage", row["passage"]) if row.get("passage") else ("ruling", row.get("ruling"))
            self.statements["rows"] = [x for x in self.statements["rows"] if x.get(k[0]) != k[1]] + [row]
        for r in reply.get("requests") or []:
            self.requests.append({**self.resolve(scope, r), "raised_by": scope})
        for d in reply.get("doubts") or []:
            self.raised["raised"].append({**self.resolve(scope, d), "raised_by": scope})

    def placed_item(self, o):
        """The item a placed piece gave: the piece's row in the placement ledger names it (the outcome form of
        `prompts/forms.md` gives `piece` and, for `same`, the system item in `item`)."""
        if o.get("piece_item") or o.get("item_placed"):
            return o.get("piece_item") or o.get("item_placed")
        its = self.piece_items(o)
        return its[0] if its else ""

    def opscen_outcome(self, scope, o):
        """ADA.R40: a placed operational scenario of another level: `same` (the system one gets its anchor and
        `replaces` it, the links moved), `another` (moved to level `system` as a `draft` with a doubt) or `rewrite` (left
        to the `plan` stage of the PS level or the `takeup` stage of the PL level)."""
        lv, placed = self.find(self.placed_item(o))
        if placed is None:
            self.refused.append(f"{o.get('piece')}: no placed item of the piece to give the outcome {o.get('outcome')}")
            return
        if o.get("outcome") == "same":
            _, sysop = self.find(o.get("item"))
            if sysop is None:
                return
            self.replace_item(placed, sysop)
        elif o.get("outcome") == "another":
            self.levels[lv]["items"].remove(placed)
            placed["status"] = "draft"
            self.levels["system"]["items"].append(placed)
            self.raised["raised"].append({
                "question": f"Is the placed operational scenario {placed.get('text')} ({placed['id']}) one of the "
                            "system?", "items": [placed["id"]], "cause": "operational scenario the source does not state",
                "options": [{"name": "a", "text": "Keep it at level system."}, {"name": "b", "text": "Remove it."}],
                "recommendation": "a", "reason": o.get("reason") or "No system scenario is the same.",
                "raised_by": scope})

    def replace_item(self, old, new):
        """AD §5 "Replaced items" (ADA.R37): `new` `replaces` `old`, which is superseded; its placed anchors carried to
        `new`; every link that points at it (`concerns`, `derives-from`, `realizes`, `satisfies`, the trace of a
        driver method) moved to `new`."""
        if old is new or old.get("id") == new.get("id"):
            return
        new["replaces"] = sorted(set(new.get("replaces") or []) | {old["id"]})
        have = [s for s in new.get("source") or []]
        new["source"] = have + [s for s in old.get("source") or [] if isinstance(s, dict) and s.get("role") == "placed"
                                and s not in have]
        if not new["source"]:
            new.pop("source")
        for doc in self.levels.values():
            for it in doc["items"]:
                for k in ("concerns", "derives-from", "realizes", "satisfies"):
                    if old["id"] in (it.get(k) or []):
                        it[k] = uniq([new["id"] if x == old["id"] else x for x in it[k]])
        for f in (self.tree.get("fields") or {}).values():
            for meth in f.get("methods") or []:
                if isinstance(meth, dict) and old["id"] in (meth.get("derives-from") or []):
                    meth["derives-from"] = uniq([new["id"] if x == old["id"] else x for x in meth["derives-from"]])
        old["status"] = "superseded"

    def piece_items(self, o):
        """The items of the piece of an outcome, from the placement ledger."""
        if not hasattr(self, "_pieces"):
            led = self.paths.load(self.paths.lay.placement("pieces.yaml"), {}) or {}
            self._pieces = {p.get("id"): p for p in led.get("pieces") or []}
        return list((self._pieces.get(o.get("piece")) or {}).get("items") or [])

    def merged_outcome(self, scope, o):
        """ADA.R118, AD §5 "Outcome at a level": a reuse candidate merged into an item of the level is removed (set
        superseded), its anchor carried and its links moved to that item, which `replaces` it (CA-9, finding 14)."""
        _, into = self.find(o.get("item"))
        if into is None:
            self.refused.append(f"{scope}: piece {o.get('piece')} merged into {o.get('item')}, which is not in the "
                                "level files; its outcome is kept, its items not changed")
            return
        for iid in self.piece_items(o):
            _, old = self.find(iid)
            if old is not None and old.get("status") not in DEAD:
                self.replace_item(old, into)

    def record_premise(self):
        """ADA.R69: each raised doubt that has none gets its premise, the hash of each item it changes (its `changes`,
        else its `items`), product-tree elements included, as the files just written hold it (CA-13). Not while the
        tree changes of a PL or PS call stage wait for `assemble` (`defer`): the doubt gets it at the assembly, with
        the changes of the call that raised it. Only the doubts this level raised (`raised_by` a call of the level):
        the PL and PS levels share the doubts file of G2 and each records its own on its own state. -> whether a
        premise was recorded."""
        lacking = [d for d in self.raised["raised"] if "premise" not in d and (d.get("changes") or d.get("items"))
                   and str(d.get("raised_by") or "").startswith(f"{self.level}-")]
        if not lacking:
            return False
        m = self.paths.model()
        for d in lacking:
            d["premise"] = {i: h for i in dict.fromkeys(d.get("changes") or d.get("items") or [])
                            if isinstance(i, str) and (h := m.premise_hash(i))}
        return True

    def write(self):
        written = []
        for lv, doc in self.levels.items():
            if lv == "system" and self.level != "system":            # read from the snapshot (ADA.R43)
                continue
            if self.level in ("pl", "ps") and lv in ("pl", "ps") and lv != self.level and lv not in self.also_write:
                continue                      # each level writes its own file, and the other where ADA.R52 moved items
            if doc["items"] or doc.get("allocated") or lv in self.also_write:   # emptied by a move: written empty
                doc["items"] = sorted(doc["items"], key=lambda x: x["id"])
                if doc.get("allocated"):
                    doc["allocated"] = sorted(doc["allocated"], key=lambda x: x["id"])
                written.append(self.store.write(self.paths.graph(lv), dump_yaml(doc)))
        if self.defer:
            pp = self.run.dir / "tree-pending.yaml"
            old = (load_yaml(pp) or {}) if pp.is_file() else {}
            items = (old.get("items") or []) + [i for i in self.delta["items"]
                                                if i["id"] not in {x["id"] for x in old.get("items") or []}]
            fields = old.get("fields") or {}
            for k, v in self.delta["fields"].items():
                fields.setdefault(k, {}).update(v)
            pp.write_text(dump_yaml({"items": items, "fields": fields}), encoding="utf-8")
        elif self.tree["items"] or self.tree.get("fields"):
            self.tree["items"] = sorted(self.tree["items"], key=lambda x: x["id"])
            written.append(self.store.write(self.paths.graph("tree"), dump_yaml(self.tree)))
        lay = self.paths.lay
        self.outcomes["outcomes"].sort(key=lambda x: str(x.get("piece")))
        self.statements["rows"].sort(key=lambda x: (str(x.get("passage") or "~"), str(x.get("ruling"))))
        if self.outcomes["outcomes"]:
            written.append(self.store.write(lay.ledger("placed-outcomes.yaml"), dump_yaml(self.outcomes)))
        if self.statements["rows"]:
            written.append(self.store.write(lay.ledger("design-statements.yaml"), dump_yaml(self.statements)))
        if self.raised["raised"]:
            written.append(self.store.write(lay.gate_file(GATE_OF[self.level], "doubts"),
                                            dump_yaml(self.raised)))
            if not self.defer and self.premise and self.record_premise():
                self.store.write(lay.gate_file(GATE_OF[self.level], "doubts"), dump_yaml(self.raised))
        (self.run.dir / "keymap.json").write_text(json.dumps(self.keymap, indent=1, sort_keys=True) + "\n")
        if self.requests:
            rp = self.run.dir / "requests-raised.yaml"
            old = (load_yaml(rp) or {}).get("requests") or [] if rp.is_file() else []
            seen = {json.dumps(x, sort_keys=True) for x in old}
            new = old + [r for r in self.requests if json.dumps(r, sort_keys=True) not in seen]
            rp.write_text(dump_yaml({"requests": new}), encoding="utf-8")
            self.requests = []
        return written


def is_placed(it):
    return any(isinstance(x, dict) and x.get("role") == "placed" for x in it.get("source") or [])


DEAD = ("superseded", "rejected")
LINKS = ("element", "allocated-to", "governs", "concerns", "realizes", "satisfies")
TREE_FIELDS = ("id", "kind", "name", "level", "key", "parent", "ends", "instance-of", "class")


def live(it):
    return it.get("status") not in DEAD


def lvl(it):
    return it.get("level") or "system"


def cited_passages(it):
    """The passages an item cites: its source anchors and the evidence `passage:<id>` of its options (ADA.R29)."""
    out = [a["passage"] for a in it.get("source") or [] if isinstance(a, dict) and a.get("passage")]
    return out + re.findall(r"passage:([A-Z2-9]{6})", json.dumps(it.get("options") or [], default=str))


def hop(m, ids):
    """The items given and the items they cite by identifier (one step)."""
    out = [i for i in ids if i in m.by]
    for i in list(out):
        out += [x for x in re.findall(r"\b[A-Z2-9]{6}\b", json.dumps({k: v for k, v in m.by[i].items()
                                                                    if not k.startswith("_")}, default=str))
                if x in m.by]
    return uniq(out)


def piece_view(p, its):
    """A placed piece as a call reads it: its identifier, anchor, kind, container, note and live items."""
    return {**{k: p[k] for k in ("id", "anchor", "kind", "container", "level", "note") if p.get(k)}, "items": list(its)}


def plan_piece(m, its):
    """A placed piece of the PS level whose items are all flows or operational scenarios: the `plan` stage gives
    it its outcome (ADA.R40, ADA.R41)."""
    return all(m.by[i].get("kind") == "scenario" or m.by[i].get("subtype") == "operational-scenario" for i in its)


def digest(paths):
    """SHA-256 over the files given (their bytes), for `run.json` (ADA.R31)."""
    h = []
    for p in sorted(str(x) for x in paths if x):
        q = Path(p)
        h.append(q.name + ":" + (sha256_text(q.read_text(encoding="utf-8")) if q.is_file() else "-"))
    return sha256_text("\n".join(h))


class Level:
    def __init__(self, cfg, store, issuer, level, project_run=False, echo=print):
        if level not in STAGES:
            raise Refused(f"no level {level}: system, pl or ps (ADA.R2)")
        self.cfg, self.store, self.iss, self.level = cfg, store, issuer, level
        self.project_run, self.echo = project_run, echo
        self.paths = Paths(cfg, store, level)
        self.run_folder = issuer.run
        self.lock_fd = None

    # ---- units of work of each call stage (ADA.R41, ADA.R23) and their inputs (ADA.R29)
    def units(self, stage, m):
        """The units of work of a call stage -> [(name, work, bound item, build)]: `work` the identifiers the unit works
        on where the stage is split by the reply bound (ADA.R23; None otherwise), `bound item` the kind of item of
        `bounds.reply` its work counts, `build(work)` -> (unit, item ids, passage ids, element ids) for the part of
        the work given. Readings in the module notes and REUSE.md (CA-5)."""
        t, th, lv = m.tree, self.cfg["thread"], self.level
        out = []

        def one(name, unit, items=(), passages=(), elements=()):
            out.append((name, None, None, lambda _w, u=unit, i=list(items), p=list(passages), e=list(elements):
                        (u, i, p, e)))

        def batch(name, work, bound, build):
            if work:
                out.append((name, list(work), bound, build))

        source = [p["id"] for p in m.passages] if lv == "system" else []   # the thread's passages: the source
        if stage == "design":
            units = [str(u) for u in th.get("units") or []]
            groups = [(f"u{u}", u, [p["id"] for p in m.passages if str(p.get("unit")) == u]) for u in units]
            other = [p["id"] for p in m.passages if str(p.get("unit")) not in units]
            # CA-9, findings 3 b, 3 d: the answered SYR issues of the unit (each gets one outcome, a `ruling` row) and
            # the decisions of level system already in the model (placed or written), against which a design
            # statement is the same or contradicts
            answered = [i for i in m.items if i.get("_syr") and i.get("kind") == "issue" and i.get("answer")]
            decs = [i["id"] for i in m.items if i.get("kind") == "decision" and lvl(i) == "system" and live(i)
                    and not i.get("_syr")]

            def unit_of(i):                         # the unit of an issue: its own, else that of its cited passage
                if i.get("unit") is not None:
                    return str(i["unit"])
                ps = [m.passage_by[x] for x in cited_passages(i) if x in m.passage_by]
                return str(ps[0].get("unit")) if ps else None
            for name, u, pas in groups + ([("other", "other", other)] if other else []):
                rul = [i["id"] for i in answered if (unit_of(i) == u if u != "other" else unit_of(i) not in units)]

                def build(w, u=u, pas=pas, rul=rul):
                    part = list(w) if w else pas            # a cut reply splits the unit by its passages (ADA.R24)
                    return ({"unit": u, "passages": part, "rulings": rul if part == pas or part[:1] == pas[:1] else []},
                            uniq(self.citing(m, set(part)) + rul + decs), part, [])
                if len(pas) > 1:
                    batch(name, pas, None, build)
                else:
                    one(name, {"unit": u, "passages": pas, "rulings": rul}, uniq(self.citing(m, set(pas)) + rul + decs),
                        pas)
        elif stage == "elements":
            stated = [i["id"] for i in m.items if i.get("_syr") and i.get("basis") == "stated" and live(i)]
            design = [i["id"] for i in m.items if not i.get("_syr") and lvl(i) == "system" and live(i)
                      and i.get("kind") in ("decision", "context") and not is_placed(i)]
            one("all", {"stated": stated, "design": design}, stated + design)
        elif stage == "hsi":
            iface = [i["id"] for i in m.items if i.get("_syr") and i.get("kind") == "requirement" and live(i)
                     and i.get("type") == "interface"]
            for i in t.interfaces():
                if t.is_ps_pl(i):
                    its = self.naming(m, {i["id"]}) + self.naming(m, set(i["ends"]), ("system",)) + iface
                    one(i["id"], {"interface": i["id"]}, uniq(its), (), [i["id"], *i["ends"]])
        elif stage == "alloc":
            for r in m.items:
                if r.get("_syr") and r.get("basis") == "stated":
                    leaves = [x["id"] for x in m.leaves(r["id"])]
                    one(r["id"], {"requirement": r["id"], "leaves": leaves}, hop(m, [r["id"], *leaves]))
        elif stage == "opscen":
            res = self.resolved()
            work = [(p, its) for other in ("pl", "ps") for p, its in self.placed_pieces(m, other)
                    if p["id"] not in res and any(m.by[i].get("subtype") == "operational-scenario" for i in its)]
            ctx = [i["id"] for i in m.items if i.get("kind") == "context" and lvl(i) == "system" and live(i)]
            one("all", {"work": [p["id"] for p, _ in work], "pieces": [piece_view(p, its) for p, its in work]},
                [i for _, its in work for i in its] + ctx, source)
        elif stage == "scen":
            # CA-9, finding 1: a step performs a requirement, child or decision of the system level, so the call gets
            # the stated requirements with their leaves and the decisions of level system, as the trial did
            stated = [i["id"] for i in m.items if i.get("_syr") and i.get("basis") == "stated" and live(i)]
            leaves = [x["id"] for r in stated for x in m.leaves(r)]
            decs = [i["id"] for i in m.items if i.get("kind") == "decision" and lvl(i) == "system" and live(i)]
            ifs = [i["id"] for i in t.interfaces() if t.is_ps_pl(i)]
            for c in m.of_kind("context"):
                if c.get("subtype") == "operational-scenario" and lvl(c) == "system" and live(c):
                    one(c["id"], {"scenario": c["id"]}, uniq(hop(m, [c["id"]]) + stated + leaves + decs), (), ifs)
        elif stage in ("oldec", "pldec", "psdec"):
            decs = [i["id"] for i in m.items if i.get("kind") == "decision" and lvl(i) == lv and is_placed(i)
                    and live(i)]
            by_item = self.pieces_by_item(m)

            def build(w):
                views = {}
                for i in w:
                    if i in by_item:
                        views.setdefault(by_item[i][0]["id"], piece_view(*by_item[i]))
                return {"work": list(w), "pieces": list(views.values())}, hop(m, w), source, []
            batch("all", decs, "decision", build)
        elif stage == "takeup":
            res = self.resolved()
            work = {p["id"]: (p, its) for p, its in self.placed_pieces(m, lv) if p["id"] not in res
                    and not (lv == "ps" and plan_piece(m, its))}

            def build(w):
                its = hop(m, [i for x in w for i in work[x][1]])
                if lv in ("pl", "ps"):          # CA-9 (report §4): the items of the level the pieces may merge into
                    els = {work[x][0].get("container") for x in w} - {None}
                    els |= {y["id"] for e in list(els) for y in t.instances_of(e)}
                    its += [i for i in self.naming(m, els, (lv,)) if not is_placed(m.by[i])]
                return {"work": list(w), "pieces": [piece_view(*work[x]) for x in w]}, uniq(its), source, []
            batch("all", list(work), "piece", build)
        elif stage in ("derive", "struct", "drivers"):
            inside = {x.get("key") for x in th.get("modules") or []}     # the modules of the thread (ADA.R49)
            mods = [e for e in t.elements() if t.is_pl_module(e) and (not inside or e.get("key") in inside)]
            at = ("system", "ps") if stage == "drivers" else ("system", "pl")
            roots = t.ps_pl_roots()[1] if stage == "derive" else set()
            res = self.resolved()
            pieces = self.placed_pieces(m, "pl") if stage == "derive" else []
            taken = set()
            keys = [e.get("key") for e in mods]
            for e in mods:
                ids = {e["id"]} | {x["id"] for x in t.instances_of(e["id"])}
                ifs = [i["id"] for i in t.interfaces() if set(i.get("ends") or []) & ids]
                its = self.naming(m, ids | set(ifs), at, keys={e["key"]}) + \
                    [i for i in self.naming(m, roots, ("system",)) if stage == "derive"]
                unit = {"module": e["key"], "element": e["id"], "instances": sorted(ids - {e["id"]})}
                if stage == "derive":
                    mine = [(p, x) for p, x in pieces if p["id"] not in res and p["id"] not in taken
                            and set(x) & set(its)]
                    taken |= {p["id"] for p, _ in mine}
                    unit.update({"work": [p["id"] for p, _ in mine], "pieces": [piece_view(*q) for q in mine]})
                # two modules of one key (a model defect the checks report) get two calls of distinct names: one
                # name per call, else the requests and replies of the two overwrite each other (ADA.R6)
                one(e["key"] if keys.count(e["key"]) == 1 else f"{e['key']}-{e['id']}", unit, uniq(its), (),
                    sorted(ids) + ifs)
            if stage == "derive":
                mine = [(p, x) for p, x in pieces if p["id"] not in res and p["id"] not in taken]
                its = [i for _, x in mine for i in x] + self.naming(m, roots, ("system",))
                one("plwide", {"group": "PL-wide", "work": [p["id"] for p, _ in mine],
                               "pieces": [piece_view(*q) for q in mine]}, uniq(its), (), sorted(roots))
        elif stage in ("components", "loopdec", "plan"):
            ps_els = [e["id"] for e in t.elements() if lvl(e) == "ps"]
            mods = [e["id"] for e in t.elements() if t.is_pl_module(e) and e.get("methods")]
            ifs = [i["id"] for i in t.interfaces() if t.is_ps_pl(i)]
            els = ps_els + mods + ifs
            if stage == "components":
                its = [i["id"] for i in m.items if lvl(i) == "ps" and live(i)
                       and i.get("kind") in ("requirement", "scenario", "context")]
                one("all", {"work": its}, its, (), els)
            elif stage == "loopdec":
                its = [i["id"] for i in m.items if lvl(i) == "ps" and live(i) and i.get("kind") == "requirement"]
                one("all", {"work": its}, its, (), els)
            else:
                res = self.resolved()
                work = [(p, its) for p, its in self.placed_pieces(m, "ps") if p["id"] not in res
                        and plan_piece(m, its)]
                ops = [i["id"] for i in m.items if lvl(i) == "system" and live(i) and (
                    i.get("subtype") == "operational-scenario" or i.get("kind") == "scenario")]
                one("all", {"work": [p["id"] for p, _ in work], "pieces": [piece_view(*q) for q in work]},
                    [i for _, x in work for i in x] + ops, (), els)
        elif stage == "flows":
            mods = [e["id"] for e in t.elements() if t.is_pl_module(e) and e.get("methods")]
            comps = [e["id"] for e in t.elements() if t.is_ps_component(e)]
            for s in m.of_kind("scenario"):
                if lvl(s) == "ps" and live(s):
                    one(s["id"], {"flow": s["id"]}, hop(m, [s["id"]]), (), mods + comps)
        else:
            raise Refused(f"no unit of work for the call stage {stage} (ADA.R41)")
        return out

    def ledger(self):
        return (self.paths.load(self.paths.lay.placement("pieces.yaml"), {}) or {}).get("pieces") or []

    def placed_pieces(self, m, level):
        """The placed pieces of a level (the placement ledger, ADA.R34) with their live items in the model:
        [(piece, [item ids])], in ledger order. A piece the ledger gives no level (no element named, ADA.R117) is of
        the level of its first live item."""
        out = []
        for p in self.ledger():
            its = [i for i in p.get("items") or [] if i in m.by and live(m.by[i])]
            if p.get("outcome") == "placed" and its and (p.get("level") or lvl(m.by[its[0]])) == level:
                out.append((p, its))
        return out

    def pieces_by_item(self, m):
        """item id -> (its first placed piece, the piece's live items)."""
        out = {}
        for lv in ("system", "pl", "ps"):
            for p, its in self.placed_pieces(m, lv):
                for i in its:
                    out.setdefault(i, (p, its))
        return out

    def resolved(self):
        """The pieces a stage other than `takeup` of this level, or the `opscen` stage, gave an outcome
        (`placed-outcomes.yaml`); a `rewrite` is left to the stage of its level that rewrites it (ADA.R40). The outcome
        another level gave a mixed piece resolves nothing here (AD §5 "Outcome at a level", CA-12)."""
        rows = (self.paths.load(self.paths.lay.ledger("placed-outcomes.yaml"), {}) or {}).get(
            "outcomes") or []
        return {r.get("piece") for r in rows if r.get("stage") != "takeup" and r.get("outcome") != "rewrite"
                and (r.get("level") in (None, self.level) or r.get("stage") == "opscen")}

    def citing(self, m, passages):
        """The live items of the system level that cite one of the passages given."""
        return [i["id"] for i in m.items if lvl(i) == "system" and live(i) and set(cited_passages(i)) & passages]

    def naming(self, m, ids, levels=None, keys=()):
        """The live items, of the levels given, that name an element or interface of `ids` by a link field
        (`element`, `allocated-to`, `governs`, `concerns`, `realizes`, `satisfies`) or, for a scenario, by a step's
        element or, with `keys`, a step's call `<key>.<name>`."""
        out = []
        for i in m.items:
            if not live(i) or (levels and lvl(i) not in levels):
                continue
            named = set()
            for k in LINKS:
                v = i.get(k)
                named |= set(v) if isinstance(v, list) else ({v} if isinstance(v, str) else set())
            for s in i.get("steps") or []:
                if isinstance(s, dict):
                    named |= {s.get("element"), s.get("via")}
                    if keys and str(s.get("call") or "").split(".")[0] in keys:
                        named.add("<key>")
            if named & set(ids) or (keys and "<key>" in named):
                out.append(i["id"])
        return out

    @staticmethod
    def selected(unit, m, items=(), passages=()):
        """-> (the items of a call, its passage records): the items given and those the unit cites by identifier; the
        passages given, those the unit cites and those the items cite (ADA.R29)."""
        cited = set(re.findall(r"\b[A-Z2-9]{6}\b", json.dumps(unit, default=str)))
        ids = uniq([i for i in items if i in m.by] + sorted(i for i in cited if i in m.by))
        its = [{k: v for k, v in m.by[i].items() if not k.startswith("_")} for i in ids]
        want = set(passages) | cited | {p for it in its for p in cited_passages(it)}
        return its, [{"id": p["id"], "text": p.get("text"), "section": p.get("section")} for p in m.passages
                     if p["id"] in want]

    def inputs_of(self, unit, m, items=(), passages=(), elements=()):
        """The inputs of a call (ADA.R29): its unit; the product tree, with every field of the elements and interfaces
        of `elements`; the passages with their text: those given, those the unit cites and those the items cite; the
        items by identifier: those given and those the unit cites."""
        its, pas = self.selected(unit, m, items, passages)
        full = set(elements)
        tree = [{k: v for k, v in e.items() if not k.startswith("_")} if e.get("id") in full else
                {k: e.get(k) for k in TREE_FIELDS if e.get(k) is not None} for e in m.tree.items]
        out = [("unit.yaml", dump_yaml(json.loads(json.dumps(unit, default=str)))),
               ("product-tree.yaml", dump_yaml({"items": tree})),
               ("passages.yaml", dump_yaml({"passages": pas})), ("items.yaml", dump_yaml({"items": its}))]
        regs = self.registers_of(m, elements)
        if regs:
            out.append(("registers.yaml", dump_yaml({"register_lists": regs})))
        rul = self.rulings_input()
        if rul:
            out.append(("rulings.yaml", rul))
        return out

    def registers_of(self, m, elements):
        """CA-9, finding 10: the register list of each PL module among `elements` (or the module of an instance
        element or of an interface end among them), by reference: `<list>#<block>.<register>` per register, names
        only (AD §2, MF-35), as `hsi.registers` and a driver method's `registers` cite them."""
        from archdef.generate.listings import register_names
        t, mods = m.tree, []
        for i in elements or ():
            e = t.by.get(i) or {}
            cands = [e] + [t.by.get(x) or {} for x in e.get("ends") or []]
            for c in cands:
                c = t.by.get(c.get("instance-of")) or c if c.get("instance-of") else c
                if c.get("register_list") and c not in mods:
                    mods.append(c)
        return [{"module": c.get("key") or c["id"], "element": c["id"], "register_list": c["register_list"],
                 "registers": register_names(self.store.project, c["register_list"])} for c in mods]

    def rulings_input(self):
        """CA-9, finding 9: at the PL and PS levels, the rulings of the gates for the level (`rulings/<level>.yaml`,
        ADA.R83), which every call of the level reads."""
        if self.level not in ("pl", "ps"):
            return None
        p = self.paths.eff(self.paths.lay.ruling(self.level))
        return p.read_text(encoding="utf-8") if p is not None else None

    def calls(self, stage, m):
        kind = stage
        task, kinds = task_text(kind)
        system = PKG / "prompts/system.md"
        out = []
        for name, work, bound, build in self.units(stage, m):
            def render(w, build=build, work=work):
                unit, its, pas, els = build(list(w) if w and w != [None] else work)
                if self.level == "system" and "request" in kinds and not self.selected(unit, m, its, pas)[1]:
                    pas = [p["id"] for p in m.passages]     # a request cites its passages (D-11): the thread's
                return task + "\n" + forms_text(kinds), self.inputs_of(unit, m, its, pas, els)
            out.append(Call(reply_schema=reply_schema(kind), name=f"{self.level}-{stage}-{name}", kind=kind,
                            level=self.level, stage=stage, system=system, render=render,
                            work=list(work) if work else [None], bound_item=bound))
        dup = sorted({c.name for c in out if [x.name for x in out].count(c.name) > 1})
        if dup:
            raise Refused(f"stage {stage}: more than one call named {', '.join(dup)} (ADA.R6)")
        return out

    def call_model(self):
        """The model a call stage reads: at the PL and PS levels with the tree changes of the earlier call stages of
        this run, kept in the run folder until `assemble` (`tree-pending.yaml`, ADA.R120), so that `components`,
        `loopdec`, `plan` and `flows` see the driver methods of `drivers`."""
        pp = self.run_folder.dir / "tree-pending.yaml"
        return self.paths.model([pp] if self.level in ("pl", "ps") and pp.is_file() else [])

    # ---- script stages
    def prepare(self, mg):
        if self.level == "system":
            from archdef.tree import Tree
            approved = load_yaml(self.store.project / self.cfg["tree"]) or {}
            tree = Tree(approved, [mg.tree])
            adopted = []
            mg.tree, new = A.write_instances(self.cfg, tree, mg.tree, mg.drawer, adopted)   # ADA.R126
            return {"instance elements written": new, "elements of the tree used as instance elements": adopted}
        snap = snapshot_of(self.cfg, self.store)                                         # ADA.R43
        self.run_folder.data["snapshot"] = snap
        self.run_folder.save()
        out = {"snapshot of G1": snap}
        if self.level == "pl":
            lists = self.register_lists(mg)
            if lists:
                out["register lists set by script"] = lists
        return out

    def register_lists(self, mg):
        """AD §3 PL ("the registers by reference by script"), AD §7 Instances (the type element holds "the register
        list by reference"), ADA.R34 (register pieces referenced to the register list of their module): each PL module
        of the thread with no `register_list` gets one, by script, among the register lists the placement referenced
        under a folder named after its key (CA-16, QB). The list chosen: the one the existing design's module
        specification (`existing.layout`, its `registers.file`) names; where none does, the configuration list
        (`<key>_cfg.yaml`); where neither is there, none, reported. Written as a tree change kept until `assemble`
        (`tree-pending.yaml`, ADA.R120), so that the calls of the level read it (`registers.yaml`). -> {key: list}"""
        import os
        from archdef.tree import Tree
        ex = self.cfg.get("existing") or {}
        if not ex.get("copy"):
            return {}
        project = self.store.project
        pieces = (self.paths.load(self.paths.lay.placement("pieces.yaml"), {}) or {}).get("pieces") or []
        refs = sorted({str(Path(ex["copy"]) / p["anchor"].split("#")[0]) for p in pieces
                       if p.get("outcome") == "referenced" and p.get("kind") == "register-list" and p.get("anchor")})
        tree = Tree(load_yaml(project / self.cfg["tree"]) or {}, [mg.tree])
        inside = {x.get("key") for x in (self.cfg.get("thread") or {}).get("modules") or []}
        chosen = {}
        for e in tree.elements():
            key = e.get("key")
            if not tree.is_pl_module(e) or e.get("instance-of") or (inside and key not in inside) or \
                    e.get("register_list"):
                continue
            mine = [r for r in refs if key in Path(r).parts[:-1]]
            pick, named = None, None
            sp = placed_spec_path(project, ex, key)
            if sp.is_file():
                named = ((load_yaml(sp) or {}).get("registers") or {}).get("file")
            if named:
                rel = os.path.normpath(os.path.join(os.path.relpath(sp.parent, project), named))
                pick = rel if (project / rel).is_file() else None
            if pick is None:
                pick = next((r for r in mine if Path(r).stem == f"{key}_cfg"), None)
            chosen[key] = pick
            if pick:
                mg.delta["fields"].setdefault(e["id"], {})["register_list"] = pick
        if any(chosen.values()):
            mg.defer = True                              # a tree change of the level, kept until `assemble`
        return chosen

    def requests_stage(self, mg, m):
        """ADA.R46, ADA.R112: one request file per unit, after the lookup; the waiting items held per unit."""
        from archdef import requests as Q
        return Q.write(self, mg, m)

    def take_pending(self, mg):
        """The tree changes of the PL or PS call stages, kept in the run folder, written now under the lock (ADA.R120):
        the tree file both levels write changes only between `assemble` and the end of the level."""
        pp = self.run_folder.dir / "tree-pending.yaml"
        if not pp.is_file():
            return
        d = load_yaml(pp) or {}
        have = {x["id"] for x in mg.tree["items"]}
        mg.tree["items"] += [i for i in d.get("items") or [] if i["id"] not in have]
        for k, v in (d.get("fields") or {}).items():
            mg.tree.setdefault("fields", {}).setdefault(k, {}).update(v)
        mg.write()
        pp.rename(pp.with_name("tree-pending.taken.yaml"))

    def assemble(self, mg):
        mg.premise = False          # ADA.R69: premises recorded on the assembled state, at the last write (CA-13)
        self.take_pending(mg)
        # a passage that a stated requirement of SYR cites as its source is covered by it, by script (the ledger
        # gives every passage record one outcome, AD §3 step 2)
        have = {r.get("passage") for r in mg.statements["rows"]}
        for it in self.paths.model().items:
            if it.get("_syr") and (it.get("basis") == "stated" or it.get("kind") in ("parameter", "issue")):
                for a in it.get("source") or []:
                    if a.get("passage") and a["passage"] not in have:
                        have.add(a["passage"])
                        mg.statements["rows"].append({"passage": a["passage"], "outcome": "covered",
                                                      "items": [it["id"]], "reason": f"Cited by the {it.get('kind')} {it['id']} of SYR.",
                                                      "call": "assemble"})
        mg.write()
        self.gap_holds(mg)
        self.held_outcomes(mg)
        m = self.paths.model()
        A.write_held(m)
        A.place_issues(m)
        A.set_basis(m)
        alloc = A.allocate_from_leaves(m)
        # ADA.R52: an issue in the graph file of its level. At the PL or PS level the two level files are read
        # fresh under the lock (ADA.R120) and both written where an item moved between them. An item of a level
        # file that the assembly levels `system` (a hold on the thread's PL element) stays in the file that holds
        # it: the level reads the system level from the snapshot (ADA.R43) and G2 shows the PL and PS levels; where
        # it belongs is put to the lead (CA-12). Before CA-12 the level wrote its own file only: an item moved out
        # of it was lost, an item moved into it from the other level's file was written twice. One entry per
        # identifier in a file.
        file_level = {str(p): lv for lv in ("system", "pl", "ps") if (p := self.paths.eff(self.paths.graph(lv)))}
        own = {lv: [] for lv in ("system", "pl", "ps")}
        for it in m.own():
            lv = it.get("level") or "system"
            src = file_level.get(str(it.get("_file") or ""))
            if lv == "system" and self.level != "system" and src in ("pl", "ps"):
                lv = src
            own[lv].append(it)
        before = {lv: [x["id"] for x in mg.levels[lv]["items"]] for lv in ("pl", "ps")}
        for lv in own:
            doc = mg.levels[lv]
            keep = {k: v for k, v in doc.items() if k != "items"}
            items, seen = [], set()
            for it in sorted(own[lv], key=lambda x: x["id"]):
                if it["id"] in seen:
                    continue
                seen.add(it["id"])
                x = {k: v for k, v in it.items() if not k.startswith("_") and k != "level"}
                if x.get("status") == doc.get("status"):
                    x.pop("status")
                items.append(x)
            doc.clear()
            doc.update({**keep, "items": items})
        if self.level in ("pl", "ps"):
            for lv in ("pl", "ps"):                          # a level file whose items moved: written, also empty
                if sorted(before[lv]) != [x["id"] for x in mg.levels[lv]["items"]]:
                    mg.also_write.add(lv)
        if alloc:
            al = {a["id"]: a for a in mg.levels["system"].get("allocated") or []}
            for a in alloc:
                al.setdefault(a["id"], a)
            mg.levels["system"]["allocated"] = sorted(al.values(), key=lambda x: x["id"])
        mg.premise = True
        return {"written": [str(p) for p in mg.write()]}

    def gap_holds(self, mg):
        """ADA.R116: a step whose callee is not declared held by a gap issue naming the missing method. ADA.R49: at
        the PS level, a driver method declared under a module outside the thread written `draft`, held by a gap issue
        until its thread runs."""
        from archdef.assembly import IssueNumbers
        from archdef.checks import rules as R
        m = self.paths.model()
        nums = IssueNumbers(self.store.project, self.cfg, branch_texts=[] if not self.project_run else None, out=self.store.out)
        have = {it.get("text") for doc in mg.levels.values() for it in doc["items"] if it.get("kind") == "issue"}

        def raise_gap(text, concerns, check=None):
            if text in have:
                return
            have.add(text)
            iss = nums.raise_issue(self.store, text, f"archdef run {self.level} (assemble)")
            it = {"id": mg.ident("gap", text[:60]), "kind": "issue", "subtype": "gap", "iss": iss, "text": text,
                  "concerns": concerns}
            if check:
                it["check"] = [check]
            mg.levels[self.level]["items"].append(it)
        inp = CR.Inputs(model=m)
        for iid, msg in R.check_step_call(inp):
            mm = re.search(r"(method|function) '([^']+)' is not declared under the (?:module|component) '([^']+)'", msg)
            if mm and iid and (m.by.get(iid) or {}).get("level", "system") == self.level:
                raise_gap(f"The callee {mm.group(3)}.{mm.group(2)} of a step of {iid} is not declared: the "
                          f"{mm.group(1)} {mm.group(2)} is missing under {mm.group(3)}.", [iid], "step-call")
        if self.level == "ps":
            inside = {x.get("key") for x in self.cfg["thread"].get("modules") or []}
            for e in m.tree.elements():
                if not m.tree.is_pl_module(e) or e.get("key") in inside or e.get("instance-of"):
                    continue
                f = mg.tree.setdefault("fields", {}).get(e["id"]) or {}
                for meth in f.get("methods") or []:
                    if isinstance(meth, dict) and meth.get("status") != "approved":
                        meth["status"] = "draft"
                        raise_gap(f"The driver method {meth.get('name')} is declared under {e.get('key') or e['id']}, "
                                  "a module outside the thread; it stays draft until that module's thread runs.",
                                  [e["id"]])
        mg.write()

    def held_outcomes(self, mg):
        """ADA.R118, AD §5 "Outcome at a level": the reuse candidates of the level that a stage held, held by one
        issue of the level per element and cause, that states the cause and concerns their items (CA-9, finding
        14)."""
        rows = [o for o in mg.outcomes["outcomes"] if o.get("outcome") == "held" and o.get("level") == self.level]
        if not rows:
            return
        from archdef.assembly import IssueNumbers
        m = self.paths.model()
        pieces = {p.get("id"): p for p in self.ledger()}
        groups = {}
        for o in rows:
            p = pieces.get(o.get("piece")) or {}
            el = p.get("container") or self.cfg["thread"].get("pl") or ""
            cause = str(o.get("cause") or "no cause given").strip()
            its = [i for i in p.get("items") or [] if i in m.by and live(m.by[i])]
            groups.setdefault((el, cause), []).extend(its or ([el] if el else []))
        have = {it.get("text") for doc in mg.levels.values() for it in doc["items"] if it.get("kind") == "issue"}
        nums = IssueNumbers(self.store.project, self.cfg, branch_texts=[] if not self.project_run else None,
                            out=self.store.out)
        for (el, cause), its in sorted(groups.items()):
            name = (m.tree.by.get(el) or {}).get("name") or el or "the level"
            text = f"Reuse candidates of {name} held at level {self.level}: {cause}"
            if text in have or not its:
                continue
            have.add(text)
            iss = nums.raise_issue(self.store, text, f"archdef run {self.level} (assemble)")
            mg.levels[self.level]["items"].append({"id": mg.ident("held", text[:80]), "kind": "issue",
                                                   "subtype": "gap", "iss": iss, "text": text,
                                                   "concerns": sorted(set(its))})
        mg.write()

    def lift_at_once(self):
        """ADA.R59 (CA-14): when the level starts, the holds at once that another level wrote on its items are lifted,
        so that its own corrective call reaches what still fails (the check stage lifts again those written since)."""
        from archdef import correct
        held = self.lock_fd is not None
        self.acquire()                                   # ADA.R120: the level files both levels write
        try:
            mg = Merger(self.cfg, self.store, self.run_folder, self.level, self.project_run)
            n = correct.lift_at_once(mg, self.level)
            if n:
                mg.write()
                self.echo(f"holds at once on the items of the {self.level} level lifted: {n} (ADA.R59)")
        finally:
            if not held:
                self.release(span=False)

    def check(self, mg):
        from archdef import correct
        return correct.check_stage(self, mg)

    def generate(self):
        from archdef.cli import generate_all
        st = generate_all(self.store.project, self.cfg, self.store.out, store=self.store)
        return {"written": len(st.trace)}

    # ---- ADA.R120: one level at a time from its `assemble` stage to the end of its last driver event
    def acquire(self):
        import fcntl
        import time as _t
        if self.lock_fd is not None:
            return
        p = Path(self.cfg.calls_dir()) / f"{self.cfg.thread}-levels.lock"
        p.parent.mkdir(parents=True, exist_ok=True)
        self.lock_fd = open(p, "w")
        fcntl.flock(self.lock_fd, fcntl.LOCK_EX)
        self.lock_t0 = _t.time()

    def release(self, span=True):
        """`span`: the hold from `assemble` to the end of the level, recorded in `run.json`; a short hold around the
        merge of a call stage is not recorded."""
        import fcntl
        import time as _t
        if self.lock_fd is None:
            return
        if span:
            self.run_folder.data.setdefault("lock", []).append({"acquired": self.lock_t0, "released": _t.time()})
            self.run_folder.save()
        fcntl.flock(self.lock_fd, fcntl.LOCK_UN)
        self.lock_fd.close()
        self.lock_fd = None

    # ---- the run
    def files_digest(self):
        """SHA-256 over the files of the thread and the inputs and prompts of the level (ADA.R31)."""
        rels = [self.paths.graph(lv) for lv in ("system", "pl", "ps", "tree")]
        files = [self.paths.eff(r) for r in rels]
        for d in self.paths.lay.reread_folders():
            for b in ([self.store.out] if self.store.out else []) + [self.store.project]:
                files += sorted((b / d).glob("*")) if (b / d).is_dir() else []
        files += sorted((PKG / "prompts").glob("*.md"))
        return digest(files)

    def stage_inputs(self, stage):
        files = [self.paths.eff(self.paths.graph(lv)) for lv in ("system", "pl", "ps", "tree")]
        files.append(self.paths.eff(self.paths.lay.input_form()))
        return digest(files) + ":" + sha256_text((PKG / f"prompts/{stage}.md").read_text()
                                                 if (PKG / f"prompts/{stage}.md").is_file() else stage)

    def run(self, start=None, only=None):
        stages = STAGES[self.level]
        if start and start not in stages:
            raise Refused(f"--from {start}: no stage {start} at level {self.level} ({', '.join(stages)})")
        go = start is None
        report = {}
        done = self.run_folder.data["stages"]
        resume_at = None
        if start is None and not self.iss.dry:
            prefix = []
            for st in stages:
                if st not in done:
                    break
                prefix.append(st)
            if prefix and done[prefix[-1]].get("outputs") == self.files_digest():
                resume_at = stages.index(prefix[-1]) + 1     # ADA.R31: the first stage not finished
            if resume_at is not None and resume_at >= len(stages):
                return {}
        if start is None and resume_at is None and not self.iss.dry and self.level in ("pl", "ps"):
            self.lift_at_once()
        for stage in stages:
            if not go and stage == start:
                go = True
            if not go and start is not None:
                continue
            if resume_at is not None and stages.index(stage) < resume_at:
                continue
            if stage == "assemble":
                self.acquire()
            ins = self.files_digest()
            call_stage = stage not in SCRIPT and stage not in ("proposals", "compare")
            if self.iss.dry:
                cs = []
                if call_stage:
                    cs = self.calls(stage, self.call_model())
                elif stage == "compare":                     # CA-9, finding 15: the script stages' calls rendered
                    cs = self.compare_calls(self.paths.model(), dry=True)[1]
                elif stage == "proposals":
                    from archdef import requests as Q
                    cs = Q.match_calls(self)
                self.iss.issue_all([c for c in cs if not only or c.name in only])
                continue
            m = self.call_model() if call_stage else self.paths.model()
            if not call_stage:
                mg = Merger(self.cfg, self.store, self.run_folder, self.level, self.project_run)
                res = self.script(stage, mg, m)
            else:
                cs = self.calls(stage, m)
                if only:
                    cs = [c for c in cs if c.name in only]
                replies = self.iss.issue_all(cs)
                held = self.lock_fd is not None
                self.acquire()                   # ADA.R120: the merge writes the tree both levels write
                try:
                    mg = Merger(self.cfg, self.store, self.run_folder, self.level, self.project_run)
                    mg.defer = self.level in ("pl", "ps") and not held
                    for c in cs:
                        mg.merge(c.name, replies.get(c.name), stage)
                    mg.write()
                finally:
                    if not held:
                        self.release(span=False)
                res = {"calls": len(cs), "refused": mg.refused}
            report[stage] = res
            self.run_folder.stage_done(stage, ins, self.files_digest())
            self.echo(f"stage {stage}: done")
        return report

    def script(self, stage, mg, m):
        if stage == "prepare":
            r = self.prepare(mg)
            mg.write()
            return r
        if stage == "requests":
            return self.requests_stage(mg, m)
        if stage == "proposals":
            from archdef import requests as Q
            return Q.proposals(self, mg, m)
        if stage == "assemble":
            return self.assemble(mg)
        if stage == "check":
            return self.check(mg)
        if stage in ("generate", "spec"):
            return self.generate()
        if stage == "compare":
            return self.compare_stage(mg, m)
        return {}

    def compare_calls(self, m, dry=False):
        """ADA.R65: one compare call per module with a placed specification -> (modules, calls, generated spec
        before). CA-9, finding 15: each call carries, besides the losses and the two specifications, the items of
        levels system and pl that name the module, its instances or their interfaces, and the tree with every field
        of these, so that a loss can be fixed in the model the generator reads. `dry`: a module whose
        specification is not generated yet is rendered with an empty one (the size estimate of `--dry-run`)."""
        from archdef import compare as CMP
        from archdef.cli import spec_dir
        from archdef.generate import spec as S
        ex = self.cfg.get("existing") or {}
        t = m.tree
        mods, els = [], []
        inside = set(S.modules(m, self.cfg))           # CA-10: the developed PL modules of the thread (ADA.R9)
        for e in t.elements():
            if t.is_pl_module(e) and e.get("key") in inside and (ex.get("copy") or ex.get("layout")):
                placed = placed_spec_path(self.store.project, ex, e["key"])
                gen = self.paths.eff(spec_dir(self.cfg, e["key"]) + "/spec.yaml")
                if placed.is_file() and (gen is not None or dry):
                    mods.append((e["key"], placed, gen))
                    els.append(e)
        task, kinds = task_text("compare")
        calls, before = [], {}
        keys = [k for k, _, _ in mods]
        for (key, placed, gen), e in zip(mods, els):
            before[key] = (load_yaml(gen) or {}) if gen is not None else {}
            lost = CMP.losses(load_yaml(placed) or {}, before[key])
            ids = {e["id"]} | {x["id"] for x in t.instances_of(e["id"])}
            ifs = [i["id"] for i in t.interfaces() if set(i.get("ends") or []) & ids]
            its = self.naming(m, ids | set(ifs), ("system", "pl"), keys={key})
            model = [x for x in self.inputs_of({"module": key, "element": e["id"]}, m, its, (), sorted(ids) + ifs)
                     if x[0] != "unit.yaml"]
            ins = [("losses.yaml", dump_yaml({"module": key, "element": e["id"], "losses": lost})),
                   ("placed-spec.yaml", placed.read_text(encoding="utf-8")),
                   ("generated-spec.yaml", gen.read_text(encoding="utf-8") if gen is not None else "{}\n")] + model
            name = key if keys.count(key) == 1 else f"{key}-{e['id']}"      # one name per call (ADA.R6)
            calls.append(Call(reply_schema=reply_schema("compare"), name=f"{self.level}-compare-{name}", kind="compare",
                              level=self.level, stage="compare", system=PKG / "prompts/system.md",
                              render=lambda _w, ins=ins: (task + "\n" + forms_text(kinds), ins)))
        return mods, calls, before

    def compare_stage(self, mg, m):
        """ADA.R65: one call per module with a placed specification (`placed_spec_path`: `existing.layout`, else
        `existing.copy`/spec/<key>/spec.yaml), its reply
        merged; then `assemble`, `check`, `spec` once more and the losses counted, a loss fixed only where the
        regenerated `spec.yaml` holds it (`compare.count`), written to `compare/losses.yaml`."""
        from archdef import compare as CMP
        from archdef.cli import spec_dir
        mods, calls, before = self.compare_calls(m)
        if not mods:
            return {"compare": "no placed specification"}
        replies = self.iss.issue_all(calls)
        for c in calls:
            mg.merge(c.name, replies.get(c.name), "compare")
        mg.write()
        self.assemble(Merger(self.cfg, self.store, self.run_folder, self.level, self.project_run))
        self.check(Merger(self.cfg, self.store, self.run_folder, self.level, self.project_run))
        self.generate()
        out = {}
        for (key, placed, gen), c in zip(mods, calls):
            out[key] = CMP.count(load_yaml(placed) or {}, before[key], load_yaml(self.paths.eff(
                spec_dir(self.cfg, key) + "/spec.yaml")) or {}, (replies.get(c.name) or {}).get("compare") or {})
        self.store.write(self.paths.lay.compare("losses.yaml"), dump_yaml({"modules": out}))
        return {"losses": {k: {"lost": len(v["losses"]), "fixed": len(v["fixed"]), "open": len(v["open"])}
                           for k, v in out.items()}}
