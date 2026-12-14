"""`syr split (--all | --rows <sid>…)`: iteration Split, in sets (specification §3.2.3).

SYRA.R117: one split call per split set: with `--all`, sets of `split.rows` live stated requirements that have no
tree, in source order; with `--rows`, one set of the named rows whose tree is not approved, a named row whose tree is
approved refused (exit 1). The calls one at a time, sets in source order, each request built when its call is issued
(SYRA.R215).
SYRA.R118: the call carries the fixed part (system prompt, codebook criteria 1 and 2 with the clarification of
criterion 1, the task prompt with its reply form) and, per row, its `sid`, requirement cell, value, apply mechanism and
source cells.
SYRA.R177: a reply that passes its checks is written: the tree of each row under the row, each node with an
identifier mapped from its key (for a node without `key`, its path in the tree, such as `1.2`) and a `source` that
anchors its `when` and its `text` in the row's requirement cell (role `requirement-table-row`), and the parts of the
cell that state no obligation under `no_obligation`.
SYRA.R120: the reading of a node (`packet.reading`, that is `review.reading`). SYRA.R122: the flag of a `reworded`
text is the review page's (`review.subject_flag`).
SYRA.R222: a row named by `--rows` whose tree is `draft` or `rejected` is split again (`resplit()`).
Checks after the call: `call.split`, then `graph.schema`, `graph.verbatim`, `graph.condition`, `graph.number`,
`graph.id` on the files as staged; one corrective call (SYRA.R105); the failures left become issues (SYRA.R216).
`--dry-run`: the request of every set and its sizes, no call (SYRA.R31, SYRA.R195).

Run folder of a set: `split/<k>`, `<k>` the set's number (§1 Terms), the next number for a new set. Its `run.json`
records the set (`set`: its rows and the digest of their trees as the set is formed), so that a new start after a stop
finds the same folder for the same set (sets are formed in source order from the rows without a tree, and the sets
already written drop out whole); a row split again (`--rows`) has other trees, so a new set: a new call with newly
drawn identifiers, and its rerun after a stop the same folder. The call of set `<k>` is `split-<k>`.
"""
import copy
import json
from pathlib import Path

from syr import packet as P
from syr.adapter import Call, merge_by_key
from syr.callrun import Writer, check_issues, failures_for_corrective, relevant, run_named
from syr.common import Refused, sha256_text
from syr.forms import schema, walk_children
from syr.ids import new_ids

STAGE = "split"
GRAPH_CHECKS = ("graph.schema", "graph.verbatim", "graph.condition", "graph.number", "graph.id")
reading = P.reading


def trees_sig(rows):
    """A digest of the trees and old trees of rows, with their statuses: a new split of a row is a new state."""
    return sha256_text(json.dumps([[r.get("id"), r.get("status"), r.get("tree"), r.get("old_tree")] for r in rows],
                                  sort_keys=True, ensure_ascii=False))


def rows_text(rows):
    """SYRA.R118: per row its `sid`, requirement cell, value, apply mechanism and source cells only."""
    L = ["# Stated rows to split", ""]
    for _, r in rows:
        L += [f"## {r['sid']}", f"Requirement: {r['text']}", f"Value: {r.get('value', '')}",
              f"Apply mechanism: {r.get('apply', '')}", f"Source: {r.get('source_cell', '')}", ""]
    return "\n".join(L)


def form_sets(ctx, model):
    """SYRA.R117: the split sets, each a list of (graph file, row) in source order."""
    if ctx.args.all:
        todo = [(rel, r) for rel, r in model.live_rows() if not r.get("tree")]
        n = int(ctx.cfg["split"]["rows"])
        return [todo[i:i + n] for i in range(0, len(todo), n)]
    named, refused = [], []
    for sid in ctx.args.rows:
        rel, r = model.find_row(sid)
        if r is None or model.row_status(rel, r) in P.NOT_LIVE:
            raise Refused(f"syr split --rows: {sid} is no live stated requirement; nothing written", [f"row {sid}"])
        st = P.tree_status(r, model.header_status(rel))
        if st in ("approved", "baselined", "frozen"):
            refused.append(f"row {sid}: its tree is {st}")
        elif (rel, r) not in named:
            named.append((rel, r))
    if refused:
        raise Refused("syr split --rows: a named row whose tree is approved is refused (SYRA.R117); nothing written",
                      refused)
    return [sorted(named, key=lambda x: model.row_order(x[1]))]


