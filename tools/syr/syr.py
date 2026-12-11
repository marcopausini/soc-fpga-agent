#!/usr/bin/env python3
"""syr: the procedure of SYR (process.md) over the records of a project workspace.

Run from the workspace root (it holds syr/records/). Every verb prints a count line for what it selects and exits
non-zero on refusal, with the reason. Verbs: init, list, get, find, new-id, claim, sel, put, answer, confirm, approve, check, status, units,
rules, reading {packet,submit,compare}, currency, view, sample, tag, audit. `syr.py <verb> -h` for each.
"""
import argparse
import contextlib
import fcntl
import hashlib
import io
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checks as C  # noqa: E402
import model as M  # noqa: E402
import readings as RD  # noqa: E402
import store  # noqa: E402
import views as V  # noqa: E402
from store import Refused, words_of  # noqa: E402

WS = "."

ROLE_SECTIONS = {
    "writer": ["1", "2", "3", "4", "5", "6", "7.1", "7.3", "7.4", "7.5", "8", "9.1"],
    "context-reader": ["2", "4.1", "4.2", "4.3", "7.3"],
    "figure-reader": ["2", "5.4", "7.3"],
    "source-reader": ["2", "4.2", "5.2", "5.3", "7.3"],
    "requirement-reader": ["2", "6.3", "6.6", "7.3"],
    "third-reader": ["2", "5.2", "5.3", "6.3", "11.3"],
}
READER_ROLE = {"context": "context-reader", "figure": "figure-reader", "source": "source-reader",
               "requirement": "requirement-reader", "third": "third-reader"}

# fields each record kind may hold (anything else is refused: no derived state, count or reverse link, H1)
FIELDS = {
    "start": {"field", "words", "who", "when", "where", "input", "span"},
    "sources": {"id", "analysed", "marks", "handed_to", "system_terms", "superseded_by", "by"},
    "context": {"name", "part", "other_names", "side", "port", "far_end", "entries", "governing", "basis", "status",
                "issue", "why_not", "added_since_confirmation", "drafted", "by"},
    "conditions": {"dimension", "alternatives", "wordings", "defined_by", "set_by", "status", "issue", "why_not", "drafted", "by"},
    "topics": {"topic", "name", "tailored", "found", "tailoring", "by"},
    "names": {"name", "by"},
    "items": {"figure", "fact", "labels", "relation", "direction", "basis", "sure", "readings", "reading_2",
              "against_body", "type", "kind", "ground", "names", "by"},
    "parts": {"statement", "words", "at", "type", "kind", "ground", "names", "reason", "rests_on", "added_by_reading",
              "restates", "by"},
    "requirements": {"id", "text", "object", "citations", "answers", "method", "withdrawn", "by"},
    "issues": {"id", "question", "family", "items", "proposes", "who_can_answer", "status", "analysis", "admissible",
               "recommended", "follows", "same_decision", "acts", "dispositions", "closed_how", "closed_on", "remark", "by"},
    "settlements": {"reading", "item", "difference", "settled", "recurs", "cause", "selector", "reading_kind", "by"},
    "findings": {"id", "owner", "owner_id", "rule", "items", "what", "reading_kind", "settled_by", "by"},
}
KEY = {"sources": "id", "context": "name", "conditions": "dimension", "topics": "topic", "names": "name",
       "requirements": "id", "issues": "id", "findings": "id"}
ACT = {"start": "A1", "sources": "A3", "context": "A3", "conditions": "A3", "topics": "A3", "names": "A10", "items": "A5",
       "parts": "A6", "requirements": "A8", "issues": "A11", "settlements": "A7", "findings": "A14"}


def out(line):
    print(line)


def records():
    return store.load(WS)


def confirmed(R):
    return any(a.get("kind") == "confirmation" for a in R["approvals"])


# ---------------------------------------------------------------- init, list

def cmd_init(a):
    ws = Path(WS)
    for d in ("syr/records/readings", "syr/inputs", "syr/packets"):
        (ws / d).mkdir(parents=True, exist_ok=True)
    if store.git(WS, "rev-parse", "--is-inside-work-tree", check=False).strip() != "true":
        store.git(WS, "init", "-q")
    (ws / "syr" / ".gitignore").write_text("packets/\n", encoding="utf-8")
    R = records()
    if any(s.get("field") == "methodology" for s in R["start"]):
        raise Refused("already initialised: the start record holds the methodology revision")
    store.write(WS, "start", R["start"] + [{"field": "methodology", "revision": a.methodology, "repo": a.repo,
                                             "path": "system-requirements-analysis/process.md"}])
    (ws / "syr/inputs/.keep").write_text("", encoding="utf-8")
    store.commit(WS, "[A1] init: methodology " + a.methodology, (store.REC, "syr/inputs", "syr/.gitignore"))
    out(f"initialised: 1 start record (methodology {a.methodology})")


def cmd_list(a):
    import listing
    src = Path(a.source)
    raw = src.read_bytes()
    try:
        items = listing.list_source(raw, a.id, a.prefix)
    except listing.S.Refused as e:
        raise Refused(str(e))
    fails, dropped = listing.listing_checks(raw, items)
    bad = {k: v for k, v in fails.items() if v}
    if bad:
        raise Refused("listing checks fail; nothing written:\n" + "\n".join(f"  {k}: {x}" for k, v in bad.items() for x in v[:20]))
    R = records()
    old = {s["id"]: s for s in R["statements"] if s.get("source") == a.id}
    others = [s for s in R["statements"] if s.get("source") != a.id]
    new = {s["id"]: s for s in items}
    kept = sum(1 for k, s in new.items() if k in old and old[k] == s)
    changed = sorted(k for k in new if k in old and old[k].get("text") != new[k].get("text"))
    restructured = sorted(k for k in new if k in old and old[k] != new[k] and k not in changed)
    added = sorted(set(new) - set(old))
    removed = sorted(set(old) - set(new))
    store.write(WS, "statements", others + items)
    try:
        rel = os.path.relpath(src.resolve(), Path(WS).resolve())
    except ValueError:
        rel = str(src)
    srcs = [s for s in R["sources"] if s.get("id") != a.id]
    prev = next((s for s in R["sources"] if s.get("id") == a.id), {})
    srcs.append({**prev, "id": a.id, "file": rel, "sha256": store.sha256(raw)})
    store.write(WS, "sources", sorted(srcs, key=lambda s: s["id"]))
    store.commit(WS, f"[A2] list {a.id}: {len(items)} statements")
    out(f"{a.id}: {len(items)} statements ({sum(s['kind'] == 'figure' for s in items)} figures); kept {kept}; "
        f"Text changed {len(changed)}; structure changed {len(restructured)}; added {len(added) if old else 0}; removed {len(removed)}")
    out("listing checks: SYR.R16 holds; SYR.R17 holds; not listed: " + ", ".join(f"{k} {v}" for k, v in sorted(dropped.items())))
    for k in changed:
        out(f"  changed {k}: {old[k]['text'][:60]!r} -> {new[k]['text'][:60]!r}")
    for k in removed:
        out(f"  removed {k}")


# ---------------------------------------------------------------- selections

SEL = {"1": "stmt", "2": "section", "3": "req", "4": "issue", "5": "reverse", "6": "name", "7": "remains"}


def _scope_ids(R, scope):
    return {x["id"] for x in M.scope_stmts(R, scope)} if scope else None


# kinds a `get` refuses to return whole: a whole kind in the context is what SYR.R38 selections exist to avoid
GET_NEEDS_FILTER = {"statements", "parts", "requirements"}


def _where(spec):
    """field=value (equal; a list field holds an element equal to it, or a dict element with a value equal to it),
    field^=value (begins with), field~=value (contains, case-insensitive, over the field as JSON)."""
    m = re.fullmatch(r"([\w.]+)(\^=|~=|=)(.*)", spec, flags=re.S)
    if not m:
        raise Refused(f"--where {spec!r}: field=value, field^=value or field~=value")
    k, op, v = m.groups()

    def test(x):
        val = x.get(k)
        if op == "~=":
            return v.lower() in json.dumps(val, ensure_ascii=False).lower()
        if op == "^=":
            return isinstance(val, str) and val.startswith(v)
        if isinstance(val, list):
            return any(str(e) == v or (isinstance(e, dict) and any(str(y) == v for y in e.values())) for e in val)
        return ("null" if val is None else str(val).lower() if isinstance(val, bool) else str(val)) == v
    return test


