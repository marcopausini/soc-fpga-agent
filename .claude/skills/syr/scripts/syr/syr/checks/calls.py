"""Checks of the calls (specification §3.3, work product "Calls"): `call.packet`, `call.split`, `call.reconcile`,
`call.propose`, `call.areas`. A reply that fails its schema is a failed call under SYRA.R15, not a check failure:
these checks run on a reply that passed its reply schema (the reply schemas are the calls').

The caller gives what a check reads as attributes of the check context (`checks.Context(store, book, **extra)`), and
runs the check by name (`checks.run("call", ctx, ["call.split"])`); a check whose inputs are not given returns no
finding:

| Check | Context attributes |
|---|---|
| `call.packet` | `request` (the text of the request, as issued), `packet` (the passages of the unit's packet: dicts with `id` and `text`) |
| `call.split` | `reply` (the parsed split reply), `set_rows` (the `sid` of each row of the split set, in order) |
| `call.reconcile` | `reply` (the parsed reconcile reply), `unit` (dict: `packet`, the packet's passages as above; `rows`, the stated rows of the unit as in the graph files, each with its `tree`; `cites`, {row `sid`: the sections of the map the row cites}) |
| `call.propose` | `reply` (the parsed propose reply), `packet` |
| `call.areas` | `reply` (the parsed iteration-0 reply), `sections` (the section numbers of `sections.md`, in order), optional `reply_text` (the YAML of the reply, so that a section given twice is seen) |

Each finding carries the `key` of the reply item it is on (and `item` where the item has an identifier, `passage`,
`section` or `area` where it is on one), for the corrective call (SYRA.R105, SYRA.R153) and the holding of SYRA.R217.
`RULES` holds the text of the rule of each check, which a corrective call carries.
"""
import re

from syr.checks import Finding, check
from syr.common import collapse, load_yaml_dups

RULES = {
    "call.packet": "Every passage of the unit's packet is given to its call (method §5).",
    "call.split": "Every row of the split set is answered once; each key once in a row.",
    "call.reconcile": ("Each finding key once; each quote's ref a passage of the packet, a row or a node of the unit, the quote "
                       "a part of it; the recommendation one of the options; reworded only on packed or ambiguous, and an "
                       "option of effect reworded only with it; each row and node of the unit given its fields once; area "
                       "only on a row that cites several sections; rationale on a node only; supersede <item> only on a "
                       "finding that concerns two items, one of them <item>; only the fields method §4.2 gives the "
                       "reconcile call."),
    "call.propose": ("Each proposal key once; each passage one of the packet, each quote a part of its passage; only the fields "
                     "method §4.2 gives the propose call."),
    "call.areas": ("Every section of sections.md mapped once, no other; each area identifier once; each question with a "
                   "recommendation and a reason; each option with an effect of SYRA.R158."),
}

# method §4.2, writer table: the fields each call may give (with the keys of its reply form, §2.4)
RECONCILE_TOP = {"findings", "rows", "earlier_issues"}
RECONCILE_FINDING = {"key", "concerns", "mark", "quotes", "question", "options", "recommendation", "reason", "reworded"}
RECONCILE_ROW = {"id", "type", "verification", "uses", "element", "anchors", "rationale", "ext-ref", "note", "tbx_issue",
                 "area"}
RECONCILE_EARLIER = {"iss", "concerns", "close", "reason"}
PROPOSE_TOP = {"proposals", "covered"}
PROPOSE_ITEM = {"key", "passage", "exact", "text", "type", "verification", "uses", "element", "reason"}
PROPOSE_COVERED = {"passage", "exact", "by"}
REWORDED_MARKS = ("packed", "ambiguous")
EFFECTS_R158 = [re.compile(p) for p in (r"map \S+ (?!none\b)\S+", r"map \S+ none \S.*", r"keep", r"rename \S+ \S.*",
                                        r"merge \S+ \S+", r"split \S+ \S+ \S.* \S+", r"issue")]


def _keys_twice(items, field="key"):
    seen, out = {}, []
    for it in items:
        if isinstance(it, dict) and it.get(field) is not None:
            seen[str(it[field])] = seen.get(str(it[field]), 0) + 1
    return [k for k, n in seen.items() if n > 1]


def _list(x):
    return [i for i in x if isinstance(i, dict)] if isinstance(x, list) else []


@check("call.packet", "call")
def call_packet(ctx):
    request, packet = getattr(ctx, "request", None), getattr(ctx, "packet", None)
    if request is None or packet is None:
        return []
    req = collapse(request)
    out = []
    for p in packet:
        pid, text = str(p.get("id", "")), collapse(p.get("text", ""))
        if (pid and pid in request) or (text and text in req):
            continue
        out.append(Finding("call.packet", f"passage {pid} of the unit's packet is missing from the request: '{text[:60]}'",
                           passage=pid or None))
    return out


def _walk(nodes):
    for n in _list(nodes):
        yield n
        yield from _walk(n.get("children"))


