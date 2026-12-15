"""The `spec.yaml` of one developed PL module and its trace file (ADA.R63, ADA.R64), from the fields and parameters of
the model only, never from the text of a requirement.

Mapping (model -> spec.yaml):
  identity      the type element (key, name); derives-from the decisions that govern it
  context       the context items and assumption issues the module's requirements derive from, and the assumptions of
                the decisions that govern the module
  parameters    every parameter of the module and of its instances, with its `range`: those its rendered requirements
                use, the widths of its port signals, the error bound of its oracle, its clock domains, the budgets
                allocated to it, the parameters that name one of its instance elements (`instance`, named after the
                instance); the base address of each instance element, as a parameter of that instance
  clocks        the `clocks` of the type element: the clock name and the parameter its period comes from
  resets        the resets its clocks take, from their declaration
  interfaces    one per port at an end of the module (for a module with instance elements, the ends of its instance
                elements: one entry per port name, rendered from the first instance, the others checked equal by
                "Specification marks"); signals with the width of their width parameter
  registers     the register list of the type element (`register_list`), by reference
  oracle        the field `oracle`: reference, entry point, error bound
  requirements  the requirements the PL level derived or took up on the module or its instance elements, those that
                bear on one instance rendered naming it; left out, and listed in the trace file under `left_out`: a
                requirement of `basis: placed`, one that reaches no system item through derives-from and is held by an
                open issue
  control       the rendered requirements with the field `ears` (pattern and condition), their `title` and their
                `cycle_bound` (a parameter of cycles) from fields; the text is rendered whole and never parsed
  testplan      by reference, the field `testplan` of the type element

A value that no field holds is not made up (no verification method by type, no protocol, direction or testplan by
default): it is left out and listed under `information`, and `spec-schema` fails where the PLM schema requires it.

The `PLM` schema lacks an instances section; while it does, a module with instance elements is rendered as above and
the trace file says so (`information`); when the schema holds `instances`, the section is written: one entry per
instance element with its name, role, base address and parameters.

Trace file: `module` (the type element), `ids` (spec identifier -> model item), `fields` (JSON pointer of a top-level
field or list element -> the items it is generated from), `left_out`, `held` (the module's items an open issue holds,
placed pieces among them), `information`.

Provenance: `trial/spec_gen.py` (`Gen`: mapping, identifiers `m` + 6 hex digits of a hash, the trace file), changed:
port signals, widths and the oracle from fields (the trial read them from the text of requirements: MF-46); the
instances (P-6 d); the parameter range; the held and placed requirements left out (P-5); allocation by `allocated-to`.
"""
import hashlib
import re

from archdef.common import uniq

TYPE = {"design-constraint": "design constraint"}
STOP = {"of", "the", "a", "an", "per", "by", "to", "for", "in", "at", "on"}


def mid(x):
    return "m" + hashlib.sha1(str(x).encode()).hexdigest()[:6]


def pname(text, taken, prefix=""):
    words = [w for w in re.findall(r"[A-Za-z0-9_]+", str(text)) if w.lower() not in STOP]
    base = re.sub(r"[^A-Z0-9_]", "_", (prefix + "_".join(words[:4])).upper()).strip("_") or "P"
    if not base[0].isalpha():
        base = "P_" + base
    n, out = 1, base
    while out in taken:
        n += 1
        out = f"{base}_{n}"
    taken.add(out)
    return out


def single(v):
    if isinstance(v, dict) and len(v) == 1:
        v = next(iter(v.values()))
    try:
        return int(str(v))
    except (TypeError, ValueError):
        return v


