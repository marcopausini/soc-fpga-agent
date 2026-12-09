"""Views V1 to V6 of process.md §9.3: generated from a named revision, state before text, counts, deterministic."""
import json

import model as M
from store import words_of


def state_of(R, r, H, P, A):
    """The computed state shown before a requirement's text (§9.3 "Beside a requirement")."""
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


def v2_blocks(R):
    H = M.held(R)
    blocks = []
    for i in R["issues"]:
        if not M.not_closed(i):
            continue
        items = []
        for it in i.get("items") or []:
            c = M.content_of(R, it.get("ref", ""))
            if M.ref_kind(it.get("ref", "")) == "requirement" and c is not None:
                c = {"state": "held" if c["id"] in H else "candidate", "text": c.get("text")}
            items.append({"ref": it.get("ref"), "as": it.get("as"), "words": words_of(it), "content": c})
        releases = sorted(r for r, iids in H.items() if i["id"] in iids)
        prop = None
        if i.get("proposes"):
            pr = R["REQ"].get(i["proposes"]["requirement"])
            prop = {"requirement": i["proposes"]["requirement"], "basis": i["proposes"].get("basis"), "text": (pr or {}).get("text")}
        earlier = [{"issue": it["ref"], "answer": (R["ISS"].get(it["ref"], {}).get("answer") or {}).get("words")}
                   for it in i.get("items") or [] if M.ref_kind(it.get("ref", "")) == "issue"]
        blocks.append({"issue": i["id"], "family": i.get("family"), "question": i.get("question"), "items": items,
                       "earlier_answers": earlier, "analysis": i.get("analysis"), "releases": releases,
                       "releases_count": len(releases), "proposal": prop, "who_can_answer": i.get("who_can_answer"),
                       "status": i.get("status"), "deferral": (i.get("answer") or {}).get("deferral")})
    blocks.sort(key=lambda b: (-b["releases_count"], b["family"] or "", b["issue"]))
    return blocks