def cmd_get(a):
    """Records of one kind as JSON Lines, filtered (CA-1). A named selection: its count line is what the audit lists. With
    --rev, the records at that revision (an earlier text, for an issue offering both texts: pair run gap)."""
    R = store.load(WS, store.resolve(WS, a.rev)) if getattr(a, "rev", None) else records()
    kind = {"statement": "statements", "reading": "readings"}.get(a.kind, SINGULAR.get(a.kind, a.kind))
    rows = R["statements"] if kind == "statements" else R.get(kind) if kind in FIELDS or kind in ("approvals", "readings", "departures") else None
    if rows is None:
        raise Refused(f"no record kind {a.kind!r}; kinds: statements, {', '.join(FIELDS)}, approvals, readings")
    if kind in GET_NEEDS_FILTER and not (a.where or a.scope):
        raise Refused(f"get {kind} needs --scope or --where: a whole kind is not a selection (SYR.R38); "
                      f"for the listing use `find`, for one statement `sel stmt`")
    if kind == "readings":
        rows = [{**r["header"], "file": r["file"], "results": r["results"]} for r in rows]
    ids = _scope_ids(R, a.scope)
    tests = [_where(w) for w in a.where or []]

    def touches(x):
        if ids is None:
            return True
        if kind == "statements":
            return x["id"] in ids
        if kind == "parts":
            return x.get("statement") in ids
        blob = json.dumps(x, ensure_ascii=False)
        return any(re.search(re.escape(i) + r"(?![\d.])", blob) for i in ids)
    res = [x for x in rows if touches(x) and all(t(x) for t in tests)]
    keep = a.fields.split(",") if a.fields else None
    filt = " ".join([f"--scope {a.scope}"] * bool(a.scope) + [f"--where {w}" for w in a.where or []])
    out(f"selection get {kind} {filt}: {len(res)} records")
    for x in res:
        if kind not in ("readings", "statements", "approvals") and "by" in x and not a.by:
            x = {k: v for k, v in x.items() if k != "by"}
        if kind == "statements" and not a.fields:
            x = {k: v for k, v in x.items() if k != "geometry"}
        print(json.dumps({k: x.get(k) for k in keep} if keep else x, ensure_ascii=False, sort_keys=True))


def cmd_find(a):
    """Statements of the whole listing whose text, cells, caption or figure labels match a regular expression."""
    R = records()
    try:
        rx = re.compile(a.pattern, re.I)
    except re.error as e:
        raise Refused(f"find: not a regular expression ({e})")
    ids = _scope_ids(R, a.scope)

    def texts(s):
        yield s.get("text") or ""
        yield s.get("caption") or ""
        for c in s.get("cells") or []:
            yield c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)
        for lab in s.get("labels") or []:
            yield lab if isinstance(lab, str) else json.dumps(lab, ensure_ascii=False)
    hits = [s for s in R["statements"] if (ids is None or s["id"] in ids) and any(rx.search(t) for t in texts(s))]
    out(f"selection find {a.pattern!r}{' --scope ' + a.scope if a.scope else ''}: {len(hits)} statements"
        + (f" (first {a.limit} shown)" if len(hits) > a.limit else ""))
    for s in hits[: a.limit]:
        cls = "classified" if s["id"] in R["PARTS"] else "not classified"
        t = next((t for t in texts(s) if rx.search(t)), "")
        print(f"{s['id']} [{cls}] {t[:a.width]}")


def _drawn_path():
    return Path(WS) / ".git" / "syr-ids-drawn"


def cmd_new_id(a):
    """Unused identifiers for requirements (R), issues (I) or findings (F): not in the records, not in their history, not
    drawn before in this clone (held in .git/syr-ids-drawn, under the exclusive lock, so parallel sessions never share one)."""
    import secrets
    R = records()
    blob = json.dumps({k: R.get(k) for k in ("requirements", "issues", "findings", "settlements", "parts", "items")})
    hist = C.history_ids(WS)
    dp = _drawn_path()
    drawn = set(dp.read_text().split()) if dp.is_file() else set()
    got = []
    for _ in range(100000):
        if len(got) >= a.n:
            break
        i = f"{a.prefix}-{secrets.token_hex(2)}"
        if i not in blob and i not in hist and i not in drawn and i not in got:
            got.append(i)
    if len(got) < a.n:
        raise Refused(f"new-id: only {len(got)} unused {a.prefix} identifiers found")
    if dp.parent.is_dir():
        with open(dp, "a") as f:
            f.write("\n".join(got) + "\n")
    out(f"new-id {a.prefix}: {len(got)} identifiers")
    print(" ".join(got))


def _claims_path():
    return Path(WS) / ".git" / "syr-claims.json"


def cmd_claim(a):
    """A unit or whole-source act claimed by one lead session (R6, CA-1): local to the clone, not a record."""
    cp = _claims_path()
    claims = json.loads(cp.read_text()) if cp.is_file() else {}
    if a.list or not a.what:
        out(f"claims: {len(claims)}")
        for k, v in sorted(claims.items()):
            out(f"  {k}: {v}")
        return 0
    if not a.instance:
        raise Refused("claim needs --instance (the claiming session)")
    holder = claims.get(a.what)
    if a.release:
        if holder != a.instance:
            raise Refused(f"{a.what} is claimed by {holder!r}, not {a.instance!r}")
        del claims[a.what]
    elif holder and holder != a.instance:
        raise Refused(f"{a.what} is claimed by {holder}; take another unit or act")
    else:
        claims[a.what] = a.instance
    cp.write_text(json.dumps(claims, indent=1, sort_keys=True) + "\n")
    out(f"claim {a.what}: {'released' if a.release else a.instance}")


def cmd_sel(a):
    R = records()
    which = SEL.get(a.n, a.n)
    if which == "stmt":
        res, n = M.sel_stmt(R, a.arg), 1
    elif which == "section":
        res = M.sel_section(R, a.arg)
        n = len(res)
        res = [{"statement": s, "parts": R["PARTS"].get(s["id"], [])} for s in res]
    elif which == "req":
        res, n = M.sel_req(R, a.arg), 1
    elif which == "issue":
        res, n = M.sel_issue(R, a.arg), 1
    elif which == "reverse":
        res = M.sel_reverse(R)
        n = sum(len(v) for v in res.values())
    elif which == "name":
        res = M.sel_name(R, a.arg)
        n = len(res["statements"]) + len(res["requirements"])
    elif which == "remains":
        res = remains(R)
        n = sum(len(v) for v in res.values())
    else:
        raise Refused(f"no selection {a.n}: 1..7 or {', '.join(SEL.values())}")
    out(f"selection {which} {a.arg or ''}: {n} items")
    print(json.dumps(res, ensure_ascii=False, sort_keys=True, indent=1))


def remains(R, F=None):
    F = F if F is not None else C.run(WS, R)
    cur = RD.currency(WS, R)
    nd = M.items_not_done(R)
    return {
        "parts not accounted for": [f"{k} {i} {w}" for k in ("K04", "K06", "K07") for i, w in F[k]],
        "answers not applied": [i["id"] for i in R["issues"] if M.answer_waits(i)],
        "deferrals with a condition for reconsideration occurred": [f"{i['id']} ({M.disposition(i)}): put again"
                                                                     for i in R["issues"] if M.reconsider(R, i)],
        "finding references not settled": [f"{f['id']} ({f.get('owner') or 'no owner'}): items not done "
                                           f"{sum(f['id'] in v for v in nd.values())}" for f in R["findings"] if not M.settled(f)],
        "readings not current": [f"{c['kind']} {c['item']} ({c['reading']}): {', '.join(c['inputs_changed'])}" for c in cur if not c["current"]],
        "items not read": [f"{k} {i}" for k, i in RD.not_read(R)],
        "statements not classified": [s["id"] for s in R["statements"] if s["id"] not in R["PARTS"]
                                      and next((x for x in R["sources"] if x.get("id") == s.get("source")), {}).get("analysed", True)],
        "failing checks": [f"{k}: {len(v)}" for k, v in sorted(F.items()) if v],
    }


# ---------------------------------------------------------------- put

def _by_ok(x):
    b = x.get("by")
    return isinstance(b, dict) and all(b.get(k) for k in ("role", "instance", "model"))


