"""Derived states (process.md §3.3, §3.4, §11.2), selections (§9.1), scopes, units (§7.2). Nothing here is stored."""
import json
import re

import store
from store import holds_name, overlaps, words_of

TYPES = {"information", "context", "verification", "decision", "requirement", "open"}


def live(r):
    return not r.get("withdrawn")


def not_closed(i):
    return i.get("status") != "closed"


# ---- an issue's acts, disposition and resolution (process.md §2, §3.1, §8.3; G1-18, G1-19, G1-23)

ACTS = ("answer", "deferral", "forwarding")
DISPOSITION = {None: "none", "answer": "answered", "deferral": "deferred", "forwarding": "forwarded"}


def acts(i):
    return list(i.get("acts") or [])


def last_act(i):
    a = acts(i)
    return a[-1] if a else None


def disposition(i):
    """What the project authority last did with the issue: none, answered, deferred, forwarded (derived, never recorded)."""
    a = last_act(i)
    return DISPOSITION[a.get("act") if a else None]


def answer_of(i):
    """The answer of the issue (its last act, where that is an answer), or None; a deferral is no answer."""
    a = last_act(i)
    return a if a and a.get("act") == "answer" else None


def answer_words(i):
    return (answer_of(i) or {}).get("words")


def answer_waits(i):
    """An answer recorded and not applied (§9.1 selection 7)."""
    return not_closed(i) and answer_of(i) is not None


def proposals(i):
    p = i.get("proposes")
    if not p:
        return []
    return [p] if isinstance(p, dict) else list(p)


def admissible(i):
    return list(i.get("admissible") or [])


def open_answer(i):
    """The admissible answer marked as leaving the issue open or deferring it (§8.1: the mark, not the words, is read)."""
    return next((x for x in admissible(i) if x.get("open") is True), None)


def chosen(R, i):
    """The admissible answer the issue's answer names (`chosen`), or the recommended one for words "as recommended"."""
    a = answer_of(i)
    lab = (a or {}).get("chosen")
    return next((x for x in admissible(i) if x.get("label") == lab), None) if lab else None


# conditions for reconsideration the records can show (§8.3); `authority states` and `taken up again` occur only by a later
# act of the authority, which V2 lists on every batch
CONDITION_KINDS = ("document received", "source version", "answer", "statement classified", "authority states",
                   "taken up again")


def condition_occurred(R, c):
    k, ref = c.get("kind"), c.get("ref")
    if k == "document received":
        return any(s.get("id") == ref and s.get("file") for s in R["sources"])
    if k == "source version":
        return any(s.get("id") == ref and s.get("superseded_by") for s in R["sources"])
    if k == "answer":
        i = R["ISS"].get(ref)
        return bool(i and answer_of(i))
    if k == "statement classified":
        return ref in R["PARTS"]
    return False


def reconsider(R, i):
    """The conditions for reconsideration of a deferred or forwarded issue that have occurred."""
    a = last_act(i)
    if not a or a.get("act") not in ("deferral", "forwarding") or not not_closed(i):
        return []
    return [c for c in a.get("conditions") or [] if condition_occurred(R, c)]


def waits_for(R, i):
    """The issue this one waits for (§8.4 "Waiting"): its analysis gives an answer of its own for some admissible answers of
    another issue not closed and none for others."""
    f = i.get("follows")
    if not f or not not_closed(i):
        return None
    o = R["ISS"].get(f.get("issue"))
    if not o or not not_closed(o):
        return None
    vals = list((f.get("map") or {}).values())
    return o["id"] if vals and any(v is None for v in vals) and any(v is not None for v in vals) else None


def decisions(R, issues=None):
    """Issues put as one decision (§8.4 "One decision for several issues"): connected by `same_decision`; each group sorted."""
    ids = [i["id"] for i in (issues if issues is not None else R["issues"])]
    parent = {x: x for x in ids}

    def root(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for x in ids:
        for d in R["ISS"][x].get("same_decision") or []:
            if d.get("issue") in parent:
                parent[root(x)] = root(d["issue"])
    groups = {}
    for x in ids:
        groups.setdefault(root(x), []).append(x)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: g[0])


