"""The derivable checks of process.md §9.2, each with its identifier; failures are what remains."""
import json
import re
from pathlib import Path

import model as M
import store
from store import found, holds_name, words_of

GROUNDS = {"external need", "imposed", "ruled", None}
KINDS = {"interface characteristic", "external constraint", "assumption", None}  # §5.3, revision 4
METHODS = {"test", "demonstration", "inspection", "analysis"}
STATUS = {"open", "closed"}  # the resolution of an issue (§2); its disposition is derived from its acts
DIRS = {"in", "out", "both", "not stated"}
CLOSED_HOW = {None, "applied", "source answers", "same items", "nothing in question"}
ROW_STATUS = {"draft", "confirmed", "undecided", "withdrawn"}
DISPOSITIONS = {"stands", "rejected", "changed"}
OWNERS = {"Method Engineering", "Agent Engineering"}
THIRD_KINDS = ("words added, changed or lost", "two properties in one", "part not carried", "typed against normative meaning",
               "not verifiable as written", "property stated twice", "question not raised")  # §11.3, each significant

# id: (statement, whole-source)
CHECKS = {
    "K01": ("every cited identifier exists and is not withdrawn unless the citing item is", True),
    "K02": ("every quoted word string is found verbatim in its statement", False),
    "K03": ("no identifier is given twice, and none ever given is missing", True),
    "K04": ("coverage (§3.4): every part whose current type is requirement reached, in question or `rejected`; every live requirement resolves, cites an answer or is proposed", False),
    "K05": ("every `from` citation lies in a part or names a usable reading item whose current type is requirement", False),
    "K06": ("every requirement part has a ground or is in question; every ground names an existing row or element, an evidence or an answered issue", False),
    "K07": ("every `open` part, `undecided` field, `not stated` field and unconfirmed-name sameness is in question in an issue not closed", True),
    "K08": ("`external need` names an interface row or outside element; `interface characteristic` an interface row; interface rows have far end and directions; row names found in what the row cites or marked `drafted`", True),
    "K09": ("no requirement that is not held depends on an `undecided` field", False),
    "K10": ("a proposal has no `from` citation, has a `with` citation that resolves and its derivation; none proposed twice; a live requirement no issue proposes has a `from` citation or an answer", False),
    "K11": ("every marker names an issue not closed that has the requirement in question; every `figure only` requirement is in question or cites an answer", False),
    "K12": ("every V2 block shows its question, the words it turns on with where each stands, the acts it rests on, its admissible answers with the open one marked and the recommendation with its rationale; every item it names resolves; every issue not closed is put or listed apart; the issues of one decision correspond one to one", True),
    "K13": ("form of a requirement (§6.3)", False),
    "K14": ("no live requirement names another; every interface and condition row is used, says why not, or is rested on by an issue asking about its use", True),
    "K15": ("no second or third reading of an item is by its writer; no third reading by an earlier reader", False),
    "K16": ("every requirement and requirement part lies in the selection of a name of the A10 list", True),
    "K17": ("every statement of a superseded source version is accounted for; approved content differing from the live one is listed", True),
    "K18": ("every answer, deferral and approval is a span of a kept input, verbatim", True),
    "K19": ("every tag an approval names exists and names the approval's revision", True),
    "K20": ("an issue names its items by identifier; its admissible answers are listed, each with what it changes, one marked as leaving it open or deferring it, the recommendation named", False),
    "K21": ("form of the records: fields and values in range", True),
    "K22": ("SYR.R16, SYR.R17: the listing of every analysed source", True),
    "K23": ("every difference of a reading is settled by the rule of §7.3 and its settlement recorded", False),
    "K24": ("every part and reading item in question in an issue closed by an answer has its disposition there; an issue is closed without an answer only with no act recorded, in a case of §8.3 and naming what it rests on", True),
    "K25": ("every deferral or forwarding records its disposing process or event and a condition for reconsideration the records can show; every act taken from an earlier act names the issue or record it was given on, and its words are found there", True),
    "K26": ("every finding reference names its owner, the owner's identifier and the items it affects; settled only by its owner's record naming a full revision", True),
    "K27": ("every revision identifier a record or a kept page names is full and resolves; a kept page is built again identically, or listed where its generator cannot run; a release tag names its approval's revision", True),
    "K28": ("every finding of a third reading records its kinds; every one that stands records whether its cause can recur, and its cause and selector where it can; every reading made again on a failed verification or new evidence records its occasion and is by a reader new to its items", True),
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

    CUR = M.current_parts(R)
    CURP = [p for ps in CUR.values() for p in ps]  # each part with its current type, kind and ground (§2, G1-07)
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
    for c in R0["context"] + R0["conditions"]:
        if c.get("status") not in ROW_STATUS:
            fail("K21", c.get("name") or c.get("dimension"), f"status {c.get('status')!r}")
    for f, key, why in R0.get("legacy") or []:
        fail("K21", key, f"{f}: {why}: a record in the form of revision 3, not migrated (migrate_rev4.py)")
    for p in R["parts"]:
        for x in p.get("rests_on") or []:
            if x == p["statement"] or x not in S:
                fail("K21", p["statement"], f"rests_on {x!r}: a statement outside the part's own")
    for i in R["issues"]:
        if i.get("status") == "closed" and i.get("closed_how") is None:
            fail("K21", i["id"], "closed without closed_how")
        for a in M.acts(i):
            if a.get("act") not in M.ACTS:
                fail("K21", i["id"], f"act {a.get('act')!r}")
            if a.get("chosen") and not any(x.get("label") == a["chosen"] for x in M.admissible(i)):
                fail("K21", i["id"], f"act names admissible answer {a['chosen']!r}, which the analysis does not list")
            for cnd in a.get("conditions") or []:
                if cnd.get("kind") not in M.CONDITION_KINDS:
                    fail("K21", i["id"], f"condition kind {cnd.get('kind')!r}")
        for x in M.admissible(i):
            for ch in x.get("changes") or []:
                if ch.get("how") not in M.HOW:
                    fail("K21", i["id"], f"admissible answer {x.get('label')}: change how {ch.get('how')!r}")
        for d in i.get("dispositions") or []:
            if d.get("disposition") not in DISPOSITIONS:
                fail("K21", i["id"], f"disposition {d.get('disposition')!r}")
            elif d["disposition"] == "changed" and d.get("type") not in M.TYPES | {None}:
                fail("K21", i["id"], f"disposition type {d.get('type')!r}")
        for p in M.proposals(i):
            if p.get("basis") not in ("implication", "gap"):
                fail("K21", i["id"], f"proposal basis {p.get('basis')!r}")
    for f in R["findings"]:
        if f.get("owner") not in OWNERS and "items_not_done" not in f:
            fail("K21", f.get("id"), f"owner {f.get('owner')!r}")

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
                    fail("K01", i["id"], f"{ref} withdrawn")
            elif k == "condition" and ref[10:] in R0["COND"] and ref[10:] not in R["COND"]:
                if M.not_closed(i) and it.get("as") == "question":
                    fail("K01", i["id"], f"{ref} withdrawn")
            elif M.content_of(R, ref) is None and k not in ("name",):
                fail("K01", i["id"], ref)
        for pr in M.proposals(i):
            if pr.get("requirement") not in R["REQ"]:
                fail("K01", i["id"], f"proposes {pr.get('requirement')}")
        for x in [(i.get("follows") or {}).get("issue")] + [d.get("issue") for d in i.get("same_decision") or []]:
            if x and x not in R["ISS"]:
                fail("K01", i["id"], f"names issue {x}")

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

    # K04 coverage; K05 from in requirement part; K06 ground (on the current type, kind and ground)
    for p in CURP:
        sid = p["statement"]
        if sid not in stmts_in or sid not in S:
            continue
        w = words_of(p)
        if p.get("type") == "requirement":
            reached = any(c.get("role") == "from" and c.get("statement") == sid and store.overlaps(S[sid], words_of(c), w)
                          for r in SET for c in r.get("citations") or [])
            if not reached and not M.in_question(R, sid, w) and p.get("disposition") != "rejected":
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
                if not any(n in R["ISS"] and M.answer_of(R["ISS"][n]) for n in names):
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
                reqp = [p for p in CUR.get(c["statement"], []) if p.get("type") == "requirement"]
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
    for p in CURP:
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
    for p in CURP:
        if p["statement"] not in stmts_in:
            continue
        names = p.get("names") or []
        if p.get("type") == "requirement" and p.get("ground") == "external need" and not any(
                n in iface or n in outside for n in names):
            fail("K08", p["statement"], f"external need names no interface row or outside element: {names}")
        if p.get("type") == "context" and p.get("kind") == "interface characteristic" and not any(n in iface for n in names):
            fail("K08", p["statement"], f"interface characteristic names no interface row: {names}")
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
        if c.get("basis") and c["name"] not in basis_text and not c.get("drafted") \
                and not any(b.startswith("start:") or b.startswith("I-") for b in c["basis"]):
            fail("K08", c["name"], "row name not found in what the row cites, nor marked `drafted`")
    for d in R["conditions"]:
        cited = " ".join(M.stmt_all(S[b]) for b in d.get("defined_by") or [] if b in S)
        cited += " " + " ".join(M.stmt_all(S[h]) for b in d.get("defined_by") or [] if b in S
                                for h in S[b].get("headings") or [] if h in S)
        if d.get("defined_by") and d["dimension"] not in cited and not d.get("drafted") and \
                not any(str(b).startswith(("start:", "I-")) for b in d["defined_by"]):
            fail("K08", d["dimension"], "condition row name not found in what the row cites, nor marked `drafted`")

    # K09 not held depends on undecided field
    undecided = {c["name"] for c in R["context"] if c.get("status") == "undecided" or c.get("side") == "undecided"}
    undecided |= {d["dimension"] for d in R["conditions"] if d.get("status") == "undecided"}
    for r in SET:
        if not req_in(r) or r["id"] in H:
            continue
        deps = set(M.where_dims(r.get("text"))) & undecided
        for c in r.get("citations") or []:
            if c.get("role") == "from" and c.get("statement"):
                for p in CUR.get(c["statement"], []):
                    if store.overlaps(S.get(c["statement"]), words_of(p), words_of(c)):
                        deps |= set(p.get("names") or []) & undecided
        if deps:
            fail("K09", r["id"], f"depends on undecided {sorted(deps)}, not held")

    # K10 proposals
    cnt = {}
    for i in R["issues"]:
        for pr in M.proposals(i):
            cnt.setdefault(pr.get("requirement"), []).append(i["id"])
            r = R["REQ"].get(pr.get("requirement"))
            if not r or not M.live(r) or not M.not_closed(i) or not req_in(r):
                continue
            withs = [c for c in r.get("citations") or [] if c.get("role") == "with" and c.get("statement") in S
                     and words_of(c) and all(found(S[c["statement"]], w) for w in words_of(c))]
            if not withs:
                fail("K10", r["id"], "proposal without a `with` citation that resolves (§6.5)")
            if not str(pr.get("derivation") or "").strip():
                fail("K10", r["id"], f"proposal of {i['id']} without its derivation (§6.5)")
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

    # K12 the V2 page (§9.2): computed on the batch V2 would put at this revision
    import views
    for item, why in views.v2_failures(ws, R):
        fail("K12", item, why)

    # K13 form
    for r in SET:
        if req_in(r):
            for why in form_failures(R, r, outside_names):
                fail("K13", r["id"], why)

    # K14 no requirement names another; rows used
    for r in LIVE:
        if re.search(r"\bR-[0-9a-f]{4}\b", r.get("text", "")):
            fail("K14", r["id"], "names another requirement")
    named = {n for p in CURP for n in p.get("names") or []}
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
        for p in CURP:
            if p.get("type") == "requirement" and p.get("disposition") != "rejected" and p["statement"] in stmts_in and not any(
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

    # K18 verbatim words of the authority: every act, approval, tailoring and departure
    for i in R["issues"]:
        for a in M.acts(i):
            why = span_failure(ws, a)
            if why:
                fail("K18", i["id"], f"{a.get('act')}: {why}")
            if not a.get("words"):
                fail("K18", i["id"], f"{a.get('act')} without words")
            if a.get("disposing") and a["disposing"] not in (a.get("words") or ""):
                fail("K18", i["id"], "the disposing process or event is not in the authority's words")
    for a in R["approvals"]:
        why = span_failure(ws, a)
        if why:
            fail("K18", a.get("revision"), why)
    for t in R["topics"]:
        if t.get("tailoring"):
            why = span_failure(ws, t["tailoring"])
            if why:
                fail("K18", f"topic:{t.get('topic')}", why)
    for d in R["departures"]:
        why = span_failure(ws, d)
        if why:
            fail("K18", d.get("id"), why)

    # K19 tags: an approval's tag names its revision (rev 4: the revision is the full identifier; the tag is a name, H7).
    # A reading's tag is the skill's working name, which no record relies on (G1-16): not checked.
    for a in R["approvals"]:
        t = a.get("tag") or (a.get("revision") if not FULL.fullmatch(str(a.get("revision", ""))) else None)
        if not t:
            continue
        want = a.get("commit") or (a.get("revision") if FULL.fullmatch(str(a.get("revision", ""))) else None)
        try:
            sha = store.resolve(ws, t)
            if want and sha != want:
                fail("K19", t, f"tag moved: {want[:8]} -> {sha[:8]}")
        except store.Refused:
            fail("K19", t, "tag missing")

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
            adm = M.admissible(i)
            if not adm:
                fail("K20", i["id"], "no admissible answers listed")
                continue
            if not M.open_answer(i):
                fail("K20", i["id"], "no admissible answer marked as leaving the issue open or deferring it (§8.1)")
            nochange = [x.get("label") for x in adm if "changes" not in x]
            if nochange:
                fail("K20", i["id"], f"admissible answers without what they change: {nochange} (§8.1, §10 Issue raised)")
            rec = (i.get("recommended") or {}).get("label")
            if not any(x.get("label") == rec for x in adm):
                fail("K20", i["id"], "no recommendation naming an admissible answer")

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

    # K24 dispositions at the issue; closure without an answer (§8.3, §9.2; G1-06, G1-22)
    for i in R0["issues"]:
        if i.get("status") != "closed":
            continue
        how = i.get("closed_how")
        q = [x for x in i.get("items") or [] if x.get("as") == "question"]
        if how == "applied":
            disp = i.get("dispositions") or []
            for x in q:
                ref = x.get("ref", "")
                k = M.ref_kind(ref)
                if k == "statement" and R["PARTS"].get(ref):
                    if not any(d.get("ref") == ref and store.overlaps(S.get(ref), words_of(d), words_of(x)) for d in disp):
                        fail("K24", i["id"], f"{ref}: a part in question without its disposition")
                elif k == "item" and any(M.item_key(t) == ref[5:] for t in R["items"]):
                    if not any(d.get("ref") == ref for d in disp):
                        fail("K24", i["id"], f"{ref}: a reading item in question without its disposition")
            for d in disp:
                if not any(x.get("ref") == d.get("ref") for x in q):
                    fail("K24", i["id"], f"disposition of {d.get('ref')}, which the issue does not have in question")
        elif how in ("source answers", "same items", "nothing in question"):
            if M.acts(i):
                fail("K24", i["id"], f"closed without an answer ({how}) although an act of the project authority is recorded")
            on = i.get("closed_on") or []
            if not on:
                fail("K24", i["id"], f"closed ({how}) without naming what the closure rests on")
            elif how == "source answers" and not all(x in S for x in on):
                fail("K24", i["id"], "closed as answered by the source without naming the quoted statement")
            elif how == "same items":
                o = R0["ISS"].get(on[0])
                if not o or not M.not_closed(o):
                    fail("K24", i["id"], f"closed as the same items as {on[0]}, which is not an issue not closed")
                else:
                    oq = [y for y in o.get("items") or [] if y.get("as") == "question"]
                    for x in q:
                        if not any(y.get("ref") == x.get("ref") and store.overlaps(S.get(x.get("ref")), words_of(y), words_of(x))
                                   for y in oq):
                            fail("K24", i["id"], f"{x.get('ref')} is not in question in {o['id']}")
            elif how == "nothing in question":
                if not q:
                    fail("K24", i["id"], "an issue that had nothing in question is never closed as having nothing in question")
                for x in q:
                    if not _gone(R0, x.get("ref", "")):
                        fail("K24", i["id"], f"{x.get('ref')} is neither withdrawn by an applied answer nor gone from the sources")

    # K25 deferrals, forwardings and acts taken from an earlier act (§8.3, §8.4; G1-19, G1-26)
    for i in R0["issues"]:
        for a in M.acts(i):
            if a.get("act") in ("deferral", "forwarding"):
                if not str(a.get("disposing") or "").strip():
                    fail("K25", i["id"], f"{a['act']} without its disposing process or event")
                if not [c for c in a.get("conditions") or [] if c.get("kind") in M.CONDITION_KINDS]:
                    fail("K25", i["id"], f"{a['act']} without a condition for reconsideration the records can show")
            if a.get("from"):
                why = _earlier_act_failure(R0, i, a)
                if why:
                    fail("K25", i["id"], why)

    # K26 finding references (§3.1, §8.2; G1-20, G1-21)
    for f in R0["findings"]:
        if f.get("owner") not in OWNERS:
            fail("K26", f.get("id"), "no owner, Method Engineering or Agent Engineering")
        if not str(f.get("owner_id") or "").strip():
            fail("K26", f.get("id"), "no owner's identifier of the finding")
        if not f.get("items"):
            fail("K26", f.get("id"), "names no item of the project (such a finding stays in its owner's record only)")
        sb = f.get("settled_by")
        if sb and (not re.fullmatch(r"[0-9a-f]{40}", str(sb.get("revision", ""))) or not sb.get("record")):
            fail("K26", f.get("id"), "settled without the owner's record naming the full revision that settles it")

    # K27 revision identifiers (§9.2, H7; G1-16, G1-17)
    for item, why in revision_failures(ws, R0):
        fail("K27", item, why)

    # K28 third readings, standing findings, readings made again on a new occasion (§7.3, §11.3; G1-37, G1-40)
    for item, why in third_failures(ws, R0):
        fail("K28", item, why)
    return F


def _gone(R, ref):
    """An item no longer to decide (§8.3 case 3): withdrawn by an applied answer, or gone from every analysed source version.
    An item the agent withdrew, merged or split by its own act does not count."""
    k = M.ref_kind(ref)
    if k == "requirement":
        r = R["REQ"].get(ref)
        return bool(r and r.get("withdrawn") and r["withdrawn"].get("reason") in ("rejected by an answer", "source statement removed"))
    if k == "statement":
        s = R["S"].get(ref)
        if not s:
            return True
        src = next((x for x in R["sources"] if x.get("id") == s.get("source")), {})
        return bool(src.get("superseded_by"))
    if k == "context":
        c = R["CTX"].get(ref[8:].split(".")[0])
        return bool(c and c.get("status") == "withdrawn" and c.get("issue"))
    if k == "condition":
        c = R["COND"].get(ref[10:])
        return bool(c and c.get("status") == "withdrawn" and c.get("issue"))
    return False


def _earlier_act_failure(R, i, a):
    """An act taken from an earlier act's words: names the issue or record it was given on, and its words, who and when are
    found there (§8.4 "From an earlier act")."""
    src = a["from"]
    if src == i["id"]:
        return "an act taken from the issue's own act"
    if src in R["ISS"]:
        for b in M.acts(R["ISS"][src]):
            if a.get("words") and a["words"] in (b.get("words") or "") and (a.get("who"), a.get("when")) == (b.get("who"), b.get("when")):
                return None
        return f"act taken from {src}: its words, who and when are not those of an act recorded there"
    for x in R["approvals"]:
        if src in (x.get("revision"), x.get("commit"), x.get("tag")):
            if a.get("words") and a["words"] in (x.get("words") or "") and (a.get("who"), a.get("when")) == (x.get("who"), x.get("when")):
                return None
            return f"act taken from the approval at {src}: its words, who and when are not that act's"
    if src.startswith("start:"):
        for x in R["start"]:
            if x.get("field") == src[6:] and a.get("words") and a["words"] in (x.get("words") or ""):
                return None
    return f"act taken from {src}: names no issue or record whose words hold it"


FULL = re.compile(r"[0-9a-f]{40}")


def revision_failures(ws, R):
    out = []
    tags = set(store.git(ws, "tag", "-l", check=False).split())
    for x in R["start"]:
        if x.get("field") == "methodology" and not FULL.fullmatch(str(x.get("revision", ""))):
            out.append(("start:methodology", f"methodology revision {x.get('revision')!r} not a full identifier"))
    for a in R["approvals"]:
        rev = str(a.get("revision", ""))
        if not FULL.fullmatch(rev):
            out.append((rev, f"{a.get('kind')} names its revision {rev!r}, not by its full identifier"))
        else:
            try:
                if store.resolve(ws, rev) != rev:
                    out.append((rev, "revision does not resolve to itself"))
            except store.Refused:
                out.append((rev, "revision not in the kept history"))
        if a.get("kind") == "release" and a.get("tag"):
            try:
                if store.resolve(ws, a["tag"]) != rev:
                    out.append((a["tag"], f"release tag does not name the approved revision {rev[:12]}"))
            except store.Refused:
                out.append((a["tag"], "release tag missing"))
    for i in R["issues"]:
        for a in M.acts(i):
            named = [t for t in re.findall(r"[\w.\-/]+", str(a.get("where") or "")) if t in tags]
            if named:
                out.append((i["id"], f"act names a revision by its tag {named[0]!r}, not by its full identifier"))
    for rd in R["readings"]:
        rev = str(rd["header"].get("revision") or "")
        if not FULL.fullmatch(rev):
            out.append((rd["file"], f"reading names revision {rev!r}, not a full identifier"))
    import views
    for page, why in views.kept_page_failures(ws):
        out.append((page, why))
    return out


def third_failures(ws, R):
    out = []
    sett = R["settlements"]
    for rd in R["readings"]:
        h = rd["header"]
        names = {rd["file"], h.get("reading"), rd["file"][:-6] if rd["file"].endswith(".jsonl") else rd["file"]}
        if h.get("kind") == "third":
            for x in rd["results"]:
                for n, f in enumerate(x.get("findings") or [], 1):
                    if not isinstance(f.get("kinds"), list) or any(k not in THIRD_KINDS for k in f["kinds"]):
                        out.append((x.get("item"), f"{rd['file']}: finding {n} records no kinds of §11.3 (or none)"))
            for st in [y for y in sett if y.get("reading") in names]:
                if not str(st.get("settled", "")).startswith(("corrected", "issue ")):
                    continue
                if not isinstance(st.get("recurs"), bool):
                    out.append((st.get("item"), f"{rd['file']}: a finding that stands without whether its cause can recur"))
                elif st["recurs"] and not (st.get("cause") and st.get("selector") and st.get("reading_kind") in ("source", "requirement")):
                    out.append((st.get("item"), f"{rd['file']}: a cause that can recur without its cause, selector and reading kind"))
        occ = h.get("occasion") or {}
        if occ.get("kind") in ("verification failed", "new evidence"):
            if not occ.get("ref"):
                out.append((rd["file"], f"made again on {occ['kind']} without the finding or finding reference that occasioned it"))
            who = (h.get("by") or {}).get("instance")
            for other in R["readings"]:
                if other is rd or (other["header"].get("by") or {}).get("instance") != who:
                    continue
                if set(other["header"].get("items") or []) & set(h.get("items") or []):
                    out.append((rd["file"], f"made again on {occ['kind']} by {who}, who read these items before"))
                    break
    return out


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
    base = re.sub(r" \(\d+ of \d+\)$", "", kind)
    words = str(d.get("words") or "")

    def matches(x):
        # one settlement per difference: by its name ("lost (2 of 3)"), or by its kind and its words; a settlement naming the
        # kind only settles a difference that is the only one of its kind on the item (pair run gap a3-4, F-317b)
        t = str(x.get("difference", ""))
        return t.startswith(kind) or (base != kind and bool(words) and t.startswith(base) and words in t)
    recs = [x for x in (R["settlements"] if sett is None else sett) if x.get("reading") in names and x.get("item") == it
            and matches(x)]
    if not recs:
        return f"{rd['file']}: {d['difference']} {d.get('words') or ''!s:.40} — no settlement recorded"
    why = _settled_mechanically(R, d, recs, rd)
    return f"{rd['file']}: {d['difference']} — {why}" if why else None


def _settled_mechanically(R, d, recs, rd):
    """None when the records show the settlement §7.3 names for this case; else what is missing."""
    it, kind = d["item"], d["difference"]
    s = R["S"].get(it)
    words = d.get("words") or ""
    parts = M.cur(R, it)
    if s and d.get("at"):
        a0, a1 = d["at"]
        on = [p for p in parts if any(x0 < a1 and a0 < x1 for x0, x1 in store.spans(s, words_of(p)))]
    else:
        on = [p for p in parts if s and store.overlaps(s, words_of(p), [words])]
    if kind == "required by the reader only":
        unshown = _rests_unshown(R, rd, on)
        if unshown:
            # §7.3 (G1-09): the writer's part rests on a statement the reader was not shown: no part is added; the words are
            # `open`, in question in an issue of their family that quotes them and the statement the part rests on
            if not any(p.get("type") == "open" for p in on):
                return f"the writer's part rests on {unshown[0]}, not shown to the reader: the words are an `open` part"
            if not any(M.not_closed(i) and any(x.get("ref") == it and x.get("as") == "question" and store.overlaps(s, words_of(x), [words])
                                               for x in i.get("items") or [])
                       and any(x.get("ref") in unshown for x in i.get("items") or []) for i in R["issues"]):
                return "no issue not closed has these words in question and names the statement the part rests on"
            return None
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
        if any(M.answer_of(i) and any(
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
    if rd["header"].get("kind") == "requirement" and kind.startswith("part not carried"):
        # §7.3 (G1-41): settled by coverage, by lookup where another requirement's citation carries the part or an issue not
        # closed has it in question, otherwise by a requirement of its own or an issue; never a correction of this requirement
        if _carried_elsewhere(R, it, words):
            return None
        st = str(recs[-1].get("settled", ""))
        m = re.match(r"(issue|requirement) ([IR]-[0-9a-f]{4})", st)
        if m and m.group(1) == "issue":
            i = R["ISS"].get(m.group(2))
            r = R["REQ"].get(it) or {}
            cited = {c.get("statement") for c in r.get("citations") or []}
            if i and M.not_closed(i) and any(y.get("ref") in cited | {it} for y in i.get("items") or []):
                return None
            return f"{m.group(2)} is not an issue not closed naming the part"
        if m and m.group(1) == "requirement":
            o = R["REQ"].get(m.group(2))
            if o and M.live(o) and o["id"] != it and any(c.get("role") == "from" and words and any(
                    words in w or w in words for w in words_of(c)) for c in o.get("citations") or []):
                return None
            return f"{m.group(2)} carries no `from` citation of these words"
        return "a part not carried is settled by coverage (lookup, a requirement of its own or an issue), not by a correction"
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
                if rd["header"].get("reread"):
                    # §7.3: a finding on the corrected text is an issue of its family, never a second correction
                    return "a finding on corrected text is settled by an issue offering both texts, not by a second correction"
                return None
        return "settled neither by a correction nor by an issue"
    return None


def _rests_unshown(R, rd, parts):
    """Statements outside the packet that the writer's parts on these words rest on (§5.2 "Normative meaning")."""
    shown = set(rd["header"].get("items") or [])
    for sid in list(shown):
        s = R["S"].get(sid) or {}
        shown |= {h for h in (s.get("headings") or []) + [s.get("header_row"), s.get("caption")] if h}
    return sorted({x for p in parts for x in p.get("rests_on") or [] if x not in shown})


def _carried_elsewhere(R, rid, words):
    r = R["REQ"].get(rid) or {}
    for c in r.get("citations") or []:
        sid = c.get("statement")
        s = R["S"].get(sid)
        if not s or not words or not found(s, words):
            continue
        for o in R["requirements"]:
            if o["id"] != rid and M.live(o) and any(x.get("role") == "from" and x.get("statement") == sid and
                                                     store.overlaps(s, words_of(x), [words]) for x in o.get("citations") or []):
                return True
        if M.in_question(R, sid, [words]):
            return True
    return False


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
    if not rec.get("input"):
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
        hay.append(M.answer_words(R["ISS"].get(a) or {}) or "")
    hay = " ".join(hay)
    body_nums = store.MARKER.sub("", t) + " " + " ".join(" ".join(row) for row in (r.get("object") or {}).get("rows") or [])
    for num in sorted(set(re.findall(r"\d[\d,.]*\d|\d", re.sub(r"\b[RI]-[0-9a-f]{4}\b", "", body_nums)))):
        if num not in hay:
            out.append(f"number {num} in no cited words or answer")
    why = _input_verb_failure(R, r, tt, hay)
    if why:
        out.append(why)
    obj = r.get("object")
    if obj:
        cells = " ".join(" ".join(s.get("cells") or [s.get("text", "")]) for c in r.get("citations") or []
                         for s in [R["S"].get(c.get("statement"))] if s)
        for row in obj.get("rows") or []:
            for cell in row:
                if cell and cell not in cells:
                    out.append(f"cell {cell[:30]!r} found in no cited row")
    return out


def _input_verb_failure(R, r, text, hay):
    """§6.3 step 4 and "Input" (G1-02): a requirement from a requirement part on an input takes the verb of a cited statement
    where it has one, else "accept". A part on an input: its `from` parts name only interface rows whose entries all go `in`."""
    rows = {c["name"]: c for c in R["context"]}
    named = set()
    for c in r.get("citations") or []:
        if c.get("role") != "from" or not c.get("statement"):
            continue
        s = R["S"].get(c["statement"])
        for p in M.cur(R, c["statement"]):
            if p.get("type") == "requirement" and s and store.overlaps(s, words_of(p), words_of(c)):
                named |= set(p.get("names") or [])
    if not named or not all(n in rows and rows[n].get("part") == "interface" and rows[n].get("entries")
                            and all(e.get("direction") == "in" for e in rows[n]["entries"]) for n in named):
        return None
    m = re.search(r"\bshall (?:be able to )?(?:not )?([A-Za-z]+)", text)
    if not m:
        return None
    verb = m.group(1).lower()
    if verb == "accept" or (len(verb) >= 4 and verb[:4] in hay.lower()) or verb in hay.lower():
        return None
    return f"input requirement: verb {verb!r} is neither \"accept\" nor a verb of a cited statement (§6.3)"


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
