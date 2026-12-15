"""Placement of the existing design of the thread (specification §3.3, ADA.R34 to ADA.R39, ADA.R115, ADA.R117).

  Placement(cfg, store, issuer, project_run).run()
      the selection (`existing.selection`, its outcome fields dropped) -> exclusions and retired grounds by script
      (ADA.R35), register pieces referenced by script, one `place` call per batch of the other pieces (ADA.R36), the
      replies merged (items by key, each `draft` with its anchor `path#section` at the pinned revision), the level of an
      item without one from its piece's element, or a hold where none is named (ADA.R117), a placed step whose callee
      is not declared placed with the callee as a `draft` method (ADA.R115), the fixes after placement and the link
      moves (ADA.R37), issue numbers given once after all merges, one hold per level, element and cause (ADA.R38),
      `placement/pieces.yaml` with one outcome per piece (ADA.R34) and `placement/sample.yaml`, 30 placed pieces drawn
      with the run's seed (ADA.R39).

Reply form of a `place` call (`prompts/forms.md` "placement"): `outcomes` [{piece, outcome placed | excluded | held,
kind, container, level, items [ids or key:<k>], reason, cause}] and `items` (the new items, by `key`).

Readings (REUSE.md): a piece rests on a retired ground where the version string of `existing.retired` is in its text;
it is excluded with the configured reason and flagged `retired`. A piece the call holds is placed and held: its items
are written and held by the hold of its level, element and cause.
"""
import fnmatch
import random
import re

from archdef import assembly as A
from archdef.common import PKG, Refused, dump_yaml, load_yaml
from archdef.layout import Layout
from archdef.levels import Merger, Paths, forms_text, task_text
from archdef.calls import Call, reply_schema

OUTCOME_FIELDS = ("outcome", "items", "level", "container", "reason", "by", "retired")
SAMPLE = 30
BATCH = 20


def selection(cfg, store):
    rel = (cfg.get("existing") or {}).get("selection")
    if not rel:
        raise Refused("no existing.selection in the configuration: nothing to place (ADA.R34)")
    doc = load_yaml(store.project / rel) or {}
    pieces = [{k: v for k, v in p.items() if k not in OUTCOME_FIELDS} for p in doc.get("pieces") or []]
    return doc.get("revision") or cfg["existing"].get("revision"), pieces


def by_script(cfg, p):
    """ADA.R35: process material, empty pieces, withdrawn files (the configured patterns), retired grounds."""
    ex = cfg.get("existing") or {}
    if not str(p.get("text") or "").strip(" -*_\n"):
        return {"outcome": "excluded", "reason": "No content.", "by": "script"}
    for e in ex.get("exclude") or []:
        if fnmatch.fnmatch(p["anchor"], e["pattern"]):
            return {"outcome": "excluded", "reason": e["reason"], "by": "script"}
    for r in ex.get("retired") or []:
        if r["version"] in str(p.get("text") or ""):
            return {"outcome": "excluded", "reason": r["reason"], "retired": r["version"], "by": "script"}
    if p.get("kind") == "register-list":
        return {"outcome": "referenced", "reason": "Referenced to the register list of its module.", "by": "script"}
    return None


