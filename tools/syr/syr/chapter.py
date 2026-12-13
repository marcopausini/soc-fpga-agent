"""A chapter run (specification §3.2): the stages from the packet to the review page, their checks, corrective
calls (SYRA.R21 to SYRA.R23), stubs (SYRA.R24), numbering (SYRA.R25), assembly (SYRA.R26 to SYRA.R28), resume
(SYRA.R29), stops (SYRA.R30) and the dry run (SYRA.R31)."""
import json
import re
from pathlib import Path

from syr import checks as C
from syr import ids as I
from syr import packet as PK
from syr import views as V
from syr.adapter import Adapter, Call, message
from syr.common import (PKG, Stop, collapse, dump_json, dump_yaml, load_yaml, sha256_file, write)
from syr.config import CONFIG, git_show
from syr.issues import IssueBook, split_cells, is_rule
from syr.runstate import Run, stop_report

STAGES = ["packet", "inputs", "triage", "items", "placement", "comparison", "views", "review", "summary"]
FIELDS = ["id", "kind", "subtype", "type", "iss", "area", "text", "value", "unit", "source", "uses", "derives-from",
          "realizes", "concerns", "element", "tbx", "verification", "apply", "rationale", "ext-ref", "note", "status", "level"]
CARRIED = ["tbx", "verification", "apply", "value", "unit", "note"]
LINK_FIELDS = ["uses", "derives-from", "realizes", "concerns"]
PROMPTS = PKG / "prompts"
STAGE_FILES = {
    "packet": ["packet.json", "packet.md"],
    "inputs": ["inputs/passages.yaml", "inputs/rows.yaml", "inputs/earlier-issues.yaml", "inputs/areas.yaml",
               "inputs/product-tree.yaml", "inputs/rulings.yaml"],
    "triage": ["calls/triage.request.md", "calls/triage.reply.md", "calls/triage.yaml", "calls/triage-fix.request.md",
               "calls/triage-fix.reply.md", "calls/triage-fix.yaml", "calls/triage.result.yaml", "inputs/triage-fix.yaml",
               "inputs/triage.yaml", "inputs/passages-content.yaml"],
    "items": ["calls/items.request.md", "calls/items.reply.md", "calls/items.yaml", "calls/items-fix.request.md",
              "calls/items-fix.reply.md", "calls/items-fix.yaml", "calls/items.result.yaml", "inputs/items-fix.yaml",
              "inputs/candidates.yaml"],
    "placement": ["calls/placement.request.md", "calls/placement.reply.md", "calls/placement.yaml",
                  "calls/placement-fix.request.md", "calls/placement-fix.reply.md", "calls/placement-fix.yaml",
                  "calls/placement.result.yaml", "inputs/placement-fix.yaml", "keymap.yaml", "calls/corrections.yaml"],
    "comparison": ["calls/comparison.request.md", "calls/comparison.reply.md", "calls/comparison.yaml",
                   "calls/comparison-fix.request.md", "calls/comparison-fix.reply.md", "calls/comparison-fix.yaml",
                   "calls/comparison.result.yaml", "inputs/comparison-fix.yaml", "inputs/earlier-set.yaml",
                   "inputs/graph-items.yaml"],
    "views": ["views.md"],
    "review": ["review.md", "questions.yaml"],
    "summary": ["summary.md"],
}


def system_prompt():
    return PROMPTS / "system-chapter.md"


def read_earlier_set(cfg, ws, chapter):
    es = (cfg.get("earlier_sets") or {}).get(str(chapter))
    if not es:
        return None
    raw = git_show(ws.project, es["revision"], es["path"]) if es.get("revision") else (ws.project / es["path"]).read_bytes()
    cols = es["columns"]
    header, out = None, []
    for line in raw.decode("utf-8").splitlines():
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = split_cells(line)
        if header is None:
            header = cells if cols["id"] in cells else []
            continue
        if is_rule(cells) or not header:
            continue
        row = dict(zip(header, cells))
        if row.get(cols["id"]):
            e = {"id": row[cols["id"]], "text": row.get(cols["text"], "")}
            if cols.get("author_row"):
                e["author_row"] = row.get(cols["author_row"], "")
            out.append(e)
    return out


