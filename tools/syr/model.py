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
                            for p in R["PARTS"].get(c["statement"], []):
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
    return {i["proposes"]["requirement"] for i in R["issues"] if not_closed(i) and i.get("proposes")}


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
    answers = [{"issue": a, "question": R["ISS"].get(a, {}).get("question"), "answer": R["ISS"].get(a, {}).get("answer")}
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
        return {"issue": ref, "question": i.get("question"), "answer": i.get("answer")} if i else None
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
        if i.get("proposes"):
            out["requirement->proposing_issue"][i["proposes"]["requirement"]] = i["id"]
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
    """R without the context and condition rows an applied answer dropped (status `dropped`); the records keep them."""
    if not any(c.get("status") == "dropped" for c in R["context"] + R["conditions"]):
        return R
    L = dict(R)
    L["context"] = [c for c in R["context"] if c.get("status") != "dropped"]
    L["conditions"] = [c for c in R["conditions"] if c.get("status") != "dropped"]
    L["CTX"] = {c["name"]: c for c in L["context"]}
    L["COND"] = {c["dimension"]: c for c in L["conditions"]}
    return L