@check("call.split", "call")
def call_split(ctx):
    reply, rows = getattr(ctx, "reply", None), getattr(ctx, "set_rows", None)
    if reply is None or rows is None:
        return []
    out = []
    got = [str(r.get("row")) for r in _list(reply.get("rows"))]
    for sid in rows:
        n = got.count(str(sid))
        if n == 0:
            out.append(Finding("call.split", f"row {sid} of the set missing from the reply", key=str(sid)))
        elif n > 1:
            out.append(Finding("call.split", f"row {sid} given {n} times", key=str(sid)))
    for sid in dict.fromkeys(got):
        if sid not in map(str, rows):
            out.append(Finding("call.split", f"row {sid} is not a row of the set", key=sid))
    for r in _list(reply.get("rows")):
        for k in _keys_twice(list(_walk(r.get("tree")))):
            out.append(Finding("call.split", f"row {r.get('row')}: key {k} given twice", key=f"{r.get('row')}/{k}"))
    return out


def _unit_refs(unit):
    """{ref: [texts a quote of it may be a part of]} of the packet's passages, the unit's rows (by `sid` and by
    identifier) and their nodes; {node id: row sid}; [row ids]; [node ids]."""
    refs, node_row, row_ids, node_ids = {}, {}, [], []
    for p in _list(unit.get("packet")):
        refs[str(p.get("id"))] = [p.get("text", "")]
    for r in _list(unit.get("rows")):
        refs[str(r.get("sid"))] = [r.get("text", "")]
        refs[str(r.get("id"))] = [r.get("text", "")]
        row_ids.append(str(r.get("id")))
        for n in _walk(r.get("tree")):
            refs[str(n.get("id"))] = [n.get(f, "") for f in ("when", "text", "reworded") if n.get(f)]
            node_row[str(n.get("id"))] = str(r.get("sid"))
            node_ids.append(str(n.get("id")))
    return refs, node_row, row_ids, node_ids


@check("call.reconcile", "call")
def call_reconcile(ctx):
    reply, unit = getattr(ctx, "reply", None), getattr(ctx, "unit", None)
    if reply is None or unit is None:
        return []
    out = []

    def F(detail, **kw):
        out.append(Finding("call.reconcile", detail, **kw))

    refs, node_row, row_ids, node_ids = _unit_refs(unit)
    for k in sorted(set(reply) - RECONCILE_TOP):
        F(f"field {k!r} is not one the reconcile call gives (method §4.2)")
    findings = _list(reply.get("findings"))
    for k in _keys_twice(findings):
        F(f"finding key {k} given twice", key=k)
    for f in findings:
        k = str(f.get("key"))
        for fld in sorted(set(f) - RECONCILE_FINDING):
            F(f"finding {k}: field {fld!r} is not one the reconcile call gives (method §4.2)", key=k)
        for q in _list(f.get("quotes")):
            ref, ex = str(q.get("ref")), collapse(q.get("exact", ""))
            if ref not in refs:
                F(f"finding {k}: ref {ref} is no passage of the packet, row or node of the unit", key=k)
            elif not ex or not any(ex in collapse(t) for t in refs[ref]):
                F(f"finding {k}: quote '{ex[:60]}' is not a part of {ref}", key=k, passage=ref if ref in
                  {str(p.get('id')) for p in _list(unit.get('packet'))} else None)
        opts = _list(f.get("options"))
        okeys = [str(o.get("key")) for o in opts]
        if str(f.get("recommendation")) not in okeys:
            F(f"finding {k}: recommendation {f.get('recommendation')!r} is no option", key=k)
        if f.get("reworded") and f.get("mark") not in REWORDED_MARKS:
            F(f"finding {k}: reworded on mark {f.get('mark')!r}; only on packed or ambiguous", key=k)
        concerns = [str(c) for c in f.get("concerns") or []] if isinstance(f.get("concerns"), list) else []
        for o in opts:
            eff = str(o.get("effect", "")).strip()
            if eff == "reworded" and not f.get("reworded"):
                F(f"finding {k}: option {o.get('key')} has effect reworded and the finding no reworded text", key=k)
            m = re.fullmatch(r"supersede\s+(\S+)", eff)
            if m:
                if len(set(concerns)) != 2:
                    F(f"finding {k}: option {o.get('key')} supersede {m.group(1)} on a finding that does not concern two items",
                      key=k)
                elif m.group(1) not in concerns:
                    F(f"finding {k}: option {o.get('key')} supersedes {m.group(1)}, which the finding does not concern", key=k)

    entries = _list(reply.get("rows"))
    given = {}
    for e in entries:
        given.setdefault(str(e.get("id")), []).append(e)
    cites = unit.get("cites") or {}
    sid_of = {str(r.get("id")): str(r.get("sid")) for r in _list(unit.get("rows"))}
    for i in row_ids + node_ids:
        es = given.get(i, [])
        what = f"row {sid_of[i]} ({i})" if i in sid_of else f"node {i}"
        if not es:
            F(f"{what} of the unit without its fields", item=i)
            continue
        if len(es) > 1:
            F(f"{what} given its fields {len(es)} times", item=i)
        for e in es:
            for fld in ("type", "verification"):
                if fld not in e:
                    F(f"{what} without its field {fld!r}", item=i)
    for i, es in given.items():
        if i not in row_ids and i not in node_ids:
            F(f"rows: {i} is no row or node of the unit", item=i)
            continue
        for e in es:
            for fld in sorted(set(e) - RECONCILE_ROW):
                F(f"{i}: field {fld!r} is not one the reconcile call gives (method §4.2)", item=i)
            if i in row_ids:
                if "rationale" in e:
                    F(f"row {sid_of[i]} ({i}): rationale on a row; only on a node", item=i)
                if "area" in e and len(cites.get(sid_of[i], [])) <= 1:
                    F(f"row {sid_of[i]} ({i}): area on a row that cites one section", item=i)
            elif "area" in e:
                F(f"node {i}: area on a node; only on a row that cites several sections", item=i)
    for e in _list(reply.get("earlier_issues")):
        for fld in sorted(set(e) - RECONCILE_EARLIER):
            F(f"earlier issue {e.get('iss')}: field {fld!r} is not one the reconcile call gives", key=str(e.get("iss")))
    return out


