"""Checks of the work products and of the calls (specification §3.3, SYRA.R32, SYRA.R33, SYRA.R63, SYRA.R70).

Each check prints `OK <check>`, or one `FAIL <check>: <detail>` or `HELD <check>: <detail> (<issue>)` per finding;
information as `INFO`. A finding on an item that an open issue concerns, or on a passage or row that the row of an
open issue names (`passage <n> of chapter <c>`, row `` `<id>` ``), is HELD and not counted.
"""
import difflib
import re
from dataclasses import dataclass, field

import jsonschema

from syr import passages as P
from syr import pdftext
from syr.common import collapse, in_section, load_yaml_dups, norm_name, sha256_file
from syr.config import schema

GRAPH_CHECKS = ["graph.schema", "graph.vocabulary", "graph.link-kind", "graph.direction", "graph.dangling",
                "graph.cycle", "graph.quote", "graph.coverage", "graph.tree-ref"]
GRAPH_INFO = ["graph.tbx", "graph.placement", "graph.ears"]
TREE_CHECKS = ["tree.schema", "tree.id", "tree.soi", "tree.parent", "tree.ends", "tree.owner", "tree.document",
               "tree.source", "tree.lists"]
AREAS_CHECKS = ["areas.mapped", "areas.used", "areas.basis", "areas.name"]
TRIAGE_CATEGORIES = ["requirement", "parameter", "decision", "context", "issue", "information"]
DIFFERENCES = ["same", "split", "merged", "other-kind", "partial", "missing"]
ROLES = ["text", "requirement-table-row", "parameters-index-row", "open-issue-row"]
# interim, finding M5 of the specification: the pilot's list of discipline words
DISCIPLINES = ["pl", "ps", "fpga fabric", "fpga", "fabric", "processor", "processing system", "programmable logic",
               "clock device", "clock devices", "clock chip", "clock chips", "software", "firmware", "hardware"]
LINKS = {  # method §4.4: link -> (kinds it starts at, kinds it ends at)
    "derives-from": ({"requirement"}, {"context", "requirement"}),
    "uses": ({"requirement", "decision"}, {"parameter"}),
    "realizes": ({"decision"}, {"requirement"}),
    "concerns": ({"issue"}, {"requirement", "parameter", "decision", "context", "issue"}),
}
TBX_RE = re.compile(r"\b(TBD|TBR)\b")
EARS_RE = re.compile(r"^\s*(While|When|Where|If)\b")
# the text of the rule each check holds, carried by a corrective call (SYRA.R21)
RULES = {
    "graph.schema": "Every item has id, kind, text, source, status and level; a requirement has a type; an interface requirement and an allocation decision name an element; a decision and a context item have a subtype; a parameter has a value; an issue item has an issue number; only a requirement has a type (method §4.2).",
    "graph.vocabulary": "Every value is in its vocabulary (method §4.1, §4.2, §4.5); an area is an area of the functional-area file.",
    "graph.link-kind": "A link starts and ends at the kinds method §4.4 allows: derives-from requirement to context or requirement; uses requirement or decision to parameter; realizes decision to requirement; concerns issue to any item.",
    "graph.direction": "A link runs in the direction method §4.4 gives it.",
    "graph.dangling": "Every link target is an item of the chapter graph.",
    "graph.cycle": "No cycle among derives-from, uses and realizes.",
    "graph.quote": "Every anchor's exact text is in a passage of its section or subsections, in the source version it names.",
    "graph.coverage": "Every passage of the chapter and every row citing it is cited by an item or on the list of passages without an item, not both (method §4.1).",
    "graph.tree-ref": "An element is an identifier of the product-tree file.",
    "call.triage": "Every passage of the chapter gets exactly one category of the six: requirement, parameter, decision, context, issue, information (method §3).",
    "call.candidates": "Every key once; every anchor names a passage given, a role of the vocabulary and a quote found in that passage; every passage not triaged information and every row is cited or under no_item, not both (method §3).",
    "call.comparison": "Every earlier requirement is paired exactly once; every identifier is an item of the chapter graph; every difference is one of same, split, merged, other-kind, partial, missing.",
    "tree.schema": "The product-tree file has the form of its schema.",
    "tree.id": "Every identifier is used once.",
    "tree.soi": "Exactly one element is the system of interest, and it has no parent.",
    "tree.parent": "Every other element has a parent that is an element; no cycle; every chain reaches the system of interest.",
    "tree.ends": "Every interface has two ends that are items of the tree, different, and not both external.",
    "tree.owner": "An owner only on a developed element, with the value SYA.",
    "tree.document": "Every document exists and its SHA-256 matches.",
    "tree.source": "Every source is found: an HTML quote in a passage of its section, a PDF phrase on its page, an issue number known, closed and its quote in its answer.",
    "tree.lists": "Every guide-list entry is on its page and is covered by an item or excluded with a reason.",
}