def set_key(rows):
    """What identifies a split set across runs: its rows in order and their trees as the set is formed."""
    return {"rows": [r["sid"] for _, r in rows], "trees": trees_sig([r for _, r in rows])}


def set_folder(calls_dir, rows):
    """The run folder `split/<k>` of a split set (§1 Terms): the folder whose `run.json` records the same set (its rows
    and their trees as it was formed), so that a stopped set resumes there (SYRA.R29); else the next number. A row
    split again (SYRA.R222) has other trees, so a new set and folder. Returns (k, folder)."""
    key = set_key(rows)
    base = Path(calls_dir) / "split"
    used = []
    for d in sorted(base.iterdir()) if base.is_dir() else []:
        if not d.name.isdigit():
            continue
        used.append(int(d.name))
        p = d / "run.json"
        if p.is_file() and json.loads(p.read_text(encoding="utf-8")).get("set") == key:
            return int(d.name), f"split/{d.name}"
    k = max(used, default=0) + 1
    return k, f"split/{k}"


def make_call(k, inputs):
    return Call(name=f"split-{k}", kind="split", stage=STAGE, system=P.prompt("system.md"),
                task=P.prompt("split.md"), inputs=inputs, reply_schema=schema("reply-split"))


def run_split(ctx):
    store = ctx.store
    model = P.Project(store)
    sets = form_sets(ctx, model)
    if not sets or not sets[0]:
        ctx.info("no live stated requirement without a tree: no split call")
    dry = getattr(ctx.args, "dry_run", False)
    total = {"requests": 0, "chars": 0, "output": 0}
    for k, rows0 in enumerate(sets, 1):
        if not rows0:
            continue
        model = P.Project(store)  # the files as they are now (SYRA.R215)
        rows = [model.find_row(r["id"]) for _, r in rows0]
        k, folder = set_folder(ctx.cfg.calls_dir, rows)
        run = ctx.run(folder)
        run.data["set"] = set_key(rows)
        run.save()
        if getattr(ctx.args, "from_stage", None):
            run.discard_from(ctx.args.from_stage, [STAGE])
        ad = ctx.adapter(run, command="split")
        inputs = [P.prompt("codebook-split.md"), P.write_input(run.dir, "rows.md", rows_text(rows))]
        call = make_call(k, inputs)
        if dry:
            rec = ad.dry(call)
            total["requests"] += 1
            total["chars"] += rec["request_chars"] + rec["system_chars"]  # the system prompt once per call
            total["largest"] = max(total.get("largest", 0), rec["request_chars"] + rec["system_chars"])
            total["output"] += rec["output_tokens"]["value"]
            continue
        sig = [*inputs, ("project:trees", trees_sig([r for _, r in rows]))]
        if run.done(STAGE, sig):
            ctx.info(f"split set {k} ({folder}): finished, its inputs unchanged: not run again (SYRA.R29)")
            continue
        with ctx.event(run, f"split set {k}"):  # the call in its event: its tokens in the trailer
            reply = ad.issue(call)
            write_set(ctx, run, ad, call, rows, reply)
            post = P.Project(store)
            rows2 = [post.find_row(r["id"])[1] for _, r in rows]
            run.finish(STAGE, [*inputs, ("project:trees", trees_sig(rows2))], [run.dir / "keymap.yaml"])
    if dry:
        ctx.info(f"dry run: {total['requests']} split requests, {total['chars']} characters (the system prompt counted "
                 f"once per call); outputs estimated at {total['output']} tokens (dry_run.output.split per call, SYRA.R195); "
                 f"the largest request {total.get('largest', 0)} characters")
    for line in model.infos:
        ctx.info(line)
    return 0


# ------------------------------------------------------------------ writing a reply (SYRA.R177, SYRA.R222)


def _cell_anchor(model, row, exact):
    """An anchor of `exact` in the row's requirement cell, within its table-row passage (role
    `requirement-table-row`), or None where the cell does not hold it."""
    p = model.row_passage(row)
    if p is None or not exact:
        return None
    t = p["text"]
    start = t.find(row["text"])
    if start < 0:
        return None
    i = row["text"].find(exact)
    if i < 0:
        return None
    i += start
    j = i + len(exact)
    a = {"section": str(p["section"]), "exact": exact, "prefix": t[max(0, i - 30):i], "suffix": t[j:j + 30],
         "role": "requirement-table-row"}
    if not a["suffix"]:
        del a["suffix"]
    return a


