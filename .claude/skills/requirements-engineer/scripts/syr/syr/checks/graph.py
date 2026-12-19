"""Checks of the graph files, the issues list and rulings, and the passage index (specification §3.3, SYRA.R32).

Registered for the work product `graph` (in this order): `graph.schema`, `graph.vocabulary`, `graph.link-kind`,
`graph.direction`, `graph.dangling`, `graph.cycle`, `graph.quote` (SYRA.R63), `graph.import`, `graph.verbatim`,
`graph.condition`, `graph.number`, `graph.rationale`, `graph.tree-ref` (SYRA.R204), `graph.id`, and the information
checks `graph.tbx`, `graph.ears`; for `issues`: `issues.number`, `issues.owner`; for `passages`: `passages.schema`. `syr check graph`
runs the three products.

Every finding names what it is on (`item`, `passage`, `section`), so that an open issue can hold it (SYRA.R217).
The graph files are read from the configured list only, never a glob (SYRA-17 b).

Readings of this build (named in the report of I2b):
- `graph.schema` also fails an item whose `status` equals the status it inherits (the header's, or its row's or node's
  for a node and a reworded child): a header field repeated on an item (method §4.2, SYRA-19);
- `graph.quote` searches the passage records of the anchor's own section, in the configured source version (the
  passage index where it is of that version, else the source parsed); where the header names another version, each
  quote not found is listed as changed or vanished (SYRA.R63);
- `graph.condition`: the source sentence of a quote is the sentence of its passage (of its cell, for a table row) that
  holds the quote or that the quote holds; its condition clause is one that opens the sentence: the sentence's first
  word is "When", "While", "If" or "Where", as written (capitalised); a keyword elsewhere in the sentence is not read
  as its condition clause; the clause runs to the next comma or the sentence end; the text
  fails when it lacks the clause's keyword or a number or identifier of the clause;
- `graph.number`: a number is a run of digits (with `.` or `,` groups, or `0x…`) not inside a word; an identifier is a
  word of letters and digits joined by `_` or `-` that holds an upper-case letter and a digit or an `_`; "its row or
  table line" is the stated row an item stands under (text, value, apply, source cell) and the whole passage of a
  quoted table row;
- `graph.id` reads the base branch for the identifiers it added since the work tree's branch left it (the files of the
  namespace at the merge base of `HEAD` and the base branch subtracted), so that a file the run changed, moved an item
  out of or removed is not read twice; an identifier is held twice when two `id` fields hold it, in one file or in two.
"""
import difflib
import re
from collections import defaultdict

import jsonschema

from syr import forms as F
from syr import gitops
from syr import ids as I
from syr import passages as P
from syr.checks import Finding, check
from syr.common import collapse, load_yaml

RULINGS = "syr/rulings.yaml"
REQ_KINDS = (F.ROW, F.CHILD, F.REWORDED, F.PROPOSAL, F.OLD)
LINK_RULES = {  # method §4.4: link -> (kinds it starts at, kinds it ends at)
    "uses": (set(REQ_KINDS), {F.PARAMETER}),
    "concerns": ({F.ISSUE}, {*REQ_KINDS, F.PARAMETER, F.ISSUE}),
    "replaces": (set(REQ_KINDS), set(REQ_KINDS)),
}
KIND_NAME = {F.ROW: "stated requirement", F.CHILD: "subrequirement", F.REWORDED: "reworded subrequirement", F.PROPOSAL: "proposal",
             F.OLD: "old node", F.PARAMETER: "parameter", F.ISSUE: "issue item"}
TBX = re.compile(r"\b(TBD|TBR)\b")
EARS = re.compile(r"^\s*(While|When|Where|If)\b")
COND = re.compile(r"^\s*(When|While|If|Where)\b")
NUM = re.compile(r"(?<![A-Za-z0-9_.\-])(?:0x[0-9A-Fa-f]+|\d+(?:[.,]\d+)*)")
WORDISH = re.compile(r"(?<![A-Za-z0-9_\-])[A-Za-z0-9]+(?:[_\-][A-Za-z0-9]+)+(?![A-Za-z0-9_\-])")