@dataclass
class Finding:
    check: str
    detail: str
    level: str = "FAIL"
    item: str = None
    key: str = None
    passage: int = None
    row: str = None
    issue: str = None
    data: dict = field(default_factory=dict)

    def line(self):
        if self.level == "HELD":
            return f"HELD {self.check}: {self.detail} ({self.issue})"
        return f"{self.level} {self.check}: {self.detail}"


def failures(findings):
    return [f for f in findings if f.level == "FAIL"]


def report(findings, checks):
    """The printed report: per check `OK`, or its FAIL and HELD lines; then the INFO lines."""
    out = []
    for c in checks:
        mine = [f for f in findings if f.check == c and f.level in ("FAIL", "HELD")]
        out += [f.line() for f in mine] if mine else [f"OK {c}"]
    out += [f.line() for f in findings if f.level == "INFO"]
    n = len(failures(findings))
    held = sum(1 for f in findings if f.level == "HELD")
    out.append(f"{n} failures, {held} held")
    return "\n".join(out) + "\n"


# ---------------------------------------------------------------- held (SYRA.R33)
def held_items(graph, book):
    """{item id: issue number} of the items an open issue item of the graph concerns."""
    out = {}
    for i in items_of(graph):
        if i.get("kind") == "issue" and i.get("status") not in ("rejected", "superseded") and book.is_open(i.get("iss")):
            for t in i.get("concerns") or []:
                out.setdefault(t, str(i.get("iss") or i.get("id")))
    return out


def apply_held(findings, held, book, chapter):
    prefs, rrefs = book.open_refs() if book else ({}, {})
    for f in findings:
        if f.level != "FAIL":
            continue
        iss = None
        if f.item and f.item in held:
            iss = held[f.item]
        elif f.passage is not None and (int(f.passage), str(chapter)) in prefs:
            iss = prefs[(int(f.passage), str(chapter))]
        elif f.row and f.row in rrefs:
            iss = rrefs[f.row]
        if iss:
            f.level, f.issue = "HELD", iss
    return findings


# ---------------------------------------------------------------- chapter graph
def items_of(g):
    return [i for i in (g.get("items") or []) if isinstance(i, dict)] if isinstance(g, dict) else []


def _links(g):
    for it in items_of(g):
        for ln in LINKS:
            for t in it.get(ln) or []:
                yield it, ln, t


def check_schema(g):
    out = []
    items = g.get("items") if isinstance(g, dict) and isinstance(g.get("items"), list) else []
    v = jsonschema.Draft202012Validator(schema("graph"))
    for e in sorted(v.iter_errors(g), key=lambda e: (list(map(str, e.absolute_path)), e.message)):
        if e.validator in ("enum", "const"):
            continue
        path = list(e.absolute_path)
        iid = None
        if len(path) > 1 and path[0] == "items" and isinstance(path[1], int) and isinstance(items[path[1]], dict):
            iid = items[path[1]].get("id")
        msg = e.message
        if e.validator is None or msg.startswith("False schema"):
            msg = f"'{path[-1]}' is not allowed for kind {items[path[1]].get('kind')}" if iid else msg
        out.append(Finding("graph.schema", f"{'/'.join(map(str, path)) or '(root)'}{' (' + iid + ')' if iid else ''}: {msg[:200]}", item=iid))
    return out