def validate(R, kind, recs, issue):
    errs = []
    S = R["S"]
    for n, x in enumerate(recs, 1):
        where = f"record {n}"
        extra = set(x) - FIELDS[kind]
        if extra:
            errs.append(f"{where}: fields not of a {kind} record (derived state, counts and links are never stored): {sorted(extra)}")
        if kind != "start" and not _by_ok(x):
            errs.append(f"{where}: `by` with role, instance and model is required")
        if kind == "start":
            for f in ("field", "words", "who", "when", "where"):
                if not x.get(f):
                    errs.append(f"{where}: start condition without {f}")
            if x.get("field") == "methodology":
                errs.append(f"{where}: the methodology revision is written by init only")
        if kind in KEY and not x.get(KEY[kind]) and x.get(KEY[kind]) != 0:
            errs.append(f"{where}: no {KEY[kind]}")
        if kind == "parts":
            if not confirmed(R):
                errs.append(f"{where}: no part before the confirmation of V1 (SYR.R9, §7.1 A6 needs A4)")
            s = S.get(x.get("statement"))
            if not s:
                errs.append(f"{where}: no statement {x.get('statement')}")
            else:
                for w in words_of(x):
                    if not store.found(s, w):
                        errs.append(f"{where}: words not verbatim in {s['id']}: {w[:60]!r}")
            if not words_of(x):
                errs.append(f"{where}: a part without words")
            if x.get("type") not in M.TYPES:
                errs.append(f"{where}: type {x.get('type')!r}")
            if x.get("type") == "requirement" and x.get("ground") not in C.GROUNDS:
                errs.append(f"{where}: ground {x.get('ground')!r}")
            if x.get("type") != "requirement" and x.get("ground"):
                errs.append(f"{where}: a ground on a part not typed requirement")
            if x.get("type") == "context" and x.get("kind") not in C.KINDS:
                errs.append(f"{where}: kind {x.get('kind')!r} (revision 4: interface characteristic, external constraint, assumption)")
            if issue and s:
                # §3.1 "the type recorded ... never rewritten by an answer" (H5; G1-07): applying an answer records the
                # disposition in the issue, and the current type, kind and ground are derived from it
                for p_ in R["PARTS"].get(s["id"], []):
                    if store.overlaps(s, words_of(p_), words_of(x)) and any(
                            p_.get(k) != x.get(k) for k in ("type", "kind", "ground")):
                        errs.append(f"{where}: a part's type, kind and ground are never rewritten by an answer (§3.1, H5); "
                                    f"record the disposition in {issue} (`dispositions`: stands, rejected or changed)")
                        break
            for r_ in x.get("rests_on") or []:
                if r_ == x.get("statement") or r_ not in S:
                    errs.append(f"{where}: rests_on {r_!r} is not a statement outside the part's own")
            at = x.get("at")
            if at is not None and s:
                ws_ = words_of(x)
                if not isinstance(at, list) or len(at) != len(ws_) or any(
                        a_ and not (isinstance(a_, list) and len(a_) == 2 and s.get("text", "")[a_[0]:a_[1]] == w)
                        for a_, w in zip(at, ws_)):
                    errs.append(f"{where}: `at` gives, per words, [start, end] where those words stand in the Text (or null)")
        if kind == "items":
            f = S.get(x.get("figure"))
            if not f or f.get("kind") != "figure":
                errs.append(f"{where}: no figure statement {x.get('figure')}")
            elif not confirmed(R):
                errs.append(f"{where}: figure items need the confirmation of V1 first (§7.1 A5 needs A4)")
            elif any(l not in (f.get("labels") or []) and l not in f.get("text", "") for l in x.get("labels") or []):
                errs.append(f"{where}: a quoted label not in the figure statement")
        if kind == "requirements":
            if not re.fullmatch(r"R-[0-9a-f]{4}", x.get("id", "")):
                errs.append(f"{where}: requirement identifier {x.get('id')!r}")
            if x.get("method") not in C.METHODS:
                errs.append(f"{where}: method {x.get('method')!r}")
            for c in x.get("citations") or []:
                if c.get("role") not in ("from", "with"):
                    errs.append(f"{where}: citation role {c.get('role')!r}")
                if c.get("statement"):
                    s = S.get(c["statement"])
                    if not s:
                        errs.append(f"{where}: cites no statement {c['statement']}")
                        continue
                    for w in words_of(c):
                        if not store.found(s, w):
                            errs.append(f"{where}: cited words not verbatim in {s['id']}: {w[:60]!r}")
                    if c.get("role") == "from" and s["id"] not in R["PARTS"]:
                        errs.append(f"{where}: {s['id']} is not classified (§7.1 A8 needs A6 on every statement cited `from`)")
            for i in x.get("answers") or []:
                if not M.answer_of(R["ISS"].get(i) or {}):
                    errs.append(f"{where}: cites {i}, which has no recorded answer")
            old = R["REQ"].get(x.get("id"))
            if old and old.get("withdrawn"):
                errs.append(f"{where}: {old['id']} is withdrawn; nobody writes after a withdrawal (H6)")
            if old and (old.get("text"), old.get("method")) != (x.get("text"), x.get("method")):
                appr = M.approved(WS, R)
                if old["id"] in appr:
                    iss = R["ISS"].get(issue or "")
                    if not iss or not M.answer_of(iss) or not any(it.get("ref") == old["id"] for it in iss.get("items") or []) \
                            and old["id"] not in M.held(R):
                        errs.append(f"{where}: {old['id']} is approved; its text or method changes only by an answer to an issue "
                                    f"that has it in question (SYR.R51): give --issue")
        if kind == "issues":
            if not re.fullmatch(r"I-[0-9a-f]{4}", x.get("id", "")):
                errs.append(f"{where}: issue identifier {x.get('id')!r}")
            old = R["ISS"].get(x.get("id")) or {}
            if "acts" in x and (x.get("acts") or []) != M.acts(old):
                errs.append(f"{where}: an act of the project authority (answer, deferral, forwarding) is written by `answer` only, "
                            f"from its words (SYR.R35, H6)")
            x.setdefault("acts", M.acts(old))
            if x.get("status") not in C.STATUS:
                errs.append(f"{where}: status {x.get('status')!r}: the resolution, `open` or `closed` (§2); whether it is "
                            f"answered, deferred or forwarded is derived from its acts")
            if x.get("status") == "closed":
                how = x.get("closed_how")
                if how not in C.CLOSED_HOW - {None}:
                    errs.append(f"{where}: closed without closed_how of {sorted(C.CLOSED_HOW - {None})}")
                if how == "applied" and not M.answer_of(x):
                    errs.append(f"{where}: closed as applied without an answer to apply (a deferral or forwarding leaves it open, §8.3)")
                if how not in (None, "applied") and M.acts(x):
                    errs.append(f"{where}: an issue with an act of the project authority recorded is closed only by applying its "
                                f"answer (§8.3)")
                if how not in (None, "applied") and not x.get("closed_on"):
                    errs.append(f"{where}: a closure without an answer names what it rests on (`closed_on`, §8.3)")
            if M.acts(old) and len(x.get("items") or []) > len(old.get("items") or []):
                errs.append(f"{where}: an issue the project authority has acted on takes no new items; raise a new issue of the "
                            f"family (§8.2)")
            if x.get("dispositions") and not M.answer_of(x):
                errs.append(f"{where}: dispositions are recorded when an answer is applied (§8.3)")
            if x.get("dispositions") and (old.get("dispositions") or []) != x["dispositions"] and issue != x.get("id"):
                errs.append(f"{where}: dispositions are written when applying this issue's answer: give --issue {x.get('id')}")
            qrefs = {it.get("ref") for it in x.get("items") or [] if it.get("as") == "question"}
            for d in x.get("dispositions") or []:
                if d.get("ref") not in qrefs:
                    errs.append(f"{where}: disposition of {d.get('ref')!r}, not in question in the issue")
                if d.get("disposition") not in C.DISPOSITIONS:
                    errs.append(f"{where}: disposition {d.get('disposition')!r} (stands, rejected, changed)")
                if d.get("disposition") == "changed" and d.get("type") not in M.TYPES:
                    errs.append(f"{where}: a changed disposition gives the type")
                if d.get("kind") not in C.KINDS:
                    errs.append(f"{where}: disposition kind {d.get('kind')!r}")
            labels = [a.get("label") for a in M.admissible(x)]
            if len(labels) != len(set(labels)) or any(not lab for lab in labels):
                errs.append(f"{where}: admissible answers each need a label of their own")
            for a in M.admissible(x):
                for ch in a.get("changes") or []:
                    if ch.get("how") not in M.HOW or not ch.get("ref"):
                        errs.append(f"{where}: admissible answer {a.get('label')}: a change is {{ref, how}}, how one of {list(M.HOW)}")
            if x.get("recommended") and x["recommended"].get("label") not in labels:
                errs.append(f"{where}: the recommendation names no admissible answer")
            for pr in M.proposals(x):
                if not re.fullmatch(r"R-[0-9a-f]{4}", str(pr.get("requirement", ""))) or pr.get("basis") not in ("implication", "gap"):
                    errs.append(f"{where}: a proposal is {{requirement, basis implication|gap, derivation}}")
            f_ = x.get("follows")
            if f_ and (not R["ISS"].get(f_.get("issue")) or not isinstance(f_.get("map"), dict)):
                errs.append(f"{where}: `follows` names an issue and maps each of its admissible answers to one of this issue or null")
            for d in x.get("same_decision") or []:
                if not R["ISS"].get(d.get("issue")) or not isinstance(d.get("map"), dict):
                    errs.append(f"{where}: `same_decision` names an issue and maps the admissible answers one to one")
            for it in x.get("items") or []:
                ref = it.get("ref", "")
                if M.ref_kind(ref) == "statement":
                    s = S.get(ref)
                    if not s:
                        errs.append(f"{where}: no statement {ref}")
                    else:
                        for w in words_of(it):
                            if not store.found(s, w):
                                errs.append(f"{where}: words not verbatim in {ref}: {w[:60]!r}")
                if it.get("as") not in ("question", "rests"):
                    errs.append(f"{where}: item `as` {it.get('as')!r}")
        if kind in ("context", "conditions") and x.get("status") not in C.ROW_STATUS:
            errs.append(f"{where}: status {x.get('status')!r} ({', '.join(sorted(C.ROW_STATUS))})")
        if kind in ("context", "conditions") and x.get("status") == "withdrawn":
            iss = R["ISS"].get(issue or "")
            ref = ("context:" if kind == "context" else "condition:") + str(x.get(KEY[kind]))
            if not (iss and M.answer_of(iss)
                    and any(it.get("ref", "").split(".")[0] == ref and it.get("as") == "question" for it in iss.get("items") or [])):
                errs.append(f"{where}: a row is withdrawn only by applying an answer to an issue that has it in question: give --issue")
            elif x.get("issue") != issue:
                errs.append(f"{where}: a withdrawn row names the answer's issue in `issue` (§4.2)")
        if kind in ("context", "conditions") and confirmed(R):
            key = KEY[kind]
            old = (R["CTX"] if kind == "context" else R["COND"]).get(x.get(key))
            if old and old.get("status") == "confirmed":
                free = {"basis", "other_names", "added_since_confirmation", "by", "defined_by", "why_not"}
                diff = {k for k in set(old) | set(x) if old.get(k) != x.get(k)} - free
                iss = R["ISS"].get(issue or "")
                ref = ("context:" if kind == "context" else "condition:") + x.get(key)
                ok = iss and M.answer_of(iss) and any(it.get("ref", "").split(".")[0] == ref for it in iss.get("items") or [])
                if diff and not ok:
                    errs.append(f"{where}: confirmed row {x.get(key)} changes ({sorted(diff)}) only by an answer to an issue that "
                                f"has it in question (SYR.R15): give --issue")
        if kind == "findings":
            if not re.fullmatch(r"F-[0-9a-f]{4}", x.get("id", "")):
                errs.append(f"{where}: finding identifier {x.get('id')!r} (F- and four hex digits)")
            if x.get("owner") not in C.OWNERS:
                errs.append(f"{where}: owner {x.get('owner')!r}: Method Engineering or Agent Engineering, placed by §8.2")
            if not x.get("items"):
                errs.append(f"{where}: a finding reference names the items of the project it affects; one that names none "
                            f"stays in its owner's record only (§8.2)")
        if kind == "topics" and x.get("tailoring"):
            t = x["tailoring"]
            if not all(t.get(k) for k in ("words", "input", "span", "who", "when", "where")):
                errs.append(f"{where}: `tailoring` holds the authority's words as a span of a kept input, with who, when, where")
    return errs


