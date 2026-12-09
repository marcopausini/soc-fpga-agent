"""The derivable checks of process.md §9.2, each with its identifier; failures are what remains."""
import json
import re
from pathlib import Path

import model as M
import store
from store import found, holds_name, words_of

GROUNDS = {"external need", "imposed", "ruled", None}
KINDS = {"interface condition", "assumption", None}
METHODS = {"test", "demonstration", "inspection", "analysis"}
STATUS = {"open", "answered", "closed"}
DIRS = {"in", "out", "both", "not stated"}
CLOSED_HOW = {None, "applied", "source answers", "same items", "nothing in question"}

# id: (statement, whole-source)
CHECKS = {
    "K01": ("every cited identifier exists and is not withdrawn unless the citing item is", True),
    "K02": ("every quoted word string is found verbatim in its statement", False),
    "K03": ("no identifier is given twice, and none ever given is missing", True),
    "K04": ("coverage (§3.4): every requirement part reached or in question; every live requirement resolves, cites an answer or is proposed", False),
    "K05": ("every `from` citation lies in a requirement part or names a usable reading item typed requirement", False),
    "K06": ("every requirement part has a ground or is in question; every ground names an existing row or element, an evidence or an answered issue", False),
    "K07": ("every `open` part, `undecided` field, `not stated` field and unconfirmed-name sameness is in question in an issue not closed", True),
    "K08": ("`external need` names an interface row or outside element; `interface condition` an interface row; interface rows have far end and directions; row names found in what the row cites", True),
    "K09": ("no requirement that is not held depends on an `undecided` field", False),
    "K10": ("a proposal has no `from` citation; none proposed twice; a live requirement no issue proposes has a `from` citation or an answer", False),
    "K11": ("every marker names an issue not closed that has the requirement in question; every `figure only` requirement is in question or cites an answer", False),
    "K12": ("every item a V2 block names is shown in it with its content", True),
    "K13": ("form of a requirement (§6.3)", False),
    "K14": ("no live requirement names another; every interface and condition row is used, says why not, or is rested on by an issue asking about its use", True),
    "K15": ("no second or third reading of an item is by its writer; no third reading by an earlier reader", False),
    "K16": ("every requirement and requirement part lies in the selection of a name of the A10 list", True),
    "K17": ("every statement of a superseded source version is accounted for; approved content differing from the live one is listed", True),
    "K18": ("every answer, deferral and approval is a span of a kept input, verbatim", True),
    "K19": ("every tag an approval or reading names exists and has not moved", True),
    "K20": ("an issue names its items by identifier and lists its admissible answers with `left open or deferred`", False),
    "K21": ("form of the records: fields and values in range", True),
    "K22": ("SYR.R16, SYR.R17: the listing of every analysed source", True),
    "K23": ("every difference of a reading is settled by the rule of §7.3 and its settlement recorded", False),
}


