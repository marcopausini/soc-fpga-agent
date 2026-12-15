"""Generation of the page and of its report (specification §1 "Output"; EXP.R1, EXP.R2, EXP.R6, EXP.R7, EXP.R17,
EXP.R45).

The page is one self-contained HTML file: the template, the style and the script of `assets/` with the data of the
views as JSON; no remote font, script or style (specification §8). The report states the counts, the unresolved
identifiers, the values derived for a doubts file that lacks them, the instances read from the field `instances`,
the load against its bound and the files read.
"""
import json
import os
from datetime import datetime
from pathlib import Path

from explorer.diagram import Builder, DiagramModel
from explorer.gate import GROUPS, Gate
from explorer.inputs import Inputs, Reader
from explorer.model import TREE_KINDS, Model, as_list
from explorer.text import Scanner, count_words, plain
from explorer.views import (directions, interface_data, scenarios, source_passages, spec_fields, trace_marks)

ASSETS = Path(__file__).resolve().parent / "assets"
TEXT_FIELDS = ("text", "note", "question", "choice", "rationale", "summary", "reworded", "consequences",
               "confirmation", "trigger", "preconditions", "outcome", "name", "role", "constraint")
KEEP = ("kind", "subtype", "basis", "type", "level", "sid", "area", "text", "reading", "reworded", "when", "note",
        "name", "role", "value", "unit", "range", "apply", "verification", "tbx", "uses", "derives-from", "realizes",
        "allocated-to", "governs", "element", "held", "concerns", "assumptions", "supersedes", "superseded_by",
        "question", "criteria", "options", "choice", "rationale", "consequences", "confirmation", "evidence",
        "project_wide", "summary", "answer", "iss", "parent", "origin", "owner", "key", "ends", "hsi", "methods",
        "functions", "instance-of", "soi", "constraint", "clocks", "resets", "modes", "domains", "crossing", "scope",
        "trigger", "preconditions", "outcome", "test_case", "ext-ref", "from_field", "stated")
VIEW_HEAD = {
    "gate": ("Can the level's items be approved as a set, and what must be answered first?",
             "you, the project authority at the gate",
             "technical review (ECSS-M-ST-10-01C, NASA SP-2016-6105); each doubt as a decision report (NASA §6.8)"),
    "decision": ("What was decided, between which options, why, by whom, and what it governs?",
                 "you, the project authority; the next level",
                 "decision recording and rationale (NASA decision report, Table 6.8-1; ISO/IEC/IEEE 42010 decision detail)"),
    "trace": ("Where does a requirement come from, and what realises it?",
              "you, the project authority judging the impact of an answer; the verifier",
              "bidirectional traceability (NASA §6.2; SEBoK); correspondence (ISO/IEC/IEEE 42010 3.11)"),
    "alloc": ("Which element carries what, and where does the thread run?",
              "you, the project authority; PLR, SWR",
              "context and allocation view (architecture definition §2); viewpoints by concern (SEBoK); allocation matrix"),
    "ifaces": ("Which elements exchange what, through which interface, and who owns each side?",
               "you, the project authority; PLM, SWR",
               "N2 diagram and interface control document (NASA SP-2016-6105 Rev1, RP-1370)"),
    "scen": ("How does each operational scenario run across the PS software and the PL modules?",
             "you, the project authority; SWR, SWA, PLM",
             "operational scenario (ISO/IEC/IEEE 29148 3.1.17); sequence diagram (SEBoK)"),
}
MODES = [("gate", "Gate view"), ("decision", "Decision card"), ("trace", "Trace"),
         ("alloc", "Context and allocation"), ("ifaces", "Interfaces"), ("scen", "Scenarios")]


def rel(path, out_dir):
    return Path(os.path.relpath(Path(path).resolve(), Path(out_dir).resolve())).as_posix()


