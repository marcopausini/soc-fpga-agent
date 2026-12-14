"""`syr reconcile (--all | <section>…)`: iteration Reconcile, one unit after another in source order (§3.2.4).

SYRA.R123: one reconcile call per unit, with the packet of its section (`packet.Project.unit`), units in source order.
SYRA.R124: a section of the skip rule is skipped and listed in the summary with its reason.
SYRA.R125: a unit with a row that has no tree is refused (exit 1), the row named (not in the dry run of `--all`, which
gives the requirement cells in place of the trees, SYRA.R195).
SYRA.R126, SYRA.R127: what the call carries (`packet.unit_inputs`).
SYRA.R215: the calls one at a time, each request built when its call is issued, from the files as they are then.
Writing a reply that passes its checks: SYRA.R128 (each finding an issue item, its row appended under SYRA.R221),
SYRA.R129 (a finding equal to an issue already in the issue file: no new issue, the unit added to it), SYRA.R132 (the
`reworded` text held in the issue item), SYRA.R178 (the fields of each row and node), SYRA.R131 (`area`), SYRA.R133
(the earlier issues of SYRA.R127).
Checks after the call: `call.reconcile` and the graph checks of `GRAPH_CHECKS`; one corrective call (SYRA.R105), whose
change of the type of an item is not taken (SYRA.R22); the failures left become issues (SYRA.R216).
SYRA.R173: the unit that completes the run of every unit of a chapter whose graph file `earlier.graphs` names removes
that file in its commit, its identifiers written to `reserved.yaml` (`earlier.chapter_done`).

One driver event per unit (§1 Terms): its project files are staged and written, and in a project run committed, at
its end; the review page of its gate is written by `syr.review.write_gate(store, record, run)`, its record built from
the unit record (`gate_record()`).

The unit record `unit.yaml` of the run folder holds, by script, what the review page of the gate needs and no graph
file holds (`unit_record()` reads it): per finding its issue number and item, its quotes, question, options with
their effects, recommendation and reason (the call's); the findings equal to an issue already in the issue file
(SYRA.R129, SYRA.R197); the questions of SYRA.R131 and SYRA.R133 (the script's); the issues of SYRA.R216 and
SYRA.R22. Its form:

    gate: items-<section>
    unit: '<section>'
    call: reconcile-<section>
    findings: [{key, issue, item, mark, concerns, quotes, question, options, recommendation, reason, reworded, source: call}]
    repeats: [{key, issue, item, answered, mark, concerns, quotes, question, options, recommendation, reason}]
    area_questions: [{row, sid, area, options, recommendation, reason, source: script}]
    earlier_issues: [{iss, action: concerns | close, concerns, reason, question}]
    checks: [{issue, item, check, message}]
"""
import datetime
from pathlib import Path

from syr import packet as P
from syr.adapter import Call, merge_by_key, message
from syr.callrun import (Writer, check_issues, failures_for_corrective, packet_passages, relevant, run_named,
                         type_guard, unit_context)
from syr.common import Refused, collapse, dump_yaml, load_yaml, write
from syr.forms import schema
from syr.ids import new_ids
from syr.issues import table_line

GRAPH_CHECKS = ("graph.schema", "graph.vocabulary", "graph.link-kind", "graph.dangling", "graph.quote",
                "graph.condition", "graph.number", "graph.rationale", "graph.tree-ref", "graph.id")
TYPE_WORDS = {"design constraint": "design-constraint"}


def unit_record(cfg, kind, section):
    """The unit record of a unit's run folder (`<calls>/<kind>/<section>/unit.yaml`), or None."""
    p = Path(cfg.calls_dir) / kind / str(section) / "unit.yaml"
    return load_yaml(p) if p.is_file() else None


def run_reconcile(ctx):
    store = ctx.store
    model = P.Project(store)
    if model.tree_others:  # SYRA.R204
        ctx.info(f"{model.tree_others} items of the product-tree file are not approved: not read for the calls (SYRA.R204)")
    if ctx.args.all:
        sections = list(model.sections)
    else:
        unknown = [s for s in ctx.args.sections if s not in model.sections]
        if unknown:
            raise Refused(f"syr reconcile: no section {', '.join(unknown)} in the passage index; nothing written",
                          [f"section {s}" for s in unknown])
        sections = [s for s in model.sections if s in ctx.args.sections]  # source order (SYRA.R123)
    totals = Totals()
    for s in sections:
        run_unit(ctx, "reconcile", s, totals)
    totals.report(ctx, "reconcile")
    for line in P.Project(store).infos:
        ctx.info(line)
    return 0