def check_vocabulary(g, area_ids):
    d = schema("graph")["$defs"]
    out = []

    def val(it, what, v, name):
        if v is not None and v not in d[name]["enum"]:
            out.append(Finding("graph.vocabulary", f"{it.get('id')} {what}: '{v}' is not in {name[6:]}", item=it.get("id")))

    for it in items_of(g):
        val(it, "kind", it.get("kind"), "vocab-kind")
        val(it, "type", it.get("type"), "vocab-type")
        val(it, "status", it.get("status"), "vocab-status")
        val(it, "level", it.get("level"), "vocab-level")
        if it.get("kind") == "decision":
            val(it, "subtype", it.get("subtype"), "vocab-subtype-decision")
        if it.get("kind") == "context":
            val(it, "subtype", it.get("subtype"), "vocab-subtype-context")
        if isinstance(it.get("verification"), dict):
            val(it, "verification", it["verification"].get("method"), "vocab-verification")
        if isinstance(it.get("tbx"), dict):
            val(it, "tbx", it["tbx"].get("value"), "vocab-tbx")
        for a in it.get("source") or []:
            if isinstance(a, dict):
                val(it, "anchor role", a.get("role"), "vocab-role")
        if "area" in it and it["area"] not in area_ids:
            out.append(Finding("graph.vocabulary", f"{it.get('id')} area: '{it['area']}' is not an area of the functional-area file", item=it.get("id")))
    return out


def check_links(g):
    kinds = {i.get("id"): i.get("kind") for i in items_of(g)}
    kk, dr, dg = [], [], []
    for it, ln, t in _links(g):
        frm, to = LINKS[ln]
        a, iid = it.get("kind"), it.get("id")
        if t not in kinds:
            dg.append(Finding("graph.dangling", f"{iid} {ln} {t}: no item of the file", item=iid))
            continue
        b = kinds[t]
        if a in frm and b in to:
            continue
        if b in frm and a in to:
            dr.append(Finding("graph.direction", f"{iid} ({a}) {ln} {t} ({b}): reversed; {ln} runs from {'/'.join(sorted(frm))} to {'/'.join(sorted(to))}", item=iid))
        else:
            kk.append(Finding("graph.link-kind", f"{iid} ({a}) {ln} {t} ({b}): {ln} runs from {'/'.join(sorted(frm))} to {'/'.join(sorted(to))}", item=iid))
    return kk, dr, dg


def check_cycle(g):
    ids = [i.get("id") for i in items_of(g)]
    adj = {i: [] for i in ids}
    for it, ln, t in _links(g):
        if ln != "concerns" and t in adj:
            adj[it.get("id")].append(t)
    out, state, seen = [], {}, set()

    def visit(n, path):
        state[n] = 1
        for m in adj[n]:
            if state.get(m) == 1 and m in path:
                cyc = path[path.index(m):]
                if frozenset(cyc) not in seen:
                    seen.add(frozenset(cyc))
                    out.append(Finding("graph.cycle", "cycle " + " -> ".join(cyc + [m]), item=cyc[0]))
            elif m not in state:
                visit(m, path + [m])
        state[n] = 2

    for n in sorted(adj, key=str):
        if n not in state:
            visit(n, [n])
    return out


def quote_change(passages, section, exact):
    """'changed' when a passage of the section holds a close match of the quote, else 'vanished' (SYRA.R63)."""
    q = collapse(exact)
    for p in passages:
        if not in_section(p["section"], section):
            continue
        t = p["text"]
        if len(q) <= len(t):
            sm = difflib.SequenceMatcher(None, q, t, autojunk=False)
            blocks = sum(b.size for b in sm.get_matching_blocks())
            if blocks / max(len(q), 1) >= 0.8:
                return "changed"
        elif difflib.SequenceMatcher(None, q, t, autojunk=False).ratio() >= 0.8:
            return "changed"
    return "vanished"