SINGULAR = {k[:-1]: k for k in FIELDS if k.endswith("s")}


def cmd_put(a):
    a.kind = SINGULAR.get(a.kind, a.kind)
    if a.kind not in FIELDS:
        raise Refused(f"no record kind {a.kind!r}; kinds: {', '.join(FIELDS)} (statements by `list`, approvals by `confirm`/`approve`, "
                      f"readings by `reading submit`)")
    recs = []
    for n, line in enumerate(sys.stdin.read().splitlines(), 1):
        if line.strip():
            try:
                recs.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise Refused(f"line {n}: not JSON ({e})")
    if not recs:
        raise Refused("no records on stdin")
    activity = a.activity or ACT[a.kind]
    if activity == "A13" and not a.issue:
        raise Refused("A13 applies one answer: give --issue")
    R = records()
    if a.issue:
        i = R["ISS"].get(a.issue)
        if not i:
            raise Refused(f"no issue {a.issue}")
    if getattr(a, "merge", False):
        if a.kind not in KEY:
            raise Refused(f"--merge needs a keyed kind ({', '.join(KEY)})")
        base = {r.get(KEY[a.kind]): r for r in R[a.kind]}
        merged = []
        for x in recs:
            old = base.get(x.get(KEY[a.kind]))
            if old is None:
                raise Refused(f"--merge: no {a.kind} {x.get(KEY[a.kind])!r} to merge into")
            merged.append({**{k: v for k, v in old.items() if k not in ("file", "sha256")}, **x})
        recs = merged
    errs = validate(R, a.kind, recs, a.issue)
    if errs:
        raise Refused("\n".join(errs))
    rows = R[a.kind]
    if a.kind == "parts":
        stmts = {x["statement"] for x in recs}
        rows = [p for p in rows if p["statement"] not in stmts] + recs
        rows.sort(key=lambda p: (R["S"][p["statement"]].get("source", ""), R["S"][p["statement"]].get("place", 0)))
    elif a.kind in KEY:
        k = KEY[a.kind]
        idx = {r.get(k): n for n, r in enumerate(rows)}
        rows = list(rows)
        for x in recs:
            if x[k] in idx:
                if a.kind == "sources":
                    # `file` and `sha256` are written by `list` only; a put of the writer's fields keeps them
                    old = rows[idx[x[k]]]
                    x = {**x, **{f: old[f] for f in ("file", "sha256") if f in old}}
                rows[idx[x[k]]] = x
            else:
                idx[x[k]] = len(rows)
                rows.append(x)
    elif a.kind == "items":
        rows = list(rows)
        for x in recs:
            j = next((n for n, r in enumerate(rows) if (r.get("figure"), r.get("fact")) == (x.get("figure"), x.get("fact"))), None)
            if j is None:
                rows.append(x)
            else:
                rows[j] = x
    else:
        rows = list(rows) + recs
    store.write(WS, a.kind, rows)
    msg = f"[{activity}] " + (f"apply {a.issue}: " if activity == "A13" else (f"{a.issue}: " if a.issue else "")) + \
          f"put {a.kind}: {len(recs)} records" + (f" — {a.message}" if a.message else "")
    sha = store.commit(WS, msg)
    out(f"put {a.kind}: {len(recs)} records; commit {sha[:8]}")
    F = C.run(WS, records())
    failing = {k: v for k, v in F.items() if v}
    out(f"what remains: {sum(len(v) for v in failing.values())} check failures in {len(failing)} checks")
    for k, v in sorted(failing.items()):
        out(f"  {k} {C.CHECKS[k][0][:70]}: {len(v)}")


# ---------------------------------------------------------------- authority's words

def _kept_span(inp, span):
    base = (Path(WS) / "syr" / "inputs").resolve()
    p = Path(inp)
    p = (p if p.is_absolute() else (Path(WS) / p if (Path(WS) / p).exists() else base / p)).resolve()
    if base not in p.parents:
        raise Refused(f"{inp}: not a kept input under syr/inputs/")
    if not p.is_file():
        raise Refused(f"{inp}: no such kept input")
    m = re.fullmatch(r"(\d+):(\d+)", span or "")
    if not m:
        raise Refused("--span is start:end")
    s, e = int(m.group(1)), int(m.group(2))
    t = p.read_text(encoding="utf-8")
    if not (0 <= s < e <= len(t)):
        raise Refused(f"span {s}:{e} outside the kept input ({len(t)} characters)")
    rel = str(p.relative_to(base))
    tracked = store.git(WS, "ls-files", "--", f"syr/inputs/{rel}", check=False).strip()
    if not tracked:
        store.git(WS, "add", "--", f"syr/inputs/{rel}")
    return rel, [s, e], t[s:e]


CONDITION_HELP = "kind:ref or kind:words, kind one of " + ", ".join(M.CONDITION_KINDS)


def _conditions(a, words, analysed):
    """The conditions for reconsideration of a deferral or forwarding (§8.3): the disposing process or event, in the
    authority's words, is one of them; a forwarding adds the author's answer and a new source version; others as given."""
    disposing = a.deferral if a.deferral is not None else a.forwarding
    out = [{"kind": "authority states", "words": disposing}]
    if a.forwarding is not None:
        out.append({"kind": "authority states", "words": "the source author's answer"})
        out += [{"kind": "source version", "ref": x} for x in analysed]
    for c in a.condition or []:
        k, _, v = c.partition(":")
        if k not in M.CONDITION_KINDS or not v.strip():
            raise Refused(f"--condition {c!r}: {CONDITION_HELP}")
        if k in ("authority states",) and v not in words:
            raise Refused(f"--condition {c!r}: the words of the condition are not in the authority's words")
        out.append({"kind": k, ("words" if k in ("authority states",) else "ref"): v.strip()})
    return out


