"""Views V1 to V6 of process.md §9.3 (revision 4): generated from a named revision, stating it and what generated them, state
before text, counts, deterministic. Pages for the project authority are Markdown with no record syntax (§9.4); the data for
a receiver is JSON (`--format json`)."""
import json
import re
import subprocess
from pathlib import Path

import model as M
import store
from store import words_of

TOOL = Path(__file__).resolve().parent


# ---- what generated a view (§9.3, G1-17)

def generator():
    """The tool's revision, `+dirty` where its files differ from that revision (then the page cannot be built again by it)."""
    rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=TOOL, capture_output=True, text=True).stdout.strip() or "unknown"
    dirty = subprocess.run(["git", "status", "--porcelain", "--", "."], cwd=TOOL, capture_output=True, text=True).stdout.strip()
    return rev + ("+dirty" if dirty else "")


def methodology_rev(R):
    m = next((s for s in R["start"] if s.get("field") == "methodology"), {})
    return m.get("revision") or "unknown"


HEAD_RE = re.compile(r"^Generated from revision ([0-9a-f]{40}) by syr ([\w+]+) under process\.md (\S+); view (V\d), selection (.+?)\.$",
                     re.M)


def head_line(v):
    return (f"Generated from revision {v['revision']} by syr {v['generator']} under process.md {v['methodology']}; "
            f"view {v['view']}, selection {v['selection']}.")


# ---- small words beside identifiers (§9.4: an identifier never alone)

def short(t, n=90):
    t = " ".join(str(t or "").split())
    return t if len(t) <= n else t[: n - 1] + "…"


def name_of(R, ref):
    """Words that say what an identifier names."""
    k = M.ref_kind(ref)
    if k == "statement":
        s = R["S"].get(ref)
        return f"statement {ref} ({_where(R, ref)}): «{short(M.stmt_all(s) if s else '')}»"
    if k == "requirement":
        r = R["REQ"].get(ref)
        return f"requirement {ref}: «{short((r or {}).get('text'))}»"
    if k == "issue":
        i = R["ISS"].get(ref)
        return f"issue {ref}: «{short((i or {}).get('question'))}»"
    if k == "context":
        row, _, field = ref[8:].partition(".")
        return f"context row «{row}»" + (f", its field {field}" if field else "")
    if k == "condition":
        return f"condition row «{ref[10:]}»"
    if k == "item":
        return f"figure reading item «{ref[5:]}»"
    if k == "topic":
        t = next((x for x in R["topics"] if str(x.get("topic")) == ref[6:]), {})
        return f"topic {ref[6:]} «{t.get('name', '')}»"
    if k == "source":
        return f"source {ref[7:]}"
    if k == "start":
        return f"start condition «{ref[6:]}»"
    return f"«{ref}»"


def _where(R, sid):
    s = R["S"].get(sid) or {}
    return f"{s.get('source', '')} §{s.get('section', '')}".strip()


def cell(t):
    return str(t if t is not None else "").replace("|", "\\|").replace("\n", " ")


# ---- the state beside a requirement (§9.3 "Beside a requirement")

def state_of(R, r, H, P, A):
    if not M.live(r):
        w = r["withdrawn"]
        return f"withdrawn ({w.get('reason')}; successors {', '.join(w.get('successors') or []) or 'none'})"
    if r["id"] in P:
        return "proposed"
    parts = []
    if r["id"] in H:
        parts.append("held by " + ", ".join(H[r["id"]]))
    if r["id"] in A:
        parts.append(f"approved at {A[r['id']]}")
    if M.figure_only(R, r):
        parts.append("figure only")
    return "; ".join(parts) or "candidate"


# ---- V2: decisions (§8.4, §9.3)

def classify(R):
    """Each issue not closed, by what a batch does with it: put (in a decision), or listed apart (settled from an earlier act,
    waiting, deferred or forwarded with no condition occurred), or an answer waiting to be applied (not on the page)."""
    out = {}
    for i in R["issues"]:
        if not M.not_closed(i):
            if any(a.get("from") for a in M.acts(i)):
                out[i["id"]] = "settled from an earlier act"
            continue
        if M.answer_waits(i):
            out[i["id"]] = "settled from an earlier act" if any(a.get("from") for a in M.acts(i)) else "answer to apply"
        elif M.waits_for(R, i):
            out[i["id"]] = "waiting"
        elif M.disposition(i) in ("deferred", "forwarded") and not M.reconsider(R, i):
            out[i["id"]] = M.disposition(i)
        else:
            out[i["id"]] = "put"
    return out