def check_quote(g, passages, version):
    out = []
    sels = [(i.get("id"), a) for i in items_of(g) for a in i.get("source") or [] if isinstance(a, dict)]
    sels += [(None, s) for s in (g.get("without_item") or []) if isinstance(s, dict)]
    for iid, a in sels:
        sec, exact, ver = str(a.get("section", "")), str(a.get("exact", "")), str(a.get("version", ""))
        who = iid or "without_item"
        if P.find(passages, sec, exact):
            continue
        if ver != str(version):
            how = quote_change(passages, sec, exact)
            out.append(Finding("graph.quote", f"{who}: quote of version {ver} {how} in version {version} (section {sec}): '{collapse(exact)[:60]}'",
                               item=iid, data={"change": how}))
        else:
            out.append(Finding("graph.quote", f"{who}: '{collapse(exact)[:60]}' not in a passage of section {sec} of version {ver}", item=iid))
    return out


def cited_units(selectors, units):
    got = {}
    for owner, a in selectors:
        q = collapse(a.get("exact", ""))
        for n, u in units.items():
            if q and in_section(u["section"], str(a.get("section", ""))) and q in u["text"]:
                got.setdefault(n, []).append(owner)
    return got


def check_coverage(g, units, chapter):
    cited = cited_units([(i.get("id"), a) for i in items_of(g) for a in i.get("source") or [] if isinstance(a, dict)], units)
    listed = cited_units([(None, s) for s in g.get("without_item") or [] if isinstance(s, dict)], units)
    out = []
    for n, u in sorted(units.items()):
        what = f"row `{u['row']}` (passage {n})" if u["row"] else f"passage {n} of chapter {chapter}"
        if n not in cited and n not in listed:
            out.append(Finding("graph.coverage", f"{what} is cited by no item and not on without_item: '{u['text'][:60]}'", passage=n, row=u["row"]))
        elif n in cited and n in listed:
            out.append(Finding("graph.coverage", f"{what} is cited by an item and on without_item", passage=n, row=u["row"]))
    return out


def check_tree_ref(g, tree_ids):
    return [Finding("graph.tree-ref", f"{i.get('id')} element: '{i['element']}' is not an identifier of the product-tree file", item=i.get("id"))
            for i in items_of(g) if "element" in i and i["element"] not in tree_ids]


def tbx_items(g):
    out = []
    for i in items_of(g):
        v = i.get("value")
        hay = str(i.get("text", "")) + " " + (" ".join(map(str, v.values())) if isinstance(v, dict) else str(v or ""))
        if TBX_RE.search(hay) or i.get("tbx"):
            out.append(i.get("id"))
    return out


def placement_flags(g):
    kinds = {i.get("id"): i.get("kind") for i in items_of(g)}
    by = {}
    for it, ln, t in _links(g):
        if ln == "uses" and kinds.get(t) == "parameter":
            by.setdefault(t, set()).add(it.get("kind"))
    return sorted(t for t, ks in by.items() if "decision" in ks and "requirement" not in ks)


def ears_counts(g):
    out = {}
    for i in items_of(g):
        c = out.setdefault(str(i.get("kind")), {"items": 0, "While": 0, "When": 0, "Where": 0, "If": 0})
        c["items"] += 1
        m = EARS_RE.match(str(i.get("text", "")))
        if m:
            c[m.group(1)] += 1
    return out


def graph_checks(g, ctx):
    """All checks of a chapter graph; ctx: version, passages (source), units, area_ids, tree_ids, book, chapter."""
    f = check_schema(g)
    f += check_vocabulary(g, ctx["area_ids"])
    kk, dr, dg = check_links(g)
    f += kk + dr + dg + check_cycle(g)
    f += check_quote(g, ctx["passages"], ctx["version"])
    f += check_coverage(g, ctx["units"], ctx["chapter"])
    f += check_tree_ref(g, ctx["tree_ids"])
    tb = tbx_items(g)
    f.append(Finding("graph.tbx", f"{len(tb)} items with a TBD or TBR marker" + (": " + ", ".join(map(str, tb)) if tb else ""), level="INFO"))
    pf = placement_flags(g)
    f.append(Finding("graph.placement", f"{len(pf)} parameters used by decisions and by no requirement" + (": " + ", ".join(pf) if pf else ""), level="INFO"))
    for k, c in sorted(ears_counts(g).items()):
        f.append(Finding("graph.ears", f"{k}: " + ", ".join(f"{n} {v}" for n, v in c.items()), level="INFO"))
    return apply_held(f, held_items(g, ctx["book"]), ctx["book"], ctx["chapter"])