# what an admissible answer changes, each change {ref, how} (§8.1); the class of a decision is derived from them (§8.4
# "Consequential or routine"): a change of the context, the condition list, a start condition or the set of requirements is
# consequential, and so is any change of an approved item
CONSEQUENTIAL_HOW = ("write", "withdraw", "change text", "change value", "change condition", "change method",
                     "accept proposal", "make requirement part", "end requirement part", "add row", "change row",
                     "withdraw row", "change condition row", "change start condition", "change source")
ROUTINE_HOW = ("record ground", "record kind", "disposition", "reject proposal", "defer", "forward", "confirm", "nothing")
HOW = CONSEQUENTIAL_HOW + ROUTINE_HOW


def consequential(R, i, approved_ids=()):
    """True or False by the changes the analysis records for the recommended answer; None where it records none (not
    derivable: the analysis lacks what §8.1 asks)."""
    rec = (i.get("recommended") or {}).get("label")
    x = next((a for a in admissible(i) if a.get("label") == rec), None)
    if x is None or "changes" not in x:
        return None
    return any(ch.get("how") in CONSEQUENTIAL_HOW or (ch.get("ref") in approved_ids and ch.get("how") not in ("nothing", "confirm"))
               for ch in x.get("changes") or [])


def may_change_set(i):
    """A decision one of whose admissible answers would change the set of requirements or the context (its block says so;
    "as recommended" does not reach it, §8.4 "Answering")."""
    return any(ch.get("how") in CONSEQUENTIAL_HOW for a in admissible(i) for ch in a.get("changes") or [])


# ---- finding references (§3.1, §8.2, §10; G1-20)

def settled(f):
    s = f.get("settled_by") or {}
    return bool(s.get("revision") and s.get("record"))


def items_not_done(R):
    """{item: finding ids}: the items a finding reference not settled names (§10)."""
    out = {}
    for f in R["findings"]:
        if settled(f):
            continue
        named = f.get("items_not_done") if "items_not_done" in f else f.get("items")
        for x in named or []:
            out.setdefault(x, []).append(f["id"])
    return out


# ---- current type, kind and ground of a part (§2 "Disposition (of an item)"; G1-07, G1-08)

def current_parts(R):
    """{statement: [parts]} with each part's current type, kind and ground: those of its last disposition, by the issues
    closed by an answer in record order, else those of its classification. A disposition on some of a part's words gives
    those words their own piece; the recorded part is never changed. Each piece keeps `recorded` (its classification)."""
    if "_CUR" in R:
        return R["_CUR"]
    disp = []
    for i in R["issues"]:
        if i.get("status") == "closed" and answer_of(i):
            for d in i.get("dispositions") or []:
                if ref_kind(str(d.get("ref", ""))) == "statement":
                    disp.append((i["id"], d))
    out = {}
    for sid, ps in R["PARTS"].items():
        ds = [(iid, d) for iid, d in disp if d.get("ref") == sid]
        if not ds:
            out[sid] = ps
            continue
        s = R["S"].get(sid)
        res = []
        for p in ps:
            pieces = [dict(p, recorded={k: p.get(k) for k in ("type", "kind", "ground")})]
            for iid, d in ds:
                dw = words_of(d)
                nxt = []
                for piece in pieces:
                    if not overlaps(s, words_of(piece), dw) or d.get("disposition") == "stands":
                        nxt.append(piece)  # a disposition `stands` changes nothing of the part
                        continue
                    new = dict(piece, disposed_by=iid, disposition=d.get("disposition"))
                    if d.get("disposition") == "changed":
                        for k in ("type", "kind", "ground", "names"):
                            if k in d:
                                new[k] = d[k]
                        if new.get("type") != "requirement":
                            new["ground"] = None
                        if new.get("type") != "context":
                            new["kind"] = None
                    if not dw or _covers(s, dw, words_of(piece)):
                        nxt.append(new)
                    else:
                        new["words"] = list(dw)
                        new.pop("at", None)
                        nxt += [piece, new]
                pieces = nxt
            res += pieces
        out[sid] = res
    R["_CUR"] = out
    return out