def run(ws, R, scope=None, history_ids=None):
    """{check id: [(item, why)]}; scope limits the checks that are not whole-source."""
    F = {k: [] for k in CHECKS}
    R0, R = R, M.live_rows(R)
    S = R["S"]
    stmts_in = {s["id"] for s in M.scope_stmts(R, scope)} if scope else set(S)
    reqs_scope = {r["id"] for r in M.scope_reqs(R, scope)} if scope else None
    H = M.held(R)
    P = M.proposed(R)
    LIVE = [r for r in R["requirements"] if M.live(r)]
    SET = [r for r in LIVE if r["id"] not in P]

    def req_in(r):
        return reqs_scope is None or r["id"] in reqs_scope or (r["id"] in P and any(
            c.get("statement") in stmts_in for c in r.get("citations") or []))

    def fail(k, item, why=""):
        F[k].append((item, why))

    ctxnames = {n for c in R["context"] for n in M.row_names(R, c["name"])}
    iface = {c["name"] for c in R["context"] if c.get("part") == "interface"}
    outside = {c["name"] for c in R["context"] if c.get("part") == "outside"}
    outside_names = {n for c in R["context"] if c.get("part") == "outside" for n in M.row_names(R, c["name"])}

    # K21 form of the records
    for p in R["parts"]:
        if p.get("type") not in M.TYPES:
            fail("K21", p.get("statement"), f"type {p.get('type')!r}")
        if p.get("type") == "requirement" and p.get("ground") not in GROUNDS:
            fail("K21", p.get("statement"), f"ground {p.get('ground')!r}")
        if p.get("type") == "context" and p.get("kind") not in KINDS:
            fail("K21", p.get("statement"), f"kind {p.get('kind')!r}")
        if not words_of(p):
            fail("K21", p.get("statement"), "part without words")
    for r in R["requirements"]:
        if r.get("method") not in METHODS:
            fail("K21", r.get("id"), f"method {r.get('method')!r}")
        for c in r.get("citations") or []:
            if c.get("role") not in ("from", "with"):
                fail("K21", r.get("id"), f"role {c.get('role')!r}")
    for i in R["issues"]:
        if i.get("status") not in STATUS:
            fail("K21", i.get("id"), f"status {i.get('status')!r}")
        if i.get("closed_how") not in CLOSED_HOW:
            fail("K21", i.get("id"), f"closed_how {i.get('closed_how')!r}")
        for it in i.get("items") or []:
            if it.get("as") not in ("question", "rests"):
                fail("K21", i.get("id"), f"item as {it.get('as')!r}")
    for c in R["context"]:
        for e in c.get("entries") or []:
            if e.get("direction") not in DIRS:
                fail("K21", c.get("name"), f"direction {e.get('direction')!r}")

    # K01 identifiers resolve; K02 words verbatim
    for p in R["parts"]:
        if p["statement"] not in S:
            fail("K01", p["statement"], "part of an unknown statement")
        elif p["statement"] in stmts_in:
            for w in words_of(p):
                if not found(S[p["statement"]], w):
                    fail("K02", p["statement"], f"part words {w[:50]!r}")
    for r in R["requirements"]:
        for c in r.get("citations") or []:
            if c.get("statement"):
                if c["statement"] not in S:
                    fail("K01", r["id"], c["statement"])
                elif req_in(r):
                    for w in words_of(c):
                        if not found(S[c["statement"]], w):
                            fail("K02", r["id"], f"{c['statement']}: {w[:50]!r}")
            elif c.get("item") and not any(M.item_key(i) == c["item"] for i in R["items"]):
                fail("K01", r["id"], c["item"])
        for a in r.get("answers") or []:
            if a not in R["ISS"]:
                fail("K01", r["id"], a)
        for s in (r.get("withdrawn") or {}).get("successors") or []:
            if s not in R["REQ"]:
                fail("K01", r["id"], f"successor {s}")
    for i in R["issues"]:
        for it in i.get("items") or []:
            ref = it.get("ref", "")
            k = M.ref_kind(ref)
            if k == "statement":
                if ref not in S:
                    fail("K01", i["id"], ref)
                else:
                    for w in words_of(it):
                        if not found(S[ref], w):
                            fail("K02", i["id"], f"{ref}: {w[:50]!r}")
            elif k == "requirement":
                if ref not in R["REQ"]:
                    fail("K01", i["id"], ref)
                elif not M.live(R["REQ"][ref]) and M.not_closed(i) and it.get("as") == "question":
                    fail("K01", i["id"], f"{ref} withdrawn")
            elif k == "context":
                row = ref[8:].split(".")[0]
                if row not in R0["CTX"]:
                    fail("K01", i["id"], ref)
                elif row not in R["CTX"] and M.not_closed(i) and it.get("as") == "question":
                    fail("K01", i["id"], f"{ref} dropped")
            elif k == "condition" and ref[10:] in R0["COND"] and ref[10:] not in R["COND"]:
                if M.not_closed(i) and it.get("as") == "question":
                    fail("K01", i["id"], f"{ref} dropped")
            elif M.content_of(R, ref) is None and k not in ("name",):
                fail("K01", i["id"], ref)
        if i.get("proposes") and i["proposes"].get("requirement") not in R["REQ"]:
            fail("K01", i["id"], f"proposes {i['proposes'].get('requirement')}")

    # K03 identifiers
    seen = {}
    for kind, key in (("requirements", "id"), ("issues", "id"), ("statements", "id"), ("findings", "id")):
        for x in R[kind]:
            if x.get(key) in seen:
                fail("K03", x.get(key), f"given twice ({seen[x.get(key)]}, {kind})")
            seen[x.get(key)] = kind
    for x in R["requirements"]:
        if not re.fullmatch(r"R-[0-9a-f]{4}", x.get("id", "")):
            fail("K03", x.get("id"), "requirement identifier form")
    for x in R["issues"]:
        if not re.fullmatch(r"I-[0-9a-f]{4}", x.get("id", "")):
            fail("K03", x.get("id"), "issue identifier form")
    for gone in sorted((history_ids or set()) - set(seen)):
        fail("K03", gone, "given earlier, missing now")

    # K04 coverage; K05 from in requirement part; K06 ground
    for p in R["parts"]:
        sid = p["statement"]
        if sid not in stmts_in or sid not in S:
            continue
        w = words_of(p)
        if p.get("type") == "requirement":
            reached = any(c.get("role") == "from" and c.get("statement") == sid and store.overlaps(S[sid], words_of(c), w)
                          for r in SET for c in r.get("citations") or [])
            if not reached and not M.in_question(R, sid, w):
                fail("K04", sid, f"requirement part not reached: {w[0][:50]!r}")
            g, names = p.get("ground"), p.get("names") or []
            if g is None:
                if not M.in_question(R, sid, w):
                    fail("K06", sid, f"empty ground, not asked: {w[0][:50]!r}")
            elif g == "external need":
                if not any(n in ctxnames for n in names):
                    fail("K06", sid, f"external need names {names}")
            elif g == "imposed":
                if not names or not all(n in S or n.startswith("start:") for n in names):
                    fail("K06", sid, f"imposed evidence {names}")
            elif g == "ruled":
                if not any(n in R["ISS"] and R["ISS"][n].get("answer") for n in names):
                    fail("K06", sid, f"ruled names {names}")
    for it in R["items"]:
        if M.usable(it) and it.get("type") == "requirement" and it.get("figure") in stmts_in:
            k = M.item_key(it)
            if not any(c.get("role") == "from" and c.get("item") == k for r in SET for c in r.get("citations") or []) \
                    and not M.ref_in_question(R, "item:" + k):
                fail("K04", k, "requirement reading item not reached")
    for r in LIVE:
        if not req_in(r):
            continue
        froms = [c for c in r.get("citations") or [] if c.get("role") == "from"]
        ok = False
        for c in froms:
            if c.get("statement") in S:
                reqp = [p for p in R["PARTS"].get(c["statement"], []) if p.get("type") == "requirement"]
                lies = any(store.overlaps(S[c["statement"]], words_of(p), words_of(c)) for p in reqp) and words_of(c)
                if not lies:
                    fail("K05", r["id"], f"{c['statement']} words in no requirement part")
                src = next((x for x in R["sources"] if x.get("id") == S[c["statement"]].get("source")), None)
                if lies and all(found(S[c["statement"]], w) for w in words_of(c)) and (not src or src.get("analysed", True)):
                    ok = True
            elif c.get("item"):
                itm = next((i for i in R["items"] if M.item_key(i) == c["item"]), None)
                if not itm or not M.usable(itm) or itm.get("type") != "requirement":
                    fail("K05", r["id"], f"{c['item']}: not a usable reading item typed requirement")
                else:
                    ok = True
        if not ok and not r.get("answers") and r["id"] not in P:
            fail("K04", r["id"], "no `from` citation that resolves, no answer, not proposed")

    # K07 open parts, undecided / not stated fields, unconfirmed sameness
    for p in R["parts"]:
        if p.get("type") == "open" and p["statement"] in stmts_in and not M.in_question(R, p["statement"], words_of(p)):
            fail("K07", p["statement"], f"open part without issue: {words_of(p)[0][:50]!r}")
    for c in R["context"]:
        base = "context:" + c["name"]
        need = []
        if c.get("status") == "undecided":
            need.append(base)
        if c.get("side") == "undecided":
            need.append(base + ".side")
        if c.get("port") == "not stated":
            need.append(base + ".port")
        if c.get("far_end") == "not stated":
            need.append(base + ".far_end")
        if any(e.get("direction") == "not stated" for e in c.get("entries") or []):
            need.append(base + ".entries")
        if any(g.get("status") == "not stated" for g in c.get("governing") or []):
            need.append(base + ".governing")
        if any(o.get("sameness") == "unsure" for o in c.get("other_names") or []):
            need.append(base + ".other_names")
        for n in need:
            if not (M.ref_in_question(R, n) or M.ref_in_question(R, base)):
                fail("K07", c["name"], f"{n[len(base):] or 'row'} without an issue not closed")
    for d in R["conditions"]:
        if d.get("status") == "undecided" and not M.ref_in_question(R, "condition:" + d["dimension"]):
            fail("K07", d["dimension"], "undecided condition row without an issue not closed")

    # K08 names of rows
    for p in R["parts"]:
        if p["statement"] not in stmts_in:
            continue
        names = p.get("names") or []
        if p.get("type") == "requirement" and p.get("ground") == "external need" and not any(
                n in iface or n in outside for n in names):
            fail("K08", p["statement"], f"external need names no interface row or outside element: {names}")
        if p.get("type") == "context" and p.get("kind") == "interface condition" and not any(n in iface for n in names):
            fail("K08", p["statement"], f"interface condition names no interface row: {names}")
    for c in R["context"]:
        if c.get("part") == "interface":
            if not c.get("far_end"):
                fail("K08", c["name"], "no far end")
            if any(not e.get("direction") for e in c.get("entries") or []):
                fail("K08", c["name"], "an entry without direction")
        basis_text = " ".join(M.stmt_all(S[b]) for b in c.get("basis") or [] if b in S)
        basis_text += " " + " ".join(s.get("words", "") for s in R["start"] for b in c.get("basis") or [] if b == "start:" + s.get("field"))
        for o in c.get("other_names") or []:
            n = o.get("name")
            sam = o.get("sameness")
            where = M.stmt_all(S[sam]) if sam in S else basis_text
            if n and sam != "unsure" and n not in where and n not in basis_text:
                fail("K08", c["name"], f"name {n!r} not found in what the row cites")
        if c.get("basis") and c["name"] not in basis_text and not any(b.startswith("start:") or b.startswith("I-") for b in c["basis"]):
            fail("K08", c["name"], "row name not found in what the row cites")

    # K09 not held depends on undecided field
    undecided = {c["name"] for c in R["context"] if c.get("status") == "undecided" or c.get("side") == "undecided"}
    undecided |= {d["dimension"] for d in R["conditions"] if d.get("status") == "undecided"}
    for r in SET:
        if not req_in(r) or r["id"] in H:
            continue
        deps = set(M.where_dims(r.get("text"))) & undecided
        for c in r.get("citations") or []:
            if c.get("role") == "from" and c.get("statement"):
                for p in R["PARTS"].get(c["statement"], []):
                    if store.overlaps(S.get(c["statement"]), words_of(p), words_of(c)):
                        deps |= set(p.get("names") or []) & undecided
        if deps:
            fail("K09", r["id"], f"depends on undecided {sorted(deps)}, not held")

    # K10 proposals
    cnt = {}
    for i in R["issues"]:
        if i.get("proposes"):
            cnt.setdefault(i["proposes"]["requirement"], []).append(i["id"])
    for rid, iids in cnt.items():
        if len(iids) > 1:
            fail("K10", rid, f"proposed by {iids}")
    for r in LIVE:
        if not req_in(r):
            continue
        froms = [c for c in r.get("citations") or [] if c.get("role") == "from"]
        if r["id"] in P and froms:
            fail("K10", r["id"], "proposal with a `from` citation")
        if r["id"] not in P and not froms and not r.get("answers"):
            fail("K10", r["id"], "no `from` citation and no answer")

    # K11 markers, figure only
    for rid, iid in M.markers(R):
        if not req_in(R["REQ"][rid]):
            continue
        i = R["ISS"].get(iid)
        if not i or not M.not_closed(i):
            fail("K11", rid, f"marker names {iid}, not an issue not closed")
        elif iid not in H.get(rid, []):
            fail("K11", rid, f"marker issue {iid} does not have the requirement in question")
    for r in SET:
        if req_in(r) and M.figure_only(R, r) and r["id"] not in H and not r.get("answers"):
            fail("K11", r["id"], "figure only, not in question, cites no answer")

    # K12 V2 blocks complete
    import views
    for blk in views.v2_blocks(R):
        for it in blk["items"]:
            if it.get("content") is None:
                fail("K12", blk["issue"], f"{it['ref']} shown without content")

    # K13 form
    for r in SET:
        if req_in(r):
            for why in form_failures(R, r, outside_names):
                fail("K13", r["id"], why)

    # K14 no requirement names another; rows used
    for r in LIVE:
        if re.search(r"\bR-[0-9a-f]{4}\b", r.get("text", "")):
            fail("K14", r["id"], "names another requirement")
    named = {n for p in R["parts"] for n in p.get("names") or []}
    named |= {d for r in SET for d in M.where_dims(r.get("text"))}
    for c in R["context"]:
        if c.get("part") == "interface" and c["name"] not in named and not c.get("why_not") and not _rested_use(R, "context:" + c["name"]):
            fail("K14", c["name"], "interface row used by nothing and nothing says why")
    for d in R["conditions"]:
        if d["dimension"] not in named and not d.get("why_not") and not _rested_use(R, "condition:" + d["dimension"]):
            fail("K14", d["dimension"], "condition row used by nothing and nothing says why")

    # K15 readers
    writer_of = writers(R)
    readers = {}
    for rd in R["readings"]:
        h = rd["header"]
        who = (h.get("by") or {}).get("instance")
        for x in rd["results"]:
            it = x.get("item")
            if h.get("kind") in ("source", "requirement", "figure", "context", "third"):
                if who and who in writer_of.get(it, set()):
                    fail("K15", it, f"{h.get('kind')} reading {rd['file']} by its writer {who}")
                if h.get("kind") == "third" and who in readers.get(it, set()):
                    fail("K15", it, f"third reading by an earlier reader {who}")
            if h.get("kind") != "third":
                readers.setdefault(it, set()).add(who)

    # K16 A10 list
    names = M.a10_names(R)
    if names:
        pats = [store.name_re(n) for n in names]
        for r in SET:
            if req_in(r) and not any(p.search(r.get("text", "") + " " + M.cited_words(R, r)) for p in pats):
                fail("K16", r["id"], "in no name's selection")
        for p in R["parts"]:
            if p.get("type") == "requirement" and p["statement"] in stmts_in and not any(
                    pt.search(" ".join(words_of(p))) for pt in pats):
                fail("K16", p["statement"], f"requirement part in no name's selection: {words_of(p)[0][:40]!r}")
    elif SET:
        fail("K16", "A10", "no A10 list")

    # K17 superseded sources
    sup = {s["id"] for s in R["sources"] if s.get("superseded_by")}
    for s in R["statements"]:
        if s.get("source") in sup:
            cited = any(c.get("statement") == s["id"] for r in LIVE for c in r.get("citations") or [])
            if cited:
                fail("K17", s["id"], "statement of a superseded source version still cited")

    # K18 verbatim words of the authority
    for i in R["issues"]:
        a = i.get("answer")
        if a:
            why = span_failure(ws, a)
            if why:
                fail("K18", i["id"], why)
            if not a.get("words"):
                fail("K18", i["id"], "answer without words")
    for a in R["approvals"]:
        why = span_failure(ws, a)
        if why:
            fail("K18", a.get("revision"), why)

    # K19 tags
    for a in R["approvals"]:
        try:
            sha = store.resolve(ws, a["revision"])
            if a.get("commit") and sha != a["commit"]:
                fail("K19", a["revision"], f"tag moved: {a['commit'][:8]} -> {sha[:8]}")
        except store.Refused:
            fail("K19", a.get("revision"), "tag missing")
    for rd in R["readings"]:
        t = rd["header"].get("tag")
        if t:
            try:
                store.resolve(ws, t)
            except store.Refused:
                fail("K19", rd["file"], f"tag {t} missing")

    # K20 issue content
    for i in R["issues"]:
        if i["id"] not in {x["id"] for x in R["issues"]} or (scope and not any(
                it.get("ref") in stmts_in or it.get("ref") in (reqs_scope or ()) for it in i.get("items") or [])):
            continue
        for it in i.get("items") or []:
            ref = it.get("ref", "")
            if ref.lower() in ("all", "") or re.fullmatch(r"(chapter|section|§)\s*[\d.]+.*", ref, flags=re.I):
                fail("K20", i["id"], f"names {ref!r}, not an identifier")
        if M.not_closed(i) and not i.get("remark"):
            an = i.get("analysis") or ""
            if "left open or deferred" not in an.lower():
                fail("K20", i["id"], "analysis lists no `left open or deferred`")

    # K22 listing
    for src in R["sources"]:
        if not src.get("analysed", True) or not src.get("file"):
            continue
        f = Path(ws) / src["file"]
        if not f.is_file():
            fail("K22", src["id"], f"source file {src['file']} missing")
            continue
        raw = f.read_bytes()
        if src.get("sha256") and store.sha256(raw) != src["sha256"]:
            fail("K22", src["id"], "source file differs from the listed version")
            continue
        import listing
        mine = [s for s in R["statements"] if s.get("source") == src["id"]]
        lf, _ = listing.listing_checks(raw, mine)
        for k, v in lf.items():
            for x in v:
                fail("K22", src["id"], f"{k}: {x}")
    # K23 settlement of reading differences (§7.3 "A difference"), each against the records the reading was compared with
    for item, why in settlement_failures(ws, R, stmts_in, reqs_scope):
        fail("K23", item, why)
    return F