# ---------------------------------------------------------------- calls
def check_triage(reply, passages):
    out, tri = [], {str(k): v for k, v in ((reply or {}).get("triage") or {}).items()}
    want = [str(p["n"]) for p in passages]
    for n in want:
        if n not in tri:
            out.append(Finding("call.triage", f"passage {n} has no category", passage=int(n)))
    for n, c in tri.items():
        if n not in want:
            out.append(Finding("call.triage", f"passage {n} is not a passage of the chapter", passage=int(n) if n.isdigit() else None))
        elif c not in TRIAGE_CATEGORIES:
            out.append(Finding("call.triage", f"passage {n}: category '{c}' is not one of the six", passage=int(n)))
    return out


def check_candidates(reply, units, triage, chapter):
    out, items = [], (reply or {}).get("items") or []
    keys = [str(i.get("key")) for i in items]
    for k in sorted({k for k in keys if keys.count(k) > 1}):
        out.append(Finding("call.candidates", f"key {k} given {keys.count(k)} times", key=k))
    cited = {}
    for it in items:
        k = str(it.get("key"))
        for a in it.get("source") or []:
            n = str(a.get("passage"))
            u = units.get(int(n)) if n.isdigit() else None
            if u is None:
                out.append(Finding("call.candidates", f"{k}: passage {n} is not a passage given", key=k))
                continue
            if a.get("role", "text") not in ROLES:
                out.append(Finding("call.candidates", f"{k}: role '{a.get('role')}' is not in the role vocabulary", key=k))
            if collapse(a.get("exact", "")) not in u["text"] or not collapse(a.get("exact", "")):
                out.append(Finding("call.candidates", f"{k}: quote '{collapse(a.get('exact', ''))[:60]}' not in passage {n}", key=k, passage=int(n)))
            cited.setdefault(int(n), []).append(k)
    no_item = {int(str(x.get("passage"))) for x in (reply or {}).get("no_item") or [] if str(x.get("passage")).isdigit()}
    content = [n for n, u in units.items() if u["row"] or (triage or {}).get(str(n)) != "information"]
    for n in sorted(content):
        u = units[n]
        what = f"row `{u['row']}` (passage {n})" if u["row"] else f"passage {n} of chapter {chapter}"
        if n not in cited and n not in no_item:
            out.append(Finding("call.candidates", f"{what} is neither cited nor under no_item", passage=n, row=u["row"]))
        elif n in cited and n in no_item:
            out.append(Finding("call.candidates", f"{what} is cited and under no_item", passage=n, row=u["row"]))
    return out


def new_only_ids(entries):
    """The item ids of `new_only`: an id, or `new` and `note` (the pilot's form)."""
    return [str(e.get("new")) if isinstance(e, dict) else str(e) for e in entries or []]


def check_comparison(reply, earlier_ids, graph_ids):
    out, pairs = [], (reply or {}).get("pairs") or []
    olds = [str(p.get("old")) for p in pairs]
    for e in earlier_ids:
        c = olds.count(str(e))
        if c != 1:
            out.append(Finding("call.comparison", f"earlier requirement {e} paired {c} times"))
    for o in sorted(set(olds) - set(map(str, earlier_ids))):
        out.append(Finding("call.comparison", f"{o} is not a requirement of the earlier set"))
    for p in pairs:
        new = p.get("new")
        for i in ([new] if isinstance(new, str) else new or []):
            if i not in graph_ids:
                out.append(Finding("call.comparison", f"pair of {p.get('old')}: {i} is not an item of the graph"))
        if p.get("difference") not in DIFFERENCES:
            out.append(Finding("call.comparison", f"pair of {p.get('old')}: difference '{p.get('difference')}' is not in the vocabulary"))
    for i in new_only_ids((reply or {}).get("new_only")):
        if i not in graph_ids:
            out.append(Finding("call.comparison", f"new_only {i} is not an item of the graph"))
    return out