def _covers(s, a, b):
    A, B = store.spans(s, a), store.spans(s, b)
    if not A or not B:
        return all(any(y in x for x in a) for y in b)
    return all(any(x0 <= y0 and y1 <= x1 for x0, x1 in A) for y0, y1 in B)


def cur(R, sid):
    return current_parts(R).get(sid, [])


def ref_kind(ref):
    if ref.startswith("context:"):
        return "context"
    if ref.startswith("condition:"):
        return "condition"
    if ref.startswith("item:"):
        return "item"
    if re.fullmatch(r"R-[0-9a-f]{4}", ref):
        return "requirement"
    if re.fullmatch(r"I-[0-9a-f]{4}", ref):
        return "issue"  # an issue rested on: its answer (§8.3)
    if ref.startswith(("topic:", "source:", "start:", "name:")):
        return ref.split(":")[0]
    return "statement"


def row_names(R, name):
    c = R["CTX"].get(name)
    if not c:
        return [name]
    return [name] + [o["name"] for o in c.get("other_names") or [] if o.get("name")]


def cited_with_scope(R, c):
    """A citation's statement and the header row, caption and headings it stands under (cited `with`, §3.2)."""
    s = R["S"].get(c.get("statement"))
    if not s:
        return []
    out = [(s["id"], words_of(c))]
    for h in (s.get("headings") or []) + [s.get("header_row"), s.get("caption")]:
        if h and h in R["S"]:
            out.append((h, []))
    return out


def where_dims(text):
    return re.findall(r"\bWhere (.+?) is ", text or "")


def cited_words(R, r):
    return " ".join(w for c in r.get("citations") or [] for w in words_of(c))


# fields of a context row whose question holds (§3.3): the row as a whole (existence), the side of an edge part, the direction
# of an entry, a `not stated` governing document
HOLDING_FIELDS = ("", "side", "entries", "direction", "governing")


def held(R):
    """{requirement id: sorted issue ids that hold it} by the rule of §3.3."""
    H = {}
    reqs = [r for r in R["requirements"] if live(r)]
    for i in R["issues"]:
        if not not_closed(i):
            continue
        for it in i.get("items") or []:
            if it.get("as") != "question":
                continue
            ref = it.get("ref", "")
            k = ref_kind(ref)
            for r in reqs:
                hit = False
                if k == "requirement":
                    hit = ref == r["id"]
                elif k == "statement":
                    hit = any(sid == ref and (not ws or overlaps(R["S"].get(sid), ws, words_of(it)))
                              for c in r.get("citations") or [] for sid, ws in cited_with_scope(R, c))
                    hit = hit or any(sid == ref and not words_of(it) for c in r.get("citations") or [] for sid, _ in cited_with_scope(R, c))
                elif k == "context":
                    row, _, field = ref[8:].partition(".")
                    if field not in HOLDING_FIELDS:
                        continue  # a port, far end, other name or any other field holds none (§3.3)
                    names = row_names(R, row)
                    hit = any(holds_name(cited_words(R, r), n) for n in names)
                    for c in r.get("citations") or []:
                        if c.get("role") == "from" and c.get("statement"):
                            for p in cur(R, c["statement"]):
                                if overlaps(R["S"].get(c["statement"]), words_of(p), words_of(c)) and row in (p.get("names") or []):
                                    hit = True
                elif k == "condition":
                    hit = ref[10:] in where_dims(r.get("text"))
                elif k == "item":
                    hit = any(c.get("item") == ref[5:] for c in r.get("citations") or [])
                if hit:
                    H.setdefault(r["id"], set()).add(i["id"])
    return {k: sorted(v) for k, v in H.items()}


def proposed(R):
    return {p.get("requirement") for i in R["issues"] if not_closed(i) for p in proposals(i)}


def the_set(R):
    P = proposed(R)
    return [r for r in R["requirements"] if live(r) and r["id"] not in P]


def in_question(R, sid, ws=None, asks=None):
    """An issue not closed has these words of the statement in question."""
    for i in R["issues"]:
        if not not_closed(i):
            continue
        for it in i.get("items") or []:
            if it.get("as") == "question" and it.get("ref") == sid and overlaps(R["S"].get(sid), words_of(it), ws or []):
                return i["id"]
    return None