def normal_rows(reply):
    """{sid: reply row} of a split reply, the first entry of a row kept; `kept_in_parent` read as `no_obligation`."""
    out = {}
    for r in reply.get("rows") or []:
        if isinstance(r, dict) and str(r.get("row")) not in out:
            out[str(r.get("row"))] = r
    return out


def build_tree(model, row, entry, idfor):
    """The nodes of a reply row as graph nodes (SYRA.R177); `idfor(key, node)` gives a node's identifier. Returns
    (tree, {node id: key})."""
    keys = {}
    used = {}

    def conv(nodes, prefix):
        out = []
        for i, n in enumerate(nodes or [], 1):
            if not isinstance(n, dict):
                continue
            path = f"{prefix}{i}"
            k = str(n["key"]) if n.get("key") is not None else path
            used[k] = used.get(k, 0) + 1
            if used[k] > 1:
                k = f"{k}#{used[k]}"
            g = {"id": idfor(k, n)}
            keys[g["id"]] = k
            for f in ("when", "text"):
                if n.get(f):
                    g[f] = str(n[f])
            src = [a for a in (_cell_anchor(model, row, g.get(f)) for f in ("when", "text") if g.get(f)) if a]
            if src:
                g["source"] = src
            if n.get("reworded"):
                g["reworded"] = str(n["reworded"])
                g["reason"] = str(n.get("reason") or "")
                if not g["reason"]:
                    del g["reason"]
            ch = conv(n.get("children"), path + ".")
            if ch:
                g["children"] = ch
            out.append(g)
        return out

    return conv(entry.get("tree"), ""), keys


def node_keys_of(nodes):
    """The `key` values of the nodes of a reply tree (those `call.split` checks for a key twice)."""
    out = []
    for n in nodes or []:
        if isinstance(n, dict):
            if n.get("key") is not None:
                out.append(str(n["key"]))
            out += node_keys_of(n.get("children"))
    return out


def no_obligation(entry):
    parts = entry.get("no_obligation")
    if parts is None:
        parts = entry.get("kept_in_parent")
    out = []
    for p in parts or []:
        if isinstance(p, dict) and p.get("exact"):
            out.append({"exact": str(p["exact"]), "why": str(p.get("why") or "")})
    return out


def _eff(node, inherited):
    return node.get("status") or inherited


CARRIED = ("type", "verification", "uses", "element", "ext-ref", "note", "rationale", "reworded_children")


def resplit(w, rel, row, new_tree, header_status):
    """SYRA.R222: the new tree of a row whose tree is `draft` or `rejected`."""
    row_status = row.get("status") or header_status
    old_tree = row.get("tree") or []
    tstatus = old_tree[0].get("status") or row_status if old_tree else row_status
    old = []  # (node, effective status, parent effective)

    def walk(nodes, inherited):
        for n in nodes:
            st = _eff(n, inherited)
            old.append((n, st))
            walk(n.get("children") or [], st)

    walk(old_tree, row_status)
    matched = {}  # old id -> new node

    def match(nodes):
        for n in nodes:
            for o, st in old:
                if o["id"] in matched or st == "rejected":
                    continue
                if o.get("when") == n.get("when") and o.get("text") == n.get("text"):
                    matched[o["id"]] = n
                    n["id"] = o["id"]
                    for f in CARRIED:
                        if f in o and f not in n:
                            n[f] = copy.deepcopy(o[f])
                    break
            match(n.get("children") or [])

    match(new_tree)
    moved_rc = []
    tops = []

    def keep(nodes, inherited, top):
        out = []
        for n in nodes:
            st = _eff(n, inherited)
            kids = keep(n.get("children") or [], st, top and n["id"] in matched)
            if n["id"] in matched:
                out += kids
                continue
            c = {k: copy.deepcopy(v) for k, v in n.items() if k not in ("children", "reworded_children")}
            if st != row_status and "status" not in c:
                c["status"] = st
            rcs = []
            for rc in n.get("reworded_children") or []:
                (moved_rc if _eff(rc, st) == "approved" else rcs).append(copy.deepcopy(rc))
            if rcs:
                c["reworded_children"] = rcs
            if kids:
                c["children"] = kids
            out.append(c)
        return out

    kept = keep(old_tree, row_status, True)
    tops = [n["id"] for n in kept]
    for n in new_tree:  # the new tree `draft`, its status written where the row's differs (SYRA-19)
        if row_status != "draft":
            n["status"] = "draft"
        if tstatus == "draft" and tops:
            n["replaces"] = list(tops)
    row["tree"] = new_tree
    if kept:
        row["old_tree"] = list(row.get("old_tree") or []) + kept
    if moved_rc:
        row["reworded_children"] = list(row.get("reworded_children") or []) + moved_rc
    unmatched = {o["id"] for o, _ in old if o["id"] not in matched}
    for it in w.issues["issues"]:
        conc = it.get("concerns") or []
        if set(conc) & unmatched:
            it["concerns"] = list(dict.fromkeys(row["id"] if c in unmatched else c for c in conc))
            w.touch(w.cfg["graph"]["issues"])
    return {"matched": sorted(matched), "unmatched": sorted(unmatched), "replaces": tops if tstatus == "draft" else []}