# the text of the rule each check holds (carried by a corrective call, SYRA.R105)
RULES = {
    "graph.schema": "Each graph file has the form of its schema (SYRA.R103) and repeats no header field on an item (method §4.2).",
    "graph.vocabulary": "Every status, type, subtype, mark, verification method and anchor role is in its vocabulary; an area is an area of the functional-area file or none.",
    "graph.link-kind": "uses runs from a requirement to a parameter; concerns from an issue to an item; replaces from a requirement to a requirement (method §4.4).",
    "graph.direction": "A link runs in the direction method §4.4 gives it.",
    "graph.dangling": "Every link target is an item of the graph files.",
    "graph.cycle": "No cycle among replaces and the tree.",
    "graph.quote": "Every anchor's exact text is in a record of the passage index of its section, of the version the header names.",
    "graph.import": "Every live row of the source is imported, its text, value and apply equal to its cells; a withdrawn row is rejected.",
    "graph.verbatim": "Every when and text of a child is a verbatim part of its row's requirement cell.",
    "graph.condition": "A reworded text, a reworded child or a proposal keeps the condition clause (When, While, If, Where) of the source sentence it quotes.",
    "graph.number": "A reworded text, a reworded child or a proposal holds no number or identifier that neither its quoted sentence nor its row or table line holds.",
    "graph.rationale": "A rationale is a part of the answer of a ruling in rulings.yaml.",
    "graph.tree-ref": "An element is an identifier of an approved item of the product-tree file.",
    "graph.id": "Every identifier is held once in the passage index, the graph files, reserved.yaml, the product-tree file and the namespace files.",
    "issues.number": "An issue number once in the file new issues go to; one issue item per number; a ruling identifier once.",
    "issues.owner": "With `issues.owners` configured: the file new issues go to has a Kind column, and every open issue names owners of `issues.owners` and a kind of the method (SYR-28); without it, reported as information.",
    "passages.schema": "The passage index has the form of its schema and each identifier once.",
}


# ------------------------------------------------------------------------------------------------ shared reading

class View:
    """The graph files read once for the checks of one context: files, items with kind and holder, the index by id."""

    def __init__(self, ctx):
        self.ctx, self.cfg = ctx, ctx.cfg
        self.files = {}      # rel -> data
        self.errors = []     # (rel, message) of files that do not parse
        for rel in ctx.store.graph_files():
            try:
                g = ctx.graph(rel)
            except Exception as e:  # noqa: BLE001 - reported by graph.schema
                self.errors.append((rel, f"does not parse: {str(e).splitlines()[0][:160]}"))
                continue
            if g is not None:
                self.files[rel] = g
        self.items = []      # (kind, item, holder, rel)
        self.by_id = {}
        self.row_of = {}     # id(item dict) -> the stated row above it (or itself)
        self.status_of = {}  # id(item dict) -> the status it inherits
        for rel, g in self.files.items():
            sname = F.graph_schema_name(self.cfg, rel)
            hstatus = ((g.get("header") or {}).get("status")) if isinstance(g, dict) else None
            rows_seen = {}
            for kind, it, holder in F.walk_graph(g, sname):
                if not isinstance(it, dict):
                    continue
                self.items.append((kind, it, holder, rel))
                if it.get("id") is not None:
                    self.by_id.setdefault(str(it["id"]), (kind, it, rel))
                if kind == F.ROW:
                    rows_seen[id(it)] = it
                    self.row_of[id(it)] = it
                    self.status_of[id(it)] = hstatus
                elif holder is not None and id(holder) in self.row_of:
                    self.row_of[id(it)] = self.row_of[id(holder)]
                    self.status_of[id(it)] = holder.get("status") or self.status_of.get(id(holder), hstatus)
                else:
                    self.status_of[id(it)] = hstatus

    def effective_status(self, it):
        return it.get("status") or self.status_of.get(id(it))

    def row(self, it):
        return self.row_of.get(id(it))


def view(ctx):
    if "_graph_view" not in ctx.__dict__:
        ctx.__dict__["_graph_view"] = View(ctx)
    return ctx.__dict__["_graph_view"]


def index(ctx):
    """The passage index as staged or written ({} where absent)."""
    if "_passage_index" not in ctx.__dict__:
        try:
            ctx.__dict__["_passage_index"] = ctx.store.read_yaml(I.PASSAGES) or {}
        except Exception:  # noqa: BLE001 - passages.schema reports it
            ctx.__dict__["_passage_index"] = {}
    return ctx.__dict__["_passage_index"]