def v2_decisions(R, approved_ids=()):
    H = M.held(R)
    cls = classify(R)
    put = [R["ISS"][x] for x, c in cls.items() if c == "put"]
    decs = []
    for group in M.decisions(R, put):
        iss = [R["ISS"][x] for x in group]
        conseq = [M.consequential(R, i, approved_ids) for i in iss]
        klass = "consequential" if any(c is True for c in conseq) else "routine" if all(c is False for c in conseq) else "not derivable"
        releases = sorted({r for r, iids in H.items() for i in iss if i["id"] in iids})
        decs.append({"issues": group, "class": klass, "releases": releases})
    order = {"consequential": 0, "not derivable": 1, "routine": 2}
    decs.sort(key=lambda d: (order[d["class"]], -len(d["releases"]), d["issues"][0]))
    for n, d in enumerate(decs, 1):
        d["number"] = n
    return decs, cls


def block(R, i, H):
    """The content of one issue's block (§9.3 V2)."""
    words = []
    for it in i.get("items") or []:
        if it.get("as") != "question":
            continue
        ref = it.get("ref", "")
        words.append({"ref": ref, "words": words_of(it), "where": name_of(R, ref), "resolves": M.content_of(R, ref) is not None})
    earlier = []
    for it in i.get("items") or []:
        if M.ref_kind(it.get("ref", "")) == "issue" and it.get("as") == "rests":
            o = R["ISS"].get(it["ref"])
            for a in M.acts(o or {}):
                earlier.append({"issue": it["ref"], "question": short((o or {}).get("question"), 70), "act": a.get("act"),
                                "words": a.get("words")})
    props = []
    for pr in M.proposals(i):
        r = R["REQ"].get(pr.get("requirement")) or {}
        props.append({"requirement": pr.get("requirement"), "basis": pr.get("basis"), "text": r.get("text"),
                      "derivation": pr.get("derivation")})
    releases = sorted(r for r, iids in H.items() if i["id"] in iids)
    again = None
    if M.disposition(i) in ("deferred", "forwarded"):
        again = {"disposition": M.disposition(i), "occurred": M.reconsider(R, i)}
    return {"issue": i["id"], "question": i.get("question"), "family": i.get("family"), "words": words, "earlier": earlier,
            "admissible": M.admissible(i), "recommended": i.get("recommended"), "releases": releases, "proposals": props,
            "put_again": again, "who_can_answer": i.get("who_can_answer"),
            "forwardable": "source author" in str(i.get("who_can_answer") or "").lower(),
            "may_change_set": M.may_change_set(i)}


def v2_failures(ws, R):
    """K12 (§9.2): what the page V2 would put at this revision lacks."""
    out = []
    A = M.approved(ws, R)
    decs, cls = v2_decisions(R, set(A))
    H = M.held(R)
    for d in decs:
        for iid in d["issues"]:
            i = R["ISS"][iid]
            b = block(R, i, H)
            if not str(b["question"] or "").strip():
                out.append((iid, "block without its question"))
            for w in b["words"]:
                if not w["resolves"]:
                    out.append((iid, f"{w['ref']} named on the page does not resolve at its revision"))
                if M.ref_kind(w["ref"]) == "statement" and not w["words"]:
                    out.append((iid, f"{w['ref']}: the words the block turns on are not quoted"))
            if not M.open_answer(i):
                out.append((iid, "no admissible answer marked as leaving the issue open or deferring it"))
            rec = i.get("recommended") or {}
            if not any(x.get("label") == rec.get("label") for x in M.admissible(i)) or not str(rec.get("rationale") or "").strip():
                out.append((iid, "no recommendation with its rationale"))
            if d["class"] == "not derivable":
                out.append((iid, "consequential or routine not derivable: the recommended answer records no changes"))
        for iid in d["issues"]:
            for sd in R["ISS"][iid].get("same_decision") or []:
                why = _one_to_one(R["ISS"][iid], R["ISS"].get(sd.get("issue")), sd.get("map") or {})
                if why:
                    out.append((iid, why))
    for i in R["issues"]:
        if M.not_closed(i) and i["id"] not in cls:
            out.append((i["id"], "an issue not closed neither put nor listed apart"))
    return out


def _one_to_one(a, b, mp):
    if not b:
        return "one decision with an issue that does not exist"
    la, lb = {x.get("label") for x in M.admissible(a)}, {x.get("label") for x in M.admissible(b)}
    if set(mp) != la or set(mp.values()) != lb or len(set(mp.values())) != len(mp):
        return f"admissible answers of {a['id']} and {b['id']} do not correspond one to one"
    oa, ob = M.open_answer(a), M.open_answer(b)
    if oa and ob and mp.get(oa.get("label")) != ob.get("label"):
        return f"the answers that leave {a['id']} and {b['id']} open do not correspond"
    return None


# ---- build