def build(ws, R, view, tag, scope=None):
    R_all, R = R, M.live_rows(R)
    H, P = M.held(R), M.proposed(R)
    A = M.approved(ws, R)
    head = {"view": view, "revision": tag, "selection": scope or "all"}
    if view == "V1":
        rows = [{"row": c["name"], **{k: v for k, v in sorted(c.items()) if k not in ("by",)}} for c in R["context"]]
        per_iface = {}
        for c in R["context"]:
            if c.get("part") != "interface":
                continue
            sel = []
            for p in R["parts"]:
                if c["name"] in (p.get("names") or []):
                    reqs = sorted(r["id"] for r in R["requirements"] if M.live(r) and any(
                        x.get("statement") == p["statement"] for x in r.get("citations") or []))
                    sel.append({"statement": p["statement"], "type": p.get("type"), "kind": p.get("kind"),
                                "words": words_of(p), "requirements": reqs})
            per_iface[c["name"]] = sel
        questions = [b for b in v2_blocks(R) if any(it["ref"].startswith(("context:", "condition:", "topic:", "start:"))
                                                    for it in b["items"])]
        body = {"context": rows, "conditions": R["conditions"], "topics": R["topics"],
                "sources": [{k: s.get(k) for k in ("id", "analysed", "marks", "handed_to")} for s in R["sources"]],
                "questions": questions,
                "added_since_confirmation": [c["name"] for c in R["context"] if c.get("added_since_confirmation")],
                "per_interface": per_iface,
                "per_interface_rule": "parts whose ground or kind names the row, with the requirements citing their statement"}
        count = len(rows) + len(R["conditions"]) + len(R["topics"])
    elif view == "V2":
        blocks = v2_blocks(R)
        if scope and scope.startswith("ids:"):
            # a batch: the blocks of the named issues, in V2's order (§7.4 "in batches")
            want = set(scope[4:].split(","))
            blocks = [b for b in blocks if b.get("issue") in want]
            head["remaining_blocks"] = len(v2_blocks(R)) - len(blocks)
        body = {"blocks": blocks}
        count = len(body["blocks"])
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
        for s in sorted(sts, key=lambda s: (s.get("source", ""), s.get("place", 0))):
            rows.append({"id": s["id"], "text": s.get("text"),
                         "parts": [{k: p.get(k) for k in ("words", "type", "kind", "ground", "names")} for p in R["PARTS"].get(s["id"], [])],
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
                "counts": counts(R, scope, H, P, A)}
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
    parts = [p for p in R["parts"] if p["statement"] in sts]
    live = [r for r in R["requirements"] if M.live(r)]
    S = [r for r in live if r["id"] not in P]
    by_reading = {}
    for rd in R["readings"]:
        by_reading[rd["file"]] = {"kind": rd["header"].get("kind"), "items_read": len(rd["results"]),
                                  "settlements": sum(1 for x in R["settlements"] if x.get("reading") in (rd["file"], rd["header"].get("reading")))}
    return {"statements": len(sts), "parts": len(parts),
            "parts_by_type": {t: sum(p.get("type") == t for p in parts) for t in sorted(M.TYPES)},
            "requirement_parts_by_ground": {str(g): sum(p.get("type") == "requirement" and p.get("ground") == g for p in parts)
                                            for g in ("external need", "imposed", "ruled", None)},
            "parts_added_by_reading": sum(p.get("added_by_reading") is not None or p.get("by", {}).get("role") == "source reading"
                                          if isinstance(p.get("by"), dict) else p.get("by") == "source reading" for p in parts),
            "requirements_live": len(live), "in_set": len(S), "proposed": len(P & {r["id"] for r in live}),
            "held": sum(r["id"] in H for r in S), "approved": len(A), "withdrawn": len(R["requirements"]) - len(live),
            "with_marker": len({m[0] for m in M.markers(R)}), "figure_only": sum(M.figure_only(R, r) for r in S),
            "issues": len(R["issues"]), "open": sum(i.get("status") == "open" for i in R["issues"]),
            "answered": sum(i.get("status") == "answered" for i in R["issues"]),
            "closed": sum(i.get("status") == "closed" for i in R["issues"]),
            "deferred": sum(bool((i.get("answer") or {}).get("deferral")) for i in R["issues"]),
            "readings": by_reading, "settlements": len(R["settlements"])}


def differences(ws, R, H, P, A):
    """V6: per item against its content as last approved, or new; state before text."""
    last = {}
    import store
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
        if i.get("status") == "closed" and i.get("closed_how") not in (None, "applied"):
            rows.append({"state": "closed without an answer", "id": i["id"], "change": i.get("closed_how")})
    return rows


def render(v, fmt):
    if fmt == "json":
        return json.dumps(v, ensure_ascii=False, sort_keys=True, indent=1) + "\n"
    lines = [f"# {v['view']} at {v['revision']}", "", f"Selection: {v['selection']}. Count: {v['count']}.", ""]
    if v["view"] == "V3":
        for sec in v["sections"]:
            lines.append(f"## {sec['section']}")
            lines.append("")
            for r in sec["requirements"]:
                lines.append(f"- **{r['state']}** · {r['id']} · {r['text']} · method: {r['method']}")
                for c in r["cited"]:
                    lines.append(f"  - {c['role']} {c['statement']}: " + " … ".join(f"\"{w}\"" for w in c["words"]))
            lines.append("")
    elif v["view"] == "V6":
        for r in v["items"]:
            lines.append(f"- **{r['state']}** · {r['id']} · {r['change']}" + (f" · {r['text']}" if r.get("text") else ""))
    else:
        body = {k: x for k, x in v.items() if k not in ("view", "revision", "selection", "count")}
        lines += ["```json", json.dumps(body, ensure_ascii=False, sort_keys=True, indent=1), "```"]
    return "\n".join(lines) + "\n"