def _earlier(R, src, rel, span):
    """The act or record an act is taken from (§8.4 "From an earlier act"): its words must hold the span's words; the who,
    when and where are the earlier act's."""
    if src in R["ISS"]:
        acts_ = [x for x in M.acts(R["ISS"][src]) if x.get("input") == rel and x["span"][0] <= span[0] and span[1] <= x["span"][1]]
        if not acts_:
            raise Refused(f"--from {src}: the span is not inside an act recorded on {src}")
        return acts_[-1]
    for x in R["approvals"]:
        if src in (x.get("revision"), x.get("commit"), x.get("tag")):
            if x.get("input") == rel and x["span"][0] <= span[0] and span[1] <= x["span"][1]:
                return x
            raise Refused(f"--from {src}: the span is not inside that approval's words")
    raise Refused(f"--from {src}: no issue or approval of that name")


def cmd_answer(a):
    """Record an act of the project authority on one issue or a named set: an answer, a deferral or a forwarding (§8.3,
    §8.4), verbatim from a kept input; or an act taken from the words of an earlier act (--from)."""
    R = records()
    ids = [x for x in a.issue.split(",") if x]
    if a.deferral is not None and a.forwarding is not None:
        raise Refused("an act is a deferral or a forwarding, not both")
    disposing = a.deferral if a.deferral is not None else a.forwarding
    if disposing is not None and not disposing.strip():
        raise Refused("a deferral or forwarding names the process or event that disposes of the issue (§8.3)")
    rel, span, words = _kept_span(a.input, a.span)
    if not words.strip():
        raise Refused("the span holds no words")
    earlier = _earlier(R, a.from_, rel, span) if a.from_ else None
    who, when, where = (earlier.get("who"), earlier.get("when"), earlier.get("where")) if earlier else (a.who, a.when, a.where)
    for f, v in (("who", who), ("when", when), ("where", where)):
        if not v:
            raise Refused(f"--{f} is required")
    if disposing is not None and disposing not in words:
        raise Refused("the disposing process or event is the authority's words: it is not in the span")
    analysed = [x["id"] for x in R["sources"] if x.get("analysed", True)]
    kind = "deferral" if a.deferral is not None else "forwarding" if a.forwarding is not None else "answer"
    recommended = re.search(r"\bas recommended\b", words, flags=re.I)
    new = []
    for iid in ids:
        i = R["ISS"].get(iid)
        if not i:
            raise Refused(f"no issue {iid}")
        if i.get("status") == "closed":
            raise Refused(f"{iid} is closed")
        if M.answer_of(i):
            raise Refused(f"{iid} already holds an answer; nobody writes after it (H6)")
        chosen = a.chosen
        # an act taken from an earlier act (--from) decides this issue by words given on another: they need not name it
        if (len(ids) > 1 and not a.from_) or (recommended and not store.holds_name(words, iid)):
            # §11 "Naming a scope, rows or decisions": the words name each issue, or "as recommended" reaches it
            named = store.holds_name(words, iid)
            if not named:
                ok = kind == "answer" and recommended and M.consequential(R, i, M.approved(WS, R)) is False and not M.may_change_set(i)
                if not ok:
                    raise Refused(f"the words do not name {iid}; \"as recommended\" reaches only a routine decision no "
                                  f"admissible answer of which changes the set or the context (§8.4): ask again, naming the forms of §11")
                chosen = (i.get("recommended") or {}).get("label")
        if chosen and not any(x.get("label") == chosen for x in M.admissible(i)):
            raise Refused(f"{iid}: --chosen {chosen!r} names no admissible answer of its analysis")
        act = {"act": kind, "words": words, "input": rel, "span": span, "who": who, "when": when, "where": where}
        if chosen:
            act["chosen"] = chosen
        if disposing is not None:
            act["disposing"] = disposing
            act["conditions"] = _conditions(a, words, analysed)
        if a.from_:
            act["from"] = a.from_
        x = dict(i)
        x["acts"] = M.acts(i) + [act]
        new.append(x)
    byid = {x["id"]: x for x in new}
    store.write(WS, "issues", [byid.get(x["id"], x) for x in R["issues"]])
    store.git(WS, "add", "--", "syr/inputs")
    sha = store.commit(WS, f"[A12] {kind} {','.join(ids)}" + (f" (from {a.from_})" if a.from_ else ""), (store.REC, "syr/inputs"))
    out(f"{kind} {','.join(ids)}: {len(ids)} records ({len(words)} characters); commit {sha[:8]}")


def cmd_departure(a):
    """A direction of the project authority that departs from the specification (§11.6): followed, or, to relax or skip a
    reading or a check, recorded as asked and not followed. Its words are a span of a kept input."""
    R = records()
    rel, span, words = _kept_span(a.input, a.span)
    for f in ("who", "when", "where", "rule"):
        if not getattr(a, f):
            raise Refused(f"--{f} is required")
    did = a.id or f"D-{len(R['departures']) + 1}"
    if any(d.get("id") == did for d in R["departures"]):
        raise Refused(f"departure {did} exists")
    rec = {"id": did, "rule": a.rule, "followed": a.followed == "yes", "words": words, "input": rel, "span": span,
           "who": a.who, "when": a.when, "where": a.where}
    store.write(WS, "departures", R["departures"] + [rec])
    sha = store.commit(WS, f"[A14] departure {did}" + ("" if rec["followed"] else " (asked, not followed)"), (store.REC, "syr/inputs"))
    out(f"departure {did}: 1 record; commit {sha[:8]}")


def _names_all(words, parts):
    return all(store.holds_name(words, p) or p in words for p in parts)


def _scope_words(scope):
    if scope in (None, "", "all"):
        return ["all"]
    kind, _, arg = scope.partition(":")
    return [x for x in arg.split(",") if x]


def offer_blockers(ws, R, scope, rev):
    """§11.1 step 2 at the revision: §10 holds over the scope; every issue not closed that holds or proposes an item of the
    scope has the disposition `deferred` or `forwarded`; no finding reference not settled names an item of the scope (Table C);
    A15 done at the first release."""
    why = []
    F = C.run(ws, R, scope)
    Fall = C.run(ws, R)
    for k, v in F.items():
        if v:
            why.append(f"check {k} fails over the scope ({len(v)})")
    for k, v in Fall.items():
        if v and C.CHECKS[k][1] and not F[k]:
            why.append(f"whole-source check {k} fails ({len(v)})")
    if not confirmed(R):
        why.append("V1 not confirmed")
    sel = {r["id"] for r in M.scope_reqs(R, scope)}
    H = M.held(R)
    for i in R["issues"]:
        if not M.not_closed(i):
            continue
        holds = {r for r, iids in H.items() if i["id"] in iids} & sel
        props = {p.get("requirement") for p in M.proposals(i)}
        if (holds or props & sel or (props and scope in (None, "", "all"))) and M.disposition(i) not in ("deferred", "forwarded"):
            why.append(f"{i['id']} holds or proposes an item of the scope and is {M.disposition(i)}, not deferred or forwarded")
    if any(M.answer_waits(x) for x in R["issues"]):
        why.append("an answer waits to be applied")
    cache = {}
    cur = RD.currency(ws, R, cache)
    if any(not c["current"] for c in cur):
        why.append(f"{sum(not c['current'] for c in cur)} readings not current")
    a10 = {c["item"]: c["current"] for c in cur if c["kind"] == "a10"}
    names = M.a10_names(R)
    unread = [n for n in names if n not in a10]
    stale = [n for n in names if n in a10 and not a10[n]]
    if not names:
        why.append("A10 not done: no A10 name list")
    if unread:
        why.append(f"A10 not done over the whole source: {len(unread)} names not read ({', '.join(unread[:5])})")
    if stale:
        why.append(f"A10 not current over the whole source: {len(stale)} names ({', '.join(stale[:5])})")
    nr = RD.not_read(R)
    if nr:
        why.append(f"{len(nr)} items without their second reading")
    unclassified = [s for s in R["statements"] if s["id"] not in R["PARTS"]
                    and next((x for x in R["sources"] if x.get("id") == s.get("source")), {}).get("analysed", True)]
    if unclassified:
        why.append(f"{len(unclassified)} statements not classified")
    nd = M.items_not_done(R)
    scope_items = sel | {x["id"] for x in M.scope_stmts(R, scope if scope not in (None, "") else "all")}
    for item, fids in sorted(nd.items()):
        if scope in (None, "", "all") or item in scope_items:
            why.append(f"{item}: not done, named by finding reference{'s' if len(fids) > 1 else ''} not settled {', '.join(fids)}")
    first = not any(x.get("kind") == "release" for x in R["approvals"])
    if first:
        third = [rd for rd in R["readings"] if rd["header"].get("kind") == "third"]
        if not third or not any(set(rd["header"].get("items") or []) & sel or not sel for rd in third):
            why.append("first release on the project: the third reading A15 is not done over the scope (SYR.R49)")
    return why


def _named_revision(words, sha, tag):
    """The authority's words name the revision: its full identifier, a prefix of at least 7 of its characters, or the tag
    given (§11, H7: a named revision is denoted by its identifier)."""
    if tag and tag != sha and re.search(r"(?<![\w.-])" + re.escape(tag) + r"(?![\w-])", words):
        return True
    return any(sha.startswith(m) for m in re.findall(r"\b[0-9a-f]{7,40}\b", words))


