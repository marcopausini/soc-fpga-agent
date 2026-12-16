"""Data of the views other than the gate view (specification §3, EXP.R27 to EXP.R44): what the page script needs and
cannot read from the items alone. The page draws each view from the items and from these.

- Trace view (EXP.R32 to EXP.R35): the fields of the module specifications that each item is traced to; the
  orphan and childless marks.
- Context and allocation (EXP.R36 to EXP.R39): the directions of the thread, each the elements and interfaces its
  scenarios run through; the requirements no element carries.
- Interfaces (EXP.R40 to EXP.R42): the category of each interface; whether the model holds its direction.
- Scenarios (EXP.R43, EXP.R44): the operational scenarios, their instance sets and scenarios of functions, each
  step resolved to what it calls, the element and item it names, the interface it crosses, the requirements it
  realizes.
"""
from collections import defaultdict

from explorer.model import as_list

PASSAGE_ROLES_NOT_SOURCE = ("placed",)


def is_operational(it):
    return it.get("kind") == "context" and str(it.get("subtype") or "").replace("_", "-") == "operational-scenario"


def source_passages(m, it):
    """The anchors of an item to a passage of the source (an anchor to the existing design is none)."""
    out = []
    for a in as_list(it.get("source")):
        if not isinstance(a, dict) or a.get("role") in PASSAGE_ROLES_NOT_SOURCE or a.get("ref"):
            continue
        if a.get("section") is None and not a.get("passage"):
            continue
        pid = a.get("passage")
        if not pid:
            q = " ".join(str(a.get("exact") or "").split())
            for p in m.passages.values():
                if str(p.get("section")) == str(a.get("section")) and q and q[:60] in " ".join(str(p.get("text")).split()):
                    pid = p["id"]
                    break
        out.append({"section": a.get("section"), "quote": a.get("exact") or a.get("quote"), "passage": pid,
                    "version": a.get("version")})
    return out


def spec_fields(inputs, reader, m):
    """item -> [{spec, field}] from the trace files of the module specifications; the specs listed."""
    out = defaultdict(list)
    specs = []
    for s in inputs.specs:
        doc = reader.yaml(s["spec"], "spec")
        name = (doc.get("module") or doc.get("name") or s["spec"].parent.name) if isinstance(doc, dict) else s["spec"].parent.name
        specs.append({"name": str(name), "file": str(s["spec"])})
        if s["trace"]:
            tr = reader.yaml(s["trace"], "spec trace")
            for ptr, ids in (tr.get("fields") or {}).items():
                for i in as_list(ids):
                    r = m.resolve(str(i))
                    if r:
                        out[r].append({"spec": str(name), "field": str(ptr)})
            for sid, i in (tr.get("ids") or {}).items():
                r = m.resolve(str(i))
                if r:
                    out[r].append({"spec": str(name), "field": f"id {sid}"})
    return out, specs


def trace_marks(m, sf):
    marks = {}
    for i in m.order:
        it = m.items[i]
        if it.get("kind") != "requirement":
            continue
        dn = m.down.get(i, {})
        orphan = not it.get("derives-from") and not source_passages(m, it)
        childless = (not dn.get("derives-from") and not it.get("allocated-to") and not it.get("element")
                     and not dn.get("realizes") and not dn.get("step") and not sf.get(i))
        if orphan or childless:
            marks[i] = {"orphan": orphan, "childless": childless}
    return marks


def method_index(m):
    """`<module key>.<method>` and `<component key>.<function>` -> {element, name, purpose, kind}."""
    out = {}
    for i in m.order:
        it = m.items[i]
        for kind, field in (("driver method", "methods"), ("function", "functions")):
            for mt in as_list(it.get(field)):
                if isinstance(mt, dict) and mt.get("name"):
                    for k in {str(it.get("key") or i), i}:
                        out[f"{k}.{mt['name']}"] = {"element": i, "name": mt["name"], "kind": kind,
                                                     "purpose": mt.get("purpose"), "returns": mt.get("returns")}
    return out


def step_view(m, sc, st, k, methods, scanner):
    """One step of a scenario of functions, resolved (EXP.R44)."""
    st = st if isinstance(st, dict) else {"text": str(st)}
    o = {"n": k, "guard": st.get("guard"), "text": st.get("text") or st.get("note"), "links": []}
    call = st.get("call")
    if call:
        call = str(call)
        if call in methods:
            mt = methods[call]
            o["lane"] = mt["element"]
            o["call"] = {"kind": mt["kind"], "name": mt["name"], "element": mt["element"], "purpose": mt["purpose"]}
        elif m.resolve(call):
            o["call"] = {"kind": "flow", "flow": m.resolve(call)}
            o["lane"] = "flow"
        else:
            mod = m.key.get(call.split(".")[0]) or m.resolve(call.split(".")[0])
            o["call"] = {"kind": "undeclared", "name": call, "element": mod}
            o["lane"] = mod or "?"
            scanner.scan(call, f"step {k} of {sc['id']}")
        o["args"] = [str(a) for a in as_list(st.get("args"))]
    if st.get("element"):
        e = m.resolve(str(st["element"])) or m.key.get(str(st["element"]))
        o["element"] = e or str(st["element"])
        o["lane"] = e or str(st["element"])
    if st.get("item"):
        o["item"] = m.resolve(str(st["item"])) or str(st["item"])
    if st.get("via"):
        o["via"] = m.resolve(str(st["via"])) or str(st["via"])
    if st.get("instance"):
        o["instance"] = m.resolve(str(st["instance"])) or str(st["instance"])
    pred = st.get("predicate")
    if pred or st.get("deadline") or st.get("on_expiry") or st.get("wait"):
        p = pred if isinstance(pred, dict) else {"read": pred}
        o["wait"] = {"read": p.get("read"), "value": p.get("value"),
                     "deadline": m.resolve(str(st.get("deadline"))) or st.get("deadline") if st.get("deadline") else None,
                     "on_expiry": st.get("on_expiry")}
    real = [m.resolve(str(x)) or str(x) for x in as_list(st.get("realizes"))]
    if not real and o.get("item") and m.kind(o["item"]) == "requirement":
        real = [o["item"]]
    o["realizes"] = real
    o.setdefault("lane", "flow")
    return o