def compare_revision(R, rd):
    """The revision a reading's differences are computed against (None: the records as they now stand). `reading compare`
    and K23 use the same one (CA-1: the difference list a writer settles is the one the check counts)."""
    h = rd["header"]
    if h.get("kind") == "figure":
        # the second reading is made blind, possibly before reading 1 is recorded: the items are compared as they now stand
        return None
    if h.get("kind") == "context":
        # the blind draft is read before draft 1 exists at its revision: the drafts are compared as put to the confirmation
        # (the first confirmation's commit), and before A4 as they now stand
        conf = [a for a in R.get("approvals") or [] if a.get("kind") == "confirmation" and a.get("commit")]
        return conf[0]["commit"] if conf else None
    return h.get("revision")


# what K23 accepts as the settlement of each case (§7.3 "A difference"), printed by `reading compare` and in the CLI reference
SETTLE_FORM = {
    "required by the reader only": "a `requirement` part on the words with `added_by_reading`, the writer's other part on them cut",
    "required by the writer only": "the writer's `requirement` part kept, or removed only on a recorded answer to an issue holding the words in question",
    "the reader's undecided": "an `open` part on the words and an issue not closed holding them `as: question`",
    "words a closed issue has in question": "a settlement record (no further condition)",
    "unsure in a reading": "the figure item recorded `unsure` (not usable)",
    "one reading only": "the figure item recorded `unsure` (not usable)",
    "context": "an issue with the row in question (`ref` `context:<name>`), or for a row of the second draft only, quoting its name",
    "requirement": "`settled` beginning `corrected` (text corrected once, then read again) or `issue I-xxxx` where that issue names the requirement in its items",
    "other": "a settlement record for the reading, item and difference",
}