@check("call.propose", "call")
def call_propose(ctx):
    reply, packet = getattr(ctx, "reply", None), getattr(ctx, "packet", None)
    if reply is None or packet is None:
        return []
    out = []
    texts = {str(p.get("id")): collapse(p.get("text", "")) for p in packet}
    for k in sorted(set(reply) - PROPOSE_TOP):
        out.append(Finding("call.propose", f"field {k!r} is not one the propose call gives (method §4.2)"))
    props = _list(reply.get("proposals"))
    for k in _keys_twice(props):
        out.append(Finding("call.propose", f"proposal key {k} given twice", key=k))
    for what, items, allowed in (("proposal", props, PROPOSE_ITEM), ("covered", _list(reply.get("covered")), PROPOSE_COVERED)):
        for it in items:
            k = str(it.get("key")) if what == "proposal" else f"covered {it.get('passage')}"
            for fld in sorted(set(it) - allowed):
                out.append(Finding("call.propose", f"{what} {k}: field {fld!r} is not one the propose call gives (method §4.2)",
                                   key=k))
            pid, ex = str(it.get("passage")), collapse(it.get("exact", ""))
            if pid not in texts:
                out.append(Finding("call.propose", f"{what} {k}: passage {pid} is outside the packet", key=k))
            elif not ex or ex not in texts[pid]:
                out.append(Finding("call.propose", f"{what} {k}: quote '{ex[:60]}' is not a part of passage {pid}", key=k,
                                   passage=pid))
    return out


def _yaml_of(text):
    m = re.search(r"```yaml\s*\n(.*?)```", text or "", re.S)
    return m.group(1) if m else (text or "")


@check("call.areas", "call")
def call_areas(ctx):
    reply, sections = getattr(ctx, "reply", None), getattr(ctx, "sections", None)
    if reply is None or sections is None:
        return []
    out = []
    smap = reply.get("sections") if isinstance(reply.get("sections"), dict) else {}
    got = [str(s) for s in smap]
    want = [str(s) for s in sections]
    text = getattr(ctx, "reply_text", None)
    if text:
        try:
            data, dups = load_yaml_dups(_yaml_of(text))
            twice = {k for k, _ in dups if isinstance(data, dict) and k in {str(x) for x in (data.get("sections") or {})}}
        except Exception:  # noqa: BLE001 - the schema of the reply is the call's
            twice = set()
        for s in sorted(twice):
            out.append(Finding("call.areas", f"section {s} given twice", section=s))
    for s in want:
        if s not in got:
            out.append(Finding("call.areas", f"section {s} of sections.md missing", section=s))
    for s in got:
        if s not in want:
            out.append(Finding("call.areas", f"section {s} is not a section of sections.md", section=s))
    for a in _keys_twice(_list(reply.get("areas")), "id"):
        out.append(Finding("call.areas", f"area identifier {a} given twice", area=a))
    for n, q in enumerate(_list(reply.get("questions")), 1):
        for fld in ("recommendation", "reason"):
            if not str(q.get(fld, "") or "").strip():
                out.append(Finding("call.areas", f"question {n}: no {fld}", key=f"question {n}"))
        for o in _list(q.get("options")):
            eff = str(o.get("effect", "") or "").strip()
            if not any(rx.fullmatch(eff) for rx in EFFECTS_R158):
                out.append(Finding("call.areas", f"question {n}: option {o.get('key')} has no effect of SYRA.R158"
                                                 f"{' (' + repr(eff) + ')' if eff else ''}", key=f"question {n}"))
    return out