# ---------------------------------------------------------------- product-tree file
def tree_checks(tree, ctx):
    """ctx: root (project folder), lists (guide-list entries or None), guide (document key), book (IssueBook or None),
    issue_conf ({file: issues-file configuration})."""
    f = []
    T = lambda c, d, item=None: f.append(Finding(c, d, item=item))  # noqa: E731
    for w, m, e in _schema_errs(tree, "product-tree"):
        T("tree.schema", f"{w}: {m[:200]}")
    if not isinstance(tree, dict):
        return f
    items = [i for i in tree.get("items") or [] if isinstance(i, dict)]
    by_id = {}
    for it in items:
        if it.get("id") in by_id:
            T("tree.id", f"{it.get('id')} used twice", it.get("id"))
        by_id.setdefault(it.get("id"), it)
    elements = {i: it for i, it in by_id.items() if it.get("kind") == "element"}
    sois = [i for i, it in elements.items() if it.get("soi")]
    if len(sois) != 1:
        T("tree.soi", f"{len(sois)} elements are the system of interest, expected 1")
    for i in sois:
        if "parent" in elements[i]:
            T("tree.soi", f"{i}: the system of interest has a parent", i)
    broken, cycles = set(), set()
    for i, it in elements.items():
        if it.get("soi"):
            continue
        if "parent" not in it:
            T("tree.parent", f"{i}: no parent; the chain does not reach the system of interest", i)
            broken.add(i)
            continue
        p = it["parent"]
        if p not in by_id:
            T("tree.parent", f"{i}: parent {p} missing", i)
            broken.add(i)
        elif p not in elements:
            T("tree.parent", f"{i}: parent {p} is not an element", i)
            broken.add(i)
    for i, it in elements.items():
        if it.get("soi") or i in broken:
            continue
        seen, cur = [i], it
        while True:
            p = cur.get("parent")
            if cur.get("soi") or p is None or p in broken or p not in elements:
                break
            if p in seen:
                cyc = frozenset(seen[seen.index(p):])
                if cyc not in cycles:
                    cycles.add(cyc)
                    T("tree.parent", f"cycle of parents: {' -> '.join(seen[seen.index(p):] + [p])}", p)
                break
            seen.append(p)
            cur = elements[p]
    for i, it in by_id.items():
        if it.get("kind") == "interface":
            ends = it.get("ends") or []
            if len(ends) != 2 or any(e not in by_id or by_id[e].get("kind") == "interface" for e in ends):
                T("tree.ends", f"{i}: an end missing ({ends})", i)
            elif ends[0] == ends[1]:
                T("tree.ends", f"{i}: both ends are {ends[0]}", i)
            elif all(by_id[e].get("kind") == "external" for e in ends):
                T("tree.ends", f"{i}: both ends are external", i)
        if "owner" in it:
            bad = []
            if not (it.get("kind") == "element" and it.get("origin") == "developed"):
                bad.append("an owner on an item that is not a developed element")
            if it["owner"] != "SYA":
                bad.append(f"owner '{it['owner']}' is not SYA")
            if bad:
                T("tree.owner", f"{i}: " + "; ".join(bad), i)
    docs = {}
    for key, d in (tree.get("documents") or {}).items():
        p = ctx["root"] / str(d.get("file"))
        if not p.is_file():
            T("tree.document", f"{key}: {d.get('file')} missing")
        elif sha256_file(p) != d.get("sha256"):
            T("tree.document", f"{key}: SHA-256 of {d.get('file')} differs")
        else:
            docs[key] = (d.get("form"), p, d.get("file"))
    html_cache = {}
    for i, it in by_id.items():
        for s in it.get("sources") or []:
            if not isinstance(s, dict):
                continue
            where = f"{i} source {s.get('doc')}"
            if s.get("doc") not in (tree.get("documents") or {}):
                T("tree.source", f"{where}: unknown document", i)
                continue
            if s["doc"] not in docs:
                continue
            form, p, rel = docs[s["doc"]]
            q = s.get("quote", "")
            if form == "html":
                if p not in html_cache:
                    html_cache[p] = P.parse_html(p.read_bytes())
                if "section" not in s or not P.find(html_cache[p], str(s["section"]), q):
                    T("tree.source", f"{where}: quote not in a passage of section {s.get('section')}", i)
            elif form == "pdf":
                if "page" not in s or not pdftext.on_page(p, s["page"], q):
                    T("tree.source", f"{where}: phrase not on page {s.get('page')}", i)
            else:
                book = ctx.get("book")
                row = None
                if book:
                    row = next((r for g in book.files if g.path.resolve() == p.resolve() for r in g.rows if r["id"] == s.get("issue")), None)
                if not s.get("issue") or row is None:
                    T("tree.source", f"{where}: issue {s.get('issue')} unknown", i)
                elif row["status"] != "closed":
                    T("tree.source", f"{where}: issue {s['issue']} is not closed", i)
                elif collapse(q) not in collapse(row["answer"]):
                    T("tree.source", f"{where}: quote not in the answer of {s['issue']}", i)
    lists = ctx.get("lists")
    if lists is not None:
        excl = {(x.get("list"), x.get("name")) for x in tree.get("exclusions") or [] if str(x.get("reason", "")).strip()}
        guide = docs.get(ctx.get("guide"))
        for e in lists:
            name = f"{e.get('list')}: '{e.get('name')}'"
            if guide and guide[0] == "pdf" and not pdftext.on_page(guide[1], e.get("page", 0), e.get("name", "")):
                T("tree.lists", f"{name} not on page {e.get('page')} of the guide")
            cov = [c for c in e.get("covered_by") or [] if c in by_id]
            if not cov and (e.get("list"), e.get("name")) not in excl:
                T("tree.lists", f"{name} neither covered by an item nor excluded with a reason")
    return f