def _approval(a, kind, extra):
    R = records()
    ref = a.rev or a.tag
    if not ref:
        raise Refused("give --rev (the revision identifier the page names) or --tag")
    try:
        sha = store.resolve(WS, ref)
    except Refused:
        raise Refused(f"no revision {ref}")
    for f in ("who", "when"):
        if not getattr(a, f):
            raise Refused(f"--{f} is required")
    rel, span, words = _kept_span(a.input, a.span)
    if not _named_revision(words, sha, a.tag):
        raise Refused(f"the authority's words do not name the revision {ref}; silence, a recommendation or a reply naming no "
                      f"revision is no approval (§11, §11.6)")
    return R, sha, rel, span, words


ALL_SHOWN = re.compile(r"\ball\b(?:\W+\w+){0,4}?\W+shown\b", re.I)


def cmd_confirm(a):
    R, sha, rel, span, words = _approval(a, "confirmation", None)
    rows = [x for x in (a.rows or "").split(",") if x]
    if rows:
        if not _names_all(words, rows):
            raise Refused("the authority's words do not name the rows confirmed (§11, Naming a scope, rows or decisions)")
    elif not ALL_SHOWN.search(words):
        raise Refused("the authority's words name neither the rows nor \"all shown\" at the revision: no act for what they "
                      "leave undecided; ask again, naming the forms of §11")
    exc = [x for x in (a.except_ or "").split(",") if x]
    for x in exc:
        if x not in words:
            raise Refused(f"exception {x} is not in the authority's words")
    Ra = store.load(WS, sha)
    if not Ra["context"]:
        raise Refused(f"no context draft at {sha[:12]}")
    rec = {"kind": "confirmation", "revision": sha, "commit": sha, "scope": "stated part, marks, condition list, topic list",
           "names": rows or "all shown at the revision", "except": exc,
           "input": rel, "span": span, "words": words, "who": a.who, "when": a.when, "where": a.where,
           "shown": a.shown or f"V1 at {sha}"}
    if a.tag:
        rec["tag"] = a.tag
    store.write(WS, "approvals", R["approvals"] + [rec])
    c = store.commit(WS, f"[A4] confirmation at {sha[:12]}", (store.REC, "syr/inputs"))
    out(f"confirmation at {sha}: 1 record; commit {c[:8]}")


def cmd_approve(a):
    R, sha, rel, span, words = _approval(a, "release", None)
    if not _names_all(words, _scope_words(a.scope)):
        raise Refused(f"the authority's words do not name the scope {a.scope}")
    Ra = store.load(WS, sha)
    why = offer_blockers(WS, Ra, a.scope, sha)
    if why:
        raise Refused("no release: §11.1 step 2 does not hold at " + sha[:12] + ":\n  " + "\n  ".join(why))
    exc = [x for x in (a.except_ or "").split(",") if x]
    for x in exc:
        if x not in words:
            raise Refused(f"exception {x} is not in the authority's words")
    n = 1 + sum(1 for x in R["approvals"] if x.get("kind") == "release")
    tag = f"release-{n}"
    while store.git(WS, "tag", "-l", tag).strip():
        n += 1
        tag = f"release-{n}"
    rec = {"kind": "release", "revision": sha, "commit": sha, "tag": tag, "scope": a.scope, "except": exc, "input": rel,
           "span": span, "words": words, "who": a.who, "when": a.when, "where": a.where, "shown": a.shown or f"V1 to V6 at {sha}",
           "read_beyond": a.read_beyond, "criteria_not_met": []}
    store.write(WS, "approvals", R["approvals"] + [rec])
    c = store.commit(WS, f"[release] approval at {sha[:12]}, scope {a.scope}", (store.REC, "syr/inputs"))
    # H7, §11.1 step 5: the approved revision is tagged after the act; a declined offer leaves no tag
    store.git(WS, "tag", "-a", tag, sha, "-m", f"release approved at {sha}")
    cov = M.covered(WS, Ra, rec)
    out(f"release at {sha}: covers {len(cov)} requirements; commit {c[:8]}; tag {tag}")


# ---------------------------------------------------------------- check, status, units, rules

def cmd_check(a):
    if a.list:
        for k, (d, w) in C.CHECKS.items():
            out(f"{k}{' [whole source]' if w else ''} {d}")
        return 0
    if a.history:
        revs = store.git(WS, "log", "--format=%H", "--", store.REC).split()
        bad = []
        for rev in revs:
            try:
                C.run(WS, store.load(WS, rev))
            except Exception as e:  # noqa: BLE001 — every failure to load or check is what is reported
                bad.append((rev, f"{type(e).__name__}: {e}"))
        out(f"history: {len(revs)} revisions of the records; {len(bad)} with no check result computable (SYR.R39)")
        for rev, why in bad:
            out(f"  {rev[:8]} {why}")
        return 1 if bad else 0
    rev = store.resolve(WS, a.rev) if a.rev else None
    R = store.load(WS, rev)
    hist = C.history_ids(WS) if a.rev is None else None
    F = C.run(WS, R, a.scope, history_ids=hist)
    if a.json:
        print(json.dumps({k: {"statement": C.CHECKS[k][0], "whole_source": C.CHECKS[k][1], "failures": [list(x) for x in v]}
                          for k, v in F.items()}, ensure_ascii=False, sort_keys=True, indent=1))
        return 0
    out(f"checks at {a.rev or 'working tree'} over {a.scope or 'all'}: {len(F)} checks, "
        f"{sum(bool(v) for v in F.values())} failing, {sum(len(v) for v in F.values())} failures")
    for k, v in F.items():
        mark = " [whole source]" if C.CHECKS[k][1] else ""
        out(f"{k}{mark} {C.CHECKS[k][0]}: {'passes' if not v else f'{len(v)} failing'}")
        for item, why in v[: (None if a.all else 5)]:
            out(f"    {item} {why}")
    return 0


def cmd_status(a):
    R = records()
    F = C.run(WS, R, a.scope)
    rem = remains(R, F)
    H, P = M.held(R), M.proposed(R)
    cnt = V.counts(R, a.scope, H, P, M.approved(WS, R))
    sid = _scope_ids(R, a.scope)
    outside = 0
    if sid is not None:
        # a scoped status lists only what touches the scope: its statements, the requirements citing them, the issues on
        # either (smoke run of CA-9: a unit could not see that its own work was complete)
        rids = {r["id"] for r in M.scope_reqs(R, a.scope)}
        mine = sid | rids
        iss = {i["id"] for i in R["issues"] if any(str(x.get("ref", "")) in mine for x in i.get("items") or [])}
        mine |= iss

        def touches(x):
            return any(t in mine for t in re.findall(r"[A-Z][\w.-]*-[\w.]+", str(x)))
        Fs = {k: [(i, w) for i, w in v if i in mine] for k, v in F.items()}
        outside = sum(len(v) for v in F.values()) - sum(len(v) for v in Fs.values())
        rem = remains(R, Fs)
        for k in ("answers not applied", "readings not current", "items not read", "statements not classified",
                  "deferrals with a condition for reconsideration occurred"):
            rem[k] = [x for x in rem[k] if touches(x)]
    out(f"status over {a.scope or 'all'}: {sum(len(v) for v in rem.values())} items remain"
        + (f" (check failures on items outside the scope, not counted: {outside})" if sid is not None else ""))
    for k, v in rem.items():
        out(f"  {k}: {len(v)}")
        for x in v[:10]:
            out(f"      {x}")
    out("counts: " + json.dumps({k: v for k, v in cnt.items() if k != "readings"}, ensure_ascii=False, sort_keys=True))
    out("stage per unit:")
    for u in M.units(R):
        sts = M.scope_stmts(R, f"{u['source']} {u['unit']}")  # the unit as `units` prints it, not its chapter (L4 T-16)
        if sid is not None and not any(s["id"] in sid for s in sts):
            continue
        cls = sum(s["id"] in R["PARTS"] for s in sts)
        read = {x.get("item") for rd in R["readings"] if rd["header"].get("kind") == "source" for x in rd["results"]}
        uids = {s["id"] for s in sts}
        ureqs = [r["id"] for r in R["requirements"] if M.live(r) and any(c.get("statement") in uids for c in r.get("citations") or [])]
        rread = {x.get("item") for rd in R["readings"] if rd["header"].get("kind") == "requirement" for x in rd["results"]}
        out(f"  {u['source']} {u['unit']}: {len(sts)} statements, classified {cls}, source-read {sum(s['id'] in read for s in sts)}, "
            f"requirements {len(ureqs)}, requirement-read {sum(r in rread for r in ureqs)}")
    blockers = offer_blockers(WS, R, a.scope or "all", None)
    out(f"offer over {a.scope or 'all'}: {'may be offered (§11.1 step 2 holds)' if not blockers else f'{len(blockers)} blockers'}")
    for b in blockers:
        out(f"  {b}")
    agent = sum(len(v) for k, v in rem.items())
    waiting = [i["id"] for i in R["issues"] if M.not_closed(i) and not M.answer_waits(i)]
    out(f"findings on the process (apart, not issues): {len(R['findings'])}")
    for f in R["findings"]:
        out(f"  {f['id']} {f.get('owner') or 'owner not recorded'} {f.get('owner_id') or ''} {f.get('rule')}: {f.get('what', '')[:70]}"
            + (" — settled" if M.settled(f) else " — its items not done"))
    import views as _v
    kept = _v.kept_pages(WS)
    stale = [k for k in kept if not k["runnable"]]
    if stale:
        out(f"kept pages whose generator can no longer be run (listed, not failed): {len(stale)}")
        for k in stale:
            out(f"  {k['page']}: generator {k.get('generator')}")
    out(f"waits on the authority only: {'yes' if agent == 0 and waiting else 'no'} "
        f"({agent} items for the agent; {len(waiting)} issues open for the authority)")


