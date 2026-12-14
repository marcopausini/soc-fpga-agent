"""products: the checks of the generated work products and of the ledgers (AD 8, second table; ADA.R55, ADA.R56).

Empty view, Same question same quantity (information), Fact stated twice, Specification marks, Coverage of the selection,
Doubt form, Coverage of the ledger, Approval record. New in the capability: the trial's `views_dupcheck.py` is the
starting point of `fact-twice` (ported; now also reads the text of the model items and the register width). The forms of
the ledgers and of the doubts file are the capability's own (specification 2.3, explorer 4.4).
"""
import re
from pathlib import Path

import yaml

from archdef.checks import rules as A

PRODUCT_RULES = ["empty-view", "fact-twice", "spec-marks", "selection-coverage", "doubt-form", "ledger-coverage",
                 "approval-record"]
EMPTY_MARK = "No content:"
UNITS = r"(?:ns|ps|us|µs|ms|s|Hz|kHz|MHz|GHz|bits?|bytes?|B|kB|MB|GB|LUTs?|FFs?|DSPs?|BRAMs?|%|dB|V|mV|A|mA|W|mW|samples?|cycles?)"
NUM_UNIT = re.compile(rf"(?<![\w.])(\d+(?:\.\d+)?)\s?({UNITS})(?![\w])")
SYR_BASES = ("stated", "child", "reworded-child", "proposed")


# ---- empty view -----------------------------------------------------------------------------------------------------

def check_empty_views(views_dir):
    """A view of AD 2 with no content for the thread (reported by the view generator: its Content section holds only
    the line 'No content: ...')."""
    out = []
    for f in sorted(Path(views_dir).glob("*.md")):
        t = f.read_text(encoding="utf-8")
        body = t.split("## Content", 1)[-1].strip()
        if body.startswith(EMPTY_MARK) or not body:
            out.append(f"{f.name}: view with no content for the thread")
    return out


# ---- fact stated twice ----------------------------------------------------------------------------------------------

def register_blocks(regs_dir):
    out = {}
    if regs_dir:
        for f in sorted(list(Path(regs_dir).rglob("*.yaml"))):
            try:
                d = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
            except yaml.YAMLError:
                continue
            b = d.get("block") if isinstance(d, dict) else None
            if isinstance(b, dict) and b.get("name"):
                out[b["name"]] = b
    return out


def fact_values(items, regs_dir):
    """[(kind, key, item id or register, detail)] of what the model and the register lists hold."""
    vals = []
    for i in items:
        if i.get("kind") != "parameter":
            continue
        for _, v in (i.get("value") or {}).items():
            vals.append(("named", (str(i.get("text", "")).lower(), str(v)), i["id"], f"{i.get('text')} = {v}"))
            if i.get("unit"):
                vals.append(("numunit", (str(v), i["unit"]), i["id"], f"{v} {i['unit']}"))
    for name, b in register_blocks(regs_dir).items():
        for r in b.get("registers") or []:
            o = r.get("options") or {}
            if o.get("size") is not None:
                for n in (r["name"], f"{name}.{r['name']}"):
                    vals.append(("width", (n, str(o["size"])), f"{name}.{r['name']}", f"{name}.{r['name']} is {o['size']} bits wide"))
            if o.get("addressOffset") is not None:
                for n in (r["name"], f"{name}.{r['name']}"):
                    vals.append(("offset", (n, hex(o["addressOffset"])), f"{name}.{r['name']}",
                                 f"{name}.{r['name']} offset {hex(o['addressOffset'])}"))
    return vals


def facts_in_sentence(s, vals, only_ids=None):
    low, found = s.lower(), set()
    for kind, key, iid, det in vals:
        if only_ids is not None and kind in ("named", "numunit") and iid not in only_ids:
            continue
        if kind == "numunit":
            if any((m.group(1), m.group(2)) == key for m in NUM_UNIT.finditer(s)):
                found.add((iid, det))
        elif kind == "named":
            name, v = key
            if name in low and re.search(rf"(?<![\w.]){re.escape(v)}(?!\w)(?!\.\d)", s):
                found.add((iid, det))
        elif kind == "width":
            name, w = key
            if re.search(rf"(?<![\w.]){re.escape(name)}(?![\w.])", s) and re.search(rf"\b{w}[- ]bits?\b", s):
                found.add((iid, det))
        elif kind == "offset":
            name, off = key
            if re.search(rf"(?<![\w.]){re.escape(name)}(?![\w.])", s) and off.lower() in [h.lower() for h in re.findall(r"\b0x[0-9a-fA-F]+\b", s)]:
                found.add((iid, det))
    return found