def _schema_errs(data, name):
    v = jsonschema.Draft202012Validator(schema(name))
    return [(".".join(map(str, e.absolute_path)) or "(root)", e.message, e)
            for e in sorted(v.iter_errors(data), key=lambda e: (list(map(str, e.absolute_path)), e.message))]


# ---------------------------------------------------------------- functional-area file
def areas_checks(text, sections, tree_ids):
    """text: the areas file as written (a key given twice is seen); sections: those of the source."""
    data, dups = load_yaml_dups(text)
    f = []
    A = lambda c, d: f.append(Finding(c, d))  # noqa: E731
    errs = _schema_errs(data, "areas")
    if errs:
        for w, m, _ in errs:
            A("areas.mapped", f"{w}: {m[:200]}")
        return f
    smap = {str(k): v for k, v in (data.get("sections") or {}).items()}
    ids = [a["id"] for a in data["areas"]]
    for k, line in dups:
        if k in smap:
            A("areas.mapped", f"section {k} mapped twice (line {line})")
    for s in sections:
        if s not in smap:
            A("areas.mapped", f"section {s} not mapped")
    for s, v in smap.items():
        if s not in sections:
            A("areas.mapped", f"section {s} is not a section of the source")
        elif v["area"] == "none":
            if not str(v.get("note", "")).strip():
                A("areas.mapped", f"section {s}: area none without a note")
        elif v["area"] not in ids:
            A("areas.mapped", f"section {s}: area '{v['area']}' is not an area of the file")
    used = {v["area"] for v in smap.values()}
    for i in ids:
        if i not in used:
            A("areas.used", f"area '{i}' used by no section")
    types = schema("graph")["$defs"]["vocab-type"]["enum"]
    bad = {norm_name(t): f"the requirement type '{t}'" for t in types}
    bad.update({norm_name(w): f"the discipline word '{w}'" for w in DISCIPLINES})
    for a in data["areas"]:
        if not a.get("basis"):
            A("areas.basis", f"area '{a['id']}': empty basis")
        for b in a.get("basis") or []:
            if b not in tree_ids:
                A("areas.basis", f"area '{a['id']}': basis {b} is not in the product tree")
        for fld in ("id", "name"):
            w = bad.get(norm_name(a.get(fld, "")))
            if w:
                A("areas.name", f"area '{a['id']}': {fld} '{a.get(fld)}' is {w}")
                break
    return f


def areas_data(text):
    """The areas file with every section key a string as written."""
    data, _ = load_yaml_dups(text)
    return data