def settle_form(rd, d):
    kind = d["difference"]
    if kind in SETTLE_FORM:
        return SETTLE_FORM[kind]
    if rd["header"].get("kind") == "context" and kind.startswith(("row in one draft only", "different")):
        return SETTLE_FORM["context"]
    if rd["header"].get("kind") in ("requirement", "third") and not kind.startswith("method"):
        return SETTLE_FORM["requirement"]
    return SETTLE_FORM["other"]


def settlement_failures(ws, R, stmts_in=None, reqs_scope=None):
    import readings as RD
    out = []
    cache = {}
    sett = R["settlements"]
    for rd in R["readings"]:
        h = rd["header"]
        if h.get("kind") not in ("source", "requirement", "figure", "context", "third"):
            continue
        rev = compare_revision(R, rd)
        if rev not in cache:
            cache[rev] = store.load(ws, rev) if rev else R
        diffs = RD.compare(ws, cache[rev], rd)
        names = {rd["file"], h.get("reading"), rd["file"][:-6] if rd["file"].endswith(".jsonl") else rd["file"]}
        for d in diffs:
            it = d["item"]
            if stmts_in is not None and it in R["S"] and it not in stmts_in:
                continue
            if reqs_scope is not None and it in R["REQ"] and it not in reqs_scope:
                continue  # a requirement of another unit (CA-9, unit 11.3: K23 over the unit listed unit 6.1's)
            why = difference_failure(R, rd, d, sett)
            if why:
                out.append((it, why))
    return out