def ref_in_question(R, prefix):
    for i in R["issues"]:
        if not_closed(i) and any(it.get("as") == "question" and (it.get("ref", "") == prefix or it.get("ref", "").startswith(prefix + "."))
                                 for it in i.get("items") or []):
            return i["id"]
    return None


def usable(item):
    return item.get("readings") == "same in both" and item.get("sure") == "yes" and bool(item.get("against_body"))


def item_key(it):
    return f"{it.get('figure')} {it.get('fact')}"


def figure_only(R, r):
    froms = [c for c in r.get("citations") or [] if c.get("role") == "from"]
    return bool(froms) and all(c.get("item") for c in froms)


def markers(R):
    return [(r["id"], m) for r in R["requirements"] if live(r) for m in store.MARKER.findall(r.get("text", ""))]


# ---- approvals and coverage of a release (§11.2)

def covered(ws, R_at, approval, held_at=None):
    """{rid: (text, method)} a release covers at its tag, less exceptions."""
    held_at = held_at if held_at is not None else held(R_at)
    sel = scope_reqs(R_at, approval.get("scope", "all"))
    exc = set(approval.get("except") or [])
    return {r["id"]: (r.get("text"), r.get("method")) for r in sel if r["id"] not in held_at and r["id"] not in exc}


def approved(ws, R, cache=None):
    """Requirements whose current text and method a release covers and that are not held now."""
    H = held(R)
    out = {}
    for a in R["approvals"]:
        if a.get("kind") != "release":
            continue
        try:
            rev = store.resolve(ws, a["revision"])
        except store.Refused:
            continue
        Ra = cache.setdefault(rev, store.load(ws, rev)) if cache is not None else store.load(ws, rev)
        for rid, tm in covered(ws, Ra, a).items():
            r = R["REQ"].get(rid)
            if r and live(r) and rid not in H and (r.get("text"), r.get("method")) == tm:
                out[rid] = a["revision"]
    return out


# ---- scopes and selections

def stmt_section(R, sid):
    s = R["S"].get(sid)
    return s.get("section", "") if s else ""


def in_section(sec, want):
    return sec == want or sec.startswith(want + ".")


def earliest_from(R, r):
    places = [(R["S"][c["statement"]].get("place", 0), R["S"][c["statement"]]["section"])
              for c in r.get("citations") or [] if c.get("role") == "from" and c.get("statement") in R["S"]]
    return min(places)[1] if places else None


def scope_reqs(R, scope):
    """Requirements of the set selected by a scope: all | section:<n> | ids:<a,b> | name:<x> | row:<x> | condition:<x>."""
    reqs = the_set(R)
    if scope in (None, "", "all"):
        return reqs
    u = unit_ids(R, scope)
    if u is not None:
        return [r for r in reqs if any(c.get("statement") in u for c in r.get("citations") or [])]
    kind, _, arg = scope.partition(":")
    if kind == "section":
        return [r for r in reqs if any(in_section(stmt_section(R, c.get("statement", "")), a) for a in arg.split(",")
                                       for c in r.get("citations") or [] if c.get("statement"))]
    if kind == "ids":
        ids = set(arg.split(","))
        return [r for r in reqs if r["id"] in ids]
    if kind in ("name", "row"):
        names = row_names(R, arg)
        return [r for r in reqs if any(holds_name(r.get("text", "") + " " + cited_words(R, r), n) for n in names)]
    if kind == "condition":
        return [r for r in reqs if arg in where_dims(r.get("text"))]
    raise store.Refused(f"unknown scope {scope!r}")


def unit_ids(R, scope):
    """The statement ids of a unit as `units` prints it: `unit:<n>` or `<source> <n>` (L4, F-4c8d); None if not a unit."""
    if scope.startswith("unit:"):
        want = scope[5:].strip()
        us = [u for u in units(R) if u["unit"] == want or f"{u['source']} {u['unit']}" == want]
    else:
        us = [u for u in units(R) if f"{u['source']} {u['unit']}" == scope.strip()]
    if not us and scope.startswith("unit:"):
        raise store.Refused(f"no unit {scope[5:]!r} (see `units`)")
    return set(i for u in us for i in u["ids"]) if us else None