class Placement:
    def __init__(self, cfg, store, issuer, project_run=False, echo=print):
        self.cfg, self.store, self.iss, self.project_run, self.echo = cfg, store, issuer, project_run, echo
        self.run_folder = issuer.run
        self.paths = Paths(cfg, store)

    def calls(self, pieces):
        task, kinds = task_text("place")
        bound = int(((self.cfg.get("bounds") or {}).get("reply") or {}).get("place", {}).get("piece", BATCH)) \
            if isinstance(((self.cfg.get("bounds") or {}).get("reply") or {}).get("place"), dict) else BATCH
        m = self.paths.model()
        tree = [{k: e.get(k) for k in ("id", "kind", "name", "level", "key", "parent", "class", "origin")
                 if e.get(k) is not None} for e in m.tree.items]
        out = []
        for n in range(0, len(pieces), bound):
            batch = pieces[n:n + bound]

            def render(_w, batch=batch):
                return task + "\n" + forms_text(kinds), [("pieces.yaml", dump_yaml({"pieces": batch})),
                                                         ("product-tree.yaml", dump_yaml({"items": tree}))]
            out.append(Call(reply_schema=reply_schema("place"), name=f"place-batch-{n // bound + 1}", kind="place", level="system", stage="place",
                            system=PKG / "prompts/system.md", render=render))
        return out

    def run(self):
        cfg, th = self.cfg, self.cfg.thread
        rev, pieces = selection(cfg, self.store)
        rows = {p["id"]: dict(p) for p in pieces}
        for p in pieces:
            o = by_script(cfg, p)
            if o:
                rows[p["id"]].update(o)
        todo = [p for p in pieces if "outcome" not in rows[p["id"]]]
        calls = self.calls(todo)
        if self.iss.dry:
            self.iss.issue_all(calls)
            return {"calls": len(calls)}
        replies = self.iss.issue_all(calls)
        mg = Merger(cfg, self.store, self.run_folder, "system", self.project_run)
        m0 = self.paths.model()
        holds = {}                                                   # (level, element, cause) -> [item ids]
        placed_items = {}                                            # item id -> piece
        level_given = set()
        for c in calls:
            rep = replies.get(c.name) or {}
            for raw in rep.get("items") or []:
                mg.merge(c.name, {"items": [raw]}, "place")
                if raw.get("level") and raw.get("key"):
                    level_given.add(mg.ident(c.name, raw["key"]))
            for o in rep.get("outcomes") or []:
                o = mg.resolve(c.name, o)
                p = rows.get(o.get("piece"))
                if p is None:
                    continue
                out = o.get("outcome")
                row = {"outcome": "placed" if out in ("placed", "held") else out, "by": "call"}
                for k in ("items", "level", "container", "reason"):
                    if o.get(k):
                        row[k] = o[k]
                if o.get("kind"):
                    p["kind"] = o["kind"]
                p.update(row)
                for iid in o.get("items") or []:
                    placed_items[iid] = p
                if out == "held":
                    holds.setdefault((p.get("level"), p.get("container"), o.get("cause") or "held by placement"),
                                     []).extend(o.get("items") or [])
        # every placed item: `draft`, its anchor at the pinned revision; ADA.R117 its level from its piece's element
        for iid, p in placed_items.items():
            lv, it = mg.find(iid)
            if it is None:
                continue
            it["status"] = "draft"
            src = [s for s in it.get("source") or [] if not (isinstance(s, dict) and s.get("role") == "placed")]
            it["source"] = src + [{"ref": p["anchor"], "rev": rev, "role": "placed", "piece": p["id"]}]  # placed-anchor
            if iid not in level_given:
                el = m0.tree.by.get(p.get("container")) if p.get("container") else None
                want = p.get("level") or ((el.get("level") if el.get("level") in ("pl", "ps") else "system")
                                          if el is not None else None)
                if want is None:
                    holds.setdefault((None, None, "no element named for the level of the item"), []).append(iid)
                    continue
                p["level"] = want
                if lv != want:
                    mg.levels[lv]["items"].remove(it)
                    mg.levels[want]["items"].append(it)
        self.fixes(mg, rows, placed_items)
        self.placed_callees(mg)
        nums = A.IssueNumbers(self.store.project, cfg, branch_texts=[] if not self.project_run else None, out=self.store.out)
        for (lv, el, cause), items in sorted(holds.items(), key=lambda x: tuple(str(y) for y in x[0])):   # ADA.R38
            text = f"Placement holds these items: {cause}" + (f" ({el})" if el else "") + "."
            iss = nums.raise_issue(self.store, text, "archdef place")
            hold = {"id": mg.ident("hold", f"{lv}/{el}/{cause}"), "kind": "issue", "subtype": "gap", "iss": iss,
                    "text": text, "concerns": sorted(set(items))}
            if lv is None:                       # no element: the piece lacks its container and level, held
                hold["check"] = ["selection-coverage"]
            mg.levels[lv or "system"]["items"].append(hold)
        for doc in mg.levels.values():                               # issue numbers given once, after all merges
            for it in doc["items"]:
                if it.get("kind") == "issue" and not it.get("iss"):
                    it["iss"] = nums.raise_issue(self.store, it.get("text") or it.get("question") or it["id"],
                                                 "archdef place")
        mg.write()
        led = {"thread": th, "revision": rev, "pieces": [rows[p["id"]] for p in pieces]}
        self.store.write(Layout(cfg).placement("pieces.yaml"), dump_yaml(led))
        placed = [r for r in led["pieces"] if r.get("outcome") == "placed"]
        rng = random.Random(f"archdef-sample-{cfg.get('seed') or 0}")
        sample = sorted(rng.sample(placed, min(SAMPLE, len(placed))), key=lambda r: r["id"])
        self.store.write(Layout(cfg).placement("sample.yaml"), dump_yaml({
            "seed": cfg.get("seed"), "pieces": [{k: r.get(k) for k in ("id", "anchor", "kind", "container", "level",
                                                                          "items") if r.get(k)} for r in sample]}))
        counts = {}
        for r in led["pieces"]:
            counts[r.get("outcome", "none")] = counts.get(r.get("outcome", "none"), 0) + 1
        return {"calls": len(calls), "outcomes": counts, "holds": len(holds), "sample": len(sample)}

    def fixes(self, mg, rows, placed_items):
        """ADA.R37: the fixes of AD §5 "Fixes after placement" and the link moves of "Replaced items"."""
        items = {it["id"]: it for doc in mg.levels.values() for it in doc["items"]}
        for iid, it in items.items():
            if it.get("kind") == "decision" and it.get("realizes"):
                it["realizes"] = [r for r in it["realizes"] if iid not in ((items.get(r) or {}).get("derives-from") or [])]
                if not it["realizes"]:
                    it.pop("realizes")
            if it.get("kind") == "requirement":
                for d in list(it.get("derives-from") or []):
                    a = items.get(d)
                    if a is not None and a.get("kind") == "issue" and a.get("subtype") == "assumption":
                        it["derives-from"].remove(d)
                        a["concerns"] = sorted(set(a.get("concerns") or []) | {iid})
                if "derives-from" in it and not it["derives-from"]:
                    it.pop("derives-from")
        for iid, it in list(items.items()):
            p = placed_items.get(iid) or {}
            if it.get("kind") == "issue" and not it.get("concerns"):
                if p.get("container"):
                    it["concerns"] = [p["container"]]
                else:                                               # excluded: concerns no item
                    for doc in mg.levels.values():
                        if it in doc["items"]:
                            doc["items"].remove(it)
                    if p:
                        p.update({"outcome": "excluded", "reason": "concerns no item", "by": "script"})
                        p.pop("items", None)
                    items.pop(iid)
        moved = {r: it["id"] for it in items.values() for r in it.get("replaces") or []}
        if moved:                                                    # Replaced items: the links move
            for it in items.values():
                for k in ("concerns", "derives-from", "realizes"):
                    if it.get(k):
                        it[k] = list(dict.fromkeys(moved.get(x, x) if x != it["id"] else x for x in it[k]))
            for f in (mg.tree.get("fields") or {}).values():
                for meth in f.get("methods") or []:
                    if isinstance(meth, dict) and meth.get("derives-from"):
                        meth["derives-from"] = [moved.get(x, x) for x in meth["derives-from"]]

    def placed_callees(self, mg):
        """ADA.R115: a placed flow step whose callee is not declared: the callee a `draft` method of its module or
        a `draft` function of its PS component."""
        mg.write()
        m = self.paths.model()
        for doc in mg.levels.values():
            for it in doc["items"]:
                if it.get("kind") != "scenario":
                    continue
                for st in it.get("steps") or []:
                    c = st.get("call") if isinstance(st, dict) else None
                    mm = re.match(r"^([a-z][a-z0-9_]*)\.([a-z][a-z0-9_]*)$", str(c or ""))
                    if not mm:
                        continue
                    e = m.tree.get(mm.group(1))
                    if e is None:
                        continue
                    typ = m.tree.type_of(e["id"])
                    comp = m.tree.is_ps_component(typ)
                    if (m.tree.function(typ, mm.group(2)) if comp else m.tree.method(typ, mm.group(2))) is not None:
                        continue
                    f = mg.tree.setdefault("fields", {}).setdefault(typ["id"], {})
                    key = "functions" if comp else "methods"
                    have = f.setdefault(key, list(typ.get(key) or []))
                    if not any(isinstance(x, dict) and x.get("name") == mm.group(2) for x in have):
                        have.append({"name": mm.group(2), "status": "draft",
                                     "purpose": f"Called by a placed step of {it['id']}; declared by placement.",
                                     "derives-from": [it["id"]]})