def configured_passages(ctx):
    """The passage records of the configured source version: the passage index where it is of that version, else the
    source parsed (records without identifiers)."""
    if "_conf_passages" not in ctx.__dict__:
        idx = index(ctx)
        ver = str(ctx.cfg["source"]["version"])
        if str(((idx.get("source") or {}).get("version"))) == ver and isinstance(idx.get("passages"), list):
            recs = [r for r in idx["passages"] if isinstance(r, dict)]
        else:
            from syr.importer import source_passages
            recs = P.records(source_passages(ctx.store, ctx.cfg))
        ctx.__dict__["_conf_passages"] = recs
    return ctx.__dict__["_conf_passages"]


def by_section(recs):
    out = defaultdict(list)
    for r in recs:
        out[str(r.get("section"))].append(r)
    return out


def approved_tree_ids(ctx):
    """Identifiers of the approved items of the product-tree file (SYRA.R204), and the count of the others."""
    tree = ctx.store.read_yaml(ctx.cfg["tree"]) if ctx.store.exists(ctx.cfg["tree"]) else None
    items = [i for i in (tree or {}).get("items") or [] if isinstance(i, dict)]
    ok = {str(i.get("id")) for i in items if i.get("status") in (None, "approved")}
    return ok, len(items) - len(ok)


def iid(it):
    return str(it.get("id")) if isinstance(it, dict) and it.get("id") is not None else None


def anchors(it):
    return [a for a in it.get("source") or [] if isinstance(a, dict)] if isinstance(it.get("source"), list) else []


# ------------------------------------------------------------------------------------------------ graph.schema

def _item_at(data, path):
    """The innermost dict with an `id` along a schema error's path."""
    cur, found = data, None
    for p in path:
        try:
            cur = cur[p]
        except (KeyError, IndexError, TypeError):
            break
        if isinstance(cur, dict) and cur.get("id") is not None:
            found = str(cur["id"])
    return found


@check("graph.schema", "graph")
def graph_schema(ctx):
    v = view(ctx)
    out = [Finding("graph.schema", f"{rel}: {m}") for rel, m in v.errors]
    for rel, g in v.files.items():
        sname = F.graph_schema_name(ctx.cfg, rel)
        val = jsonschema.Draft202012Validator(F.schema(sname))
        for e in sorted(val.iter_errors(g), key=lambda e: (list(map(str, e.absolute_path)), e.message)):
            path = list(e.absolute_path)
            item = _item_at(g, path)
            where = ".".join(map(str, path)) or "(root)"
            msg = e.message
            if e.validator == "anyOf":
                msg = "a child needs `text` or `when`"
            elif e.validator == "if" or (e.validator == "const" and path and path[-1] == "type"):
                msg = f"`element` on a requirement of type {e.instance!r}: only on type interface"
            out.append(Finding("graph.schema", f"{rel} {where}{' (' + item + ')' if item else ''}: {msg[:200]}", item=item))
        # a header field repeated on an item (method §4.2, SYRA-19)
        for kind, it, holder, r in v.items:
            if r != rel:
                continue
            st = it.get("status")
            if st is not None and st == v.status_of.get(id(it)):
                out.append(Finding("graph.schema", f"{rel}: {iid(it)} status {st!r} repeats the status it inherits", item=iid(it)))
    return out


# ------------------------------------------------------------------------------------------------ graph.vocabulary

def _areas(ctx):
    from syr.importer import area_names
    return set(area_names(ctx.store, ctx.cfg)) | {"none"}