def item_data(m, i, files, extra):
    it = m.items[i]
    o = {k: it[k] for k in KEEP if k in it and it[k] not in (None, "", [], {})}
    o["lab"] = m.label(i)
    o["idd"] = m.ident(i)
    o["s"] = m.status(i)
    o["lv"] = m.level(i)
    f, ln = m.where.get(i, (None, None))
    if f:
        o["f"] = files.setdefault(f, len(files))
        if ln:
            o["ln"] = ln
    if m.holders.get(i):
        o["h"] = m.holders[i]
    dn = {k: v for k, v in m.down.get(i, {}).items() if v}
    if dn:
        o["dn"] = dn
    if i in m.inst_of:
        o["inst_of"] = m.inst_of[i]
    if m.instances.get(i):
        o["insts"] = m.instances[i]
    for k, v in extra.items():
        if v.get(i):
            o[k] = v[i]
    if it.get("kind") not in TREE_KINDS:
        sp = source_passages(m, it)
        if sp:
            o["sp"] = sp
    return o


def build(inputs_path, out, report=None):
    reader = Reader()
    inp = Inputs(inputs_path, reader)
    m = Model(inp, reader)
    sc = Scanner(m, inp.id_form)
    layout = reader.yaml(inp.layout, "layout") if inp.layout else {}
    gate = Gate(inp, m, reader, sc) if inp.doubts else None
    sf, specs = spec_fields(inp, reader, m)
    marks = trace_marks(m, sf)
    ops, flows, unstated = scenarios(m, sc)
    dirs = directions(m, ops, flows)
    ifd, legend, legend_src = interface_data(m, layout)
    dm = DiagramModel(m, layout, {i: v["cat"] for i, v in ifd.items()})
    b = Builder(dm, layout)
    views = {c: b.build(c) for c in dm.containers()}
    for i in m.order:
        it = m.items[i]
        for k in TEXT_FIELDS:
            if isinstance(it.get(k), str):
                sc.scan(it[k], f"item {m.ident(i)}")
        for o in as_list(it.get("options")):
            if isinstance(o, dict):
                sc.scan(o.get("text"), f"item {m.ident(i)}")
    out = Path(out)
    out_dir = out.parent
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {}
    extra = {"sf": sf, "mk": marks,
             "ch": gate.changed_since if gate else {}, "ans": gate.item_answers if gate else {},
             "cat": {i: v["cat"] for i, v in ifd.items()}, "dir": {i: v["direction"] for i, v in ifd.items() if v["direction"]},
             "unst": {i: True for i in unstated},
             "rul": ({i: [r for r in gate.rulings if i in r["items"]] for i in m.order} if gate else {})}
    items = {i: item_data(m, i, files, extra) for i in m.order}
    passages = {p: {"lab": m.label(p), "section": v.get("section"), "text": v.get("text"), "block": v.get("block"),
                    "f": files.setdefault(v["file"], len(files)), "ln": v.get("line"),
                    "out": (m.outcomes.get(p) or {}).get("outcome")} for p, v in m.passages.items()}
    issue_no = {k: v for k, v in m.iss.items()}
    data = {
        "meta": {"thread": inp.thread, "title": inp.title, "gate": inp.gate, "levels": inp.levels,
                 "built": datetime.now().strftime("%Y-%m-%d %H:%M"), "idForm": inp.id_form,
                 "files": [rel(f, out_dir) for f, _ in sorted(files.items(), key=lambda kv: kv[1])],
                 "inputs": [{"role": r["role"], "path": rel(r["path"], out_dir), "sha256": r["sha256"][:12]}
                            for r in reader.reads],
                 "documents": m.documents},
        "heads": VIEW_HEAD, "modes": MODES,
        "items": items, "passages": passages, "iss": issue_no,
        "unresolved": {k: v for k, v in sorted(sc.unresolved.items())},
        "ops": ops, "flows": flows, "dirs": dirs, "specs": specs,
        "legend": legend, "legendSource": legend_src,
        "views": views, "root": "CONTEXT", "soi": dm.soi,
        "fromField": m.from_field,
    }
    rep = {"thread": inp.thread, "gate": inp.gate, "page": str(out), "built": data["meta"]["built"],
           "model": {"items": sum(1 for i in m.order if m.kind(i) not in TREE_KINDS and not m.items[i].get("from_field")),
                     "tree": sum(1 for i in m.order if m.kind(i) in TREE_KINDS and not m.items[i].get("from_field")),
                     "passages": len(m.passages), "duplicates": m.dups,
                     "held": sum(1 for i in m.order if m.holders.get(i))},
           "from_field": {"count": len({f["id"] for f in m.from_field}), "readings": len(m.from_field),
                          "items": m.from_field},
           "diagram": {"views": len(views), "warnings": b.warnings},
           "files_read": reader.reads}
    if gate:
        data["gate"] = gate_data(gate, m, inp, out_dir)
        rep.update(gate_report(gate, data["gate"]))
    else:
        data["gate"] = None
    rep["unresolved"] = {"count": len(sc.unresolved), "identifiers": data["unresolved"]}
    empty = []
    if not gate or not gate.doubts:
        empty.append("gate")
    if not any(m.kind(i) == "decision" for i in m.order):
        empty.append("decision")
    if not any(m.kind(i) == "requirement" for i in m.order):
        empty.append("trace")
    if not dm.nodes:
        empty.append("alloc")
    if not dm.ifaces:
        empty.append("ifaces")
    if not ops and not flows:
        empty.append("scen")
    data["empty"] = empty
    rep["empty_views"] = empty
    tpl = (ASSETS / "template.html").read_text(encoding="utf-8")
    css = (ASSETS / "explorer.css").read_text(encoding="utf-8")
    js = (ASSETS / "diagram.js").read_text(encoding="utf-8") + "\n" + (ASSETS / "explorer.js").read_text(encoding="utf-8")
    title = inp.title or f"Explorer · {inp.thread}" + (f" · gate {inp.gate}" if inp.gate else "")
    page = (tpl.replace("/*CSS*/", css).replace("/*JS*/", js).replace("<!--TITLE-->", esc(title))
            .replace("/*DATA*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")))
    out.write_text(page, encoding="utf-8")
    if report:
        Path(report).write_text(json.dumps(rep, indent=1, ensure_ascii=False), encoding="utf-8")
    return rep


def esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def gate_data(g, m, inp, out_dir):
    words = g.words()
    asked, how = g.asked()
    entries = g.entries()
    byn = {x["n"]: x for x in g.doubts}
    doubts = []
    for x in g.doubts:
        d = {k: x[k] for k in ("n", "q", "opts", "rec", "why", "cause", "decision", "derived", "rulings", "against",
                               "evidence", "cluster", "rec_i", "lacks", "changes", "context", "spread", "deps",
                               "why_major", "cls", "group", "rank", "form", "answer")}
        d["ndeps"] = len(x["dep_ids"])
        d["quotes"] = []
        for i in x["changes"] + x["context"]:
            for a in source_passages(m, m.items.get(i) or {}):
                d["quotes"].append(dict(a, item=i))
        d["words"] = sum(count_words(plain(t, m)) for t in [x["q"]] + [o["text"] for o in x["opts"]] + [x["rec"], x["why"]])
        doubts.append(d)
    total = count_words(asked) + count_words(how) + sum(words.values())
    full = [e for e in entries if e["form"] == "full"]
    major = [x for x in g.doubts if x["cls"] == "major"]
    groups = []
    for key, name, view, mode in GROUPS:
        es = [e for e in entries if e["group"] == key]
        if es:
            ds = [x for x in g.doubts if x["group"] == key]
            groups.append({"key": key, "name": name, "view": view, "mode": mode, "entries": [e["n"] for e in es],
                           "doubts": len(ds), "major": sum(1 for x in ds if x["cls"] == "major"),
                           "full": sum(1 for e in es if e["form"] == "full"),
                           "consent": sum(1 for e in es if e["form"] == "consent"),
                           "first": min(byn[e["n"]]["rank"] for e in es)})
    groups.sort(key=lambda gr: gr["first"])
    b = g.bound
    above, short = [], []
    if len(major) > b["full_form"]:
        short.append(f"{len(major)} major doubts (bound {b['full_form']})")
        above.append(f"{len(major)} major doubts, above the bound of {b['full_form']} doubts answered one by one")
    if total > b["words"]:
        short.append(f"{total:,} words to read (limit {b['words']:,})")
        above.append(f"{total:,} words to read, above the limit of {b['words']:,}")
    if len(groups) > b["groups"]:
        short.append(f"{len(groups)} groups (bound {b['groups']})")
        above.append(f"{len(groups)} groups, above the bound of {b['groups']}")
    sample = []
    for s in g.sample:
        sample.append(dict(s))
    return {"gate": g.gate, "asked": asked, "how": how, "answersFile": inp.answers.name if inp.answers else None,
            "doubts": doubts, "entries": entries, "clusters": g.cluster_list(), "groups": groups,
            "words": total, "wordsPer": words, "major": len(major), "minor": len(g.doubts) - len(major),
            "full": len(full), "consent": len(entries) - len(full), "bound": b, "above": above, "aboveShort": short,
            "derived": dict(g.derived), "withdrawn": g.withdrawn, "status": g.status_counts(),
            "failures": g.failures, "proposals": g.proposals, "propSet": g.prop_set,
            "propOneByOne": sum(1 for p in g.proposals if p["one_by_one"]),
            "ledgers": [lg for lg in g.ledgers if not lg["current"]], "outcome": g.outcome(),
            "consentAnswer": g.consent_answer, "sample": sample, "sources": g.sources(),
            "rule": (f"Rank: major doubts first, then by spread, highest first. A doubt is major where it is a "
                     f"project-wide decision, a contradiction with the source, an operational scenario the source "
                     f"does not state, or a recommendation against a ruling of an earlier gate, or where its spread "
                     f"reaches {b['class_threshold']} items; minor otherwise. The spread counts the items the answer "
                     f"changes and the items that depend on them through the links of the model; the items named as "
                     f"context and their dependents do not count. Groups are ordered by their first doubt.")}