def build(ws, R, view, rev, scope=None, request=None, costs=None):
    R_all, R = R, M.live_rows(R)
    H, P = M.held(R), M.proposed(R)
    A = M.approved(ws, R)
    head = {"view": view, "revision": rev, "selection": scope or "all", "generator": generator(),
            "methodology": methodology_rev(R_all)}
    if request:
        refs = [x for x in request.split(",") if x]
        return {**head, "view": view, "count": len(refs), "request": [{"ref": x, "name": name_of(R, x), "content": M.content_of(R, x)}
                                                                      for x in refs]}
    if view == "V1":
        rows = [dict(c) for c in R["context"]]
        per_iface = {}
        CUR = M.current_parts(R)
        for c in R["context"]:
            if c.get("part") != "interface":
                continue
            cnt = {"interface characteristics": 0, "external constraints": 0, "assumptions": 0, "requirement parts": 0,
                   "reading items": 0}
            stmts = set()
            for sid, ps in CUR.items():
                for p in ps:
                    if c["name"] not in (p.get("names") or []):
                        continue
                    key = {"interface characteristic": "interface characteristics", "external constraint": "external constraints",
                           "assumption": "assumptions"}.get(p.get("kind")) if p.get("type") == "context" else (
                        "requirement parts" if p.get("type") == "requirement" else None)
                    if key:
                        cnt[key] += 1
                        stmts.add(sid)
            cnt["reading items"] = sum(1 for it in R["items"] if c["name"] in (it.get("names") or []))
            cnt["requirements citing them"] = sum(1 for r in R["requirements"] if M.live(r) and any(
                x.get("statement") in stmts for x in r.get("citations") or []))
            per_iface[c["name"]] = cnt
        questions = [block(R, i, H) for i in R["issues"] if M.not_closed(i) and any(
            str(it.get("ref", "")).startswith(("context:", "condition:", "topic:", "start:")) for it in i.get("items") or [])]
        body = {"context": rows, "conditions": R["conditions"], "topics": R["topics"],
                "sources": [{k: s.get(k) for k in ("id", "analysed", "marks", "handed_to")} for s in R["sources"]],
                "questions": questions, "drafted": [c["name"] for c in R["context"] + R["conditions"] if c.get("drafted")],
                "added_since_confirmation": [c["name"] for c in R["context"] if c.get("added_since_confirmation")],
                "per_interface": per_iface,
                "per_interface_rule": "parts whose kind or ground names the row (their current type), reading items naming it, "
                                      "and the live requirements citing their statements; the items on request"}
        count = len(rows) + len(R["conditions"]) + len(R["topics"])
    elif view == "V2":
        decs, cls = v2_decisions(R, set(A))
        if scope and scope.startswith("ids:"):
            want = set(scope[4:].split(","))
            decs = [d for d in decs if set(d["issues"]) & want]
        blocks = []
        for d in decs:
            blocks.append({**d, "blocks": [block(R, R["ISS"][x], H) for x in d["issues"]]})
        apart = {k: [] for k in ("settled from an earlier act", "waiting", "deferred", "forwarded")}
        for iid, c in sorted(cls.items()):
            i = R["ISS"][iid]
            if c == "settled from an earlier act":
                a = next(x for x in M.acts(i) if x.get("from"))
                apart[c].append({"issue": iid, "question": i.get("question"), "words": a.get("words"), "from": a.get("from")})
            elif c == "waiting":
                apart[c].append({"issue": iid, "question": i.get("question"), "waits_for": M.waits_for(R, i)})
            elif c in ("deferred", "forwarded"):
                a = M.last_act(i)
                apart[c].append({"issue": iid, "question": i.get("question"), "conditions": a.get("conditions") or []})
        body = {"decisions": blocks, "apart": apart,
                "consequential": sum(d["class"] == "consequential" for d in decs),
                "routine": sum(d["class"] == "routine" for d in decs),
                "issues_covered": sum(len(d["issues"]) for d in decs)}
        count = len(decs)
    elif view == "V3":
        reqs = M.scope_reqs(R, scope)
        groups = {}
        for r in reqs:
            key = M.earliest_from(R, r) or ("from answers " + ",".join(r.get("answers") or []))
            groups.setdefault(key, []).append({"state": state_of(R, r, H, P, A), "id": r["id"], "text": r.get("text"),
                                               "object": r.get("object"), "method": r.get("method"),
                                               "cited": [{"role": c.get("role"), "statement": c.get("statement") or c.get("item"),
                                                          "words": words_of(c)} for c in r.get("citations") or []]})
        body = {"sections": [{"section": k, "requirements": v} for k, v in sorted(groups.items(), key=lambda kv: _seckey(kv[0]))]}
        count = len(reqs)
    elif view == "V4":
        sts = M.scope_stmts(R, scope)
        rows = []
        CUR = M.current_parts(R)
        for s in sorted(sts, key=lambda s: (s.get("source", ""), s.get("place", 0))):
            rows.append({"id": s["id"], "text": s.get("text"),
                         "parts": [{k: p.get(k) for k in ("words", "type", "kind", "ground", "names", "disposition", "disposed_by")}
                                   for p in CUR.get(s["id"], [])],
                         "requirements": sorted(r["id"] for r in R["requirements"] if M.live(r) and any(
                             c.get("statement") == s["id"] for c in r.get("citations") or [])),
                         "closed_issues": sorted(i["id"] for i in M.issues_on(R, s["id"]) if not M.not_closed(i)),
                         "reading_items": [{"fact": i.get("fact"), "usable": M.usable(i), "unsure": i.get("sure") != "yes"}
                                           for i in R["items"] if i.get("figure") == s["id"]]})
        body = {"statements": rows}
        count = len(rows)
    elif view == "V5":
        import checks
        F = checks.run(ws, R_all, scope)
        body = {"checks": {k: {"statement": checks.CHECKS[k][0], "whole_source": checks.CHECKS[k][1], "failures": len(v),
                               "items": [list(x) for x in v]} for k, v in F.items()},
                "counts": counts(R, scope, H, P, A), "readings": reading_counts(ws, R, costs),
                "batches": batches(ws), "departures": R_all.get("departures") or []}
        count = sum(len(v) for v in F.values())
    elif view == "V6":
        rows = differences(ws, R, H, P, A)
        body = {"items": rows}
        count = len(rows)
    else:
        raise ValueError(view)
    return {**head, "count": count, **body}