@check("graph.vocabulary", "graph")
def graph_vocabulary(ctx):
    v, out = view(ctx), []
    areas = _areas(ctx)

    def bad(it, what, val, vocab):
        out.append(Finding("graph.vocabulary", f"{iid(it)} {what}: {val!r} is not in {vocab}", item=iid(it)))

    for rel, g in v.files.items():
        h = g.get("header") if isinstance(g, dict) else None
        if isinstance(h, dict):
            if h.get("status") is not None and h["status"] not in F.STATUS:
                out.append(Finding("graph.vocabulary", f"{rel} header status: {h['status']!r} is not in the status vocabulary"))
            a = (h.get("area") or {}).get("id") if isinstance(h.get("area"), dict) else None
            if a is not None and str(a) not in areas:
                out.append(Finding("graph.vocabulary", f"{rel} header area: {a!r} is not an area of the functional-area file or none",
                                   area=str(a)))
    for kind, it, holder, rel in v.items:
        if it.get("status") is not None and it["status"] not in F.STATUS:
            bad(it, "status", it["status"], "the status vocabulary")
        if "type" in it and it["type"] not in F.TYPES:
            bad(it, "type", it["type"], "the type vocabulary")
        ver = it.get("verification")
        meth = ver.get("method") if isinstance(ver, dict) else ver
        if meth is not None and meth not in F.VERIFICATION:
            bad(it, "verification", meth, "the verification vocabulary")
        if kind == F.ISSUE:
            if "subtype" in it and it["subtype"] not in F.SUBTYPES:
                bad(it, "subtype", it["subtype"], "the subtype vocabulary")
            if "mark" in it and it["mark"] not in F.MARKS:
                bad(it, "mark", it["mark"], "the mark vocabulary")
            if "area" in it and str(it["area"]) not in areas:
                out.append(Finding("graph.vocabulary", f"{iid(it)} area: {it['area']!r} is not an area of the functional-area file or none",
                                   item=iid(it)))
        for a in anchors(it):
            if "role" in a and a["role"] not in F.ROLES:
                bad(it, "anchor role", a["role"], "the role vocabulary")
    return out


# ------------------------------------------------------------------------------------------------ links

def _links(v):
    for kind, it, holder, rel in v.items:
        for ln in F.LINKS:
            targets = it.get(ln)
            if isinstance(targets, (list, tuple)):
                for t in targets:
                    yield kind, it, ln, str(t)


def _link_findings(ctx):
    if "_link_findings" in ctx.__dict__:
        return ctx.__dict__["_link_findings"]
    v = view(ctx)
    kk, dr, dg = [], [], []
    for kind, it, ln, t in _links(v):
        frm, to = LINK_RULES[ln]
        if t not in v.by_id:
            dg.append(Finding("graph.dangling", f"{iid(it)} {ln} {t}: no item of the graph files", item=iid(it)))
            continue
        tk = v.by_id[t][0]
        if kind in frm and tk in to:
            continue
        if tk in frm and kind in to:
            dr.append(Finding("graph.direction", f"{iid(it)} ({KIND_NAME[kind]}) {ln} {t} ({KIND_NAME[tk]}): reversed",
                              item=iid(it)))
        else:
            kk.append(Finding("graph.link-kind", f"{iid(it)} ({KIND_NAME[kind]}) {ln} {t} ({KIND_NAME[tk]}): {ln} does not "
                                                 "run between these kinds", item=iid(it)))
    ctx.__dict__["_link_findings"] = (kk, dr, dg)
    return kk, dr, dg


@check("graph.link-kind", "graph")
def graph_link_kind(ctx):
    return _link_findings(ctx)[0]


@check("graph.direction", "graph")
def graph_direction(ctx):
    return _link_findings(ctx)[1]


@check("graph.dangling", "graph")
def graph_dangling(ctx):
    return _link_findings(ctx)[2]


@check("graph.cycle", "graph")
def graph_cycle(ctx):
    """A cycle among `replaces` and the tree (a node and a reworded child to the node or row above it)."""
    v = view(ctx)
    adj = defaultdict(list)
    for kind, it, holder, rel in v.items:
        a = iid(it)
        if a is None:
            continue
        if kind in (F.CHILD, F.OLD, F.REWORDED) and iid(holder):
            adj[a].append(iid(holder))
        for t in it.get("replaces") or [] if isinstance(it.get("replaces"), list) else []:
            adj[a].append(str(t))
    out, state, seen = [], {}, set()

    def visit(n, path):
        state[n] = 1
        for m in adj.get(n, []):
            if state.get(m) == 1 and m in path:
                cyc = path[path.index(m):]
                if frozenset(cyc) not in seen:
                    seen.add(frozenset(cyc))
                    out.append(Finding("graph.cycle", "cycle " + " -> ".join(cyc + [m]), item=cyc[0], items=cyc[1:]))
            elif m not in state:
                visit(m, path + [m])
        state[n] = 2

    for n in sorted(adj):
        if n not in state:
            visit(n, [n])
    return out