def difference_failure(R, rd, d, sett=None):
    """What K23 finds missing for one difference of a reading, or None when it is settled."""
    h = rd["header"]
    names = {rd["file"], h.get("reading"), rd["file"][:-6] if rd["file"].endswith(".jsonl") else rd["file"]}
    it = d["item"]
    kind = d["difference"].split(":")[0]
    recs = [x for x in (R["settlements"] if sett is None else sett) if x.get("reading") in names and x.get("item") == it
            and str(x.get("difference", "")).startswith(kind)]
    if not recs:
        return f"{rd['file']}: {d['difference']} {d.get('words') or ''!s:.40} — no settlement recorded"
    why = _settled_mechanically(R, d, recs, rd)
    return f"{rd['file']}: {d['difference']} — {why}" if why else None


def _settled_mechanically(R, d, recs, rd):
    """None when the records show the settlement §7.3 names for this case; else what is missing."""
    it, kind = d["item"], d["difference"]
    s = R["S"].get(it)
    words = d.get("words") or ""
    parts = R["PARTS"].get(it, [])
    if s and d.get("at"):
        a0, a1 = d["at"]
        on = [p for p in parts if any(x0 < a1 and a0 < x1 for x0, x1 in store.spans(s, words_of(p)))]
    else:
        on = [p for p in parts if s and store.overlaps(s, words_of(p), [words])]
    if kind == "required by the reader only":
        added = [p for p in on if p.get("type") == "requirement" and p.get("added_by_reading")]
        if not added:
            return "no requirement part on these words marked as added by the reading"
        others = [p for p in on if p.get("type") != "requirement"]
        if others:
            return "the writer's part of another type on these words is not cut"
        return None
    if kind == "required by the writer only":
        if any(p.get("type") == "requirement" for p in on):
            return None
        if any(i.get("answer") and not i["answer"].get("deferral") and any(
                x.get("ref") == it and x.get("as") == "question" and store.overlaps(s, words_of(x), [words])
                for x in i.get("items") or []) for i in M.issues_on(R, it)):
            return None
        return "the writer's requirement part removed without an answer"
    if kind == "the reader's undecided":
        if not any(p.get("type") == "open" for p in on):
            return "no `open` part on these words"
        if not any(M.not_closed(i) and any(x.get("ref") == it and x.get("as") == "question" and
                   store.overlaps(s, words_of(x), [words]) for x in i.get("items") or []) for i in R["issues"]):
            return "the `open` part has no issue that is not closed"
        return None
    if kind == "words a closed issue has in question":
        return None
    if kind in ("unsure in a reading", "one reading only"):
        if any(i.get("figure") == it and i.get("fact") == d.get("fact") and M.usable(i) for i in R["items"]):
            return "the item is still recorded usable, not `unsure`"
        return None
    if kind.startswith(("row in one draft only", "different")) and rd["header"].get("kind") == "context":
        def on_row(i):
            q = [x for x in i.get("items") or [] if x.get("as") == "question" and str(x.get("ref", "")).startswith("context:")]
            if any(x["ref"].split(".")[0] == "context:" + it for x in q):
                return True
            # a row of the second draft only has no row to name: the issue has a context row in question and quotes its name
            return it not in {c["name"] for c in R["context"]} and q and it in json.dumps(
                [i.get("question"), i.get("analysis"), [x.get("words") for x in i.get("items") or []]], ensure_ascii=False)
        if not any(on_row(i) for i in R["issues"]):
            return "no issue has the row in question"
        return None
    if rd["header"].get("kind") in ("requirement", "third") and not kind.startswith("method"):
        for x in recs[-1:]:  # the latest settlement of the difference stands
            st = str(x.get("settled", ""))
            m = re.match(r"issue (I-[0-9a-f]{4})", st)
            if m:
                i = R["ISS"].get(m.group(1))
                if not i or not any(y.get("ref") == it for y in i.get("items") or []):
                    return f"{m.group(1)} does not name {it}"
                return None
            if st.startswith("corrected"):
                return None
        return "settled neither by a correction nor by an issue"
    return None


