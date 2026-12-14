"""spec: the `spec.yaml` of one developed PL module, with its trace file, generated from fields and parameters of the model
only, never from the text of a requirement (ADA.R63, ADA.R64; AD 2 module specification; MF-46).

Provenance: the trial's `spec_gen.py` (WI-025 I3a), ported in structure (identifiers `m` + six hex digits, the trace
file's `ids` and `fields`, the section order of the PLM form). Rewritten: the trial read port widths, the protocol, the
EARS form, the cycle bound and the oracle from the text of requirements (MF-46); here they are fields: `signals`,
`protocol` on the interface, `ears` and `cycle_bound` and `title` on the requirement, `oracle` on the type element.
Added: a module with instance elements is generated from its type element, its interfaces, port signals and clocks from the
ends of its instance elements (checked equal by the check `spec-marks`), the base address and the parameter values of
each instance rendered as parameters naming the instance, each requirement of an instance carrying its instance in `note`;
a requirement of `basis: placed`, or one that reaches no system item and is held by an open issue, is left out and listed
in the trace file as a candidate; the range of a parameter is rendered.
"""
import hashlib
import os
import re
from pathlib import Path

import yaml

from archdef.checks import rules as A

STOP = {"of", "the", "a", "an", "per", "by", "to", "for", "in", "at"}
TYPE = {"design-constraint": "design constraint"}


def mid(x):
    return "m" + hashlib.sha1(x.encode()).hexdigest()[:6]


def uniq(xs):
    return list(dict.fromkeys(x for x in xs if x is not None))


def pname(p, taken, suffix=""):
    t = p.get("text") or p["id"]
    if isinstance(p.get("clock"), dict):
        base = p["clock"]["name"] + ("_PERIOD" if (p.get("unit") or "").endswith("s") else "_FREQ")
    elif re.match(r"^\s*[A-Za-z][\w]*\s*:", t):
        base = t.split(":", 1)[0].strip()
    else:
        words = [w for w in re.findall(r"[A-Za-z0-9_]+", t) if w.lower() not in STOP]
        base = "_".join(words[:4])
    base = re.sub(r"[^A-Z0-9_]", "_", (base + (f"_{suffix}" if suffix else "")).upper()).strip("_") or "P"
    if not base[0].isalpha():
        base = "P_" + base
    n, out = 1, base
    while out in taken:
        n += 1
        out = f"{base}_{n}"
    taken.add(out)
    return out