# ------------------------------------------------------------------------------------------------ graph.quote

def _change(recs, exact):
    """SYRA.R63: 'changed' when a record of the section holds a close match of the quote, else 'vanished'."""
    q = collapse(exact)
    for r in recs:
        t = collapse(r.get("text", ""))
        sm = difflib.SequenceMatcher(None, q, t, autojunk=False)
        if len(q) <= len(t):
            if sum(b.size for b in sm.get_matching_blocks()) / max(len(q), 1) >= 0.8:
                return "changed"
        elif sm.ratio() >= 0.8:
            return "changed"
    return "vanished"


@check("graph.quote", "graph")
def graph_quote(ctx):
    v, out = view(ctx), []
    conf_ver = str(ctx.cfg["source"]["version"])
    secs = by_section(configured_passages(ctx))
    for kind, it, holder, rel in v.items:
        hver = str((((v.files[rel].get("header") or {}).get("source") or {}).get("version")))
        for a in anchors(it):
            sec, ex = str(a.get("section", "")), collapse(a.get("exact", ""))
            recs = secs.get(sec, [])
            if ex and any(ex in collapse(r.get("text", "")) for r in recs):
                continue
            if hver != conf_ver:
                how = _change(recs, ex)
                out.append(Finding("graph.quote", f"{iid(it)}: quote of version {hver} {how} in version {conf_ver} "
                                                  f"(section {sec}): '{ex[:60]}'", item=iid(it), section=sec))
            else:
                out.append(Finding("graph.quote", f"{iid(it)}: '{ex[:60]}' not in a record of section {sec} of version {hver}",
                                   item=iid(it), section=sec))
    return out


# ------------------------------------------------------------------------------------------------ graph.import

@check("graph.import", "graph")
def graph_import(ctx):
    from syr.importer import read_tables, source_passages, withdrawn
    v, out = view(ctx), []
    ps = source_passages(ctx.store, ctx.cfg)
    rows = {}
    for kind, it, holder, rel in v.items:
        if kind == F.ROW and it.get("sid") is not None:
            rows.setdefault(str(it["sid"]), it)
    pid = {r.get("n"): r.get("id") for r in index(ctx).get("passages") or [] if isinstance(r, dict)}
    for t in read_tables(ctx.cfg, ps).get("requirement", []):
        sid, c, n = t["id"], t["cells"], t["passage"]["n"]
        it = rows.get(sid)
        if withdrawn(ctx.cfg, t):
            if it is not None and v.effective_status(it) != "rejected":
                out.append(Finding("graph.import", f"{iid(it)} ({sid}): the source withdraws the row; status "
                                                   f"{v.effective_status(it)!r}, not rejected", item=iid(it)))
            continue
        if it is None:
            out.append(Finding("graph.import", f"live row {sid} of section {t['passage']['section']} not imported",
                               passage=pid.get(n)))
            continue
        for f, cell in (("text", c.get("requirement", "")), ("value", c.get("value", "")), ("apply", c.get("apply", ""))):
            if str(it.get(f, "")) != cell:
                what = "stated text changed since the import: " if f == "text" else ""
                out.append(Finding("graph.import", f"{iid(it)} ({sid}): {what}{f} {str(it.get(f, ''))[:60]!r} is not its "
                                                   f"cell {cell[:60]!r}", item=iid(it)))
    return out


# ------------------------------------------------------------------------------------------------ graph.verbatim

@check("graph.verbatim", "graph")
def graph_verbatim(ctx):
    v, out = view(ctx), []
    for kind, it, holder, rel in v.items:
        if kind not in (F.CHILD, F.OLD):
            continue
        row = v.row(it)
        cell = collapse((row or {}).get("text", ""))
        for f in ("when", "text"):
            if it.get(f) is None:
                continue
            val = collapse(it[f])
            if not val or val not in cell:
                out.append(Finding("graph.verbatim", f"{iid(it)} {f} {val[:60]!r} is not a part of the requirement cell of "
                                                     f"{(row or {}).get('sid')}", item=iid(it)))
    return out


# ------------------------------------------------------------------------------------------------ quoted sentences