def cmd_units(a):
    R = records()
    us = M.units(R, a.limit)
    out(f"units: {len(us)}")
    for u in us:
        out(f"  {u['source']} {u['unit']}: {u['statements']} statements ({u['first']} .. {u['last']})")


def methodology(R):
    m = next((s for s in R["start"] if s.get("field") == "methodology"), None)
    if not m:
        raise Refused("no methodology revision in the start record: run init")
    return m


def process_text(R):
    m = methodology(R)
    repo = Path(os.environ.get("SYR_METHODOLOGY_REPO") or m.get("repo") or "../soc-fpga-engineering")
    if not repo.is_absolute():
        repo = (Path(WS) / repo).resolve()
    p = store.git(repo, "show", f"{m['revision']}:{m.get('path', 'system-requirements-analysis/process.md')}", check=False)
    if not p:
        raise Refused(f"process.md not found at {m['revision']} in {repo}")
    return p, m["revision"]


def sections(text, nums):
    lines = text.splitlines()
    heads = [(n, len(re.match(r"#+", l).group()), re.match(r"#+\s+([\d.]+)", l)) for n, l in enumerate(lines) if re.match(r"#{2,4}\s", l)]
    out_ = []
    for want in nums:
        for k, (n, lvl, m) in enumerate(heads):
            if m and m.group(1).rstrip(".") == want:
                end = next((h[0] for h in heads[k + 1:] if h[1] <= lvl), len(lines))
                out_.append("\n".join(lines[n:end]).rstrip())
                break
    return out_


def rules_for(R, role):
    if role not in ROLE_SECTIONS:
        raise Refused(f"no role {role!r}; roles: {', '.join(ROLE_SECTIONS)}")
    text, rev = process_text(R)
    secs = sections(text, ROLE_SECTIONS[role])
    return secs, rev


def cmd_rules(a):
    R = records()
    if a.sections:
        text, rev = process_text(R)
        secs = sections(text, a.sections.split(","))
    else:
        secs, rev = rules_for(R, a.role)
    out(f"rules for {a.role}: {len(secs)} sections of process.md at {rev}")
    print("\n\n".join(secs))


# ---------------------------------------------------------------- readings

def reread_scope(R, rid):
    """Items of reading `rid` corrected after it (a settlement beginning `corrected`): the scope its re-reading reads (§7.3
    "corrected by the writer once and read again"; CA-1, computed by the tool, not chosen by the writer)."""
    rd = next((x for x in R["readings"] if x["header"].get("reading") == rid), None)
    if not rd:
        raise Refused(f"no reading {rid}")
    names = {rid, rd["file"], rd["file"][:-6]}
    items = sorted({x["item"] for x in R["settlements"] if x.get("reading") in names
                    and str(x.get("settled", "")).startswith("corrected")})
    if not items:
        raise Refused(f"reading {rid}: no item settled as `corrected`; nothing to read again")
    return rd["header"].get("kind"), "ids:" + ",".join(items)


def cmd_reading(a):
    if a.action == "packet":
        R0 = records()
        ref = a.rev or a.tag
        if not ref:
            raise Refused("a packet is built from a named revision: give --rev (a revision identifier) or --tag")
        try:
            sha = store.resolve(WS, ref)
        except Refused:
            raise Refused(f"no revision {ref}")
        R = store.load(WS, sha)
        kind, scope = a.arg1, a.arg2
        if a.reread:
            if scope:
                raise Refused("--reread computes the scope: give no scope with it")
            rkind, scope = reread_scope(R, a.reread)
            if rkind != kind:
                raise Refused(f"reading {a.reread} is a {rkind} reading, not {kind}")
        if scope and scope.startswith("unread:"):
            # the items of a scope with no reading of this kind yet: a requirement the correction wrote is a new requirement
            # with a first reading of its own (§7.3, G1-41; pair run gap: split-out requirements outside --reread)
            base = scope[7:] or "all"
            read = {x.get("item") for rd in R["readings"] if rd["header"].get("kind") == kind for x in rd["results"]}
            ids = ([r["id"] for r in M.scope_reqs(R, base) if r["id"] not in read] if kind == "requirement"
                   else [x["id"] for x in M.scope_stmts(R, base) if x["id"] in R["PARTS"] and x["id"] not in read])
            if not ids:
                raise Refused(f"no item of {base} lacks a {kind} reading")
            scope = "ids:" + ",".join(ids)
        occasion = None
        if a.occasion:
            k, _, ref_ = a.occasion.partition(":")
            if k not in ("input changed", "verification failed", "new evidence") or (k != "input changed" and not ref_):
                raise Refused("--occasion 'verification failed:<reading>/<item>', 'new evidence:<reading>/<item> or <finding>', "
                              "or 'input changed'")
            occasion = {"kind": k, "ref": ref_ or None}
        secs, rev = rules_for(R0, READER_ROLE.get(kind, ""))
        rid, d, items = RD.make_packet(WS, R, kind, scope, ref, "\n\n".join(secs), a.instance, a.model or "opus",
                                       reread=a.reread, occasion=occasion)
        launch = json.loads((d / "meta.json").read_text())["launch"]
        out(f"packet {rid}: {len(items)} items at {a.tag}, in {d}" + (f" (re-reading of {a.reread})" if a.reread else ""))
        out("launch: start one fresh syr-reader with exactly this prompt (the audit compares it):")
        out("  " + launch)
        print(rid)
    elif a.action == "submit":
        lines = sys.stdin.read().splitlines() if a.arg2 == "-" else Path(a.arg2).read_text(encoding="utf-8").splitlines()
        meta_p = Path(WS) / "syr" / "packets" / a.arg1 / "meta.json"
        kind = json.loads(meta_p.read_text())["kind"] if meta_p.is_file() else ""
        by = {"role": a.role or READER_ROLE.get(kind, ""), "instance": a.instance, "model": a.model}
        p = RD.submit(WS, a.arg1, lines, by)
        sha = store.commit(WS, f"[{ {'source': 'A7', 'requirement': 'A9', 'figure': 'A5', 'context': 'A3', 'third': 'A15'}.get(kind, 'A7')}] "
                               f"reading {a.arg1} submitted")
        out(f"reading {a.arg1}: {len(lines)} lines recorded in {p}; commit {sha[:8]}")
    elif a.action == "compare":
        R = records()
        rd = next((x for x in R["readings"] if x["header"].get("reading") == a.arg1), None)
        if not rd:
            raise Refused(f"no reading {a.arg1}")
        rev = C.compare_revision(R, rd)
        diffs = RD.compare(WS, store.load(WS, rev) if rev else R, rd)
        RL = M.live_rows(R)
        open_n = 0
        for d in diffs:
            why = C.difference_failure(RL, rd, d)
            d["settled_by_K23"] = not why
            open_n += bool(why)
            if why:
                d["missing"] = why.split(" — ", 1)[-1]
            d["settle_form"] = C.settle_form(rd, d)
        out(f"reading {a.arg1}: {len(diffs)} differences against {('revision ' + rev[:8]) if rev else 'the records as they stand'}, "
            f"{len(diffs) - open_n} settled as K23 counts, {open_n} not")
        print(json.dumps(diffs, ensure_ascii=False, indent=1))
    else:
        raise Refused("reading packet|submit|compare")


def cmd_currency(a):
    R = records()
    cur = RD.currency(WS, R)
    bad = [c for c in cur if not c["current"]]
    out(f"readings: {len(cur)} items read; not current {len(bad)}")
    for c in bad:
        out(f"  {c['kind']} {c['item']} ({c['reading']}): changed {', '.join(c['inputs_changed'])}")