def scope_stmts(R, scope):
    if scope in (None, "", "all"):
        return list(R["statements"])
    u = unit_ids(R, scope)
    if u is not None:
        return [s for s in R["statements"] if s["id"] in u]
    kind, _, arg = scope.partition(":")
    if kind == "section":
        return [s for s in R["statements"] if any(in_section(s["section"], a) for a in arg.split(","))]
    if kind == "ids":
        ids = set(arg.split(","))
        return [s for s in R["statements"] if s["id"] in ids]
    if kind in ("name", "row"):
        return [s for s in R["statements"] if any(holds_name(stmt_all(s), n) for n in row_names(R, arg))]
    # an unknown scope selects nothing it could report as done: refused, never an empty selection (CA-1)
    raise store.Refused(f"unknown scope {scope!r}: all, unit:<n>, '<source> <n>', section:<n>[,<n>], ids:<id>[,<id>], name:<name>")


def stmt_all(s):
    return " ".join([s.get("text", "")] + list(s.get("labels") or []))


def sel_stmt(R, sid):
    s = R["S"].get(sid)
    if not s:
        raise store.Refused(f"no statement {sid}")
    ctx = [R["S"][h] for h in (s.get("headings") or []) + [s.get("header_row"), s.get("caption")] if h and h in R["S"]]
    items = [i for i in R["items"] if i.get("figure") == sid]
    return {"statement": s, "context": ctx, "parts": R["PARTS"].get(sid, []), "reading_items": items}


def sel_section(R, sec):
    return [s for s in sorted(R["statements"], key=lambda s: (s.get("source", ""), s.get("place", 0))) if in_section(s["section"], sec)]


def issues_on(R, ref, ws=None):
    out = []
    for i in R["issues"]:
        for it in i.get("items") or []:
            if it.get("ref") == ref and (ws is None or overlaps(R["S"].get(ref), words_of(it), ws)):
                out.append(i)
                break
    return out


def sel_req(R, rid):
    r = R["REQ"].get(rid)
    if not r:
        raise store.Refused(f"no requirement {rid}")
    cited = []
    for c in r.get("citations") or []:
        if c.get("statement"):
            cited.append({"citation": c, "statement": R["S"].get(c["statement"]),
                          "under": [R["S"][h] for sid, _ in cited_with_scope(R, c)[1:] for h in [sid]]})
        else:
            cited.append({"citation": c, "item": next((i for i in R["items"] if item_key(i) == c.get("item")), None)})
    answers = [{"issue": a, "question": R["ISS"].get(a, {}).get("question"), "answer": answer_of(R["ISS"].get(a, {}))}
               for a in r.get("answers") or []]
    iss = {i["id"]: i for i in issues_on(R, rid)}
    for c in r.get("citations") or []:
        if c.get("statement"):
            for i in issues_on(R, c["statement"], words_of(c)):
                iss[i["id"]] = i
    conds = [R["COND"][d] for d in where_dims(r.get("text")) if d in R["COND"]]
    return {"requirement": r, "cited": cited, "answers": answers, "issues": [iss[k] for k in sorted(iss)], "conditions": conds}


def sel_issue(R, iid):
    i = R["ISS"].get(iid)
    if not i:
        raise store.Refused(f"no issue {iid}")
    items = []
    for it in i.get("items") or []:
        items.append({"ref": it.get("ref"), "as": it.get("as"), "content": content_of(R, it.get("ref", ""))})
    H = held(R)
    holds = sorted(r for r, iids in H.items() if iid in iids)
    return {"issue": i, "items": items, "holds": holds}


def content_of(R, ref):
    k = ref_kind(ref)
    if k == "statement":
        return R["S"].get(ref)
    if k == "requirement":
        return R["REQ"].get(ref)
    if k == "issue":
        i = R["ISS"].get(ref)
        return {"issue": ref, "question": i.get("question"), "acts": acts(i)} if i else None
    if k == "context":
        row, _, field = ref[8:].partition(".")
        c = R["CTX"].get(row)
        return (c.get(field) if field else c) if c else None
    if k == "condition":
        return R["COND"].get(ref[10:])
    if k == "item":
        return next((i for i in R["items"] if item_key(i) == ref[5:]), None)
    if k == "topic":
        return next((t for t in R["topics"] if str(t.get("topic")) == ref[6:]), None)
    if k == "source":
        return next((s for s in R["sources"] if s.get("id") == ref[7:]), None)
    if k == "start":
        return [s for s in R["start"] if s.get("field") == ref[6:]] or None
    return None