def check_fact_twice(items, regs_dir=None, markdown_dir=None):
    """A hand-written sentence, in the text of a model item or in Markdown outside the generated views, restates a number
    with its unit, the value of a parameter, or a register attribute that the register list holds. A requirement is
    read against the parameters it `uses`; the register attributes, against every register list."""
    vals = fact_values(items, regs_dir)
    out = []
    for i in items:
        if i.get("kind") not in ("requirement", "decision", "scenario"):
            continue
        for s in re.split(r"(?<=[.;!?])\s+", str(i.get("text") or "")):
            for iid, det in sorted(facts_in_sentence(s, vals, only_ids=set(i.get("uses") or []))):
                out.append(f"{i.get('id')}: restates {iid} ({det}): {s.strip()[:80]}")
    if markdown_dir:
        root = Path(markdown_dir)
        for f in sorted(root.rglob("*.md")):
            t = f.read_text(encoding="utf-8")
            if "<!-- generated:" in t[:200]:
                continue
            for n, raw in enumerate(t.splitlines(), 1):
                for s in re.split(r"(?<=[.;!?])\s+", raw):
                    for iid, det in sorted(facts_in_sentence(s, vals)):
                        out.append(f"{f.relative_to(root).as_posix()}:{n}: restates {iid} ({det}): {s.strip()[:80]}")
    return out


# ---- same question, same quantity (information) --------------------------------------------------------------------

def same_question_info(items):
    """Information: open issues on the same items that ask the same question; parameters of one module with the same value
    and unit. -> (list of issue groups, list of parameter groups)."""
    by_items, by_q = {}, {}
    for i in items:
        if i.get("kind") == "issue" and not i.get("answer") and i.get("status") not in ("rejected", "superseded"):
            by_items.setdefault(tuple(sorted(i.get("concerns") or [])), []).append(i["id"])
            by_q.setdefault(" ".join(str(i.get("text", "")).lower().split()), []).append(i["id"])
    qs = [v for v in by_q.values() if len(v) > 1]
    vals = {}
    for i in items:
        if i.get("kind") == "parameter":
            for _, v in (i.get("value") or {}).items():
                vals.setdefault((str(v), i.get("unit", "")), []).append(i["id"])
    ps = [sorted(set(v)) for v in vals.values() if len(set(v)) > 1]
    return qs, ps


# ---- specification marks --------------------------------------------------------------------------------------------

def spec_marks(spec, trace, items, tree):
    """-> (failures, information). AD 8 Specification marks."""
    by = {i["id"]: i for i in items}
    ids = (trace or {}).get("ids") or {}
    tby = {i["id"]: i for i in A.tree_items(tree)}
    fail, info = [], []
    held_by = {}
    for i in items:
        if i.get("kind") == "issue" and not i.get("answer") and i.get("status") not in ("rejected", "superseded"):
            for t in i.get("concerns") or []:
                held_by.setdefault(t, []).append(i["id"])

    def reaches_system(rid, seen=()):
        r = by.get(rid) or {}
        if A.level(r) == "system":
            return True
        return any(reaches_system(t, seen + (rid,)) for t in r.get("derives-from") or [] if t not in seen and t in by)

    spec_ids = [e.get("id") for k in ("requirements", "control", "interfaces", "context") for e in (spec or {}).get(k) or []
                if isinstance(e, dict)]
    for sid in spec_ids:
        r = by.get(ids.get(sid))
        if not r or r.get("kind") != "requirement":
            continue
        if r.get("basis") == "placed":
            fail.append(f"{r['id']}: spec.yaml renders a requirement of basis placed")
        elif r["id"] in held_by and not reaches_system(r["id"]):
            fail.append(f"{r['id']}: spec.yaml renders a requirement that reaches no system item and is held by an open issue")
    for p in (spec or {}).get("parameters") or []:
        m = by.get(ids.get(p.get("id")))
        if m and m.get("range") and not p.get("range"):
            fail.append(f"{m['id']}: spec.yaml omits the range of parameter {p.get('name')}")
    # the ends of the instance elements of one module must agree while the instances section is left out
    for t, insts in sorted(_instances(tree).items()):
        sigs = [_ends_signature(tree, x) for x in insts]
        if any(s != sigs[0] for s in sigs[1:]):
            fail.append(f"{t}: the instance elements of the module differ in their interfaces, port signals or clocks")
        info.append(f"{t}: the spec.yaml carries no instances section (the PLM schema has none)")
    info.append("held and TBD marks, the context items of the module and the instances section are not rendered with "
                "marks (the PLM schema holds none): absence reported, not failed")
    return fail, info


def _instances(tree):
    out = {}
    for i in A.tree_items(tree):
        if i.get("instance-of"):
            out.setdefault(i["instance-of"], []).append(i)
    return out


def _ends_signature(tree, inst):
    ifs = []
    for i in A.tree_items(tree):
        if i.get("kind") == "interface" and inst["id"] in (i.get("ends") or []):
            sig = (i.get("signals") or {}).get(inst["id"]) or []
            ifs.append((i.get("name"), tuple(sorted((s.get("name"), s.get("direction"), s.get("width"), s.get("format")) for s in sig))))
    clocks = tuple(sorted(str(u.get("domain")) for u in inst.get("clocks") or [] if isinstance(u, dict)))
    return (tuple(sorted(ifs)), clocks)


