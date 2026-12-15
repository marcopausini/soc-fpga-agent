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
- The unit of work of each call stage (ADA.R41 "one call per unit of work named"): `design` one call per unit of the
  thread and one for the passages cited from other units; `hsi` one per PS-PL interface; `alloc` one per stated
  requirement; `scen` one per operational scenario; `derive` one per module and one for the PL-wide group; `struct`
  one per module; `drivers` one per module; `flows` one per planned flow; the other stages one call. A stage whose
  units are none issues no call and is recorded finished.
- The doubts that calls write are collected in `gate/<gate>-doubts.yaml` under `raised`, for the gate command.

New: the trial ran one script per level (`sya.py`, `plr.py`, `swr.py`), ADA-02.
"""
import copy
import json
import re
from pathlib import Path

from archdef import assembly as A
from archdef import ids as I
from archdef.calls import Call
from archdef.checks import run as CR
from archdef.common import PKG, Refused, dump_yaml, load_yaml, sha256_text, uniq
from archdef.forms import vocab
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


def forms_text(kinds):
    """The forms of the kinds named, each with its fields and one example (ADA.R28)."""
    text = (PKG / "prompts/forms.md").read_text(encoding="utf-8")
    parts = re.split(r"(?m)^## ", text)
    by = {p.split("\n", 1)[0].strip(): "## " + p for p in parts if p.strip()}
    return "\n".join(by[k].rstrip() + "\n" for k in kinds if k in by)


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


def normalise(item, merged_into=None):
    """ADA.R30: type spelling, empty fields dropped, links to an item merged into another moved to it."""
    out = {}
    for k, v in item.items():
        if v in (None, "", [], {}):
            continue
        if k == "type":
            v = norm_type(v)
        if isinstance(v, list) and merged_into:
            v = uniq([merged_into.get(x, x) if isinstance(x, str) else x for x in v])
        out[k] = v
    return out


class Paths:
    """The files of the model of the thread, read under `--out` where written there, else in the project."""

    def __init__(self, cfg, store):
        self.cfg, self.store = cfg, store
        self.th = cfg.thread

    def eff(self, rel):
        for base in ([self.store.out] if self.store.out else []) + [self.store.project]:
            if (base / rel).is_file():
                return base / rel
        return None

    def graph(self, level):
        return f"syr/graph/{self.th}-{level}.yaml"

    def model(self):
        graphs = [p for p in (self.eff(self.graph(lv)) for lv in ("system", "pl", "ps")) if p]
        inputs = [p for p in [self.eff(f"architecture/{self.th}/inputs/requirements.yaml")] if p]
        adds = [p for p in [self.eff(self.graph("tree"))] if p]
        return Model.load(graphs, inputs, self.store.project / self.cfg["tree"], adds)

    def load(self, rel, default=None):
        p = self.eff(rel)
        return (load_yaml(p) if p else None) or copy.deepcopy(default)


class Merger:
    """Merges replies into the files of the thread (specification §3.5)."""

    def __init__(self, cfg, store, run, level, project_run):
        self.cfg, self.store, self.run, self.level = cfg, store, run, level
        self.paths = Paths(cfg, store)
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
        led = f"architecture/{cfg.thread}/ledgers/"
        self.outcomes = self.paths.load(led + "placed-outcomes.yaml", {"thread": cfg.thread, "outcomes": []})
        self.statements = self.paths.load(led + "design-statements.yaml", {"thread": cfg.thread, "rows": []})
        form = self.paths.load(f"architecture/{cfg.thread}/inputs/requirements.yaml", {})
        self.passage_by = {p["id"]: p for p in form.get("passages") or []}
        self.version = (form.get("source") or {}).get("version")
        self.raised = self.paths.load(f"architecture/{cfg.thread}/gate/{GATE_OF[level]}-doubts.yaml",
                                      {"gate": GATE_OF[level].upper(), "doubts": [], "raised": []})
        self.requests = []
        self.refused = []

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
            if it.get("id") and not it.get("key"):
                lv, old = self.find(it["id"])
                if old is None:
                    self.refused.append(f"{scope}: item {it['id']} named by the reply is not in the level files")
                    continue
                for k in ("kind", "type"):                                 # ADA.R58, ADA.R82
                    if k in it and it[k] != old.get(k):
                        self.refused.append(f"{scope}: reply changes the {k} of {it['id']}; kept as it was")
                        it.pop(k)
                old.update({k: v for k, v in it.items() if k != "id"})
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
        for iid, f in (t.get("fields") or {}).items():
            iid = self.resolve(scope, iid)
            self.tree.setdefault("fields", {}).setdefault(iid, {}).update(self.resolve(scope, f))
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
            self.outcomes["outcomes"] = [x for x in self.outcomes["outcomes"] if x.get("piece") != o.get("piece")] + [o]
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

    def write(self):
        th = self.cfg.thread
        written = []
        for lv, doc in self.levels.items():
            if doc["items"] or doc.get("allocated"):
                doc["items"] = sorted(doc["items"], key=lambda x: x["id"])
                if doc.get("allocated"):
                    doc["allocated"] = sorted(doc["allocated"], key=lambda x: x["id"])
                written.append(self.store.write(self.paths.graph(lv), dump_yaml(doc)))
        if self.tree["items"] or self.tree.get("fields"):
            self.tree["items"] = sorted(self.tree["items"], key=lambda x: x["id"])
            written.append(self.store.write(self.paths.graph("tree"), dump_yaml(self.tree)))
        led = f"architecture/{th}/ledgers/"
        self.outcomes["outcomes"].sort(key=lambda x: str(x.get("piece")))
        self.statements["rows"].sort(key=lambda x: (str(x.get("passage") or "~"), str(x.get("ruling"))))
        if self.outcomes["outcomes"]:
            written.append(self.store.write(led + "placed-outcomes.yaml", dump_yaml(self.outcomes)))
        if self.statements["rows"]:
            written.append(self.store.write(led + "design-statements.yaml", dump_yaml(self.statements)))
        if self.raised["raised"]:
            written.append(self.store.write(f"architecture/{th}/gate/{GATE_OF[self.level]}-doubts.yaml",
                                            dump_yaml(self.raised)))
        (self.run.dir / "keymap.json").write_text(json.dumps(self.keymap, indent=1, sort_keys=True) + "\n")
        if self.requests:
            rp = self.run.dir / "requests-raised.yaml"
            old = (load_yaml(rp) or {}).get("requests") or [] if rp.is_file() else []
            seen = {json.dumps(x, sort_keys=True) for x in old}
            new = old + [r for r in self.requests if json.dumps(r, sort_keys=True) not in seen]
            rp.write_text(dump_yaml({"requests": new}), encoding="utf-8")
            self.requests = []
        return written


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
        self.paths = Paths(cfg, store)
        self.run_folder = issuer.run

    # ---- units of work of each call stage
    def units(self, stage, m):
        t = m.tree
        th = self.cfg["thread"]
        if stage == "design":
            return [(f"u{u}", {"unit": u, "passages": [p for p in m.passages if str(p.get("unit")) == str(u)]})
                    for u in th.get("units") or []]
        if stage == "hsi":
            return [(i["id"], {"interface": i}) for i in t.interfaces() if t.is_ps_pl(i)]
        if stage == "alloc":
            return [(r["id"], {"requirement": r, "leaves": m.leaves(r["id"])})
                    for r in m.items if r.get("_syr") and r.get("basis") == "stated"]
        if stage == "scen":
            return [(c["id"], {"scenario": c}) for c in m.of_kind("context")
                    if c.get("subtype") == "operational-scenario" and (c.get("level") or "system") == "system"]
        if stage in ("derive", "struct", "drivers"):
            mods = [e for e in t.elements() if t.is_pl_module(e)]
            u = [(e["key"], {"module": e}) for e in mods]
            return u + ([("plwide", {"group": "PL-wide"})] if stage == "derive" else [])
        if stage == "flows":
            return [(s["id"], {"flow": s}) for s in m.of_kind("scenario") if (s.get("level") or "system") == "ps"]
        return [("all", {})]

    def inputs_of(self, unit, m):
        """The inputs of a call: its unit, the passages it cites with their text, the items by identifier."""
        cited = set(re.findall(r"\b[A-Z2-9]{6}\b", json.dumps(unit, default=str)))
        pas = [{"id": p["id"], "text": p.get("text"), "section": p.get("section")} for p in m.passages
               if p["id"] in cited or str(p.get("unit")) in {str(unit.get("unit"))}]
        items = [{k: v for k, v in m.by[i].items() if not k.startswith("_")} for i in sorted(cited) if i in m.by]
        tree = [{k: e.get(k) for k in ("id", "kind", "name", "level", "key", "parent", "ends", "instance-of", "class")
                 if e.get(k) is not None} for e in m.tree.items]
        return [("unit.yaml", dump_yaml(json.loads(json.dumps(unit, default=str)))),
                ("product-tree.yaml", dump_yaml({"items": tree})),
                ("passages.yaml", dump_yaml({"passages": pas})), ("items.yaml", dump_yaml({"items": items}))]

    def calls(self, stage, m):
        kind = stage
        task, kinds = task_text(kind)
        system = PKG / "prompts/system.md"
        out = []
        for name, unit in self.units(stage, m):
            ins = self.inputs_of(unit, m)

            def render(_w, task=task, kinds=kinds, ins=ins):
                return task + "\n" + forms_text(kinds), ins
            out.append(Call(name=f"{self.level}-{stage}-{name}", kind=kind, level=self.level, stage=stage,
                            system=system, render=render))
        return out

    # ---- script stages
    def prepare(self, mg):
        if self.level == "system":
            from archdef.tree import Tree
            approved = load_yaml(self.store.project / self.cfg["tree"]) or {}
            tree = Tree(approved, [mg.tree])
            mg.tree, new = A.write_instances(self.cfg, tree, mg.tree, mg.drawer)        # ADA.R126
            return {"instance elements written": new}
        return {}

    def requests_stage(self, mg, m):
        """ADA.R46, ADA.R112: one request file per unit, after the lookup; the waiting items held per unit."""
        from archdef import requests as Q
        return Q.write(self, mg, m)

    def assemble(self, mg):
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
        m = self.paths.model()
        A.write_held(m)
        A.place_issues(m)
        A.set_basis(m)
        alloc = A.allocate_from_leaves(m)
        own = {lv: [] for lv in ("system", "pl", "ps")}
        for it in m.own():
            own[it.get("level") or "system"].append(it)
        for lv in own:
            doc = mg.levels[lv]
            keep = {k: v for k, v in doc.items() if k != "items"}
            items = []
            for it in sorted(own[lv], key=lambda x: x["id"]):
                x = {k: v for k, v in it.items() if not k.startswith("_") and k != "level"}
                if x.get("status") == doc.get("status"):
                    x.pop("status")
                items.append(x)
            doc.clear()
            doc.update({**keep, "items": items})
        if alloc:
            al = {a["id"]: a for a in mg.levels["system"].get("allocated") or []}
            for a in alloc:
                al.setdefault(a["id"], a)
            mg.levels["system"]["allocated"] = sorted(al.values(), key=lambda x: x["id"])
        return {"written": [str(p) for p in mg.write()]}

    def gap_holds(self, mg):
        """ADA.R116: a step whose callee is not declared held by a gap issue naming the missing method. ADA.R49: at
        the PS level, a driver method declared under a module outside the thread written `draft`, held by a gap issue
        until its thread runs."""
        from archdef.assembly import IssueNumbers
        from archdef.checks import rules as R
        m = self.paths.model()
        nums = IssueNumbers(self.store.project, self.cfg, branch_texts=[] if not self.project_run else None)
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

    def check(self, mg):
        from archdef import correct
        return correct.check_stage(self, mg)

    def generate(self):
        from archdef.cli import generate_all
        st = generate_all(self.store.project, self.cfg, self.store.out)
        return {"written": len(st.trace)}

    # ---- the run
    def files_digest(self):
        """SHA-256 over the files of the thread and the inputs and prompts of the level (ADA.R31)."""
        th = self.cfg.thread
        rels = [self.paths.graph(lv) for lv in ("system", "pl", "ps", "tree")]
        files = [self.paths.eff(r) for r in rels]
        for d in ("inputs", "ledgers", "gate", "requests", "rulings", "answers", "check"):
            for b in ([self.store.out] if self.store.out else []) + [self.store.project]:
                files += sorted((b / f"architecture/{th}/{d}").glob("*")) if (b / f"architecture/{th}/{d}").is_dir() else []
        files += sorted((PKG / "prompts").glob("*.md"))
        return digest(files)

    def stage_inputs(self, stage):
        files = [self.paths.eff(self.paths.graph(lv)) for lv in ("system", "pl", "ps", "tree")]
        files.append(self.paths.eff(f"architecture/{self.cfg.thread}/inputs/requirements.yaml"))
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
        for stage in stages:
            if not go and stage == start:
                go = True
            if not go and start is not None:
                continue
            if resume_at is not None and stages.index(stage) < resume_at:
                continue
            ins = self.files_digest()
            call_stage = stage not in SCRIPT and stage not in ("proposals", "compare")
            if self.iss.dry:
                if call_stage:
                    m = self.paths.model()
                    cs = self.calls(stage, m)
                    self.iss.issue_all([c for c in cs if not only or c.name in only])
                continue
            mg = Merger(self.cfg, self.store, self.run_folder, self.level, self.project_run)
            m = self.paths.model()
            if not call_stage:
                res = self.script(stage, mg, m)
            else:
                cs = self.calls(stage, m)
                if only:
                    cs = [c for c in cs if c.name in only]
                replies = self.iss.issue_all(cs)
                for c in cs:
                    mg.merge(c.name, replies.get(c.name), stage)
                mg.write()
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
            return {"compare": "no placed specification"}
        return {}