def scenarios(m, scanner):
    methods = method_index(m)
    ops, flows = [], []
    sfs = [i for i in m.order if m.items[i].get("kind") == "scenario"]
    of = defaultdict(list)
    for i in sfs:
        for t in m.items[i].get("derives-from") or []:
            of[t].append(i)
    unstated = set()
    for i in m.order:
        it = m.items[i]
        if is_operational(it):
            stated = bool(source_passages(m, it)) and it.get("stated") is not False
            if not stated:
                unstated.add(i)
            ops.append({"id": i, "stated": stated, "sets": m.instance_sets(it), "flows": of.get(i, [])})
    for i in sfs:
        it = m.items[i]
        steps = [step_view(m, it, st, k, methods, scanner) for k, st in enumerate(it.get("steps") or [], 1)]
        lanes = []
        for s in steps:
            if s["lane"] not in lanes:
                lanes.append(s["lane"])
        flows.append({"id": i, "steps": steps, "lanes": lanes, "sets": m.instance_sets(it),
                      "ops": [t for t in it.get("derives-from") or [] if is_operational(m.items.get(t) or {})]})
    return ops, flows, sorted(unstated)


def directions(m, ops, flows):
    """The directions of the thread (EXP.R36): each instance-set name, with the elements its members and the steps of
    its scenarios name and the interfaces those steps cross."""
    fl = {f["id"]: f for f in flows}
    out = {}
    for src in [(o, o["sets"], o["flows"]) for o in ops] + [(f, f["sets"], [f["id"]]) for f in flows]:
        _, sets, fids = src
        for s in sets:
            d = out.setdefault(str(s["name"]), {"name": str(s["name"]), "elements": set(), "interfaces": set()})
            for mem in s["members"]:
                if mem["id"] in m.items:
                    d["elements"].add(mem["id"])
                    t = m.inst_of.get(mem["id"])
                    if t and m.items[mem["id"]].get("from_field"):
                        d["elements"].add(t)
            for fid in fids:
                for st in fl.get(fid, {}).get("steps", []):
                    if st.get("element") in m.items:
                        d["elements"].add(st["element"])
                    if st.get("via") in m.items:
                        d["interfaces"].add(st["via"])
                    c = st.get("call") or {}
                    if c.get("element") in m.items:
                        d["elements"].add(c["element"])
    for d in out.values():
        for i in m.order:
            it = m.items[i]
            if it.get("kind") == "interface" and len(it.get("ends") or []) == 2:
                a, b = (str(x) for x in it["ends"])
                if a in d["elements"] and b in d["elements"]:
                    d["interfaces"].add(i)
        for f in list(d["interfaces"]):
            for e in m.items[f].get("ends") or []:
                d["elements"].add(str(e))
        d["elements"] = sorted(d["elements"])
        d["interfaces"] = sorted(d["interfaces"])
    return list(out.values())


def category(m, cats, i):
    if i in cats:
        return cats[i]
    it = m.items[i]
    if it.get("hsi"):
        return "hsi"
    if any(m.kind(str(e)) == "external" for e in it.get("ends") or []):
        return "external"
    return "internal"


DEFAULT_CATS = {"hsi": "Hardware-software interface (an `hsi` class in the model)",
                "external": "Link to an external system", "internal": "Link inside the system"}


def interface_data(m, layout):
    cats = {}
    names = {}
    for key, c in (layout.get("categories") or {}).items():
        names[key] = c.get("name") or key
        for i in c.get("ids") or []:
            cats[str(i)] = key
    out = {}
    used = set()
    for i in m.order:
        it = m.items[i]
        if it.get("kind") != "interface":
            continue
        c = category(m, cats, i)
        used.add(c)
        d = it.get("direction")
        out[i] = {"cat": c, "direction": d if d in ("a-to-b", "b-to-a", "both") else None}
    legend = {k: names.get(k) or DEFAULT_CATS.get(k, k) for k in sorted(used, key=lambda k: (k not in names, k))}
    source = "the layout file" if names else "the model (class `hsi`, an external end, otherwise inside the system)"
    return out, legend, source