class ChapterRun:
    def __init__(self, ws, cfg, chapter, backends, dry_run=False):
        self.ws, self.cfg, self.n, self.dry = ws, cfg, str(chapter), dry_run
        self.rel = Path("syr", "graph", self.n)
        self.dir = ws.write(self.rel)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.run = Run(self.dir, f"chapter {self.n}", cfg)
        self.graph_rel = Path("syr", "graph", f"{self.n}.yaml")
        self.adapter = Adapter(self.dir, cfg, f"syr chapter {self.n}", self.run.run_id, backends,
                               cfg.bounds_run["chapter"], state=self.run.data["calls"], save=self.run.save)
        self.earlier = (cfg.get("earlier_sets") or {}).get(self.n)
        self.stage_outcome = {}
        self.book = None

    # ------------------------------------------------------------ helpers
    def p(self, rel):
        return self.dir / rel

    def y(self, rel):
        return load_yaml(self.p(rel)) if self.p(rel).is_file() else None

    def out_yaml(self, rel, data):
        return write(self.p(rel), dump_yaml(data))

    def call(self, name, stage, bound, task, inputs, form):
        return Call(name, stage, bound, system_prompt(), PROMPTS / task, [self.p(i) for i in inputs], form)

    def issue_number(self, sig, question, raised_by):
        """SYRA.R25: a new number and its row, once per issue of the run (reruns keep the number)."""
        nums = self.run.data["issues"]
        if sig in nums:
            self.book.created.add(nums[sig]) if not self.book.known(nums[sig]) else None
            return nums[sig]
        num = self.book.new_issue(question, raised_by)
        nums[sig] = num
        self.run.save()
        return num

    def raised(self, what):
        return f"syr chapter {self.n}, {what}"

    def inputs_of(self, st):
        cfg, ws = self.cfg, self.ws
        common = [system_prompt(), PROMPTS / "corrective.md"]
        if st == "packet":
            return [ws.project / cfg["source"]["file"], ws.project / CONFIG] + [ws.read(f["path"]) for f in cfg["issues"]["files"]]
        if st == "inputs":
            return [self.p("packet.json"), ws.read(cfg["areas"]), ws.read(cfg["tree"]), ws.read("syr/rulings.yaml")]
        if st == "triage":
            return common + [PROMPTS / "triage.md"] + [self.p(f"inputs/{f}.yaml") for f in ("passages", "earlier-issues", "rulings")]
        if st == "items":
            return common + [PROMPTS / "items.md"] + [self.p(f"inputs/{f}.yaml") for f in ("passages-content", "rows", "earlier-issues", "triage", "rulings")]
        if st == "placement":
            return common + [PROMPTS / "placement.md"] + [self.p(f"inputs/{f}.yaml") for f in
                                                          ("candidates", "passages", "rows", "earlier-issues", "areas", "product-tree", "rulings")]
        if st == "comparison":
            es = [ws.project / self.earlier["path"]] if self.earlier and not self.earlier.get("revision") else []
            return common + [PROMPTS / "comparison.md", ws.read(self.graph_rel), ws.project / CONFIG] + es
        if st in ("views", "review"):
            return [ws.read(self.graph_rel), self.p("packet.json"), self.p("calls/comparison.result.yaml"),
                    self.p("calls/corrections.yaml"), self.p("calls/triage.result.yaml"), ws.read(cfg["areas"]), ws.read(cfg["tree"])]
        return []

    def stage_outputs(self, st):
        outs = [self.p(f) for f in STAGE_FILES[st] if self.p(f).is_file()]
        if st == "placement":
            outs.append(self.ws.write(self.graph_rel))
        return outs

    # ------------------------------------------------------------ run
    def run_all(self, from_stage=None):
        if from_stage:
            if from_stage not in STAGES:
                raise Stop(f"--from {from_stage}: not a stage ({', '.join(STAGES)})")
            later = STAGES[STAGES.index(from_stage):]
            # the keymap is kept: it holds the identifiers of the keys across reruns (SYRA.R4)
            self.run.data["stages"].get("placement", {}).get("outputs", {}).pop("keymap.yaml", None)
            self.run.discard(later, lambda s: [f for f in STAGE_FILES[s] if f != "keymap.yaml"])
            for s in later:
                for c in [c for c in self.run.data["calls"] if c.split("-")[0] == s]:
                    self.run.data["calls"].pop(c)
            self.run.data["pending"] = [x for x in self.run.data["pending"] if x["stage"] not in later]
            self.run.save()
        rerun = False
        for st in STAGES:
            self.book = IssueBook(self.cfg, self.ws)
            for v in self.run.data["issues"].values():
                if not self.book.known(v):
                    self.book.created.add(v)
            if st == "comparison" and not self.earlier:
                self.stage_outcome[st] = "not run: no earlier set configured"
                continue
            ins = self.inputs_of(st)
            if st != "summary" and not rerun and self.run.done(st, ins):
                self.stage_outcome[st] = "done earlier, inputs unchanged"
                continue
            rerun = True
            if st == "summary":
                self.write_summary()
                return 0
            getattr(self, f"stage_{st}")()
            self.stage_outcome.setdefault(st, "done")
            self.run.finish(st, ins, self.stage_outputs(st))
            if self.dry and st == "inputs":
                self.dry_run()
                self.stage_outcome["triage"] = "dry run: no call issued"
                self.write_summary()
                return 0
        return 0

    # ------------------------------------------------------------ stages
    def stage_packet(self):
        pk = PK.build(self.cfg, self.ws, self.n)
        write(self.p("packet.json"), dump_json(pk))
        write(self.p("packet.md"), PK.packet_md(pk))

    def packet(self):
        return json.loads(self.p("packet.json").read_text(encoding="utf-8"))

    def stage_inputs(self):
        cfg, ws = self.cfg, self.ws
        pk = self.packet()
        areas = C.areas_data(ws.read(cfg["areas"]).read_text(encoding="utf-8")) or {}
        smap = {str(k): v.get("area") for k, v in (areas.get("sections") or {}).items()}
        area = lambda s: PK.area_of(s, smap)  # noqa: E731  (SYRA.R28)
        self.out_yaml("inputs/passages.yaml", [{"n": p["n"], "section": p["section"], "area": area(p["section"]),
                                                "tag": p["tag"], "text": p["text"]} for p in pk["passages"]])
        self.out_yaml("inputs/rows.yaml", [{"n": r["n"], "kind": r["kind"], "role": r["role"], "id": r["id"], "section": r["section"],
                                            "cites": r["cites"], "area": area(r["cites"][0]) if r["cites"] else None, "text": r["text"]}
                                           for r in pk["rows"]])
        self.out_yaml("inputs/earlier-issues.yaml", pk["issues"])
        secs = sorted({p["section"] for p in pk["passages"]}, key=lambda s: [int(x) if x.isdigit() else x for x in s.split(".")])
        self.out_yaml("inputs/areas.yaml", {"areas": [{"id": a.get("id"), "name": a.get("name"), "subject": a.get("subject", "")}
                                                      for a in areas.get("areas") or []],
                                            "sections": {s: area(s) for s in secs}})
        tree = load_yaml(ws.read(cfg["tree"])) or {}
        self.out_yaml("inputs/product-tree.yaml", [{"id": i["id"], "kind": i["kind"], "name": i.get("name")}
                                                   for i in tree.get("items") or [] if i.get("kind") in ("element", "interface")])
        rp = ws.read("syr/rulings.yaml")
        self.out_yaml("inputs/rulings.yaml", (load_yaml(rp) or {}).get("rulings", []) if rp.is_file() else [])

    def fix_input(self, stage, fails, items=None, previous=None):
        data = {"stage": stage,
                "failures": [{"check": f.check, **({"key": f.key} if f.key else {}),
                              **({"passage": f.passage} if f.passage is not None else {}),
                              **({"row": f.row} if f.row else {}), "message": f.detail} for f in fails],
                "rules": {c: C.RULES[c] for c in sorted({f.check for f in fails})}}
        if items is not None:
            data["items"] = items
        if previous is not None:
            data["previous"] = previous
        self.out_yaml(f"inputs/{stage}-fix.yaml", data)

    def rows_for(self, fails, raised):
        """SYRA.R23: a failure that concerns no item becomes a row of the issues file naming the passage or row."""
        for f in fails:
            where = f"row `{f.row}`" if f.row else (f"passage {f.passage} of chapter {self.n}" if f.passage is not None else "")
            q = f"{f.check} still fails after the corrective call" + (f" on {where}" if where else "") + f": {f.detail}"
            self.issue_number(f"row:{f.check}:{f.passage}:{f.row}:{f.detail}", q, self.raised(raised or f"check {f.check}"))

    def stage_triage(self):
        passages = self.y("inputs/passages.yaml")
        ins = ["inputs/passages.yaml", "inputs/earlier-issues.yaml", "inputs/rulings.yaml"]
        reply = self.adapter.issue(self.call("triage", "triage", "triage", "triage.md", ins, "reply-triage"))
        tri = dict(reply.get("triage") or {})
        fails = C.check_triage({"triage": tri}, passages)
        if fails:
            self.fix_input("triage", fails, previous={"triage": tri})
            fix = self.adapter.issue(self.call("triage-fix", "triage", "corrective", "corrective.md", ins + ["inputs/triage-fix.yaml"], "reply-triage"))
            tri.update(fix.get("triage") or {})
            fails = C.check_triage({"triage": tri}, passages)
            if fails:
                self.rows_for(fails, "check call.triage")
                self.stage_outcome["triage"] = f"done; {len(fails)} failures left after the corrective call, as issues-file rows"
        want = {str(p["n"]) for p in passages}
        tri = {k: v for k, v in tri.items() if k in want}
        self.out_yaml("calls/triage.result.yaml", {"triage": tri})
        self.out_yaml("inputs/triage.yaml", {"triage": tri})
        self.out_yaml("inputs/passages-content.yaml", [p for p in passages if tri.get(str(p["n"])) != "information"])

    def candidate_units(self):
        return PK.units(self.packet())

    def stage_items(self):
        units = self.candidate_units()
        tri = (self.y("inputs/triage.yaml") or {}).get("triage", {})
        ins = ["inputs/passages-content.yaml", "inputs/rows.yaml", "inputs/earlier-issues.yaml", "inputs/triage.yaml", "inputs/rulings.yaml"]
        reply = self.adapter.issue(self.call("items", "items", "items", "items.md", ins, "reply-items"))
        cands = {"items": list(reply.get("items") or []), "no_item": list(reply.get("no_item") or [])}
        fails = C.check_candidates(cands, units, tri, self.n)
        self.run.data["pending"] = [x for x in self.run.data["pending"] if x["stage"] != "items"]
        corrections = []
        if fails:
            keys = sorted({f.key for f in fails if f.key})
            self.fix_input("items", fails, items=[i for i in cands["items"] if str(i.get("key")) in keys])
            fix = self.adapter.issue(self.call("items-fix", "items", "corrective", "corrective.md", ins + ["inputs/items-fix.yaml"], "reply-items"))
            cands, corrections = self.merge_by_key(cands, fix, "items")
            fails = C.check_candidates(cands, units, tri, self.n)
            for f in fails:
                if f.key:
                    self.run.data["pending"].append({"stage": "items", "kind": "fail", "key": f.key, "check": f.check, "message": f.detail})
            self.rows_for([f for f in fails if not f.key], "check call.candidates")
            if fails:
                self.stage_outcome["items"] = f"done; {len(fails)} failures left after the corrective call"
        self.run.save()
        self.out_yaml("calls/items.result.yaml", cands)
        self.out_yaml("inputs/candidates.yaml", cands)
        self.out_yaml("calls/corrections-items.yaml", corrections)

    def merge_by_key(self, old, fix, stage):
        """SYRA.R21: the items of the corrective reply merged by key; SYRA.R22: a change of kind or type rejected."""
        by = {str(i.get("key")): i for i in old["items"]}
        order = [str(i.get("key")) for i in old["items"]]
        changes = []
        for it in fix.get("items") or []:
            k = str(it.get("key"))
            prev = by.get(k)
            if prev is not None:
                diff = {f: [prev.get(f), it.get(f)] for f in sorted(set(prev) | set(it)) if f != "key" and prev.get(f) != it.get(f)}
                guarded = [f for f in ("kind", "type") if prev.get(f) != it.get(f)]
                if guarded:
                    changes.append({"stage": stage, "key": k, "fields": {f: diff[f] for f in guarded}, "kept": False})
                    self.run.data["pending"].append({"stage": stage, "kind": "guard", "key": k,
                                                     "check": "SYRA.R22",
                                                     "message": "; ".join(f"{f} {diff[f][0]} -> {diff[f][1]}" for f in guarded)})
                    continue
                if diff:
                    changes.append({"stage": stage, "key": k, "fields": diff, "kept": True})
            else:
                order.append(k)
            by[k] = it
        merged = {**old, "items": [by[k] for k in order]}
        if "no_item" in old or "no_item" in fix:
            cited = {str(a.get("passage")) for i in fix.get("items") or [] for a in i.get("source") or []}
            keep = [x for x in old.get("no_item") or [] if str(x.get("passage")) not in cited]
            have = {str(x.get("passage")) for x in keep}
            merged["no_item"] = keep + [x for x in fix.get("no_item") or [] if str(x.get("passage")) not in have]
        for f in ("issues_applied", "dropped"):
            if f in old or f in fix:
                ks = {str(x.get("key") or x.get("iss")) for x in fix.get(f) or []}
                merged[f] = [x for x in old.get(f) or [] if str(x.get("key") or x.get("iss")) not in ks] + list(fix.get(f) or [])
        return merged, changes

    # ------------------------------------------------------------ assembly (SYRA.R24 to SYRA.R28)
    def assemble(self, place, cands, final, extra=()):
        pk = self.packet()
        units = PK.units(pk)
        version = self.cfg["source"]["version"]
        areas = C.areas_data(self.ws.read(self.cfg["areas"]).read_text(encoding="utf-8")) or {}
        smap = {str(k): v.get("area") for k, v in (areas.get("sections") or {}).items()}
        cby = {str(c.get("key")): c for c in cands.get("items") or []}
        keymap = I.load_keymap(self.p("keymap.yaml"))

        def anchor(s):
            u = units.get(int(s["passage"])) if str(s.get("passage", "")).isdigit() else None
            if u is None:
                return None
            a = {"version": version, "section": u["section"], "exact": collapse(s.get("exact", "")), "role": s.get("role") or "text"}
            for k in ("prefix", "suffix"):
                if s.get(k):
                    a[k] = s[k]
            return a

        def sec_area(a):
            ar = PK.area_of(a["section"], smap) if a else None
            return ar if ar and ar != "none" else None

        specs = []  # (key, item dict before ids)
        for pi in place.get("items") or []:
            key = str(pi.get("key"))
            anchors = []
            for ck in pi.get("from") or []:
                for s in (cby.get(str(ck)) or {}).get("source") or []:
                    anchors.append(anchor(s))
            for s in pi.get("source") or []:
                anchors.append(anchor(s) if "passage" in s else s)
            seen, src = set(), []
            for a in anchors:
                if a and (a["section"], a["exact"], a.get("role")) not in seen:
                    seen.add((a["section"], a["exact"], a.get("role")))
                    src.append(a)
            it = {k: pi[k] for k in FIELDS if k in pi and k not in ("id", "source", "status", "level")}
            for ck in pi.get("from") or []:
                for f in CARRIED:
                    if f not in it and f in (cby.get(str(ck)) or {}):
                        it[f] = cby[str(ck)][f]
                if it.get("kind") == "issue" and "iss" not in it and (cby.get(str(ck)) or {}).get("iss"):
                    it["iss"] = cby[str(ck)]["iss"]  # an issue number the candidate gave (the pilot's form)
            if isinstance(it.get("type"), str):
                it["type"] = it["type"].replace(" ", "-")
            if src:
                it["source"] = src
            if "area" not in it and sec_area(src[0] if src else None):
                it["area"] = sec_area(src[0])
            specs.append((key, it))
        for s in pk["stubs"]:  # SYRA.R24
            a = anchor({"passage": s["n"], "exact": s["text"], "role": "text"})
            it = {"kind": "issue", "text": f"Section {s['section']} is a stub: {s['text']}", "source": [a]}
            if sec_area(a):
                it["area"] = sec_area(a)
            specs.append((f"stub-{s['section']}", it))
        place_keys = [k for k, _ in specs]
        keymap = I.assign(keymap, place_keys, I.Drawer(self.run.seed, I.used_ids(self.cfg, self.ws) - set(keymap.values())))
        by_key = dict(specs)
        from_key = {}
        for k, it in specs:
            for ck in (next((pi for pi in place.get("items") or [] if str(pi.get("key")) == k), {}) or {}).get("from") or []:
                from_key.setdefault(str(ck), []).append(k)
        # script issues on items (SYRA.R22 guards, SYRA.R23 failures left)
        for x in list(self.run.data["pending"]) + list(extra):
            targets = from_key.get(x["key"], []) if x["stage"] == "items" else ([x["key"]] if x["key"] in by_key else [])
            if not targets:
                continue
            for t in targets:
                k = f"{'guard' if x['kind'] == 'guard' else 'fail'}-{x['stage']}-{x['check']}-{t}"
                if x["kind"] == "guard":
                    text = f"A corrective call of stage {x['stage']} changed {x['message']}; the item is kept as it was before the correction (SYRA.R22)."
                else:
                    text = f"{x['check']} still fails after the corrective call: {x['message']}"
                tsrc = by_key[t].get("source")
                it = {"kind": "issue", "text": text, "concerns": [t]}
                if tsrc:
                    it["source"] = [tsrc[0]]
                if by_key[t].get("area"):
                    it["area"] = by_key[t]["area"]
                it["_raised"] = "SYRA.R22" if x["kind"] == "guard" else f"check {x['check']}"
                if k not in by_key:
                    specs.append((k, it))
                    by_key[k] = it
        keymap = I.assign(keymap, [k for k, _ in specs], I.Drawer(self.run.seed, I.used_ids(self.cfg, self.ws) - set(keymap.values()), salt="+"))
        tomap = lambda t: keymap.get(str(t), t)  # noqa: E731
        items = []
        for k, it in specs:
            raised = it.pop("_raised", None)
            out = {"id": keymap[k]}
            for f in FIELDS[1:]:
                if f in it:
                    out[f] = [tomap(t) for t in it[f]] if f in LINK_FIELDS and isinstance(it[f], list) else it[f]
            if out.get("kind") == "issue":
                num = out.get("iss")
                if not num or not self.book.known(num):
                    if final:
                        what = raised or ("stub section (SYRA.R24)" if k.startswith("stub-") else "call placement")
                        out["iss"] = self.issue_number(f"item:{k}", out.get("text", ""), self.raised(what))
                    else:
                        out["iss"] = f"new-{k}"
                        self.book.created.add(out["iss"])
            out["status"], out["level"] = "draft", "system"
            items.append({f: out[f] for f in FIELDS if f in out})
        cited = set(C.cited_units([(i["id"], a) for i in items for a in i.get("source") or []], units))
        tri = (self.y("inputs/triage.yaml") or {}).get("triage", {})
        wo = {int(n) for n, c in tri.items() if c == "information"}
        wo |= {int(x["passage"]) for x in cands.get("no_item") or [] if str(x.get("passage")).isdigit()}
        dropped = {str(d.get("key")) for d in place.get("dropped") or []}
        for ck in dropped:
            for s in (cby.get(ck) or {}).get("source") or []:
                if str(s.get("passage")).isdigit():
                    wo.add(int(s["passage"]))
        without = [{"version": version, "section": units[n]["section"], "exact": units[n]["text"]}
                   for n in sorted(wo - cited) if n in units]
        if final:
            write(self.p("keymap.yaml"), dump_yaml(keymap))
        return {"chapter": self.n, "items": items, "without_item": without}

    def stage_placement(self):
        cands = self.y("inputs/candidates.yaml")
        ins = ["inputs/candidates.yaml", "inputs/passages.yaml", "inputs/rows.yaml", "inputs/earlier-issues.yaml",
               "inputs/areas.yaml", "inputs/product-tree.yaml", "inputs/rulings.yaml"]
        reply = self.adapter.issue(self.call("placement", "placement", "placement", "placement.md", ins, "reply-placement"))
        place = {k: list(reply.get(k) or []) for k in ("items", "issues_applied", "dropped")}
        self.run.data["pending"] = [x for x in self.run.data["pending"] if x["stage"] != "placement"]
        pk = self.packet()
        corrections = list(self.y("calls/corrections-items.yaml") or [])
        g = self.assemble(place, cands, final=False)
        fails = C.failures(C.graph_checks(g, PK.graph_context(self.cfg, self.ws, self.n, pk, self.book)))
        extra = []
        if fails:
            keymap = I.load_keymap(self.p("keymap.yaml"))
            g_keys = {i["id"]: k for k, i in zip([str(x.get("key")) for x in place["items"]], g["items"])}
            for f in fails:
                if f.item in g_keys:
                    f.key = g_keys[f.item]
            keys = sorted({f.key for f in fails if f.key})
            self.fix_input("placement", fails, items=[i for i in place["items"] if str(i.get("key")) in keys])
            fix = self.adapter.issue(self.call("placement-fix", "placement", "corrective", "corrective.md",
                                               ins + ["inputs/placement-fix.yaml"], "reply-placement"))
            place, ch = self.merge_by_key(place, fix, "placement")
            corrections += ch
            g = self.assemble(place, cands, final=False)
            fails = C.failures(C.graph_checks(g, PK.graph_context(self.cfg, self.ws, self.n, pk, self.book)))
            g_keys = {i["id"]: k for k, i in zip([str(x.get("key")) for x in place["items"]], g["items"])}
            for f in fails:
                if f.item in g_keys:
                    extra.append({"stage": "placement", "kind": "fail", "key": g_keys[f.item], "check": f.check, "message": f.detail})
            self.rows_for([f for f in fails if f.item not in g_keys], None)
            if fails:
                self.stage_outcome["placement"] = f"done; {len(fails)} failures left after the corrective call, as issues"
            del keymap
        self.run.data["pending"] += extra
        self.run.save()
        g = self.assemble(place, cands, final=True)
        self.out_yaml("calls/placement.result.yaml", place)
        write(self.ws.write(self.graph_rel), dump_yaml(g))
        keymap = I.load_keymap(self.p("keymap.yaml"))
        for c in corrections:
            c["id"] = keymap.get(c["key"]) if c["stage"] == "placement" else None
        self.out_yaml("calls/corrections.yaml", corrections)

    def stage_comparison(self):
        g = load_yaml(self.ws.read(self.graph_rel))
        earlier = read_earlier_set(self.cfg, self.ws, self.n)
        self.out_yaml("inputs/earlier-set.yaml", earlier)
        gi = []
        for i in g["items"]:
            if i["kind"] == "issue":
                continue
            e = {"id": i["id"], "kind": i["kind"]}
            if i.get("type"):
                e["type"] = i["type"]
            if i.get("subtype"):
                e["subtype"] = i["subtype"]
            e["text"] = i["text"]
            e["sections"] = sorted({a["section"] for a in i.get("source") or []})
            gi.append(e)
        self.out_yaml("inputs/graph-items.yaml", gi)
        ins = ["inputs/earlier-set.yaml", "inputs/graph-items.yaml"]
        reply = self.adapter.issue(self.call("comparison", "comparison", "comparison", "comparison.md", ins, "reply-comparison"))
        res = {"pairs": list(reply.get("pairs") or []), "new_only": list(reply.get("new_only") or [])}
        eids = [e["id"] for e in earlier]
        gids = {i["id"] for i in g["items"]}
        fails = C.check_comparison(res, eids, gids)
        if fails:
            self.fix_input("comparison", fails, previous=res)
            fix = self.adapter.issue(self.call("comparison-fix", "comparison", "corrective", "corrective.md",
                                               ins + ["inputs/comparison-fix.yaml"], "reply-comparison"))
            olds = {str(p.get("old")) for p in fix.get("pairs") or []}
            res["pairs"] = [p for p in res["pairs"] if str(p.get("old")) not in olds] + list(fix.get("pairs") or [])
            have = set(C.new_only_ids(res["new_only"]))
            res["new_only"] += [e for e, i in zip(fix.get("new_only") or [], C.new_only_ids(fix.get("new_only"))) if i not in have]
            fails = C.check_comparison(res, eids, gids)
            if fails:
                self.rows_for(fails, "check call.comparison")  # SYRA.R23: a row of the issues file only
                self.stage_outcome["comparison"] = f"done; {len(fails)} failures left, as issues-file rows"
        self.out_yaml("calls/comparison.result.yaml", res)

    def stage_views(self):
        ctx = V.load_context(self.ws, self.cfg, self.n, self.dir, self.run.data)
        write(self.p("views.md"), V.views_md(ctx))

    def stage_review(self):
        ctx = V.load_context(self.ws, self.cfg, self.n, self.dir, self.run.data)
        review, questions, sampled = V.review_md(ctx)
        write(self.p("review.md"), review)
        write(self.p("questions.yaml"), dump_yaml(questions))
        self.run.data["sampled_section"] = sampled
        self.run.save()

    # ------------------------------------------------------------ dry run, summary, stop
    def dry_run(self):
        """SYRA.R31: the first call's request and the sizes of the known inputs of every call; no call."""
        d = self.p("dry-run")
        tri = ["inputs/passages.yaml", "inputs/earlier-issues.yaml", "inputs/rulings.yaml"]
        write(d / "triage.request.md", message(PROMPTS / "triage.md", [self.p(i) for i in tri]))
        plan = {"triage": tri,
                "items": ["inputs/passages-content.yaml", "inputs/rows.yaml", "inputs/earlier-issues.yaml", "inputs/triage.yaml", "inputs/rulings.yaml"],
                "placement": ["inputs/candidates.yaml", "inputs/passages.yaml", "inputs/rows.yaml", "inputs/earlier-issues.yaml",
                              "inputs/areas.yaml", "inputs/product-tree.yaml", "inputs/rulings.yaml"]}
        if self.earlier:
            plan["comparison"] = ["inputs/earlier-set.yaml", "inputs/graph-items.yaml"]
        sizes = {}
        for call, ins in plan.items():
            task = PROMPTS / f"{call}.md"
            sizes[call] = {"system-chapter.md": system_prompt().stat().st_size, task.name: task.stat().st_size}
            for i in ins:
                sizes[call][Path(i).name] = self.p(i).stat().st_size if self.p(i).is_file() else None
        write(d / "sizes.json", dump_json({"unit": "bytes; null where the input is made by an earlier call", "calls": sizes}))

    def tokens(self):
        from syr.adapter import logged_sum
        return {"run sum": logged_sum([self.adapter.log]), "run bound (bounds.run.chapter)": self.cfg.bounds_run["chapter"]}

    def write_summary(self, stopped=None):
        log = self.adapter.log
        calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()] if log.is_file() else []
        L = [f"# Summary of the run of chapter {self.n}", "", f"Seed: {self.run.seed}", ""]
        if stopped:
            L += [f"Stopped: {stopped}; see `stop.md`.", ""]
        L += ["| Stage | Outcome |", "|---|---|"] + [f"| {s} | {self.stage_outcome.get(s, 'not reached')} |" for s in STAGES[:-1]]
        L += ["", "| Call | Backend | Outcome | Summed tokens | Call bound |", "|---|---|---|---|---|"]
        from syr.adapter import COUNTS  # noqa: F401
        for c in calls:
            key = "corrective" if c.get("name", "").endswith("-fix") else c.get("name")
            L.append(f"| {c.get('name')} | {c.get('backend')} | {c.get('outcome')} | {c.get('summed')} | {self.cfg.call_bound(key)} |")
        t = self.tokens()
        L += ["", f"Run: {t['run sum']} summed tokens of the run bound {self.cfg.bounds_run['chapter']}.", ""]
        placed = str(self.stage_outcome.get("placement", "")).startswith("done")  # the checks of this run's graph only
        if placed and self.ws.read(self.graph_rel).is_file() and self.p("packet.json").is_file():
            g = load_yaml(self.ws.read(self.graph_rel))
            f = C.graph_checks(g, PK.graph_context(self.cfg, self.ws, self.n, self.packet()))
            L += [f"Checks: {len(C.failures(f))} failures, {sum(1 for x in f if x.level == 'HELD')} held.", ""]
        if self.p("questions.yaml").is_file():
            qs = (load_yaml(self.p("questions.yaml")) or {}).get("questions", [])
            L += [f"Doubts and new issues: {max(len(qs) - 1, 0)} questions.", "", f"Review page: `{self.rel / 'review.md'}`", ""]
        write(self.p("summary.md"), "\n".join(L))

    def stop(self, e):
        resume = f"uv run --project {PKG.parent} syr chapter {self.n} --project {self.ws.project}" + (f" --out {self.ws.out}" if self.ws.out else "")
        stop_report(self.dir, str(e), e.evidence, self.tokens(), resume)
        self.write_summary(stopped=str(e))


def run_chapter(ws, cfg, chapter, backends, dry_run=False, from_stage=None):
    r = ChapterRun(ws, cfg, chapter, backends, dry_run)
    try:
        return r.run_all(from_stage)
    except Stop as e:
        r.stop(e)
        raise