def _rested_use(R, ref):
    return any(M.not_closed(i) and any(it.get("ref") == ref and it.get("as") == "rests" for it in i.get("items") or [])
               for i in R["issues"])


def writers(R):
    """{item: {writer instances}} for parts, figure items, context drafts and requirements."""
    out = {}
    for p in R["parts"]:
        out.setdefault(p["statement"], set()).add((p.get("by") or {}).get("instance"))
    for it in R["items"]:
        out.setdefault(it.get("figure"), set()).add((it.get("by") or {}).get("instance"))
        out.setdefault(M.item_key(it), set()).add((it.get("by") or {}).get("instance"))
    for c in R["context"]:
        out.setdefault("context:" + c["name"], set()).add((c.get("by") or {}).get("instance"))
    for r in R["requirements"]:
        out.setdefault(r["id"], set()).add((r.get("by") or {}).get("instance"))
    return out


def span_failure(ws, rec):
    """The words are exactly the span of the kept input they name."""
    if "input" not in rec:
        return "no kept input named"
    p = Path(ws) / "syr" / "inputs" / rec["input"]
    if not p.is_file():
        return f"kept input {rec['input']} missing"
    t = p.read_text(encoding="utf-8")
    s, e = rec.get("span") or (None, None)
    if s is None or not (0 <= s < e <= len(t)):
        return "span outside the kept input"
    if rec.get("words") != t[s:e]:
        return "words differ from the span of the kept input"
    return None