def cmd_view(a):
    ref = a.rev or a.tag
    if not ref:
        raise Refused("a view is generated from a named revision: give --rev or --tag")
    sha = store.resolve(WS, ref)
    R = store.load(WS, sha)
    costs = json.loads(Path(a.costs).read_text(encoding="utf-8")) if a.costs else None
    v = V.build(WS, R, a.view, sha, a.scope, request=a.request, costs=costs)
    text = V.render(v, a.format)
    if a.keep:
        if a.format != "md":
            raise Refused("a kept page is the Markdown page the authority acts on")
        if not re.fullmatch(r"[\w.-]+", a.keep):
            raise Refused("--keep names the page: letters, digits, '.', '-', '_'")
        p = Path(WS) / "syr" / "views" / f"{a.keep}.md"
        if p.exists():
            raise Refused(f"kept page {a.keep} exists; a kept page is never rewritten")
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
        c = store.commit(WS, f"[view] kept page {a.keep}: {a.view} at {sha[:12]}", ("syr/views",))
        print(f"kept {p.relative_to(Path(WS))}; commit {c[:8]}", file=sys.stderr)
    sys.stdout.write(text)
    print(f"{a.view} at {sha}: count {v['count']}", file=sys.stderr)


def cmd_sample(a):
    sha = store.resolve(WS, a.seed)
    R = store.load(WS, sha)

    def draw(ids, n):
        return sorted(ids, key=lambda i: hashlib.sha256(f"{sha}:{i}".encode()).hexdigest())[:n]
    reqs = draw([r["id"] for r in M.scope_reqs(R, a.scope)], a.req)
    sts = draw([s["id"] for s in M.scope_stmts(R, a.scope) if s["id"] in R["PARTS"]], a.stmt)
    out(f"sample at {a.seed}: {len(reqs)} requirements, {len(sts)} statements")
    print(json.dumps({"requirements": reqs, "statements": sts, "scope": "ids:" + ",".join(reqs + sts)}, indent=1))


def cmd_tag(a):
    if store.git(WS, "tag", "-l", a.name).strip():
        raise Refused(f"tag {a.name} exists; a named revision is never moved (§11.6)")
    store.git(WS, "tag", "-a", a.name, "-m", a.name)
    out(f"tag {a.name}: 1 revision ({store.head(WS)[:8]})")


def cmd_audit(a):
    res = RD.audit(a.transcript, a.role, a.packet)
    out(f"audit {a.role}: {len(res['files'])} files and commands; {len(res['breaches'])} breaches; {len(res['selections'])} selections")
    for n, f in res["files"]:
        out(f"  {n}: {f[:120]}")
    for b in res["breaches"]:
        out(f"  BREACH {b}")
    for s in res["selections"]:
        out(f"  selection: {s[:120]}")
    return 1 if res["breaches"] else 0


def parser():
    p = argparse.ArgumentParser(prog="syr.py", description=__doc__.split("\n\n")[0])
    p.add_argument("--ws", default=os.environ.get("SYR_WS", "."))
    sp = p.add_subparsers(dest="verb", required=True)
    x = sp.add_parser("init"); x.add_argument("--methodology", required=True); x.add_argument("--repo", default="../soc-fpga-engineering")
    x = sp.add_parser("list"); x.add_argument("source"); x.add_argument("--id", required=True); x.add_argument("--prefix", default="STM")
    x = sp.add_parser("get", help="records of one kind as JSON Lines, filtered"); x.add_argument("kind"); x.add_argument("--rev")
    x.add_argument("--where", action="append", help="field=value, field^=value (prefix), field~=value (contains)")
    x.add_argument("--scope"); x.add_argument("--fields"); x.add_argument("--by", action="store_true")
    x = sp.add_parser("find", help="search the statement listing by regular expression"); x.add_argument("pattern"); x.add_argument("--scope")
    x.add_argument("--limit", type=int, default=200); x.add_argument("--width", type=int, default=160)
    x = sp.add_parser("new-id", help="unused identifiers"); x.add_argument("prefix", choices=["R", "I", "F"]); x.add_argument("--n", type=int, default=1)
    x = sp.add_parser("claim", help="claim a unit or act for one session"); x.add_argument("what", nargs="?")
    x.add_argument("--instance"); x.add_argument("--release", action="store_true"); x.add_argument("--list", action="store_true")
    x = sp.add_parser("sel"); x.add_argument("n"); x.add_argument("arg", nargs="?")
    x = sp.add_parser("put"); x.add_argument("kind"); x.add_argument("--merge", action="store_true"); x.add_argument("--activity"); x.add_argument("--issue"); x.add_argument("--message")
    x = sp.add_parser("answer", help="an act of the authority on an issue or a named set (I-a,I-b)"); x.add_argument("issue")
    x.add_argument("--input", required=True); x.add_argument("--span", required=True)
    x.add_argument("--who"); x.add_argument("--when"); x.add_argument("--where"); x.add_argument("--deferral"); x.add_argument("--forwarding")
    x.add_argument("--condition", action="append"); x.add_argument("--from", dest="from_"); x.add_argument("--chosen")
    x = sp.add_parser("departure"); x.add_argument("--input", required=True); x.add_argument("--span", required=True)
    x.add_argument("--who"); x.add_argument("--when"); x.add_argument("--where"); x.add_argument("--rule"); x.add_argument("--id")
    x.add_argument("--followed", choices=["yes", "no"], required=True)
    for name in ("confirm", "approve"):
        x = sp.add_parser(name); x.add_argument("--tag"); x.add_argument("--rev"); x.add_argument("--input", required=True)
        x.add_argument("--span", required=True); x.add_argument("--who"); x.add_argument("--when"); x.add_argument("--where")
        x.add_argument("--except", dest="except_"); x.add_argument("--shown"); x.add_argument("--read-beyond", dest="read_beyond")
        if name == "approve":
            x.add_argument("--scope", required=True)
        else:
            x.add_argument("--rows")
    x = sp.add_parser("check"); x.add_argument("--list", action="store_true"); x.add_argument("--rev"); x.add_argument("--scope"); x.add_argument("--history", action="store_true")
    x.add_argument("--json", action="store_true"); x.add_argument("--all", action="store_true")
    x = sp.add_parser("status"); x.add_argument("--scope")
    x = sp.add_parser("units"); x.add_argument("--limit", type=int, default=100)
    x = sp.add_parser("rules"); x.add_argument("role"); x.add_argument("--sections")
    x = sp.add_parser("reading"); x.add_argument("action"); x.add_argument("arg1"); x.add_argument("arg2", nargs="?")
    x.add_argument("--tag"); x.add_argument("--rev"); x.add_argument("--role"); x.add_argument("--instance"); x.add_argument("--model")
    x.add_argument("--reread"); x.add_argument("--occasion")
    sp.add_parser("currency")
    x = sp.add_parser("view"); x.add_argument("view", choices=["V1", "V2", "V3", "V4", "V5", "V6"]); x.add_argument("--tag")
    x.add_argument("--rev"); x.add_argument("--scope"); x.add_argument("--format", choices=["md", "json"], default="md")
    x.add_argument("--request", help="items a page names, given on request: ids or refs, comma-separated")
    x.add_argument("--keep", help="keep the page the authority acts on, under syr/views/<name>.md")
    x.add_argument("--costs", help="JSON file of per-reading cost (tokens, seconds) from Agent Engineering's records, for V5")
    x = sp.add_parser("sample"); x.add_argument("--seed", required=True); x.add_argument("--req", type=int, default=20)
    x.add_argument("--stmt", type=int, default=15); x.add_argument("--scope")
    x = sp.add_parser("tag"); x.add_argument("name")
    x = sp.add_parser("audit"); x.add_argument("transcript"); x.add_argument("packet", nargs="?")
    x.add_argument("--role", choices=["reader", "writer"], default="reader")
    x = sp.add_parser("audit-reader"); x.add_argument("transcript"); x.add_argument("packet")
    return p


def main(argv=None):
    global WS
    a = parser().parse_args(argv)
    WS = a.ws
    if a.verb == "audit-reader":
        a.verb, a.role = "audit", "reader"
    fn = globals()["cmd_" + a.verb.replace("-", "_")]
    if a.verb == "put" or (a.verb == "reading" and getattr(a, "arg2", None) == "-"):
        sys.stdin = io.StringIO(sys.stdin.read())  # read before the lock: a writer never holds it waiting on its input
    try:
        with _lock(a.verb):
            return fn(a) or 0
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1


# Verbs that only read the records share the lock; every other verb holds it alone, from its load to its commit,
# so writers on different units may run at once and give the records of the serial result (AE-01 T5, evaluation A3).
READ_ONLY = {"get", "find", "sel", "check", "status", "units", "rules", "currency", "audit"}  # `view --keep` writes


@contextlib.contextmanager
def _lock(verb):
    gd = Path(WS) / ".git"
    if verb == "init" or not gd.is_dir():
        yield
        return
    with open(gd / "syr.lock", "a") as f:
        fcntl.flock(f, fcntl.LOCK_SH if verb in READ_ONLY else fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


if __name__ == "__main__":
    sys.exit(main())