class Totals:
    def __init__(self):
        self.requests, self.chars, self.output, self.est, self.largest = 0, 0, 0, 0, 0

    def add(self, rec):
        self.requests += 1
        size = rec["request_chars"] + rec["system_chars"]  # the system prompt once per call
        self.output += rec["output_tokens"]["value"]
        e = (rec.get("estimate") or {}).get("trees.md")
        if e:
            self.est += 1
            size += e["value"] - rec["inputs_chars"].get("trees.md", 0)
        self.chars += size
        self.largest = max(self.largest, size)

    def report(self, ctx, kind):
        if self.requests:
            ctx.info(f"dry run: {self.requests} {kind} requests, {self.chars} characters (the system prompt counted once "
                     "per call" + (f"; {self.est} with trees estimated from the requirement cells times dry_run.tree_factor"
                                   if self.est else "")
                     + f"); outputs estimated at {self.output} tokens (dry_run.output.{kind} per call, SYRA.R195); "
                     f"the largest request {self.largest} characters")


def make_call(kind, section, inputs):
    return Call(name=f"{kind}-{section}", kind=kind, stage=kind, system=P.prompt("system.md"),
                task=P.prompt(f"{kind}.md"), inputs=inputs, reply_schema=schema(f"reply-{kind}"))


def run_unit(ctx, kind, section, totals):
    """One unit of `syr reconcile` or `syr propose`: its request, its call and its driver event."""
    store = ctx.store
    model = P.Project(store)
    u = model.unit(section)
    if u.skip:
        ctx.info(f"section {section} skipped: {u.skip}")
        return
    dry = getattr(ctx.args, "dry_run", False)
    cells = dry and bool(getattr(ctx.args, "all", False))
    missing = [r["sid"] for _, r in u.rows if not r.get("tree")]
    if missing and not cells:  # SYRA.R125
        raise Refused(f"syr {kind}: unit {section}: the row {', '.join(missing)} has no tree (SYRA.R125); run syr split "
                      f"first; nothing written", [f"row {m}" for m in missing])
    run = ctx.run(f"{kind}/{section}")
    if getattr(ctx.args, "from_stage", None):
        run.discard_from(ctx.args.from_stage, [kind])
    ad = ctx.adapter(run, command=kind)
    inputs, est = P.unit_inputs(model, u, run.dir, cells=cells)
    call = make_call(kind, section, inputs)
    if dry:
        totals.add(ad.dry(call, estimate=est))
        return
    if run.done(kind, inputs):
        ctx.info(f"{kind} unit {section}: finished, its inputs unchanged: not run again (SYRA.R29)")
        return
    with ctx.event(run, f"{kind} unit {section}"):  # the call in its event: its tokens in the trailer (SYRA.R165)
        reply = ad.issue(call)
        reqkey = ad.request_key(call, message(call.task, call.inputs))[:12]
        if kind == "reconcile":
            write_reconcile(ctx, run, ad, call, section, reply, reqkey)
        else:
            from syr.propose import write_propose
            write_propose(ctx, run, ad, call, section, reply, reqkey)
        post = P.Project(store)
        run.finish(kind, P.unit_inputs_sig(post, post.unit(section), run), [run.dir / "unit.yaml"])
        review_hook(ctx, run, kind, section)


def chapter_complete(ctx, kind, section):
    """The chapter whose units, the skipped aside, are all run once this unit is (the unit's own run counted done),
    or None."""
    chapter = section.split(".")[0]
    model = P.Project(ctx.store)
    units = [u for u in model.units() if (u.section == chapter or u.section.startswith(chapter + ".")) and not u.skip]
    if units and all(u.section == section or unit_done(ctx.cfg, kind, u.section) for u in units):
        return chapter
    return None