def idents(text):
    """Identifiers of a text (reading of this build, see the module text): words joined by `_` or `-` holding an
    upper-case letter and a digit or an `_`."""
    out = []
    for m in WORDISH.finditer(text or ""):
        w = m.group(0)
        if re.search(r"[A-Z]", w) and (re.search(r"\d", w) or "_" in w):
            out.append(w)
    return out


def numbers(text):
    """Numbers of a text that are not inside an identifier."""
    t = WORDISH.sub(lambda m: " " * len(m.group(0)) if m.group(0) in idents(m.group(0)) else m.group(0), text or "")
    return NUM.findall(t)


def tokens(text):
    return set(numbers(text)) | set(idents(text))


def _ref_text(rec, exact):
    """The text a quote stands in: for a table row, the cell that holds it; else the passage."""
    t = collapse(rec.get("text", ""))
    if rec.get("block") == "tr":
        for c in t.split(" | "):
            if exact in c:
                return c
    return t


def quoted(ctx, it):
    """[(sentences, passage record)] of the item's anchors found in the configured passages."""
    secs = by_section(configured_passages(ctx))
    out = []
    for a in anchors(it):
        ex = collapse(a.get("exact", ""))
        rec = next((r for r in secs.get(str(a.get("section")), []) if ex and ex in collapse(r.get("text", ""))), None)
        if rec is None:
            continue
        ref = _ref_text(rec, ex)
        sents = [s for s in P.sentences(ref) if ex in s or s in ex] or [ref]
        out.append((sents, rec))
    return out


def clause(sentence):
    """(keyword, clause) of the condition clause of a sentence, or None."""
    m = COND.match(sentence)
    if not m:
        return None
    end = sentence.find(",", m.end())
    return m.group(1).lower(), sentence[m.start(1): end if end > 0 else len(sentence)]


def reworded_texts(v):
    """(item, text, label) of every reworded text, reworded child and proposal: the `reworded` of a node (its quotes
    the node's anchors) and of an issue item (the finding's quotes), a reworded child's and a proposal's `text`."""
    for kind, it, holder, rel in v.items:
        if kind in (F.CHILD, F.OLD) and it.get("reworded"):
            yield it, str(it["reworded"]), "reworded"
        elif kind == F.ISSUE and it.get("reworded"):
            yield it, str(it["reworded"]), "reworded"
        elif kind in (F.REWORDED, F.PROPOSAL) and it.get("text"):
            yield it, str(it["text"]), "text"


@check("graph.condition", "graph")
def graph_condition(ctx):
    v, out = view(ctx), []
    for it, text, label in reworded_texts(v):
        src = it
        if not anchors(it):  # a node without anchors of its own: its row's
            src = v.row(it) or it
        for sents, rec in quoted(ctx, src):
            for s in sents:
                c = clause(s)
                if not c:
                    continue
                kw, cl = c
                lost = [x for x in sorted(tokens(cl)) if x not in tokens(text)]
                if not re.search(rf"\b{kw}\b", text, re.I) or lost:
                    what = f"keyword {kw.capitalize()!r}" if not re.search(rf"\b{kw}\b", text, re.I) else ", ".join(lost)
                    out.append(Finding("graph.condition", f"{iid(it)} {label} lacks the condition clause {cl[:60]!r} of the "
                                                          f"sentence it quotes ({what})", item=iid(it), passage=rec.get("id")))
    return out


def number_findings(ctx):
    """(failures, information) of `graph.number`; the information is shown beside the item on the review page."""
    v, fails, infos = view(ctx), [], []
    for it, text, label in reworded_texts(v):
        src = it if anchors(it) else (v.row(it) or it)
        q = quoted(ctx, src)
        if not q:
            continue
        allowed, sent_tokens = set(), set()
        for sents, rec in q:
            for s in sents:
                allowed |= tokens(s)
                sent_tokens |= tokens(s)
            if rec.get("block") == "tr":
                allowed |= tokens(rec.get("text", ""))
        row = v.row(it)
        if row is not None:
            for f in ("text", "value", "apply", "source_cell"):
                allowed |= tokens(str(row.get(f, "")))
        have = tokens(text)
        extra = sorted(have - allowed)
        if extra:
            fails.append(Finding("graph.number", f"{iid(it)} {label} holds {', '.join(extra)}, which neither the quoted sentence "
                                                 "nor its row or table line holds", item=iid(it)))
        lack = sorted(sent_tokens - have)
        if lack:
            infos.append(Finding("graph.number", f"{iid(it)} {label} lacks {', '.join(lack)} of the quoted sentence", info=True,
                                 item=iid(it)))
    return fails, infos