class SpecGen:
    def __init__(self, m, key, plm_schema=None):
        self.m, self.t = m, m.tree
        e = self.t.by_key.get(key)
        if e is None or not self.t.is_pl_module(e):
            raise ValueError(f"no developed PL module with key {key}")
        self.e, self.key = e, key
        self.insts = sorted(self.t.instances_of(e["id"]), key=lambda x: x["id"])
        self.scope = {e["id"]} | {i["id"] for i in self.insts}
        self.with_instances = bool(plm_schema and "instances" in (plm_schema.get("properties") or {}))
        self.ids, self.fields, self.info, self.left_out, self.held = {}, {}, [], [], []
        self.open_on = {}
        for i in m.open_issues():
            for x in i.get("concerns") or []:
                self.open_on.setdefault(x, []).append(i.get("id"))

    def m_(self, x):
        i = mid(x)
        if self.ids.get(i, x) != x:
            raise ValueError(f"spec identifier collision {i}: {x} and {self.ids[i]}")
        self.ids[i] = x
        return i

    def ms(self, xs):
        return [self.m_(x) for x in xs if x in self.m.by or x in self.t.by]

    def interfaces(self):
        return [i for i in self.t.interfaces() if self.scope & set(i.get("ends") or [])]

    def instance_key(self, r):
        inst = r.get("instance")
        if not inst:
            on = [x for x in r.get("allocated-to") or [] if x in self.scope]
            inst = on[0] if len(on) == 1 and on[0] != self.e["id"] else None
        return (self.t.by.get(inst) or {}).get("key") or inst

    def requirements(self):
        ifs = {i["id"] for i in self.interfaces()}
        out = []
        for r in self.m.items:
            if r.get("kind") != "requirement" or (r.get("level") or "system") != "pl":
                continue
            tg = set(r.get("allocated-to") or [])
            if not (tg & self.scope or tg & ifs):
                continue
            if r.get("basis") == "placed":
                self.left_out.append({"id": r["id"], "reason": "basis placed: no derives-from to an upstream item"})
                continue
            if r["id"] in self.open_on and not self.m.reaches_system(r["id"]):
                self.left_out.append({"id": r["id"], "reason": f"reaches no system item and is held by {self.open_on[r['id']]}"})
                continue
            out.append(r)
        return out

    def verification(self, r):
        v = (r.get("verification") or {}).get("method")
        if not v:
            self.info.append(f"{r['id']}: no verification method in the model; left out")
        return v

    def grounds(self):
        gov = [d["id"] for d in self.m.items if d.get("kind") == "decision" and self.e["id"] in (d.get("governs") or [])]
        return gov

    def run(self):
        e, m, t = self.e, self.m, self.t
        spec = {"format": "spec/1"}
        gov = self.grounds()
        spec["identity"] = {"name": self.key, "title": e.get("name", self.key), "version": 1, "level": "pl-module",
                            "derives-from": self.ms(gov)}
        self.fields["/identity"] = [e["id"]] + gov
        reqs = self.requirements()
        used = []

        # interfaces: one per port at an end of the module (the first instance where it has instances)
        ends = [e["id"]] if not self.insts else [x["id"] for x in self.insts]
        ports, iface_reqs = {}, set()
        for i in self.interfaces():
            for end in ends:
                p = (i.get("ports") or {}).get(end)
                if not p:
                    continue
                ports.setdefault(p.get("name"), []).append((i, end, p))
        spec_if = []
        for name in sorted(ports):
            i, end, p = ports[name][0]
            all_ifs = uniq(x[0]["id"] for x in ports[name])
            ireq = [r for r in reqs if set(all_ifs) & set(r.get("allocated-to") or [])]
            iface_reqs |= {r["id"] for r in ireq}
            sig = []
            for s in p.get("signals") or []:
                row = {"name": s.get("name"), "dir": s.get("direction")}
                w = m.by.get(s.get("width")) if s.get("width") else None
                if w is not None:
                    row["width"] = single(w.get("value"))
                    used.append(w["id"])
                else:
                    self.info.append(f"interface {i['id']} port {name} signal {s.get('name')}: no width parameter")
                if s.get("format"):
                    row["format"] = s["format"]
                sig.append(row)
            src = ireq[0] if ireq else None
            entry = {"id": self.m_(f"{i['id']}/{end}"), "kind": "requirement", "type": "interface",
                     "text": src["text"] if src else f"The port {name} of {self.key} is an end of {i.get('name', i['id'])}.",
                     "name": name, "protocol": p.get("protocol"), "direction": p.get("direction"), "signals": sig,
                     "derives-from": self.ms(src.get("derives-from") or []) if src else self.ms(gov),
                     "verification": self.verification(src) if src else p.get("verification")}
            for k in ("protocol", "direction", "verification"):
                if entry[k] is None:
                    entry.pop(k)
                    self.info.append(f"interface {i['id']} port {name}: no {k} in the model; left out")
            self.fields[f"/interfaces/{len(spec_if)}"] = uniq([x for x in all_ifs] + [x[1] for x in ports[name]]
                                                             + ([src["id"]] if src else []))
            spec_if.append(entry)

        # requirements and control
        spec_req, spec_ctl = [], []
        for r in reqs:
            if r["id"] in iface_reqs:
                continue
            used += list(r.get("uses") or [])
            inst = self.instance_key(r)
            text = f"For the instance {inst}: {r['text']}" if inst else r["text"]
            base = {"id": self.m_(r["id"]), "kind": "requirement", "type": TYPE.get(r.get("type"), r.get("type") or "functional")}
            ears = r.get("ears") if isinstance(r.get("ears"), dict) else None
            pat = bool(ears)
            row = dict(base)
            if pat:
                if not r.get("title"):
                    self.info.append(f"{r['id']}: control row without the field `title`; left out")
                row.update({k: v for k, v in (("title", r.get("title")),) if v})
                row.update(ears={"pattern": ears.get("pattern"), "condition": ears.get("condition")},
                           text=text, cycle_bound=self.bound(r))
            else:
                row.update({"class": "budget" if r.get("budget") or (r.get("uses") and r.get("type") == "performance") else "function"},
                           text=text)
            row["derives-from"] = self.ms(r.get("derives-from") or [])
            if r.get("uses"):
                row["uses"] = self.ms(r["uses"])
            v = self.verification(r)
            if v:
                row["verification"] = v
            if pat:
                self.fields[f"/control/{len(spec_ctl)}"] = [r["id"]]
                spec_ctl.append(row)
            else:
                self.fields[f"/requirements/{len(spec_req)}"] = [r["id"]]
                spec_req.append(row)

        # clocks and resets: of the type element, or, for a module with instance elements, of the first instance
        # element (the others checked equal by "Specification marks"; ADA.R63)
        clocks, resets, clock_params = [], [], []
        clock_src = self.insts[0] if self.insts else e
        if self.insts and not clock_src.get("clocks"):
            self.info.append(f"clocks: the instance element {clock_src['id']} holds no field `clocks`")
        for u in clock_src.get("clocks") or []:
            p = m.by.get(u.get("domain"))
            if not p or not isinstance(p.get("clock"), dict):
                self.info.append(f"clock domain {u.get('domain')}: no parameter with `clock`; left out")
                continue
            clock_params.append(p["id"])
            self.fields[f"/clocks/{len(clocks)}"] = [p["id"], clock_src["id"]]
            clocks.append({"name": p["clock"]["name"], "period_from": self.m_(p["id"])})
            if u.get("reset"):
                owner, _, name = u["reset"].rpartition(".")
                decl = t.get(owner) or {}
                rd = next((r for r in decl.get("resets") or [] if r.get("name") == name), None)
                if rd and name not in [x["name"] for x in resets]:
                    self.fields[f"/resets/{len(resets)}"] = [decl["id"], clock_src["id"]]
                    resets.append({"name": name, "active": rd.get("active", "high"),
                                   "synchronous": bool(rd.get("synchronous", True))})

        # oracle
        oracle = None
        o = e.get("oracle")
        if isinstance(o, dict) and o.get("error_bound") in m.by:
            oracle = {"reference": {"file": o["reference"]}, "bitexact": {"file": o["reference"], "entry": o["entry"]},
                      "error_bound": self.m_(o["error_bound"])}
            used.append(o["error_bound"])
            self.fields["/oracle"] = [e["id"]] + list(o.get("derives-from") or [])
        else:
            self.info.append("oracle: the module holds no field `oracle` with its error bound")

        # parameters
        budget = [p["id"] for p in m.items if p.get("kind") == "parameter" and
                  any(a.get("element") in self.scope for a in (p.get("budget") or {}).get("allocations") or [])]
        inst_params = [p["id"] for p in m.items if p.get("kind") == "parameter" and p.get("instance") in self.scope]
        pids = uniq([x for x in clock_params + used + budget + inst_params if (m.by.get(x) or {}).get("kind") == "parameter"])
        pids.sort(key=lambda x: (x not in clock_params, bool(m.by[x].get("instance")), str(m.by[x].get("text"))))
        taken, params = set(), []
        for x in pids:
            p = m.by[x]
            ik = (t.by.get(p.get("instance")) or {}).get("key")
            row = {"id": self.m_(x), "kind": "parameter",
                   "name": pname(p.get("text") or x, taken, prefix=f"{ik}_" if ik else ""),
                   "value": single(p.get("value")), "unit": p.get("unit") or ""}
            if p.get("range"):
                row["range"] = dict(p["range"])
            self.fields[f"/parameters/{len(params)}"] = [x]
            params.append(row)
        if not self.with_instances:
            for inst in self.insts:
                if inst.get("base_address") is None:
                    continue
                params.append({"id": self.m_(f"{inst['id']}/base_address"), "kind": "parameter",
                               "name": pname("base address", taken, prefix=f"{inst.get('key') or inst['id']}_"),
                               "value": inst["base_address"], "unit": "address"})
                self.fields[f"/parameters/{len(params) - 1}"] = [inst["id"]]

        # context
        refs = {x for r in reqs for x in r.get("derives-from") or []}
        refs |= {x for d in gov for x in (m.by[d].get("assumptions") or [])}
        ctx = [c for c in m.items if c["id"] in refs and (c.get("kind") == "context" or
                                                           (c.get("kind") == "issue" and c.get("subtype") == "assumption"))]
        spec_ctx = []
        for n, c in enumerate(ctx):
            spec_ctx.append({"id": self.m_(c["id"]), "kind": "context",
                             "subtype": "assumption" if c.get("subtype") == "assumption" else "other", "text": c["text"]})
            self.fields[f"/context/{n}"] = [c["id"]]

        # registers
        spec["context"] = spec_ctx
        spec["parameters"] = params
        spec["clocks"] = clocks
        spec["resets"] = resets
        spec["interfaces"] = spec_if
        spec["registers"] = {"file": e.get("register_list") or ""}
        self.fields["/registers"] = [e["id"]] + [i["id"] for i in self.interfaces() if isinstance(i.get("hsi"), dict)]
        if oracle:
            spec["oracle"] = oracle
        spec["requirements"] = spec_req
        spec["control"] = spec_ctl
        if self.with_instances and self.insts:
            spec["instances"] = [{"name": i.get("key") or i["id"], "role": i.get("role", ""),
                                  "base_address": i.get("base_address"),
                                  "parameters": [self.m_(p) for p in inst_params if m.by[p].get("instance") == i["id"]]}
                                 for i in self.insts]
            self.fields["/instances"] = [i["id"] for i in self.insts]
        elif self.insts:
            self.info.append("instances: the PLM schema holds no instances section; the instances rendered in the "
                             "parameters, the requirements and the interfaces")
        if e.get("testplan"):
            spec["testplan"] = {"file": e["testplan"]}
            self.fields["/testplan"] = [e["id"]]
        else:
            self.info.append("testplan: the module holds no field `testplan`; left out")
        # held items of the module, placed pieces among them
        mine = {r["id"] for r in m.items if set(r.get("allocated-to") or []) & self.scope} | self.scope
        for x in sorted(mine):
            if x in self.open_on:
                self.held.append({"id": x, "by": self.open_on[x]})
        return spec

    def bound(self, r):
        """The cycle bound of a control row: the parameter its field `cycle_bound` names, else none."""
        p = self.m.by.get(r.get("cycle_bound")) if r.get("cycle_bound") else None
        if p is None:
            return None
        return {"value": single(p.get("value"))}

    def trace(self):
        return {"module": self.e["id"], "ids": dict(sorted(self.ids.items())), "fields": self.fields,
                "left_out": self.left_out, "held": self.held, "information": self.info}


def generate(m, key, plm_schema=None):
    """-> (spec, trace) of the module with key `key`."""
    g = SpecGen(m, key, plm_schema)
    spec = g.run()
    return spec, g.trace()


def modules(m, cfg=None):
    """The keys of the developed PL modules of the thread (type elements and modules without instances): the developed
    PL modules of the model that the configuration `thread` names (ADA.R9; AD §11 "the `spec.yaml` of each developed
    module of the thread"; specification §1, other threads not in scope). Without a configuration, or with one that
    names no module, every developed PL module of the model, as the `derive` stage reads them (CA-10: the product tree
    holds the modules of other threads, whose files the write guard refuses, ADA.R4)."""
    keys = sorted(e["key"] for e in m.tree.elements() if m.tree.is_pl_module(e))
    inside = {x.get("key") for x in ((cfg or {}).get("thread") or {}).get("modules") or []}
    return [k for k in keys if k in inside] if inside else keys