def gate_record(ctx, kind, section, rec):
    """The record of the unit's gate in the form of `syr.review` (its module docstring), from the unit record."""
    model = P.Project(ctx.store)
    u = model.unit(section)
    out = {"gate": f"{'items' if kind == 'reconcile' else 'proposals'}-{section}", "unit": section,
           "packet_rows": u.row_ids()}
    first = []
    for _, r in u.rows:  # SYRA.R210: rows citing no section of the map whose first unit holding them is this one
        if model.cited(r):
            continue
        holder = next((x.section for x in model.units() if not x.skip and r["id"] in x.row_ids()), None)
        if holder == section:
            first.append(r["id"])
    out["first_rows"] = first
    if kind == "reconcile":
        out["findings"] = [{"issue": f["issue"], "question": f.get("question") or "",
                            "options": [{k: o.get(k) for k in ("key", "text", "effect")} for o in f.get("options") or []],
                            "recommendation": f.get("recommendation"), "reason": f.get("reason") or ""}
                           for f in rec.get("findings") or []]
        answered = []
        for f in rec.get("repeats") or []:
            if not f.get("answered"):
                continue
            qs = [a for a in (quote_anchor(model, u, q) for q in f.get("quotes") or []) if a]
            answered.append({"issue": f["issue"], "mark": f.get("mark"),
                             "quotes": [{"section": a["section"], "exact": a["exact"]} for a in qs]})
        out["answered"] = answered
        out["areas"] = [{"row": a["row"], "area": a["area"]} for a in rec.get("area_questions") or []]
        out["closes"] = [{"issue": e["iss"], "reason": e.get("reason") or ""} for e in rec.get("earlier_issues") or []
                         if e.get("action") == "close"]
    else:
        out["proposals"] = [{"id": p["id"], "reason": p.get("reason") or ""} for p in rec.get("proposals") or []]
    chapter = chapter_complete(ctx, kind, section)
    if chapter is not None:  # SYRA.R38, SYRA.R179: at the gate of the last unit run of the chapter
        out["chapter"] = chapter
    return out


def review_hook(ctx, run, kind, section):
    """The views and the review page of the unit's gate, written in the unit's event by
    `syr.review.write_gate(store, record, run)` (§3.4), from the gate record built from the unit record."""
    from syr import review
    rec = load_yaml(run.dir / "unit.yaml") or {}
    review.write_gate(ctx.store, gate_record(ctx, kind, section, rec), run)


# ------------------------------------------------------------------ the reply


def normal(reply):
    """The reply with a key on every finding (its position where it has none: the pilot's form, §2.4)."""
    reply = dict(reply or {})
    fs = []
    for i, f in enumerate(reply.get("findings") or [], 1):
        if isinstance(f, dict):
            f = dict(f)
            f["key"] = str(f.get("key", i))
            fs.append(f)
    reply["findings"] = fs
    reply["rows"] = [r for r in reply.get("rows") or [] if isinstance(r, dict)]
    reply["earlier_issues"] = [e for e in reply.get("earlier_issues") or [] if isinstance(e, dict)]
    return reply


def quote_anchor(model, unit, q):
    """A quote of a reply resolved as an anchor (SYRA.R128): in its passage, or in the table row of its row or
    node; None where the quote is not found."""
    ref, exact = str(q.get("ref")), q.get("exact")
    if not exact:
        return None
    if ref in model.pid:
        p = model.pid[ref]
        return P.find_anchor(model, p["section"], exact, model.role_of(ref), prefer=ref)
    rel, row = model.find_row(ref)
    if row is None:
        hit = model.node_index().get(ref)
        row = hit[1] if hit else None
    if row is not None:
        p = model.row_passage(row)
        if p is not None:
            return P.find_anchor(model, p["section"], exact, "requirement-table-row", prefer=p["id"])
    return None


def rows_of(model, ids):
    """The stated rows that items concern: a node counts as its row (SYRA.R129)."""
    nodes = model.node_index()
    out = set()
    for i in ids or []:
        i = str(i)
        if i in nodes:
            out.add(nodes[i][1]["id"])
        else:
            rel, r = model.find_row(i)
            out.add(r["id"] if r else i)
    return out


def equal_issue(w, model, mark, concerns, quotes):
    """SYRA.R129: the issue item equal to a finding: the same mark, the same set of stated rows concerned, and each
    quote of the finding equal to a quote of the issue, or one a part of the other, whitespace collapsed."""
    rows = rows_of(model, concerns)
    qs = [collapse(q.get("exact")) for q in quotes if q.get("exact")]
    for it in w.issues["issues"]:
        if it.get("mark") != mark or rows_of(model, it.get("concerns")) != rows:
            continue
        iq = [collapse(a.get("exact")) for a in it.get("source") or [] if a.get("exact")]
        if qs and all(any(q == x or q in x or x in q for x in iq) for q in qs):
            return it
    return None