def sel_reverse(R):
    """Every reverse link of §3.2, generated."""
    out = {"statement->requirements": {}, "answer->requirements": {}, "condition->requirements": {}, "row->parts": {},
           "row->drafted_from": {}, "item->issues": {}, "requirement->proposing_issue": {}}
    for r in R["requirements"]:
        for c in r.get("citations") or []:
            out["statement->requirements"].setdefault(c.get("statement") or c.get("item"), []).append(r["id"])
        for a in r.get("answers") or []:
            out["answer->requirements"].setdefault(a, []).append(r["id"])
        for d in where_dims(r.get("text")):
            out["condition->requirements"].setdefault(d, []).append(r["id"])
    for p in R["parts"]:
        for n in p.get("names") or []:
            out["row->parts"].setdefault(n, []).append(p["statement"])
    for c in R["context"]:
        for b in c.get("basis") or []:
            out["row->drafted_from"].setdefault(b, []).append(c["name"])
    for i in R["issues"]:
        for it in i.get("items") or []:
            out["item->issues"].setdefault(it.get("ref"), []).append(i["id"])
        for p in proposals(i):
            out["requirement->proposing_issue"][p.get("requirement")] = i["id"]
    return out


def sel_name(R, name):
    """Selection 6: over the whole source, every statement and requirement that holds the name (whole word or token)."""
    names = row_names(R, name)
    st = [s["id"] for s in R["statements"] if any(holds_name(stmt_all(s), n) for n in names)]
    rq = [r["id"] for r in R["requirements"] if live(r) and
          (any(holds_name(r.get("text", ""), n) for n in names) or name in where_dims(r.get("text")))]
    return {"statements": st, "requirements": rq}


def a10_names(R):
    out = [c["name"] for c in R["context"]] + [c["dimension"] for c in R["conditions"]] + [n["name"] for n in R["names"]]
    return list(dict.fromkeys(out))


# ---- units (§7.2): computed, never stored

def units(R, limit=100):
    by = {}
    for s in sorted(R["statements"], key=lambda s: (s.get("source", ""), s.get("place", 0))):
        by.setdefault((s.get("source", ""), s["section"].split(".")[0]), []).append(s)
    out = []
    for (src, ch), sts in by.items():
        out.extend(_cut(src, ch, sts, 1, limit))
    return out


def _cut(src, prefix, sts, depth, limit):
    if len(sts) <= limit:
        return [{"source": src, "unit": prefix, "statements": len(sts), "first": sts[0]["id"], "last": sts[-1]["id"],
                 "ids": [s["id"] for s in sts]}]
    groups = {}
    for s in sts:
        key = ".".join(s["section"].split(".")[:depth + 1])
        groups.setdefault(key, []).append(s)
    if len(groups) == 1:
        return [{"source": src, "unit": prefix, "statements": len(sts), "first": sts[0]["id"], "last": sts[-1]["id"],
                 "ids": [s["id"] for s in sts]}]
    out = []
    for k, g in groups.items():
        out.extend(_cut(src, k, g, depth + 1, limit))
    return out


def jdump(x):
    return json.dumps(x, ensure_ascii=False, sort_keys=True)


def live_rows(R):
    """R without the context and condition rows an applied answer withdrew (status `withdrawn`, §4.2); the records keep
    them, with their names."""
    if not any(c.get("status") == "withdrawn" for c in R["context"] + R["conditions"]):
        return R
    L = dict(R)
    L.pop("_CUR", None)
    L["context"] = [c for c in R["context"] if c.get("status") != "withdrawn"]
    L["conditions"] = [c for c in R["conditions"] if c.get("status") != "withdrawn"]
    L["CTX"] = {c["name"]: c for c in L["context"]}
    L["COND"] = {c["dimension"]: c for c in L["conditions"]}
    return L
