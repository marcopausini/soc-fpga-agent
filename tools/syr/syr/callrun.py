"""What the split, reconcile and propose runs share: the run of the checks after a call, the corrective call
(SYRA.R105) and its guard (SYRA.R22), the failures left after it (SYRA.R216), and the writes of one driver event.

Checks after a call: the call's own checks (`call.split`; `call.packet` and `call.reconcile` or `call.propose`; built by
part I2b in `syr.checks.calls`, the inputs given as attributes of the check context as its docstring states:
`unit_context()`) and the graph checks the stage names, each called through the runner by its name; a check not
registered (not yet built) is skipped and listed as information. Only the findings on the items of this call
count for its corrective call and for SYRA.R216: findings with a key of the reply, on an item the call wrote, or on a
passage of the unit.

`Writer`: the graph files and the issue file of one event, changed in memory and staged through the store at the end
(`stage()`); the issue items it adds are numbered by the `issues.IssueBook` (SYRA.R221), their rows appended to the
file new issues go to.
"""
import copy

from syr import checks as C
from syr.common import dump_yaml
from syr.forms import SUBTYPE_OF_MARK, header, walk_children


def load_registry():
    """Import the checks of `syr/checks/` (part I2b's) so that they register."""
    try:
        C.load_checks()
    except Exception:  # noqa: BLE001 - a module of another part that does not import leaves its checks out
        pass


def rule_text(name):
    """The rule of a check, as the `RULES` of its module in `syr/checks/` states it, for a corrective call."""
    import sys
    for mod, m in list(sys.modules.items()):
        if mod.startswith("syr.checks.") and name in (getattr(m, "RULES", None) or {}):
            return m.RULES[name]
    return "see specification §3.3"


def packet_passages(model, u):
    """The passages of a unit's packet as `call.packet` and `call.propose` read them: [{id, text}]."""
    return [{"id": i, "text": model.pid[i]["text"]} for i in u.passage_ids() if i in model.pid]


def unit_context(model, u):
    """The unit as `call.reconcile` reads it: its packet, its stated rows (with their trees) and the sections each
    row cites."""
    rows = [r for _, r in u.rows]
    return {"packet": packet_passages(model, u), "rows": rows, "cites": {r["sid"]: model.cited(r) for r in rows}}


def note(ctx, line):
    """An information line of the run, once."""
    if line not in ctx.infos:
        ctx.info(line)


def run_named(store, book, names, ctx, **extra):
    """Run the checks named, those registered; the others listed as information, once, as skipped. Returns the
    findings, held as SYRA.R217 states."""
    load_registry()
    have = set(C.registered())
    todo = [n for n in names if n in have]
    for n in names:
        if n not in have:
            note(ctx, f"check {n} is not built: skipped after the call")
    if not todo:
        return []
    ctx = C.Context(store, book, **extra)
    _, findings = C.run(None, ctx, names=todo)
    return findings


def relevant(findings, keys=(), ids=(), passages=()):
    """The failures that are this call's: every failure of a `call.*` check (they check this call's reply and
    request only); of the graph checks, those on a key of its reply, on an item it wrote, on a passage of its unit."""
    keys, ids, passages = set(map(str, keys)), set(map(str, ids)), set(map(str, passages))
    out = []
    for f in findings:
        if not f.failure:
            continue
        if f.check.startswith("call.") or (f.key is not None and str(f.key) in keys) or (f.item is not None and str(f.item) in ids) \
                or any(str(i) in ids for i in f.items) or (f.passage is not None and str(f.passage) in passages):
            out.append(f)
    return out


def failures_for_corrective(fails, key_of, item_of):
    """SYRA.R105: the failing items by key, each with every check's message (a failure on no item of the reply, such
    as a field outside the writer table at its top, under the key `reply`); and the rule texts."""
    by = {}
    for f in fails:
        k = str(f.key) if f.key is not None else ((key_of(f.item) if f.item is not None else None) or "reply")
        e = by.setdefault(k, {"key": k, "item": item_of(k), "checks": []})
        e["checks"].append({"check": f.check, "message": f.detail})
    rules = []
    for f in fails:
        r = f"{f.check}: {rule_text(f.check)}"
        if r not in rules:
            rules.append(r)
    return list(by.values()), rules


def type_guard(before, after, key):
    """SYRA.R22: the items of `after` whose `type` differs from that of the item of the same key in `before` (a
    corrective reply that changes the type of an item), as {key: (before item, old type, new type)}."""
    old = {str(i.get(key)): i for i in before or [] if isinstance(i, dict)}
    out = {}
    for i in after or []:
        if not isinstance(i, dict):
            continue
        k = str(i.get(key))
        b = old.get(k)
        if b is not None and b.get("type") and i.get("type") != b.get("type"):
            out[k] = (b, b.get("type"), i.get("type"))
    return out