def note_issue_row(book, num, note):
    """Record a change in an issue's row of the file new issues go to (SYRA.R133): a row only in another issues file
    gets a row there first, with its number, question, raiser and status; the note is added to its question."""
    f = book.new_file
    if not f.get(num):
        src = next((r for _, r in book.rows() if r["id"] == num), None) or book.base.get(num) or {}
        book.append(num, src.get("question") or "", src.get("raised_by") or "", status=src.get("status") or "open",
                    answer=src.get("answer") or "")
        if num in book.created:
            book.created.remove(num)
        f = book.new_file
    r = f.get(num)
    row = dict(r["row"])
    qcol = f.cols["question"]
    if note not in row.get(qcol, ""):
        row[qcol] = (row.get(qcol, "") + " " + note).strip()
    lines = list(f.lines)
    lines[r["line"]] = table_line([row.get(h, "") for h in f.header])
    book._write_new(lines)


def _type(t):
    return TYPE_WORDS.get(str(t).strip().lower(), str(t).strip()) if t else t


def _no_nulls(v):
    """SYRA.R178: a field of a reply entry whose value is null is left out of the graph file."""
    if isinstance(v, list):
        return [_no_nulls(x) for x in v]
    if isinstance(v, dict):
        return {k: _no_nulls(x) for k, x in v.items() if x is not None}
    return v


def set_fields(item, e, node):
    """SYRA.R178: the fields of a row or node from its entry of the reply."""
    for f in ("type", "verification"):
        if e.get(f):
            item[f] = _type(e[f]) if f == "type" else e[f]
    for f in ("uses", "element", "ext-ref", "note") + (("rationale",) if node else ()):
        if f in e:
            if e[f]:
                item[f] = list(map(str, e[f])) if f == "uses" else _no_nulls(e[f])
            else:
                item.pop(f, None)


def move_row(w, model, rel, row, area):
    """SYRA.R131: the row moved to the graph file of the area, in source order, its status kept."""
    target = w.area_file(area)
    if target == rel:
        return
    src_status = (w.files[rel].get("header") or {}).get("status", "draft")
    g = w.ensure_file(target, area)
    if not row.get("status") and (g.get("header") or {}).get("status", "draft") != src_status:
        row["status"] = src_status
    w.files[rel]["rows"] = [r for r in w.files[rel]["rows"] if r is not row]
    rows = list(g.get("rows") or []) + [row]
    g["rows"] = sorted(rows, key=lambda r: model.row_order(r))
    w.touch(rel)
    w.touch(target)