@check("graph.number", "graph")
def graph_number(ctx):
    f, i = number_findings(ctx)
    return f + i


# ------------------------------------------------------------------------------------------------ graph.rationale

@check("graph.rationale", "graph")
def graph_rationale(ctx):
    v, out = view(ctx), []
    rul = ctx.store.read_yaml(RULINGS) if ctx.store.exists(RULINGS) else None
    answers = [collapse(r.get("answer", "")) for r in (rul or {}).get("rulings") or [] if isinstance(r, dict)]
    for kind, it, holder, rel in v.items:
        if it.get("rationale") is None:
            continue
        r = collapse(it["rationale"])
        if not r or not any(r in a for a in answers):
            out.append(Finding("graph.rationale", f"{iid(it)} rationale {r[:60]!r} is not a part of the answer of a ruling",
                               item=iid(it)))
    return out


# ------------------------------------------------------------------------------------------------ graph.tree-ref

@check("graph.tree-ref", "graph")
def graph_tree_ref(ctx):
    v, out = view(ctx), []
    ok, _ = approved_tree_ids(ctx)
    for kind, it, holder, rel in v.items:
        if it.get("element") is not None and str(it["element"]) not in ok:
            out.append(Finding("graph.tree-ref", f"{iid(it)} element {it['element']!r} is not an identifier of an approved item "
                                                 "of the product-tree file", item=iid(it)))
    return out


# ------------------------------------------------------------------------------------------------ graph.id

def _ids_of(b):
    try:
        return F.ids_in(load_yaml(b.decode("utf-8"), text=True))
    except Exception:  # noqa: BLE001
        return []


def merge_base(project, base):
    r = gitops.git(project, "merge-base", "HEAD", base)
    return r.stdout.strip() if r.returncode == 0 and r.stdout.strip() else None


@check("graph.id", "graph")
def graph_id(ctx):
    st = ctx.store
    fixed, globs = I.namespace_files(st)
    work = list(fixed)
    for g in globs:
        work += [p for p in st.glob(g) if p not in work]
    where = defaultdict(list)
    for rel in work:
        if st.exists(rel):
            try:
                b = st.read_bytes(rel)
            except FileNotFoundError:
                continue
            for i in _ids_of(b):
                where[i].append(rel)
    if st.reads_base:
        base = ctx.cfg["git"]["base"]
        mb = merge_base(st.project, base)
        files = list(fixed)
        for g in globs:
            files += [p for p in st.glob_base(g) if p not in files]
        for rel in files:
            b = st.read_base(rel)
            if b is None:
                continue
            had = set(_ids_of(gitops.show(st.project, mb, rel) or b"")) if mb else set()
            for i in _ids_of(b):
                if i not in had:
                    where[i].append(f"{base}:{rel}")
    out = []
    for i, ws in where.items():
        if len(ws) > 1:
            out.append(Finding("graph.id", f"identifier {i} held {len(ws)} times: {', '.join(ws)}", item=i))
    return out


# ------------------------------------------------------------------------------------------------ information

@check("graph.tbx", "graph")
def graph_tbx(ctx):
    v = view(ctx)
    ids = []
    for kind, it, holder, rel in v.items:
        hay = " ".join(str(it.get(f, "")) for f in ("text", "when", "value", "reworded"))
        if it.get("tbx") or (kind != F.ISSUE and TBX.search(hay)):
            ids.append(iid(it))
    return [Finding("graph.tbx", f"{len(ids)} items with a TBD or TBR marker" + (": " + ", ".join(map(str, ids)) if ids else ""),
                    info=True)]


@check("graph.ears", "graph")
def graph_ears(ctx):
    v = view(ctx)
    counts = {}
    for kind, it, holder, rel in v.items:
        if kind not in (F.ROW, F.CHILD, F.REWORDED, F.PROPOSAL):
            continue
        c = counts.setdefault(kind, {"items": 0, "While": 0, "When": 0, "Where": 0, "If": 0})
        c["items"] += 1
        text = it.get("when") if kind == F.CHILD and it.get("when") else it.get("text", "")
        m = EARS.match(str(text or ""))
        if m:
            c[m.group(1)] += 1
    return [Finding("graph.ears", f"{k}: " + ", ".join(f"{n} {x}" for n, x in c.items()), info=True)
            for k, c in counts.items()]