def _seckey(s):
    return [int(x) if x.isdigit() else x for x in str(s).replace("from answers", "~").split(".")]


def counts(R, scope, H, P, A):
    sts = {s["id"] for s in M.scope_stmts(R, scope)}
    CUR = M.current_parts(R)
    parts = [p for sid in sts for p in CUR.get(sid, [])]
    live = [r for r in R["requirements"] if M.live(r)]
    S = [r for r in live if r["id"] not in P]
    by_reading = {}
    for rd in R["readings"]:
        by_reading[rd["file"]] = {"kind": rd["header"].get("kind"), "items_read": len(rd["results"]),
                                  "settlements": sum(1 for x in R["settlements"] if x.get("reading") in (rd["file"], rd["header"].get("reading")))}
    return {"statements": len(sts), "parts": len(parts),
            "parts_by_type": {t: sum(p.get("type") == t for p in parts) for t in sorted(M.TYPES)},
            "context_parts_by_kind": {k: sum(p.get("type") == "context" and p.get("kind") == k for p in parts)
                                      for k in ("interface characteristic", "external constraint", "assumption")},
            "requirement_parts_by_ground": {str(g): sum(p.get("type") == "requirement" and p.get("ground") == g for p in parts)
                                            for g in ("external need", "imposed", "ruled", None)},
            "parts_with_a_disposition": sum(1 for p in parts if p.get("disposition")),
            "parts_added_by_reading": sum(bool(p.get("added_by_reading")) for p in parts),
            "requirements_live": len(live), "in_set": len(S), "proposed": len(P & {r["id"] for r in live}),
            "held": sum(r["id"] in H for r in S), "approved": len(A), "withdrawn": len(R["requirements"]) - len(live),
            "with_marker": len({m[0] for m in M.markers(R)}), "figure_only": sum(M.figure_only(R, r) for r in S),
            "issues": len(R["issues"]),
            "issues_by_resolution": {k: sum(i.get("status") == k for i in R["issues"]) for k in ("open", "closed")},
            "issues_by_disposition": {k: sum(M.disposition(i) == k for i in R["issues"])
                                      for k in ("none", "answered", "deferred", "forwarded")},
            "closed_by": {k: sum(i.get("status") == "closed" and i.get("closed_how") == k for i in R["issues"])
                          for k in ("applied", "source answers", "same items", "nothing in question")},
            "readings": by_reading, "settlements": len(R["settlements"]),
            "finding_references_not_settled": sum(not M.settled(f) for f in R["findings"])}