class Writer:
    """The graph files and the issue file of one driver event, changed in memory and staged at `stage()`."""

    def __init__(self, store, model, ids):
        self.store, self.cfg, self.model, self.ids = store, store.cfg, model, ids
        self.files = {rel: copy.deepcopy(g) for rel, g in model.files.items()}
        g = copy.deepcopy(model.issue_graph) if model.issue_graph else {}
        g.setdefault("header", header(self.cfg))
        g.setdefault("issues", [])
        self.issues = g
        self.book = model.book
        self.changed = set()
        self.new_issues = []  # (issue number, issue item id or None)

    # ---------------------------------------------------------------- lookups
    def row(self, rid):
        for rel, g in self.files.items():
            for r in (g or {}).get("rows") or []:
                if r.get("id") == rid or r.get("sid") == rid:
                    return rel, r
        return None, None

    def node(self, nid):
        for rel, g in self.files.items():
            for r in (g or {}).get("rows") or []:
                for n, _, _ in walk_children(r.get("tree")):
                    if n.get("id") == nid:
                        return rel, r, n
        return None, None, None

    def touch(self, rel):
        self.changed.add(rel)

    def area_file(self, area):
        """The configured graph file of an area (the `graph` list; SYRA-17 b), or the path it would have."""
        return self.cfg.area_files().get(area) or f"syr/graph/{area}.yaml"

    def ensure_file(self, rel, area):
        if self.files.get(rel) is None:
            a = next((x for x in self.model.area_list if x["id"] == area), None) or {"id": area, "name": area.capitalize()}
            self.files[rel] = {"header": header(self.cfg, "draft", a), "rows": []}
        return self.files[rel]

    # ---------------------------------------------------------------- issue items (SYRA.R221)
    def add_issue(self, mark, concerns, question, raised_by, source=None, area=None, unit=None, reworded=None,
                  key=None, iss=None):
        """Append an issue item and its row in the issues list (or only the row where `concerns` is None, SYRA.R216
        for a unit with no live row). Returns (number, item id or None)."""
        num = self.book.number_for(iss, question, raised_by)
        if concerns is None:
            self.new_issues.append((num, None))
            return num, None
        iid = self.ids.get(key or f"issue/{num}")
        it = {"id": iid, "iss": num, "subtype": SUBTYPE_OF_MARK.get(mark, "gap"), "mark": mark,
              "concerns": list(dict.fromkeys(concerns))}
        if source:
            it["source"] = source
        if area:
            it["area"] = area
        if unit:
            it["unit"] = str(unit)
        if reworded:
            it["reworded"] = reworded
        self.issues["issues"].append(it)
        self.touch(self.cfg["graph"]["issues"])
        self.new_issues.append((num, iid))
        return num, iid

    def issue_by_iss(self, num):
        return next((i for i in self.issues["issues"] if i.get("iss") == num), None)

    # ---------------------------------------------------------------- staging
    def stage(self):
        """Stage every changed file through the store (SYRA.R97; a file outside the `graph` list stops, SYRA-17 b)."""
        for rel in sorted(self.changed, key=lambda r: list(self.files).index(r) if r in self.files else 10 ** 6):
            data = self.issues if rel == self.cfg["graph"]["issues"] else self.files[rel]
            self.store.write_text(rel, dump_yaml(data))


def check_issues(w, fails, raised_by, area, unit=None, key_item=None, unit_rows=None, keyprefix="check"):
    """SYRA.R216: for each failure left after the corrective call, an issue item of mark `check` per failing item and
    check, its question the check's message, anchored on the quote of the failure where the passage index holds
    it, concerning the item, or the row the failure names, or, for a failure on a passage, the unit's rows, its row
    naming the passage (`passage <id>`); in a unit with no live row, that row of the issues list alone."""
    from syr.issues import ref
    from syr.packet import find_anchor
    made = []
    seen = set()
    for f in fails:
        item = f.item or (key_item(f.key) if key_item else None)
        tag = (f.check, item, f.passage, f.detail)
        if tag in seen:
            continue
        seen.add(tag)
        q = f.detail
        src = None
        quote = getattr(f, "quote", None)
        if quote and quote.get("exact"):
            p = w.model.pid.get(str(quote.get("ref")))
            if p is not None:
                a = find_anchor(w.model, p["section"], quote["exact"], "text", prefer=p["id"])
                src = [a] if a else None
        if item:
            conc = [item]
        elif f.passage:
            q = f"{q} {ref('passage', f.passage)}"
            conc = list(unit_rows or []) or None
        else:
            conc = list(unit_rows or []) or None
        num, iid = w.add_issue("check", conc, q, f"{raised_by}; check {f.check}", source=src, area=area, unit=unit,
                               key=f"{keyprefix}/{f.check}/{item or f.passage}/{len(made)}")
        made.append((num, iid, f))
    return made