HEDGE = ("expected", "typically", "best effort", "should", "approximately")


def form_failures(R, r, outside_names):
    out = []
    t = r.get("text", "")
    tt = store.MARKER.sub("", t)
    if len(re.findall(r"\bshall\b", tt)) != 1:
        out.append(f"{len(re.findall(r'shall', tt))} 'shall'")
    if re.search(r"[.!?]\s+[A-Z]", tt.rstrip(".").strip()):
        out.append("more than one sentence")
    if re.search(r"§|\babove\b|\bsee\b", tt, flags=re.I):
        out.append("section reference, 'above' or 'see'")
    if re.search(r"\S*\d\S* / \S|\S / \S*\d", tt) and not r.get("object"):
        out.append("' / ' between values")
    dims = M.where_dims(t)
    for m in re.finditer(r"\bWhere (.+?) is (.+?)(?:,| and |$)", t):
        d, alt = m.group(1), m.group(2)
        row = R["COND"].get(d)
        if not row or not any(alt == a or alt.startswith(a + " ") for a in row.get("alternatives") or []):
            out.append(f"'Where {d} is {alt}' not a dimension and alternative of the list")
    lead = re.match(r"^((?:(?:Where|When|While|If)\b[^,]*,\s*)*)(.*)$", t)
    body = lead.group(2)
    if re.search(r",\s*(Where|When|While|If)\b", body):
        out.append("a condition after the subject")
    m = re.match(r"^[Tt]he (.+?) shall\b", body)
    if m and any(holds_name(m.group(1), n) and m.group(1).strip() == n for n in outside_names):
        out.append(f"subject is an outside element: {m.group(1)}")
    hay = []
    for c in r.get("citations") or []:
        s = R["S"].get(c.get("statement"))
        if s:
            hay.append(M.stmt_all(s))
            hay += [M.stmt_all(R["S"][h]) for h in (s.get("headings") or []) + [s.get("header_row"), s.get("caption")] if h in R["S"]]
        if c.get("item"):
            hay.append(c["item"])
    for a in r.get("answers") or []:
        hay.append(((R["ISS"].get(a) or {}).get("answer") or {}).get("words") or "")
    hay = " ".join(hay)
    body_nums = store.MARKER.sub("", t) + " " + " ".join(" ".join(row) for row in (r.get("object") or {}).get("rows") or [])
    for num in sorted(set(re.findall(r"\d[\d,.]*\d|\d", re.sub(r"\b[RI]-[0-9a-f]{4}\b", "", body_nums)))):
        if num not in hay:
            out.append(f"number {num} in no cited words or answer")
    obj = r.get("object")
    if obj:
        cells = " ".join(" ".join(s.get("cells") or [s.get("text", "")]) for c in r.get("citations") or []
                         for s in [R["S"].get(c.get("statement"))] if s)
        for row in obj.get("rows") or []:
            for cell in row:
                if cell and cell not in cells:
                    out.append(f"cell {cell[:30]!r} found in no cited row")
    return out


def history_ids(ws):
    """Every requirement and issue identifier at every revision of the records."""
    ids = set()
    if store.head(ws) is None:
        return ids
    revs = store.git(ws, "log", "--format=%H", "--", store.REC).split()  # a failed log is refused, not an empty history
    for rev in revs:
        for f in ("requirements", "issues"):
            for line in store.read_file(ws, f"{store.REC}/{f}.jsonl", rev).splitlines():
                m = re.search(r'"id": "([RI]-[0-9a-f]{4})"', line)
                if m:
                    ids.add(m.group(1))
    return ids