def reading_counts(ws, R, costs=None):
    """Per reading (§9.3 V5, §11.3): items read; differences by direction and settlement; the occasion of a reading made
    again; for a third reading its findings by kind and standing (pending while the issue is not closed, a defect once the
    applied answer changes the item); the contribution of the two complete blind readings (findings that stand only they
    made; misses a later control found) and their cost where Agent Engineering's records give it."""
    import checks
    import readings as RD
    out = {}
    cache = {}
    third_hits = {}
    for rd in R["readings"]:
        if rd["header"].get("kind") != "third":
            continue
        rev = rd["header"].get("revision")
        cache.setdefault(rev, store.load(ws, rev) if rev else R)
        for item, f, st in RD._standing(R, rd):
            m = re.match(r"issue (I-[0-9a-f]{4})", str(st.get("settled", "")))
            if m and M.not_closed(R["ISS"].get(m.group(1), {"status": "open"})):
                standing = "pending"
            elif m:
                standing = "defect" if RD._item_changed(cache[rev], R, item) else "no defect"
            else:
                standing = "defect"
            third_hits.setdefault(rd["file"], []).append({"item": item, "kinds": f.get("kinds") or [], "standing": standing})
    for rd in R["readings"]:
        h = rd["header"]
        rev = checks.compare_revision(R, rd)
        if rev not in cache:
            cache[rev] = store.load(ws, rev) if rev else R
        try:
            diffs = RD.compare(ws, cache[rev], rd)
        except Exception:  # noqa: BLE001 — a reading that cannot be compared is reported as such, never as no difference
            diffs = None
        by = {}
        for d in diffs or []:
            why = checks.difference_failure(R, rd, d)
            k = (d["difference"].split(" (")[0], "settled" if not why else "not settled")
            by[f"{k[0]}: {k[1]}"] = by.get(f"{k[0]}: {k[1]}", 0) + 1
        e = {"kind": h.get("kind"), "items_read": len({x.get("item") for x in rd["results"]}),
             "differences": by if diffs is not None else "not computable", "occasion": h.get("occasion"),
             "reread": h.get("reread")}
        if h.get("kind") == "third":
            hits = third_hits.get(rd["file"], [])
            e["findings_that_stand"] = len(hits)
            e["significant_by_kind"] = {}
            for x in hits:
                for k in x["kinds"] or ["placed in no kind"]:
                    e["significant_by_kind"].setdefault(k, {"defect": 0, "pending": 0, "no defect": 0})[x["standing"]] += 1
            e["yield_per_item_read"] = round(sum(x["standing"] == "defect" for x in hits) / max(1, e["items_read"]), 3)
        if h.get("kind") in ("source", "requirement"):
            # misses: findings of a third reading that stand, of a kind this reading is asked, on items it read and passed
            asked = RD.ASKED[h["kind"]]
            read = {x.get("item") for x in rd["results"]}
            e["misses_found_later"] = sum(1 for hs in third_hits.values() for x in hs
                                          if x["item"] in read and set(x["kinds"]) & asked and x["standing"] != "no defect")
        if costs and rd["file"] in costs:
            e["cost"] = costs[rd["file"]]
        elif h.get("kind") in ("source", "requirement", "third"):
            e["cost"] = "not given (Agent Engineering's records: view V5 --costs)"
        out[rd["file"]] = e
    return out


def batches(ws):
    """Per kept V2 page: its decisions, consequential and routine, and the issues they cover (from its head line)."""
    out = []
    for k in kept_pages(ws):
        if k.get("view") != "V2":
            continue
        t = (Path(ws) / k["page"]).read_text(encoding="utf-8")
        m = re.search(r"Decisions: (\d+) \((\d+) consequential, (\d+) routine(?:, (\d+) not derivable)?\), covering (\d+) issues", t)
        if m:
            out.append({"page": k["page"], "decisions": int(m.group(1)), "consequential": int(m.group(2)),
                        "routine": int(m.group(3)), "issues": int(m.group(5))})
    return out


def differences(ws, R, H, P, A):
    """V6: per item against its content as last approved, or new; state before text; per issue closed, how."""
    last = {}
    for a in R["approvals"]:
        if a.get("kind") != "release":
            continue
        try:
            Ra = store.load(ws, store.resolve(ws, a["revision"]))
        except store.Refused:
            continue
        for rid, tm in M.covered(ws, Ra, a).items():
            last[rid] = (tm, a["revision"], Ra["REQ"].get(rid))
    rows = []
    for r in sorted(R["requirements"], key=lambda r: r["id"]):
        st = state_of(R, r, H, P, A)
        if r["id"] not in last:
            if M.live(r) and r["id"] not in P:
                rows.append({"state": st, "id": r["id"], "change": "new", "text": r.get("text")})
            continue
        (text, method), tag, old = last[r["id"]]
        if not M.live(r):
            rows.append({"state": st, "id": r["id"], "change": "withdrawn", "successors": r["withdrawn"].get("successors")})
            continue
        if (r.get("text"), r.get("method")) != (text, method):
            rows.append({"state": st, "id": r["id"], "change": "changed in text or method", "approved_at": tag, "text": r.get("text")})
        elif r["id"] in H:
            rows.append({"state": st, "id": r["id"], "change": "newly held", "text": r.get("text")})
        elif old and len(old.get("citations") or []) < len(r.get("citations") or []):
            rows.append({"state": st, "id": r["id"], "change": "citations added", "text": r.get("text")})
    for i in R["issues"]:
        if i.get("status") != "closed":
            continue
        if i.get("closed_how") == "applied":
            how = "an answer taken from an earlier act" if any(a.get("from") for a in M.acts(i)) else "its answer applied"
        else:
            how = f"closed without an answer: {i.get('closed_how')}"
        row = {"state": "closed", "id": i["id"], "change": how, "text": i.get("question"),
               "items_changed": [d.get("ref") for d in i.get("dispositions") or []]}
        if i.get("closed_how") != "applied":
            row["rests_on"] = list(i.get("closed_on") or [])  # §8.3: the closure says what it rests on
        rows.append(row)
    return rows


