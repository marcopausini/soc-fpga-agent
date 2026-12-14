"""`syr propose <section>`: iteration Propose for one unit, on the request the session receives in place of `SYA`
(specification §3.2.5, M-8 interim, finding M19).

SYRA.R134: the propose call carries what the reconcile call of its unit carries (SYRA.R126, SYRA.R127): the same
inputs, built when the call is issued (SYRA.R215); only its task prompt differs.
SYRA.R135: each proposal of a reply that passes its checks is written as a proposed requirement at the end of the
graph file of the unit's area, with `source` its quote resolved as an anchor, `unit` the section, status `draft`
(written only where the file's header states another, SYRA-19), and its `reason` kept for the review page in the unit
record `unit.yaml` of the run folder (`reconcile.unit_record`):

    gate: proposals-<section>
    unit: '<section>'
    call: propose-<section>
    proposals: [{key, id, passage, exact, text, reason, source: call}]
    covered: [{passage, exact, by}]
    checks: [{issue, item, check, message}]

Checks after the call: `call.propose` and the graph checks of `reconcile.GRAPH_CHECKS`; one corrective call
(SYRA.R105), whose change of the type of a proposal is not taken (SYRA.R22); the failures left become issues
(SYRA.R216). One driver event per unit; the review page of the gate `proposals-<section>` by `syr.review` where built.
"""
from syr import packet as P
from syr.adapter import merge_by_key, message
from syr.callrun import Writer, check_issues, failures_for_corrective, packet_passages, relevant, run_named, type_guard
from syr.common import Refused, dump_yaml, write
from syr.ids import new_ids
from syr.reconcile import GRAPH_CHECKS, Totals, _type, run_unit

FIELDS = ("type", "verification", "uses", "element")


def run_propose(ctx):
    model = P.Project(ctx.store)
    s = str(ctx.args.section)
    if s not in model.sections:
        raise Refused(f"syr propose: no section {s} in the passage index; nothing written", [f"section {s}"])
    if model.tree_others:  # SYRA.R204
        ctx.info(f"{model.tree_others} items of the product-tree file are not approved: not read for the calls (SYRA.R204)")
    totals = Totals()
    run_unit(ctx, "propose", s, totals)
    totals.report(ctx, "propose")
    return 0


def normal(reply):
    reply = dict(reply or {})
    ps = []
    for i, p in enumerate(reply.get("proposals") or [], 1):
        if isinstance(p, dict):
            p = dict(p)
            p["key"] = str(p.get("key", i))
            ps.append(p)
    reply["proposals"] = ps
    reply["covered"] = [c for c in reply.get("covered") or [] if isinstance(c, dict)]
    return reply


def stage_propose(ctx, call, section, reply, reqkey, ids, guards=()):
    store = ctx.store
    model = P.Project(store)
    u = model.unit(section)
    w = Writer(store, model, ids)
    rel = w.area_file(u.area)
    g = w.ensure_file(rel, u.area)
    head = (g.get("header") or {}).get("status", "draft")
    rec = {"gate": f"proposals-{section}", "unit": section, "call": call.name, "proposals": [],
           "covered": reply["covered"], "checks": []}
    pid, written = {}, set()
    for p in reply["proposals"]:
        k = p["key"]
        iid = ids.get(f"{reqkey}/{k}")
        item = {"id": iid, "text": str(p.get("text"))}
        q = model.pid.get(str(p.get("passage")))
        a = P.find_anchor(model, q["section"], p.get("exact"), model.role_of(q["id"]), prefer=q["id"]) if q and p.get("exact") else None
        if a:
            item["source"] = [a]
        for f in FIELDS:
            v = p.get(f)
            if v:
                item[f] = _type(v) if f == "type" else (list(map(str, v)) if f == "uses" else v)
        item["unit"] = section
        if head != "draft":
            item["status"] = "draft"
        g.setdefault("proposals", []).append(item)
        pid[k] = iid
        written.add(iid)
        rec["proposals"].append({"key": k, "id": iid, "passage": p.get("passage"), "exact": p.get("exact"),
                                 "text": p.get("text"), "reason": p.get("reason", ""), "source": "call"})
    w.touch(rel)
    for k, (old, t0, t1) in guards:  # SYRA.R22
        num, _ = w.add_issue("check", [pid[k]], f"The corrective call changed the type of proposal {pid[k]} from {t0} "
                             f"to {t1}; the proposal is kept as it was before the correction (SYRA.R22)",
                             f"call {call.name}-corrective", area=u.area, unit=section, key=f"{reqkey}/guard/{k}")
        rec["checks"].append({"issue": num, "item": pid[k], "check": "SYRA.R22", "message": "type changed by the corrective call"})
    w.stage()
    return w, rec, pid, written, u


def write_propose(ctx, run, ad, call, section, reply, reqkey):
    store = ctx.store
    ids = new_ids(store, run.dir, run.seed)
    reply = normal(reply)

    def checks(rep, guards=()):
        w, rec, pid, written, u = stage_propose(ctx, call, section, rep, reqkey, ids, guards)
        fs = run_named(store, w.book, ["call.packet", "call.propose", *GRAPH_CHECKS], ctx, reply=rep,
                       request=message(call.task, call.inputs), packet=packet_passages(w.model, u))
        keys = [p["key"] for p in rep["proposals"]]
        return w, rec, pid, relevant(fs, keys=keys, ids=written, passages=u.passage_ids()), u

    w, rec, pid, fails, u = checks(reply)
    if fails:
        by_key = {p["key"]: p for p in reply["proposals"]}
        key_of = lambda i: next((k for k, v in pid.items() if v == i), i)  # noqa: E731
        failures, rules = failures_for_corrective(fails, key_of, by_key.get)
        corr = normal(ad.corrective(call, failures, rules, P.prompt("corrective.md")))
        merged, _, extra = merge_by_key(reply["proposals"], corr["proposals"], "key")
        gd = type_guard(reply["proposals"], merged, "key")
        merged = [gd[p["key"]][0] if p["key"] in gd else p for p in merged]  # SYRA.R22
        reply = {**reply, "proposals": merged + extra}
        guards = list(gd.items())
        store.discard()
        w, rec, pid, fails, u = checks(reply, guards)
        if fails:  # SYRA.R216
            store.discard()
            w, rec, pid, _, u = stage_propose(ctx, call, section, reply, reqkey, ids, guards)
            made = check_issues(w, fails, f"call {call.name}", u.area, unit=section, key_item=pid.get,
                                unit_rows=u.row_ids(), keyprefix=f"{reqkey}/check")
            for num, iid, f in made:
                rec["checks"].append({"issue": num, "item": f.item or pid.get(f.key), "check": f.check, "message": f.detail})
            w.stage()
            ctx.info(f"{call.name}: {len(made)} check failures left after the corrective call, each an issue (SYRA.R216)")
    write(run.dir / "unit.yaml", dump_yaml(rec))
    return reply