# ---- coverage of the selection --------------------------------------------------------------------------------------

OUTCOMES = {"placed", "excluded", "referenced"}


def check_selection_coverage(pieces):
    """ADA.R34: every piece of the thread's selection has one outcome: placed (kind, container, level, anchor, state),
    excluded with its reason, or referenced to the register list."""
    out = []
    for p in (pieces or {}).get("pieces") or []:
        o, w = p.get("outcome"), p.get("id")
        if o not in OUTCOMES:
            out.append(f"{w}: piece of the selection with no outcome")
        elif o == "placed" and [k for k in ("kind", "container", "level", "anchor", "state") if not p.get(k)]:
            out.append(f"{w}: placed without {', '.join(k for k in ('kind', 'container', 'level', 'anchor', 'state') if not p.get(k))}")
        elif o == "excluded" and not p.get("reason"):
            out.append(f"{w}: excluded without its reason")
        elif o == "referenced" and not p.get("register"):
            out.append(f"{w}: referenced without the register list entry")
    return out


# ---- doubt form -----------------------------------------------------------------------------------------------------

CUT = re.compile(r"(…|\.\.\.)\s*$")


def check_doubt_form(doubts, known_ids):
    """AD 8 Doubt form: a doubt lacks its question, two options, its recommendation or its reason, holds a part cut short,
    names an item it changes that the last assembly does not hold, or has an option without its prepared edit."""
    out = []
    for d in (doubts or {}).get("doubts") or []:
        w = f"doubt {d.get('number')}"
        opts = [o for o in d.get("options") or [] if isinstance(o, dict)]
        if not str(d.get("question") or "").strip():
            out.append(f"{w}: no question")
        if len(opts) < 2:
            out.append(f"{w}: fewer than two options")
        for k in ("recommendation", "reason"):
            if not str(d.get(k) or "").strip():
                out.append(f"{w}: no {k}")
        for k in ("question", "recommendation", "reason"):
            if CUT.search(str(d.get(k) or "")):
                out.append(f"{w}: {k} cut short")
        for o in opts:
            if CUT.search(str(o.get("text") or "")):
                out.append(f"{w}: option {o.get('label')} cut short")
            if not o.get("edit"):
                out.append(f"{w}: option {o.get('label')} without its prepared edit")
        for t in d.get("changes") or []:
            if t not in known_ids:
                out.append(f"{w}: names item {t}, which the last assembly does not hold")
    return out


# ---- coverage of the ledger -----------------------------------------------------------------------------------------

LEDGER_OUTCOMES = {"no-design-content": None, "taken-up": "decision", "same-as-placed": "decision",
                   "contradicts": "issue", "rejected": "reason"}


def check_ledger_coverage(ledger, passage_ids, ruling_ids):
    """AD 8 Coverage of the ledger: a passage record of the thread's units, or a ruling on them, with no outcome in the
    design-statement ledger, or with more than one."""
    rows = (ledger or {}).get("rows") or []
    count = {}
    out = []
    for r in rows:
        key = r.get("passage") or r.get("ruling")
        count[key] = count.get(key, 0) + 1
        o = r.get("outcome")
        if o not in LEDGER_OUTCOMES:
            out.append(f"{key}: outcome {o!r} is not one of {sorted(LEDGER_OUTCOMES)}")
        elif LEDGER_OUTCOMES[o] and not r.get(LEDGER_OUTCOMES[o]):
            out.append(f"{key}: outcome {o} without its {LEDGER_OUTCOMES[o]}")
    for k in list(passage_ids) + list(ruling_ids):
        if count.get(k, 0) == 0:
            out.append(f"{k}: no outcome in the design-statement ledger")
        elif count[k] > 1:
            out.append(f"{k}: {count[k]} outcomes in the design-statement ledger")
    return out


# ---- approval record ------------------------------------------------------------------------------------------------

def check_approval_record(items, applied):
    """AD 8 Approval record: an item written by this process is `approved` without the project authority's answer in an
    answers file (the applied-answers ledger). A stand-in's approval, in evaluation, is information (ADA.R86)."""
    pa, stand = set(), set()
    for led in applied or []:
        a = (led or {}).get("approval") or {}
        (stand if a.get("by") == "stand-in" else pa).update(a.get("set") or [])
    fail, info = [], []
    for i in items:
        if i.get("status") != "approved" or i.get("basis") in SYR_BASES:
            continue
        if i["id"] in pa:
            continue
        if i["id"] in stand:
            info.append(f"{i['id']}: approved by a stand-in's answer (evaluation)")
        else:
            fail.append(f"{i['id']}: approved with no answer of the project authority in an answers file")
    return fail, info