# ---- kept pages (§9.3: a page the authority acted on, kept with its revision and generator)

def kept_pages(ws):
    d = Path(ws) / "syr" / "views"
    out = []
    if not d.is_dir():
        return out
    gen = generator()
    for p in sorted(d.glob("*.md")):
        t = p.read_text(encoding="utf-8")
        m = HEAD_RE.search(t)
        e = {"page": str(p.relative_to(Path(ws))), "text": t}
        if m:
            e.update(revision=m.group(1), generator=m.group(2), methodology=m.group(3), view=m.group(4), selection=m.group(5))
            e["runnable"] = m.group(2) == gen and not gen.endswith("+dirty")
        else:
            e["runnable"] = False
        out.append(e)
    return out


_REBUILDING = []


def kept_page_failures(ws):
    """K27 (§9.2): each kept page built again from its revision by its generator. While a page is built again (a V5 page runs
    the checks), the kept pages are not checked a second time."""
    if _REBUILDING:
        return []
    _REBUILDING.append(ws)
    try:
        return _kept_page_failures(ws)
    finally:
        _REBUILDING.pop()


def _kept_page_failures(ws):
    out = []
    for k in kept_pages(ws):
        if "revision" not in k:
            out.append((k["page"], "kept page names no full revision and generator"))
            continue
        try:
            store.resolve(ws, k["revision"])
        except store.Refused:
            out.append((k["page"], f"kept page names revision {k['revision'][:12]}, not in the kept history"))
            continue
        if not k["runnable"]:
            continue  # listed by `status`, not failed (§9.2)
        R = store.load(ws, k["revision"])
        sel = None if k["selection"] == "all" else k["selection"]
        again = render(build(ws, R, k["view"], k["revision"], sel), "md")
        if again != k["text"]:
            out.append((k["page"], "built again from its revision by its generator, the page differs"))
    return out


# ---- rendering: Markdown pages without record syntax (§9.4), or JSON data for a receiver