# ------------------------------------------------------------------------------------------------ issues, rulings

@check("issues.number", "issues")
def issues_number(ctx):
    from syr.issues import IssueBook
    out = []
    book = ctx.book or IssueBook(ctx.store)
    f = book.new_file
    seen = defaultdict(int)
    for r in f.rows:
        seen[r["id"]] += 1
    for num, n in seen.items():
        if n > 1:
            out.append(Finding("issues.number", f"{num} given {n} times in {f.rel}"))
    g = view(ctx).files.get(ctx.cfg["graph"]["issues"]) or {}
    by = defaultdict(list)
    for it in g.get("issues") or []:
        if isinstance(it, dict) and it.get("iss") is not None:
            by[str(it["iss"])].append(iid(it))
    for num, ids in by.items():
        if len(ids) > 1:
            out.append(Finding("issues.number", f"{num} on {len(ids)} issue items: {', '.join(map(str, ids))}", item=ids[0],
                               items=ids[1:]))
    rul = ctx.store.read_yaml(RULINGS) if ctx.store.exists(RULINGS) else None
    rc = defaultdict(int)
    for r in (rul or {}).get("rulings") or []:
        if isinstance(r, dict) and r.get("id") is not None:
            rc[str(r["id"])] += 1
    for rid, n in rc.items():
        if n > 1:
            out.append(Finding("issues.number", f"ruling {rid} given {n} times in {RULINGS}"))
    return out


@check("issues.owner", "issues")
def issues_owner(ctx):
    """SYR-28: each open row of the file new issues go to names one or more owners (`issues.owners_of`), each a key
    of the configured `issues.owners`, and, where the file has a Kind column, a kind of `issues.KIND_OWNER`."""
    from syr.issues import KIND_OWNER, IssueBook, owners_of
    book = ctx.book or IssueBook(ctx.store)
    f = book.new_file
    allowed = ctx.cfg["issues"].get("owners")
    if not allowed:
        return [Finding("issues.owner", "no owners configured (`issues.owners` of the configuration): not checked",
                        info=True)]
    has_kind = f.header is not None and f.cols["kind"] in f.header
    out = [] if has_kind else [Finding("issues.owner", f"{f.rel} has no column {f.cols['kind']!r}")]
    for r in f.rows:
        if r["status"] != "open":
            continue
        names = owners_of(r["owner"])
        bad = [n for n in names if n not in allowed]
        if not names:
            out.append(Finding("issues.owner", f"{r['id']}: no owner"))
        elif bad:
            out.append(Finding("issues.owner", f"{r['id']}: owner {', '.join(bad)} not in issues.owners"))
        if has_kind and r["kind"] not in KIND_OWNER:
            out.append(Finding("issues.owner", f"{r['id']}: kind {r['kind'] or '(none)'} not a kind of SYR-28"))
    return out


# ------------------------------------------------------------------------------------------------ passage index

@check("passages.schema", "passages")
def passages_schema(ctx):
    st, out = ctx.store, []
    if not st.exists(I.PASSAGES):
        return [Finding("passages.schema", f"{I.PASSAGES} does not exist")]
    try:
        data = st.read_yaml(I.PASSAGES)
    except Exception as e:  # noqa: BLE001
        return [Finding("passages.schema", f"{I.PASSAGES} does not parse: {str(e).splitlines()[0][:160]}")]
    for where, msg in F.schema_errors(data, "passages"):
        item = _item_at(data, [int(x) if x.isdigit() else x for x in where.split(".")]) if where != "(root)" else None
        out.append(Finding("passages.schema", f"{where}: {msg[:200]}", passage=item))
    c = defaultdict(int)
    for r in (data or {}).get("passages") or [] if isinstance(data, dict) else []:
        if isinstance(r, dict) and r.get("id") is not None:
            c[str(r["id"])] += 1
    for i, n in c.items():
        if n > 1:
            out.append(Finding("passages.schema", f"identifier {i} given {n} times", passage=i))
    return out