def gate_report(g, gd):
    b = gd["bound"]
    major_words = {x["n"]: x["words"] for x in gd["doubts"] if x["cls"] == "major"}
    over = sorted([n for n, w in major_words.items() if w > b["major_words"]])
    findings = []
    if gd["above"]:
        findings.append("The gate is above its load bound: " + "; ".join(gd["above"]) + ".")
    derived_doubts = {x["n"]: x["derived"] for x in gd["doubts"] if x["derived"]}
    return {"doubts": len(gd["doubts"]), "entries": len(gd["entries"]), "full_form": gd["full"],
            "consent_list": gd["consent"], "major": gd["major"], "minor": gd["minor"],
            "groups": [{"name": gr["name"], "doubts": gr["doubts"], "major": gr["major"], "full": gr["full"],
                        "consent": gr["consent"]} for gr in gd["groups"]],
            "clusters": len(gd["clusters"]), "withdrawn": len(gd["withdrawn"]),
            "words_to_read": gd["words"], "words_bound": b["words"],
            "major_doubt_words": {"max": max(major_words.values(), default=0), "bound": b["major_words"],
                                  "above": over},
            "load": {"major": gd["major"], "full_form_bound": b["full_form"], "above_bound": bool(gd["above"])},
            "findings": findings, "derived": gd["derived"], "derived_doubts": derived_doubts,
            "file_spread_ignored": {"count": g.ignored_spread, "why": "a doubts file in the trial's form (one list "
                                    "`items`) counts its `spread` over the changed and the context items; the spread "
                                    "of specification §4.2 is derived from the derived `changes`"} if g.ignored_spread else None,
            "proposals": {"count": len(gd["proposals"]), "one_by_one": gd["propOneByOne"]},
            "answers": sum(1 for x in gd["doubts"] if x["answer"]), "outcome": gd["outcome"]}