def stage_reconcile(ctx, run, call, section, reply, reqkey, ids, guards=()):
    """Stage the writes of a reconcile reply. Returns (writer, record, {finding key: issue item id}, ids written)."""
    store = ctx.store
    model = P.Project(store)
    u = model.unit(section)
    w = Writer(store, model, ids)
    rec = {"gate": u.gate, "unit": section, "call": call.name, "findings": [], "repeats": [], "area_questions": [],
           "earlier_issues": [], "checks": []}
    sid_of = {r["sid"]: r["id"] for _, r in model.live_rows()}
    nodes = model.node_index()
    known = set(sid_of.values()) | set(nodes)
    fid, fnum, written = {}, {}, set(u.row_ids()) | set(u.node_ids())
    raised = f"call {call.name}"
    for f in reply["findings"]:  # SYRA.R128, SYRA.R129, SYRA.R132
        k = f["key"]
        conc = []
        for c in f.get("concerns") or []:
            c = sid_of.get(str(c), str(c))
            if c in known:
                conc.append(c)
            else:
                ctx.info(f"{call.name}: finding {k} concerns {c}, no row or node: not written in its concerns")
        quotes = [q for q in f.get("quotes") or [] if isinstance(q, dict)]
        src = [a for a in (quote_anchor(model, u, q) for q in quotes) if a]
        entry = {"key": k, "mark": f.get("mark"), "concerns": conc, "quotes": quotes, "question": f.get("question"),
                 "options": f.get("options") or [], "recommendation": f.get("recommendation"),
                 "reason": f.get("reason", ""), "source": "call"}
        if f.get("reworded"):
            entry["reworded"] = f["reworded"]
        eq = equal_issue(w, model, f.get("mark"), conc, quotes)
        if eq is not None:
            units = [x for x in str(eq.get("unit") or "").split(", ") if x]
            if section not in units:
                eq["unit"] = ", ".join(units + [section])
                w.touch(ctx.cfg["graph"]["issues"])
            fid[k], fnum[k] = eq["id"], eq["iss"]
            rec["repeats"].append({**entry, "issue": eq["iss"], "item": eq["id"],
                                   "answered": not model.book.is_open(eq["iss"])})
            continue
        num, iid = w.add_issue(f.get("mark"), conc, f.get("question") or "", raised, source=src or None, area=u.area,
                               unit=section, reworded=f.get("reworded") if f.get("mark") in ("packed", "ambiguous") else None,
                               key=f"{reqkey}/{k}")
        fid[k], fnum[k] = iid, num
        written.add(iid)
        rec["findings"].append({**entry, "issue": num, "item": iid})
    unit_rows = {r["id"] for _, r in u.rows}
    for e in reply["rows"]:  # SYRA.R178, SYRA.R131
        rid = sid_of.get(str(e.get("id")), str(e.get("id")))
        if rid in unit_rows:
            rel, item = w.row(rid)
            node = False
        elif rid in set(u.node_ids()):
            rel, _, item = w.node(rid)
            node = True
        else:
            ctx.info(f"{call.name}: fields given for {rid}, no row or node of the unit: not written")
            continue
        set_fields(item, e, node)
        for a in e.get("anchors") or []:
            pid, exact = (str(a.get("ref")), a.get("exact")) if isinstance(a, dict) else (str(a), None)
            p = model.pid.get(pid)
            if p is None:
                continue
            anc = P.find_anchor(model, p["section"], exact or p["text"], "text", prefer=pid)
            if anc and not any(x.get("section") == anc["section"] and x.get("exact") == anc["exact"] for x in item.get("source") or []):
                item.setdefault("source", []).append(anc)
        if not node and e.get("tbx_issue") and item.get("tbx"):
            t = str(e["tbx_issue"])
            item["tbx"]["issue"] = fnum.get(t, t)
        w.touch(rel)
        if not node and e.get("area"):
            area = str(e["area"])
            cited = model.cited(item)
            cur = model.area_of_file.get(rel, "none")
            if cited and cited[0] == section:
                if area != cur:
                    move_row(w, model, rel, item, area)
            elif area != cur:
                rec["area_questions"].append({
                    "row": rid, "sid": item["sid"], "area": area,
                    "options": [{"key": "a", "text": f"area {area}", "effect": f"area {area}"},
                                {"key": "b", "text": "keep", "effect": "keep"}],
                    "recommendation": "b",
                    "reason": f"The unit of the first section the row cites, {cited[0] if cited else 'none'}, sets its "
                              f"area (SYRA.R131, M-3 interim)", "source": "script"})
    earlier = {i["iss"]: (i, conc, file) for i, conc, file in model.earlier_issues(u)}
    for e in reply["earlier_issues"]:  # SYRA.R133
        iss = str(e.get("iss"))
        if iss not in earlier:
            ctx.info(f"{call.name}: earlier issue {iss} is not one the call carried: not written")
            continue
        if e.get("close"):
            reason = e.get("reason") or (e["close"] if isinstance(e["close"], str) else "")
            rec["earlier_issues"].append({
                "iss": iss, "action": "close", "reason": reason,
                "question": {"options": [{"key": "a", "text": "close", "effect": "close"},
                                         {"key": "b", "text": "open", "effect": "open"}],
                             "recommendation": "a", "reason": reason, "source": "call"}})
        elif e.get("concerns"):
            ids_ = [sid_of.get(str(c), str(c)) for c in e["concerns"]]
            ids_ = [c for c in ids_ if c in known]
            it = w.issue_by_iss(iss)
            if it is None:
                q, _, _ = model.question_of(iss)
                w.add_issue("check", ids_, q, raised, area=u.area, unit=section, key=f"{reqkey}/earlier/{iss}", iss=iss)
            else:
                it["concerns"] = ids_
                w.touch(ctx.cfg["graph"]["issues"])
            note_issue_row(model.book, iss, f"[Concerns set to {', '.join(ids_)} by call {call.name} (SYRA.R133).]")
            rec["earlier_issues"].append({"iss": iss, "action": "concerns", "concerns": ids_})
    for rid, (old, t0, t1) in guards:  # SYRA.R22
        num, iid = w.add_issue("check", [rid], f"The corrective call changed the type of {rid} from {t0} to {t1}; the "
                               f"item is kept as it was before the correction (SYRA.R22)", f"{raised}-corrective",
                               area=u.area, unit=section, key=f"{reqkey}/guard/{rid}")
        rec["checks"].append({"issue": num, "item": rid, "check": "SYRA.R22", "message": "type changed by the corrective call"})
    w.stage()
    return w, rec, fid, written, u