def stage_reply(ctx, run, rows, reply, ids):
    """Stage the writes of a split reply; returns (writer, {node id: (sid, key)}, ids of the set's rows and nodes)."""
    model = P.Project(ctx.store)
    w = Writer(ctx.store, model, ids)
    entries = normal_rows(reply)
    keyof, written = {}, set()
    for _, r0 in rows:
        rel, row = w.row(r0["id"])
        written.add(row["id"])
        e = entries.get(str(row["sid"]))
        if e is None:
            continue
        tree, keys = build_tree(model, row, e, lambda k, n: "@" + k)
        key_by_obj = {id(n): keys[n["id"]] for n, _, _ in walk_children(tree)}
        if row.get("tree") or row.get("old_tree"):
            run.data.setdefault("resplit", {})[row["sid"]] = resplit(w, rel, row, tree, model.header_status(rel))
        else:
            row["tree"] = tree
        for n, _, _ in walk_children(row["tree"]):  # identifiers drawn in tree order, for the unmatched nodes only
            k = key_by_obj[id(n)]
            if n["id"].startswith("@"):
                n["id"] = ids.get(f"{row['sid']}/{k}")
            keyof[n["id"]] = (row["sid"], k)
            written.add(n["id"])
        no = no_obligation(e)
        if no:
            row["no_obligation"] = no
        else:
            row.pop("no_obligation", None)
        w.touch(rel)
    return w, keyof, written


def write_set(ctx, run, ad, call, rows, reply):
    """Write a split reply after its checks (SYRA.R177), with one corrective call (SYRA.R105) and the failures left
    as issues (SYRA.R216)."""
    store = ctx.store
    sids = [r["sid"] for _, r in rows]
    ids = new_ids(store, run.dir, run.seed)

    def checks(rep):
        w, keyof, written = stage_reply(ctx, run, rows, rep, ids)
        w.stage()
        fs = run_named(store, w.book, ["call.split", *GRAPH_CHECKS], ctx, reply=rep, set_rows=sids)
        rowid = {r["id"]: r["sid"] for _, r in rows}
        key_of_item = lambda i: rowid.get(i) or (keyof.get(i) or (None,))[0]  # noqa: E731
        keys = sids + [f"{r.get('row')}/{k}" for r in rep.get("rows") or [] if isinstance(r, dict)
                       for k in node_keys_of(r.get("tree"))]
        return w, relevant(fs, keys=keys, ids=written), key_of_item

    w, fails, key_of_item = checks(reply)
    if fails:
        entries = normal_rows(reply)
        failures, rules = failures_for_corrective(fails, key_of_item, lambda k: entries.get(str(k).split("/")[0]))
        corr = ad.corrective(call, failures, rules, P.prompt("corrective.md"))
        merged, _, extra = merge_by_key(reply.get("rows") or [], corr.get("rows") or [], key="row")
        reply = {**reply, "rows": merged + [x for x in extra if str(x.get("row")) in sids]}
        store.discard()
        w, fails, key_of_item = checks(reply)
        if fails:
            store.discard()
            w, _, _ = stage_reply(ctx, run, rows, reply, ids)
            rowid_of = {r["sid"]: r["id"] for _, r in rows}
            for i, f in enumerate(fails):
                if f.item is None and str(f.key).split("/")[0] in rowid_of:  # `<sid>` or `<sid>/<key>`
                    f.item = rowid_of[str(f.key).split("/")[0]]
                rel = w.row(key_of_item(f.item))[0] if f.item else None
                check_issues(w, [f], f"call {call.name}", w.model.area_of_file.get(rel), keyprefix=f"check/{call.name}/{i}")
            w.stage()
            ctx.info(f"split set {sids[0]}: {len(fails)} check failures left after the corrective call, each an issue "
                     f"(SYRA.R216)")
    return reply