class Gen:
    def __init__(self, key, items, tree, regs=None, testplan=None):
        self.items = items
        self.by = {i["id"]: i for i in items}
        self.tree = A.tree_items(tree)
        self.tby = {i["id"]: i for i in self.tree}
        el = [i for i in self.tree if i.get("kind") == "element" and i.get("key") == key and not i.get("instance-of")]
        if not el:
            raise ValueError(f"no PL module with key {key} in the product tree")
        self.e, self.key, self.regs = el[0], key, Path(regs) if regs else None
        self.insts = sorted((i for i in self.tree if i.get("instance-of") == self.e["id"]), key=lambda i: i["id"])
        self.testplan = testplan or f"tests/{key}_testplan.md"
        self.ids, self.fields, self.info, self.candidates = {}, {}, [], []
        self.open_issue_targets = {t for i in items if i.get("kind") == "issue" and not i.get("answer")
                                   and i.get("status") not in ("rejected", "superseded") for t in i.get("concerns") or []}

    def m(self, x):
        i = mid(x)
        if self.ids.get(i, x) != x:
            raise ValueError(f"spec identifier collision {i}: {x} and {self.ids[i]}")
        self.ids[i] = x
        return i

    def scope(self):
        return [self.e["id"]] + [x["id"] for x in self.insts]

    def reaches_system(self, rid, seen=()):
        r = self.by.get(rid) or {}
        if A.level(r) == "system":
            return True
        return any(self.reaches_system(t, seen + (rid,)) for t in r.get("derives-from") or [] if t not in seen and t in self.by)

    def candidate(self, r):
        """A requirement left out of the spec.yaml until the PLM schema holds a candidate mark: basis placed, or reaching no
        system item and held by an open issue (ADA.R64)."""
        if r.get("basis") == "placed":
            return "basis placed"
        if r["id"] in self.open_issue_targets and not self.reaches_system(r["id"]):
            return "reaches no system item and is held by an open issue"
        return None

    def reqs_on(self, eid):
        return [r for r in self.items if r.get("kind") == "requirement"
                and (eid in (r.get("allocated-to") or []) or r.get("element") == eid)]

    def verification(self, r):
        v = (r.get("verification") or {}).get("method")
        if v:
            return v
        d = "inspection" if r.get("type") == "design-constraint" else "test"
        self.info.append(f"{r['id']}: verification method not in the model; generator default '{d}' by type")
        return d

    def derives(self, r, grounds):
        df = [self.m(t) for t in r.get("derives-from") or [] if t in self.by or t in self.tby]
        if not df:
            self.info.append(f"{r['id']}: no derives-from in the model; the module's grounds used")
            df = grounds
        return df

    def instance_of(self, rid):
        """The instance element a requirement is allocated to, or None (a requirement of the type element)."""
        r = self.by[rid]
        return next((x for x in self.insts if x["id"] in (r.get("allocated-to") or [])), None)

    def run(self):
        e, eid = self.e, self.e["id"]
        sc = self.scope()
        spec = {"format": "spec/1"}
        alloc = [d["id"] for d in self.items if d.get("kind") == "decision" and d.get("subtype") == "allocation"
                 and (eid in (d.get("governs") or []) or d.get("element") == eid)]
        if not alloc:
            alloc = [r["id"] for r in self.reqs_on(eid)
                     if any(A.level(self.by.get(t) or {}) != A.level(e) for t in r.get("derives-from") or [])][:1]
        grounds = [self.m(x) for x in alloc]
        spec["identity"] = {"name": self.key, "title": e.get("name", self.key), "version": 1, "level": "pl-module",
                            "derives-from": grounds}
        self.fields["/identity"] = [eid] + alloc

        ends = [x for x in (self.insts or [e])]
        ifs = [i for i in self.tree if i.get("kind") == "interface" and set(sc) & set(i.get("ends") or [])]
        hsi_ifs = [i for i in ifs if isinstance(i.get("hsi"), dict)]
        port_ifs, seen_names = [], set()
        for i in ifs:
            if isinstance(i.get("hsi"), dict) and not (i.get("signals") or {}):
                continue
            if i.get("name") in seen_names:   # the instances' ends are equal (spec-marks): one entry per interface name
                continue
            seen_names.add(i.get("name"))
            port_ifs.append(i)
        reqs = []
        for t in sc + [i["id"] for i in ifs]:
            reqs += [r for r in self.reqs_on(t) if r not in reqs]
        used, port_req_ids = set(), set()

        spec_if = []
        for i in port_ifs:
            end = next((x for x in i.get("ends") or [] if x in sc), None)
            sigs = (i.get("signals") or {}).get(end) or []
            if not sigs:
                self.info.append(f"interface {i['id']} ({i.get('name')}): no port signals on its end at the module; left out of interfaces")
                continue
            pr = next((r for r in self.reqs_on(i["id"]) if r.get("type") == "interface"), None)
            sig = []
            for s in sigs:
                p = self.by.get(s["width"])
                w = _num((p or {}).get("value"))
                if w is None:
                    self.info.append(f"interface {i['id']}: width parameter {s['width']} of signal {s['name']} is no number; signal left out")
                    continue
                row = {"name": s["name"], "width": w, "dir": s["direction"]}
                if s.get("format"):
                    row["format"] = s["format"]
                sig.append(row)
                used.add(s["width"])
            dirs = {s["dir"] for s in sig}
            src = pr or {"id": i["id"], "text": i.get("name"), "type": "interface"}
            spec_if_entry = {"id": self.m(src["id"]), "kind": "requirement", "type": "interface", "text": src["text"],
                             "name": re.sub(r"\W+", "_", str(i.get("name"))).strip("_").lower(),
                             "protocol": i.get("protocol") or "unspecified",
                             "direction": next(iter(dirs)) if len(dirs) == 1 else "out", "signals": sig,
                             "derives-from": self.derives(pr, grounds) if pr else grounds,
                             "verification": self.verification(pr) if pr else "inspection"}
            self.fields[f"/interfaces/{len(spec_if)}"] = uniq(([pr["id"]] if pr else []) + [i["id"]] + [s["width"] for s in sigs])
            spec_if.append(spec_if_entry)
            if pr:
                port_req_ids.add(pr["id"])
                used |= set(pr.get("uses") or [])

        spec_req, spec_ctl = [], []
        for r in reqs:
            if r["id"] in port_req_ids:
                continue
            why = self.candidate(r)
            if why:
                self.candidates.append({"id": r["id"], "why": why})
                continue
            used |= set(r.get("uses") or [])
            inst = self.instance_of(r["id"])
            base = {"id": self.m(r["id"]), "kind": "requirement", "type": TYPE.get(r.get("type"), r.get("type") or "functional")}
            note = {"note": f"instance {inst.get('key') or inst.get('name')}"} if inst else {}
            if r.get("ears"):
                row = dict(base, title=r.get("title") or r["id"], ears=dict(r["ears"]), text=r["text"],
                           cycle_bound={"value": _num((self.by.get(r.get("cycle_bound")) or {}).get("value"))}
                           if r.get("cycle_bound") else {"value": 1},
                           **{"derives-from": self.derives(r, grounds)}, verification=self.verification(r), **note)
                if not r.get("cycle_bound"):
                    self.info.append(f"{r['id']}: no cycle_bound field; 1 used")
                if r.get("uses"):
                    row["uses"] = [self.m(x) for x in r["uses"] if x in self.by]
                self.fields[f"/control/{len(spec_ctl)}"] = [r["id"]] + ([r["cycle_bound"]] if r.get("cycle_bound") else [])
                spec_ctl.append(row)
                continue
            cls = "budget" if r.get("uses") and r.get("type") in ("performance", "design-constraint") else "function"
            row = dict(base, **{"class": cls}, text=r["text"], **{"derives-from": self.derives(r, grounds)},
                       verification=self.verification(r), **note)
            if r.get("uses"):
                row["uses"] = [self.m(x) for x in r["uses"] if x in self.by]
            self.fields[f"/requirements/{len(spec_req)}"] = [r["id"]]
            spec_req.append(row)

        clocks, resets, clock_params = [], [], []
        for holder in [e] + self.insts:
            for u in holder.get("clocks") or []:
                p = self.by.get(u.get("domain")) or self.tby.get(u.get("domain"))
                if not p or not isinstance(p.get("clock"), dict):
                    self.info.append(f"clock domain {u.get('domain')}: no clock item; left out")
                    continue
                if p["clock"]["name"] in [c["name"] for c in clocks]:
                    continue
                clock_params.append(p["id"])
                self.fields[f"/clocks/{len(clocks)}"] = [p["id"], holder["id"]]
                clocks.append({"name": p["clock"]["name"], "period_from": self.m(p["id"])})
                if u.get("reset"):
                    owner, _, name = u["reset"].rpartition(".")
                    decl = next((x for x in self.tree if owner in (x.get("id"), x.get("key"))), {})
                    rd = next((r for r in decl.get("resets") or [] if r.get("name") == name), None)
                    if rd and name not in [x["name"] for x in resets]:
                        self.fields[f"/resets/{len(resets)}"] = [decl["id"], holder["id"]]
                        resets.append({"name": name, "active": rd.get("active", "high"), "synchronous": bool(rd.get("synchronous", True))})

        budget_params = [p["id"] for p in self.items if p.get("kind") == "parameter"
                         and any(a.get("element") in sc for a in (p.get("budget") or {}).get("allocations") or [])]
        inst_params = {pid: x for x in self.insts for pid in x.get("parameters") or []}
        oracle_err = (e.get("oracle") or {}).get("error_bound")
        pids = uniq([x for x in list(used) + clock_params + budget_params + list(inst_params) + ([oracle_err] if oracle_err else [])
                     if (self.by.get(x) or {}).get("kind") == "parameter"])
        pids.sort(key=lambda x: (x not in clock_params, self.by[x].get("text") or ""))
        taken, params = set(), []
        for n, x in enumerate(pids):
            p = self.by[x]
            row = {"id": self.m(x), "kind": "parameter",
                   "name": pname(p, taken, (inst_params[x].get("key") or "") if x in inst_params else ""),
                   "value": _val(p.get("value")), "unit": p.get("unit") or ""}
            if p.get("range"):
                row["range"] = dict(p["range"])
            params.append(row)
            self.fields[f"/parameters/{n}"] = [x] + ([inst_params[x]["id"]] if x in inst_params else [])
        for x in self.insts:
            if x.get("base-address") not in (None, ""):
                n = len(params)
                params.append({"id": self.m(f"{x['id']}#base"), "kind": "parameter",
                               "name": pname({"id": x["id"], "text": "BASE ADDR"}, taken, x.get("key") or x["id"]),
                               "value": x["base-address"], "unit": ""})
                self.fields[f"/parameters/{n}"] = [x["id"]]

        refs = {t for r in reqs for k in ("derives-from", "assumptions") for t in r.get(k) or []}
        refs |= {t for d in alloc for t in (self.by[d].get("assumptions") or [])}
        ctx = [c for c in self.items if (c.get("kind") == "context" or (c.get("kind") == "issue" and c.get("subtype") == "assumption"))
               and c["id"] in refs]
        spec_ctx = []
        for n, c in enumerate(ctx):
            spec_ctx.append({"id": self.m(c["id"]), "kind": "context",
                             "subtype": "assumption" if c.get("subtype") == "assumption" else "other", "text": c["text"]})
            self.fields[f"/context/{n}"] = [c["id"]]

        regs_f = uniq(r.split("#", 1)[0] for h in hsi_ifs for r in (h["hsi"].get("registers") or []))
        reg_file = regs_f[0] if regs_f else ""
        if regs_f:
            self.fields["/registers"] = [h["id"] for h in hsi_ifs]
        else:
            self.info.append("registers: no HSI register reference on the module's interfaces")

        orc = e.get("oracle")
        oracle = None
        if orc:
            oracle = {"reference": {"file": orc["reference"]}, "bitexact": {"file": orc["reference"], "entry": orc["entry"]},
                      "error_bound": self.m(orc["error_bound"])}
            self.fields["/oracle"] = [eid, orc["error_bound"]]
        else:
            self.info.append("oracle: the type element holds no `oracle` field")

        spec.update({"context": spec_ctx, "parameters": params, "clocks": clocks, "resets": resets, "interfaces": spec_if,
                     "registers": {"file": reg_file}})
        if oracle:
            spec["oracle"] = oracle
        spec.update({"requirements": spec_req, "control": spec_ctl, "testplan": {"file": self.testplan}})
        self.fields["/testplan"] = [eid]
        self.info.append(f"testplan: by reference, {self.testplan} (no model item names a test plan)")
        if self.insts:
            self.info.append("instances: the spec.yaml carries no instances section (the PLM schema has none); interfaces, port signals "
                             "and clocks are rendered from the ends of the instance elements")
        for c in self.candidates:
            self.info.append(f"candidate {c['id']}: left out of the spec.yaml ({c['why']})")
        return spec

    def trace(self):
        return {"ids": dict(sorted(self.ids.items())), "fields": self.fields, "candidates": self.candidates,
                "information": self.info}


def _num(v):
    if isinstance(v, dict) and len(v) == 1:
        v = next(iter(v.values()))
    try:
        return int(str(v))
    except (TypeError, ValueError):
        return None


def _val(v):
    if isinstance(v, dict) and len(v) == 1 and next(iter(v)) in ("v", "all"):
        v = next(iter(v.values()))
    n = _num(v)
    return n if n is not None else v


def dump(obj):
    return yaml.safe_dump(obj, sort_keys=False, allow_unicode=True, width=120)


def generate(key, items, tree, regs, writer, folder, testplan=None):
    """Write `<folder>/spec.yaml` and `<folder>/spec.trace.yaml` through the writer. -> (spec, trace)."""
    gen = Gen(key, items, tree, regs, testplan)
    spec = gen.run()
    head = f"# spec.yaml of the PL module {key}, generated by archdef from the model. Draft, not approved; do not edit: regenerate.\n"
    writer.write(f"{folder}/spec.yaml", head + dump(spec))
    tr = gen.trace()
    writer.write(f"{folder}/spec.trace.yaml", f"# Trace of {key}/spec.yaml to the model items (rule spec-trace); generated by archdef.\n" + dump(tr))
    return spec, tr