def render(v, fmt):
    if fmt == "json":
        return json.dumps(v, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
    L = [f"# {TITLES.get(v['view'], v['view'])}", "", head_line(v), f"Count: {v['count']}.", ""]
    if v.get("request") is not None:
        L += ["Given on request, from the page's revision.", ""]
        for x in v["request"]:
            L += [f"## {x['name']}", "", *_content_lines(x["content"]), ""]
        return "\n".join(L) + "\n"
    fn = {"V1": _r_v1, "V2": _r_v2, "V3": _r_v3, "V4": _r_v4, "V5": _r_v5, "V6": _r_v6}[v["view"]]
    L += fn(v)
    return "\n".join(L).rstrip() + "\n"


TITLES = {"V1": "Context page", "V2": "Decisions", "V3": "Requirements", "V4": "Statements by type", "V5": "Checks and counts",
          "V6": "Differences"}


def _content_lines(c):
    if c is None:
        return ["Not found at this revision."]
    if isinstance(c, dict):
        return [f"- {k}: {cell(json.dumps(x, ensure_ascii=False) if isinstance(x, (dict, list)) else x)}"
                for k, x in sorted(c.items()) if k not in ("by", "geometry")]
    return [f"- {cell(json.dumps(c, ensure_ascii=False))}"]


def _r_v1(v):
    L = ["## Rows of the stated part", "", "| # | Row | Part | Side | Port | Far end | Entries (direction) | Standing |",
         "|---|---|---|---|---|---|---|---|"]
    for n, c in enumerate(v["context"], 1):
        name = c["name"] + (" (name drafted by the agent: the source gives the thing no name of its own)" if c.get("drafted") else "")
        ents = "; ".join(f"{e.get('what')} ({e.get('direction')})" for e in c.get("entries") or [])
        far = c.get("far_end")
        far = ", ".join(far) if isinstance(far, list) else far
        L.append(f"| {n} | {cell(name)} | {cell(c.get('part'))} | {cell(c.get('side'))} | {cell(c.get('port'))} | {cell(far)} | "
                 f"{cell(ents)} | {cell(c.get('status'))} |")
    L += ["", "## Condition list", "", "| # | Dimension | Alternatives | Set by | Standing |", "|---|---|---|---|---|"]
    for n, d in enumerate(v["conditions"], 1):
        L.append(f"| {n} | {cell(d['dimension'])} | {cell(', '.join(d.get('alternatives') or []))} | {cell(d.get('set_by'))} | "
                 f"{cell(d.get('status'))} |")
    L += ["", "## Topic list", "", "| # | Topic | Tailored |", "|---|---|---|"]
    for t in v["topics"]:
        L.append(f"| {t.get('topic')} | {cell(t.get('name'))} | {cell(t.get('tailored'))} |")
    L += ["", "## Sources", "", "| Source | Analysed | Marks | Hands content to |", "|---|---|---|---|"]
    for s in v["sources"]:
        L.append(f"| {cell(s['id'])} | {'yes' if s.get('analysed', True) else 'kept for reference'} | {cell(s.get('marks'))} | "
                 f"{cell(s.get('handed_to'))} |")
    L += ["", "## Per interface row", "", f"Selection: {v['per_interface_rule']}.", "",
          "| Interface row | Interface characteristics | External constraints | Assumptions | Requirement parts | Reading items | "
          "Requirements citing them |", "|---|---|---|---|---|---|---|"]
    for name, c in v["per_interface"].items():
        L.append(f"| {cell(name)} | {c['interface characteristics']} | {c['external constraints']} | {c['assumptions']} | "
                 f"{c['requirement parts']} | {c['reading items']} | {c['requirements citing them']} |")
    if v["added_since_confirmation"]:
        L += ["", "Added to a row since confirmation: " + ", ".join(v["added_since_confirmation"]) + "."]
    if v["questions"]:
        L += ["", "## Questions", ""]
        for n, b in enumerate(v["questions"], 1):
            L += _block_lines(b, n)
    return L


def _block_lines(b, n, sub=None):
    L = [f"### {n}{sub or ''}. {cell(b['question'])}", "", f"Issue {b['issue']}" + (f", family «{b['family']}»" if b.get("family") else "") + "."]
    if b["words"]:
        L += ["", "| Words it turns on | Where they stand |", "|---|---|"]
        for w in b["words"]:
            L.append(f"| {cell(' … '.join(w['words'])) or '(the whole item)'} | {cell(w['where'])} |")
    if b["earlier"]:
        L += ["", "Earlier acts of the project authority it builds on:"]
        for e in b["earlier"]:
            L.append(f"- On «{cell(e['question'])}» ({e['issue']}), {e['act']}: «{cell(e['words'])}»")
    if b["proposals"]:
        L += ["", "Proposed requirements:"]
        for p in b["proposals"]:
            L.append(f"- {p['requirement']} ({p['basis']}): «{cell(p['text'])}». Derivation: {cell(p.get('derivation'))}")
    if b["admissible"]:
        L += ["", "| Answer | What it changes |", "|---|---|"]
        for a in b["admissible"]:
            mark = " (leaves the issue open or defers it)" if a.get("open") else ""
            ch = "; ".join(f"{c.get('how')} {c.get('ref')}" for c in a.get("changes") or []) or "nothing recorded"
            L.append(f"| ({a.get('label')}) {cell(a.get('text'))}{mark} | {cell(ch)} |")
    rec = b.get("recommended") or {}
    if rec:
        L += ["", f"The agent's recommendation: ({rec.get('label')}). {cell(rec.get('rationale'))}"]
    if b.get("may_change_set"):
        L += ["", "An admissible answer of this decision would change the set of requirements or the context: \"as recommended\" does "
                  "not reach it; name it."]
    L += ["", f"An answer releases {len(b['releases'])} requirement{'s' if len(b['releases']) != 1 else ''} held by it."]
    if b.get("put_again"):
        occ = "; ".join(f"{c.get('kind')} {c.get('ref') or c.get('words') or ''}".strip() for c in b["put_again"]["occurred"])
        L += [f"Put again: it was {b['put_again']['disposition']}; the condition that occurred: {occ}."]
    if b.get("forwardable"):
        L += ["May be forwarded to the source author."]
    L.append("")
    return L


def _r_v2(v):
    nd = sum(d["class"] == "not derivable" for d in v["decisions"])
    L = [f"Decisions: {v['count']} ({v['consequential']} consequential, {v['routine']} routine"
         + (f", {nd} not derivable" if nd else "") + f"), covering {v['issues_covered']} issues.", "",
         "Answer each decision by its number or its issue, or several in one reply naming them; \"as recommended\" reaches the "
         "routine decisions it names, or all routine decisions of this page but those excepted. Every item a decision names is "
         "given on request.", ""]
    for d in v["decisions"]:
        members = f" It settles {len(d['issues'])} issues at once." if len(d["issues"]) > 1 else ""
        L += [f"## Decision {d['number']}: {d['class']}", "", f"Releases {len(d['releases'])} requirements.{members}", ""]
        for k, b in enumerate(d["blocks"]):
            L += _block_lines(b, d["number"], f".{k + 1}" if len(d["blocks"]) > 1 else "")
    ap = v["apart"]
    if any(ap.values()):
        L += ["## Listed apart, not decisions", ""]
        for x in ap["settled from an earlier act"]:
            L.append(f"- Settled from an earlier act: issue {x['issue']} «{cell(short(x['question']))}», by the words «{cell(x['words'])}» "
                     f"given on {x['from']}.")
        for x in ap["waiting"]:
            L.append(f"- Waiting: issue {x['issue']} «{cell(short(x['question']))}» waits for issue {x['waits_for']}.")
        for k in ("deferred", "forwarded"):
            for x in ap[k]:
                cs = "; ".join(f"{c.get('kind')} {c.get('ref') or c.get('words') or ''}".strip() for c in x["conditions"])
                L.append(f"- {k.capitalize()}: issue {x['issue']} «{cell(short(x['question']))}»; put again when: {cs}.")
    return L


def _r_v3(v):
    L = []
    for sec in v["sections"]:
        L += [f"## {sec['section']}", ""]
        for r in sec["requirements"]:
            L.append(f"- **{r['state']}** · {r['id']} · {r['text']} · method: {r['method']}")
            for c in r["cited"]:
                L.append(f"  - cited {'from' if c['role'] == 'from' else 'with'} {c['statement']}: " + " … ".join(f"«{w}»" for w in c["words"]))
        L.append("")
    return L


def _r_v4(v):
    L = ["| Statement | Text | Parts (type, kind, ground) | Requirements citing it | Closed issues |", "|---|---|---|---|---|"]
    for s in v["statements"]:
        parts = "; ".join(f"«{short(' … '.join(words_of(p)), 50)}»: {p.get('type')}"
                          + (f", {p['kind']}" if p.get("kind") else "") + (f", {p['ground']}" if p.get("ground") else "")
                          + (f" (disposition {p['disposition']} by {p['disposed_by']})" if p.get("disposition") else "")
                          for p in s["parts"])
        L.append(f"| {s['id']} | {cell(short(s['text'], 120))} | {cell(parts) or 'not classified'} | "
                 f"{cell(', '.join(s['requirements']))} | {cell(', '.join(s['closed_issues']))} |")
    return L


def _r_v5(v):
    L = ["## Checks", "", "| Check | States | Failures |", "|---|---|---|"]
    for k, c in v["checks"].items():
        L.append(f"| {k} | {cell(c['statement'])} | {c['failures'] or 'passes'} |")
    c = v["counts"]
    L += ["", "## Counts", "", "| Count | Value |", "|---|---|"]
    for k, x in c.items():
        if k == "readings":
            continue
        L.append(f"| {k.replace('_', ' ')} | {cell(', '.join(f'{a}: {b}' for a, b in x.items()) if isinstance(x, dict) else x)} |")
    L += ["", "## Readings", "", "| Reading | Kind | Items read | Differences | Made again | Contribution | Cost |", "|---|---|---|---|---|---|---|"]
    for f, e in v["readings"].items():
        diffs = e["differences"] if isinstance(e["differences"], str) else "; ".join(f"{k} {n}" for k, n in sorted(e["differences"].items())) or "none"
        again = ""
        if e.get("occasion"):
            again = f"{e['occasion'].get('kind')} {e['occasion'].get('ref') or ''}".strip()
        elif e.get("reread"):
            again = f"re-reading of {e['reread']}"
        contrib = ""
        if "misses_found_later" in e:
            contrib = f"misses found later {e['misses_found_later']}"
        if e.get("kind") == "third":
            contrib = (f"findings that stand {e['findings_that_stand']}; yield per item {e['yield_per_item_read']}; by kind: "
                       + "; ".join(f"{k} {x['defect']} defect, {x['pending']} pending" for k, x in e["significant_by_kind"].items()))
        cost = e.get("cost", "")
        cost = cost if isinstance(cost, str) else ", ".join(f"{k} {x}" for k, x in cost.items())
        L.append(f"| {f} | {e['kind']} | {e['items_read']} | {cell(diffs)} | {cell(again)} | {cell(contrib)} | {cell(cost)} |")
    if v["batches"]:
        L += ["", "## Batches of decisions put", "", "| Page | Decisions | Consequential | Routine | Issues |", "|---|---|---|---|---|"]
        for b in v["batches"]:
            L.append(f"| {b['page']} | {b['decisions']} | {b['consequential']} | {b['routine']} | {b['issues']} |")
    if v["departures"]:
        L += ["", "## Departures from the specification", ""]
        for d in v["departures"]:
            L.append(f"- {d.get('id')} ({d.get('rule')}): {'followed' if d.get('followed') else 'asked and not followed'}; "
                     f"the authority's words «{cell(d.get('words'))}», {d.get('who')}, {d.get('when')}.")
    L += ["", "## What remains, by check", ""]
    for k, c in v["checks"].items():
        for item, why in c["items"][:50]:
            L.append(f"- {k} · {item} · {cell(why)}")
    return L


def _r_v6(v):
    L = []
    for r in v["items"]:
        L.append(f"- **{r['state']}** · {r['id']} · {r['change']}" + (f" · {r['text']}" if r.get("text") else "")
                 + (f" · items changed: {', '.join(r['items_changed'])}" if r.get("items_changed") else "")
                 + (f" · the closure rests on {', '.join(r['rests_on']) or 'nothing named'}" if "rests_on" in r else ""))
    return L