def write_reconcile(ctx, run, ad, call, section, reply, reqkey):
    """Write a reconcile reply after its checks, with one corrective call and the failures left as issues."""
    store = ctx.store
    ids = new_ids(store, run.dir, run.seed)
    reply = normal(reply)

    def checks(rep, guards=()):
        w, rec, fid, written, u = stage_reconcile(ctx, run, call, section, rep, reqkey, ids, guards)
        fs = run_named(store, w.book, ["call.packet", "call.reconcile", *GRAPH_CHECKS], ctx, reply=rep,
                       unit=unit_context(w.model, u), request=message(call.task, call.inputs),
                       packet=packet_passages(w.model, u))
        keys = [f["key"] for f in rep["findings"]] + list(written)
        return w, rec, fid, relevant(fs, keys=keys, ids=written, passages=u.passage_ids()), u

    w, rec, fid, fails, u = checks(reply)
    guards = []
    if fails:
        by_key = {f["key"]: f for f in reply["findings"]}
        by_id = {str(r.get("id")): r for r in reply["rows"]}
        item_of = lambda k: by_key.get(k) or by_id.get(k)  # noqa: E731
        key_of = lambda i: next((k for k, v in fid.items() if v == i), i)  # noqa: E731
        failures, rules = failures_for_corrective(fails, key_of, item_of)
        corr = normal(ad.corrective(call, failures, rules, P.prompt("corrective.md")))
        merged = dict(reply)
        merged["findings"], _, extra = merge_by_key(reply["findings"], corr["findings"], "key")
        merged["findings"] += extra
        rows, _, extra = merge_by_key(reply["rows"], corr["rows"], "id")
        g = type_guard(reply["rows"], rows, "id")
        rows = [g[str(r.get("id"))][0] if str(r.get("id")) in g else r for r in rows]  # SYRA.R22
        merged["rows"] = rows + extra
        merged["earlier_issues"], _, extra = merge_by_key(reply["earlier_issues"], corr["earlier_issues"], "iss")
        merged["earlier_issues"] += extra
        guards = [(k, v) for k, v in g.items()]
        reply = merged
        store.discard()
        w, rec, fid, fails, u = checks(reply, guards)
        if fails:  # SYRA.R216
            store.discard()
            w, rec, fid, _, u = stage_reconcile(ctx, run, call, section, reply, reqkey, ids, guards)
            key_item = lambda k: fid.get(k) or (k if k in set(u.row_ids()) | set(u.node_ids()) else None)  # noqa: E731
            made = check_issues(w, fails, f"call {call.name}", u.area, unit=section, key_item=key_item,
                                unit_rows=u.row_ids(), keyprefix=f"{reqkey}/check")
            for num, iid, f in made:
                rec["checks"].append({"issue": num, "item": f.item or key_item(f.key), "check": f.check,
                                      "message": f.detail})
            w.stage()
            ctx.info(f"{call.name}: {len(made)} check failures left after the corrective call, each an issue (SYRA.R216)")
    earlier_graphs_done(ctx, w.model, section)
    write(run.dir / "unit.yaml", dump_yaml(rec))
    return reply


def earlier_graphs_done(ctx, model, section):
    """SYRA.R173: when this unit completes the run of every unit of its chapter, the chapter's earlier graph files
    removed in this unit's event and their identifiers reserved (`earlier.chapter_done`)."""
    from syr import earlier
    chapter = section.split(".")[0]
    if not earlier.graphs_of_chapter(ctx.cfg, chapter) or chapter_complete(ctx, "reconcile", section) is None:
        return
    for line in earlier.chapter_done(ctx.store, chapter, datetime.date.today().isoformat()):
        ctx.info(line)


def unit_done(cfg, kind, section):
    p = Path(cfg.calls_dir) / kind / str(section) / "run.json"
    if not p.is_file():
        return False
    import json
    d = json.loads(p.read_text(encoding="utf-8"))
    return ((d.get("stages") or {}).get(kind) or {}).get("outcome") == "done"
