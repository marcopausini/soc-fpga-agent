"""Units, packets and the inputs of the calls (specification §3.2.3 to §3.2.5): what each call carries and in which
order.

The project's state for the calls (`Project`): the passage index, the configured graph files (never a glob,
SYRA-17 b), the functional-area file and its section map, the approved items of the product-tree file (SYRA.R204),
the issues (an `issues.IssueBook`) and `rulings.yaml`, all read through the store, so that a request is built from the
files as they are when its call is issued (SYRA.R215), staged writes of the running event included.

Units (§3.2.4, D-9 a): one per section of the passage index, in source order, with its own passages only; the live
rows that cite the section (Source cell) or name it (requirement cell), both by `cite_patterns`, a cited number with a
trailing letter that the section map lacks taken as the section without it (SYRA.R205); the passages of other
sections that name the section, one of these rows (its `sid`) or one of its configuration items (the parameters whose
Source cell cites the section, and the names of `config_item_pattern` in a table row of the section). The skip rule
(SYRA.R124): a section whose passages other than its headings are all rows of the configured tables and that no live
row cites or names.

Inputs (SYRA.R11, SYRA.R118, SYRA.R126, SYRA.R134), in an order that gives the calls of one kind a shared prefix
(strategy of WI-031 F9): the prompt files of the fixed part first, passed as they are so that their SHA-256 in the
usage log is that of the commit trailer (SYRA.R58, SYRA.R165); then the inputs that are the same for every unit (the
text of every live stated requirement, the product-tree excerpt, the functional areas); then the inputs of the unit
(the map of its section, its packet, the trees of its rows, its issues and rulings). The reconcile and propose calls
of a unit carry the same inputs (SYRA.R134); only their task prompts differ. No input holds a date, a run identifier
or an absolute path (SYRA.R98).
"""
import re
from dataclasses import dataclass, field
from pathlib import Path

from syr.common import PKG, collapse, load_yaml, sort_key, write
from syr.forms import walk_children
from syr.issues import IssueBook, REF, cites

PASSAGES = "syr/stated/passages.yaml"
RULINGS = "syr/rulings.yaml"
PROMPTS = PKG / "prompts"
HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
NOT_LIVE = ("rejected", "superseded")
SHARED_INPUTS = ("live-rows.md", "product-tree.md", "areas.md")
UNIT_INPUTS = ("section-map.md", "packet.md", "trees.md", "unit-issues.md")


def prompt(name):
    """A prompt file of the package (`syr/prompts/<name>`)."""
    return PROMPTS / name


def write_input(run_dir, name, text):
    """Write an input file of a call in `inputs/` of its run folder, only where its content changed; return its path."""
    p = Path(run_dir) / "inputs" / name
    if not p.is_file() or p.read_text(encoding="utf-8") != text:
        write(p, text)
    return p


# ------------------------------------------------------------------ readings (SYRA.R120)


def reading(path):
    """SYRA.R120: the reading of a node from its path (the nodes from the top down to it): the `when` values of the
    nodes of the path, in order, then their `text` values, in order, joined by one space; where a node of the path
    carries `reworded`, the reworded text of the deepest such node stands for the path down to it, and the `when`
    and `text` values of the nodes below it follow as above (M-2 interim, finding M13)."""
    path = list(path)
    d = max((i for i, n in enumerate(path) if n.get("reworded")), default=None)
    head, rest = ([path[d]["reworded"]], path[d + 1:]) if d is not None else ([], path)
    whens = [n["when"] for n in rest if n.get("when")]
    texts = [n["text"] for n in rest if n.get("text")]
    if d is not None:
        return " ".join([*whens, *head, *texts])
    return " ".join([*whens, *texts])


def tree_paths(tree):
    """Yield (node, path) for every node of a tree, depth first, in order."""
    for n, p, _ in walk_children(tree):
        yield n, p


# ------------------------------------------------------------------ the project's state for the calls


def status_of(item, inherited):
    return item.get("status") or inherited


def tree_status(row, header_status):
    """The status of a row's tree: that of its first top node where it has one, else the row's (SYRA-19); None
    where the row has no tree."""
    tree = row.get("tree") or []
    if not tree:
        return None
    return tree[0].get("status") or row.get("status") or header_status


@dataclass
class Unit:
    """One unit of §3.2.4: a section with its own passages, the live rows that cite or name it, the passages of other
    sections in scope, its configuration items and the parameters in scope; `skip` the reason of SYRA.R124."""
    section: str
    area: str
    own: list = field(default_factory=list)            # passages of the section
    rows: list = field(default_factory=list)           # [(graph file, row)], in source order
    row_passages: dict = field(default_factory=dict)   # row id -> the passage of its table row
    elsewhere: list = field(default_factory=list)      # [(passage, why)]
    items: list = field(default_factory=list)          # configuration items (names)
    params: list = field(default_factory=list)         # parameters in scope
    skip: str = None

    @property
    def gate(self):
        return f"items-{self.section}"

    def row_ids(self):
        return [r["id"] for _, r in self.rows]

    def node_ids(self):
        return [n["id"] for _, r in self.rows for n, _ in tree_paths(r.get("tree")) if n.get("id")]

    def passage_ids(self):
        """Every passage of the packet: the section's own, the table rows of its rows, the passages elsewhere."""
        out = [p["id"] for p in self.own]
        out += [p["id"] for p in self.row_passages.values() if p["id"] not in out]
        out += [p["id"] for p, _ in self.elsewhere if p["id"] not in out]
        return out


class Project:
    """The state of the project that the calls read, through the store; `infos` collects the information lines of
    SYRA.R205 and SYRA.R204 for the summary."""

    def __init__(self, store, book=None):
        self.store, self.cfg = store, store.cfg
        cfg = self.cfg
        idx = store.read_yaml(PASSAGES) or {}
        self.passages = list(idx.get("passages") or [])
        self.pid = {p["id"]: p for p in self.passages}
        self.sections = []
        for p in self.passages:
            if str(p["section"]) not in self.sections:
                self.sections.append(str(p["section"]))
        areas = store.read_yaml(cfg["areas"]) or {}
        self.area_list = list(areas.get("areas") or [])
        self.map = {str(k): v for k, v in (areas.get("sections") or {}).items()}
        self.map_sections = set(self.map) or set(self.sections)
        self.cite_res = [re.compile(p) for p in cfg["cite_patterns"]]
        self.item_re = re.compile(cfg["config_item_pattern"])
        g = cfg["graph"]
        self.files = {rel: store.read_graph(rel) for rel in cfg.area_files().values()}
        self.area_of_file = {rel: a for a, rel in cfg.area_files().items()}
        self.params = list((store.read_graph(g["parameters"]) or {}).get("parameters") or [])
        self.issue_graph = store.read_graph(g["issues"]) or {}
        self.book = book if book is not None else IssueBook(store)
        self.rulings = list((store.read_yaml(RULINGS) or {}).get("rulings") or [])
        tree = store.read_yaml(cfg["tree"]) or {}
        items = tree.get("items") or []
        self.tree_items = [i for i in items if i.get("status") in (None, "approved")]  # SYRA.R204
        self.tree_others = len(items) - len(self.tree_items)
        self.infos = []
        self._row_n = {}
        for p in self.passages:
            if p.get("block") == "tr":
                self._row_n.setdefault(p["text"].split(" | ")[0].strip(), p)
        self._tables = self._configured_table_rows()

    # ---------------------------------------------------------------- rows
    def header_status(self, rel):
        return ((self.files.get(rel) or {}).get("header") or {}).get("status", "draft")

    def all_rows(self):
        """[(graph file, row)] of every area file, in source order."""
        out = [(rel, r) for rel, g in self.files.items() if g for r in g.get("rows") or [] if isinstance(r, dict)]
        return sorted(out, key=lambda x: self.row_order(x[1]))

    def row_passage(self, row):
        return self._row_n.get(str(row.get("sid")))

    def row_order(self, row):
        p = self.row_passage(row)
        return (p["n"] if p else 10 ** 9, str(row.get("sid")))

    def row_status(self, rel, row):
        return status_of(row, self.header_status(rel))

    def live_rows(self):
        return [(rel, r) for rel, r in self.all_rows() if self.row_status(rel, r) not in NOT_LIVE]

    def find_row(self, rid_or_sid):
        for rel, r in self.all_rows():
            if r.get("id") == rid_or_sid or r.get("sid") == rid_or_sid:
                return rel, r
        return None, None

    def node_index(self):
        """{node id: (graph file, row, path)} of every node of every tree (old trees aside)."""
        out = {}
        for rel, r in self.all_rows():
            for n, p in tree_paths(r.get("tree")):
                if n.get("id"):
                    out[n["id"]] = (rel, r, p)
        return out

    # ---------------------------------------------------------------- sections (SYRA.R205)
    def map_section(self, s, row=None):
        """A cited section number as a section of the map (SYRA.R205), or None; the lettered case listed."""
        if s in self.map_sections:
            return s
        base = re.sub(r"[A-Za-z]+$", "", s)
        who = f"row {row.get('sid')}" if row else "a passage"
        if base != s and base in self.map_sections:
            if row is not None:
                self._note(f"{who} cites section {s}, which the section map lacks: taken as section {base} (SYRA.R205)")
            return base
        if row is not None:
            self._note(f"{who} cites section {s}, which is no section of the map: no unit holds it by that citation")
        return None

    def _note(self, line):
        if line not in self.infos:
            self.infos.append(line)

    def sections_in(self, text, row=None):
        out = []
        for s in cites(text or "", self.cite_res):
            m = self.map_section(s, row)
            if m and m not in out:
                out.append(m)
        return out

    def cited(self, row):
        """The sections of the map that a row's Source cell cites, in order (SYRA.R205)."""
        return self.sections_in(row.get("source_cell"), row)

    def named(self, row):
        """The sections of the map that a row's requirement cell names."""
        return self.sections_in(row.get("text"), row)

    def area_of_section(self, s):
        e = self.map.get(s) or {}
        return e.get("area", "none") if isinstance(e, dict) else "none"

    # ---------------------------------------------------------------- the skip rule (SYRA.R124)
    def _configured_table_rows(self):
        """{passage id: (table kind, is the header row)} of the passages that are rows (header included) of a
        configured table: a run of
        consecutive table-row passages of one section whose first row holds a cell matching the identifier header
        pattern of a configured table kind and one matching its citation header pattern."""
        tables = self.cfg["tables"]
        out, run = {}, []

        def close():
            if run:
                cells = [c.strip() for c in run[0]["text"].split(" | ")]
                for kind, t in tables.items():
                    if any(re.search(t["id"], c) for c in cells) and any(re.search(t["cite"], c) for c in cells):
                        out.update({p["id"]: (kind, i == 0) for i, p in enumerate(run)})
                        break
            run.clear()

        prev = None
        for p in self.passages:
            if p.get("block") == "tr" and prev is not None and prev.get("block") == "tr" and prev["section"] == p["section"]:
                run.append(p)
            else:
                close()
                if p.get("block") == "tr":
                    run.append(p)
            prev = p
        close()
        return out

    ROLES = {"requirement": "requirement-table-row", "parameter": "parameters-index-row", "open-issue": "open-issue-row"}

    def role_of(self, pid):
        """The anchor role of a quote in a passage: that of its configured table, else `text`."""
        kind = self._tables.get(pid)
        return self.ROLES.get(kind[0], "text") if kind and not kind[1] else "text"

    # ---------------------------------------------------------------- units (§3.2.4)
    def units(self):
        """Every unit in source order (skipped ones with their reason)."""
        return [self.unit(s) for s in self.sections]

    def unit(self, section):
        section = str(section)
        own = [p for p in self.passages if str(p["section"]) == section]
        u = Unit(section=section, area=self.area_of_section(section), own=own)
        for rel, r in self.live_rows():
            if section in self.cited(r) or section in self.named(r):
                u.rows.append((rel, r))
                p = self.row_passage(r)
                if p is not None:
                    u.row_passages[r["id"]] = p
        names = [p["name"] for p in self.params if section in self.sections_in(p.get("source_cell"))]
        for p in own:
            if p.get("block") == "tr":
                names += self.item_re.findall(p["text"])
        u.items = sorted(set(map(str, names)))
        sids = [r["sid"] for _, r in u.rows]
        rowp = {p["id"] for p in u.row_passages.values()}
        for p in self.passages:
            if str(p["section"]) == section or p["id"] in rowp:
                continue
            why = []
            if section in self.sections_in(p["text"]):
                why.append(f"names §{section}")
            hit = [s for s in sids if re.search(r"(?<![\w-])" + re.escape(s) + r"(?![\w-])", p["text"])]
            if hit:
                why.append("names " + ", ".join(hit))
            hit = [i for i in u.items if re.search(r"(?<![\w-])" + re.escape(i) + r"(?![\w-])", p["text"])]
            if hit:
                why.append("names " + ", ".join(hit))
            if why:
                u.elsewhere.append((p, "; ".join(why)))
        scope_text = " ".join([p["text"] for p in own] + [f"{r.get('text')} {r.get('value')} {r.get('apply')}" for _, r in u.rows])
        u.params = [p for p in self.params if p["name"] in u.items
                    or re.search(r"(?<![\w-])" + re.escape(str(p["name"])) + r"(?![\w-])", scope_text)]
        body = [p for p in own if p.get("block") not in HEADINGS]
        if not u.rows and all(p["id"] in self._tables for p in body):
            u.skip = ("its passages other than its heading are all rows of the configured tables, and no live row "
                      "cites or names it (SYRA.R124)")
        return u

    # ---------------------------------------------------------------- issues and rulings of a unit (SYRA.R126, R127)
    def issue_items(self):
        return list(self.issue_graph.get("issues") or [])

    def unit_issues(self, u):
        """The issue items that concern the unit's rows or nodes or are anchored in its section, and the numbers of
        the issues-list rows that name its section or one of its passages."""
        ids = set(u.row_ids()) | set(u.node_ids())
        items = [i for i in self.issue_items()
                 if set(map(str, i.get("concerns") or [])) & ids
                 or any(str(a.get("section")) == u.section for a in i.get("source") or [])]
        own = {p["id"] for p in u.own}
        named = []
        for f, r in self.book.rows():
            for m in REF.finditer(r["text"]):
                if (m.group(1) == "section" and m.group(2) == u.section) or (m.group(1) == "passage" and m.group(2) in own):
                    if r["id"] not in named:
                        named.append(r["id"])
        return items, named

    def unit_rulings(self, u):
        ids = set(u.row_ids()) | set(u.node_ids())
        return [r for r in self.rulings if set(map(str, r.get("items") or [])) & ids]

    def earlier_issues(self, u):
        """SYRA.R127: where `earlier.graphs` names a graph file of the unit's chapter, each open issue of it that
        concerns an item of that file whose anchor lies in the unit, with its items: [(issue, [items])]."""
        chapter = u.section.split(".")[0]
        out = []
        for g in (self.cfg.get("earlier") or {}).get("graphs") or []:
            if str(g.get("chapter")) != chapter or not self.store.exists(g["file"]):
                continue
            d = self.store.read_yaml(g["file"]) or {}
            items = [i for i in d.get("items") or [] if isinstance(i, dict)]
            by_id = {i.get("id"): i for i in items}
            for i in items:
                if i.get("kind") != "issue" or not i.get("iss") or not self.book.is_open(i["iss"]):
                    continue
                conc = [by_id[c] for c in i.get("concerns") or [] if c in by_id]
                if any(str(a.get("section")) == u.section for c in conc for a in c.get("source") or []):
                    out.append((i, conc, g["file"]))
        return out

    def question_of(self, num):
        for f, r in self.book.rows():
            if r["id"] == num:
                return r["question"], r["answer"], r["status"]
        r = self.book.base.get(num)
        return (r["question"], r["answer"], r["status"]) if r else ("", "", None)


# ------------------------------------------------------------------ inputs (SYRA.R11, R118, R126, R134; F9)


def _q(s):
    return '"' + str(s).replace('"', '\\"') + '"'


def live_rows_text(model):
    L = ["# Every live stated requirement of the source", "",
         "Each row: [identifier] source identifier: requirement cell. Coverage is judged against every row of this list.", ""]
    for _, r in model.live_rows():
        L.append(f"[{r['id']}] {r['sid']}: {r['text']}")
    return "\n".join(L) + "\n"


def product_tree_text(model):
    L = ["# Product tree: elements and interfaces", "", "Each item: [identifier] kind: name.", ""]
    for i in model.tree_items:
        if i.get("kind") in ("element", "interface"):
            L.append(f"[{i['id']}] {i['kind']}: {i.get('name', '')}")
    return "\n".join(L) + "\n"


def areas_text(model):
    L = ["# Functional areas", "", "Each area: identifier: name. Subject.", ""]
    for a in model.area_list:
        L.append(f"{a['id']}: {a.get('name', '')}. {a.get('subject', '')}".rstrip())
    L.append("none: no functional area.")
    return "\n".join(L) + "\n"


def section_map_text(model, u):
    e = model.map.get(u.section) or {}
    note = f" ({e['note']})" if isinstance(e, dict) and e.get("note") else ""
    return f"# Map of the unit's section\n\nSection {u.section}: area {u.area}{note}.\n"


def packet_text(model, u):
    L = [f"# Packet of unit §{u.section}", "",
         "Identifiers in square brackets: a passage, a stated row or a node. Quote one by its identifier and an exact "
         "part of its text.", "", f"## Passages of §{u.section}", ""]
    L += [f"[{p['id']}] ({p['block']}) {p['text']}" for p in u.own] or ["None."]
    L += ["", f"## Stated rows that cite or name §{u.section}", ""]
    for rel, r in u.rows:
        p = u.row_passages.get(r["id"])
        cited = model.cited(r)
        L += [f"### [{r['id']}] {r['sid']}" + (f" (table row [{p['id']}], §{p['section']})" if p else ""),
              f"Requirement: {r['text']}", f"Value: {r.get('value', '')}", f"Apply mechanism: {r.get('apply', '')}",
              f"Source: {r.get('source_cell', '')}",
              "Sections cited: " + (", ".join(cited) if cited else "none of the map")
              + (f"; the first, {cited[0]}, sets its area" if len(cited) > 1 else ""),
              f"Area: {model.area_of_file.get(rel, 'none')}", ""]
    if not u.rows:
        L += ["None.", ""]
    L += ["## Passages of other sections in scope", ""]
    L += [f"[{p['id']}] (§{p['section']}, {p['block']}; {why}) {p['text']}" for p, why in u.elsewhere] or ["None."]
    L += ["", "## Parameters in scope", ""]
    L += [f"[{p['id']}] {p['name']}: {p.get('value', '')} {p.get('unit', '')} (resolution {p.get('resolution', '')}; "
          f"apply {p.get('apply', '')}; source {p.get('source_cell', '')})" for p in u.params] or ["None."]
    return "\n".join(L) + "\n"


def trees_text(model, u, cells=False):
    """The tree of each row of the unit, each node with its identifier, `when`, `text`, `reworded` and reading
    (SYRA.R126); with `cells`, a row without a tree is given by its requirement cell (the dry run, SYRA.R195).
    Returns (text, chars of the cells given in place of trees)."""
    L = [f"# Trees of the stated rows of unit §{u.section}", "",
         "Each node: [identifier], its `when`, `text` and `reworded`, then its reading (the path read from the top).", ""]
    cell_chars = 0
    for _, r in u.rows:
        L.append(f"## [{r['id']}] {r['sid']}")
        tree = r.get("tree") or []
        if not tree:
            if cells:
                L.append(f"(No tree yet: the requirement cell in its place.) {r['text']}")
                cell_chars += len(r["text"])
            L.append("")
            continue
        for n, path in tree_paths(tree):
            parts = [f"{k}: {_q(n[k])}" for k in ("when", "text", "reworded") if n.get(k)]
            ind = "  " * (len(path) - 1)
            L.append(f"{ind}- [{n['id']}] " + "; ".join(parts))
            L.append(f"{ind}  reading: {reading(path)}")
        L.append("")
    return "\n".join(L), cell_chars


def unit_issues_text(model, u):
    items, named = model.unit_issues(u)
    L = [f"# Issues and rulings concerning the rows and passages of unit §{u.section}", "", "## Issues", ""]
    seen = set()
    for i in items:
        num = i.get("iss")
        q, a, st = model.question_of(num)
        st = "open" if model.book.is_open(num) else (st or "closed")
        L.append(f"- {num} ({st}; mark {i.get('mark')}): {q}")
        if i.get("concerns"):
            L.append("  Concerns: " + ", ".join(f"[{c}]" for c in i["concerns"]))
        quotes = [a2.get("exact") for a2 in i.get("source") or [] if a2.get("exact")]
        if quotes:
            L.append("  Quotes: " + "; ".join(_q(x) for x in quotes))
        if i.get("reworded"):
            L.append(f"  Reworded text proposed: {_q(i['reworded'])}")
        if a:
            L.append(f"  Answer: {a}")
        seen.add(num)
    for num in named:
        if num in seen:
            continue
        q, a, st = model.question_of(num)
        st = "open" if model.book.is_open(num) else (st or "closed")
        L.append(f"- {num} ({st}): {q}" + (f"\n  Answer: {a}" if a else ""))
    if len(L) == 4:
        L.append("None.")
    L += ["", "## Rulings", ""]
    rul = model.unit_rulings(u)
    for r in rul:
        L.append(f"- {r['id']} (gate {r.get('gate')}, {r.get('question')}; items "
                 + ", ".join(f"[{x}]" for x in r.get("items") or []) + f"): {r.get('answer', '')}")
    if not rul:
        L.append("None.")
    earlier = model.earlier_issues(u)
    L += ["", "## Open issues of the earlier method's graph that concern items anchored in this unit", ""]
    for i, conc, _ in earlier:
        q, _, _ = model.question_of(i["iss"])
        L.append(f"- {i['iss']}: {q or i.get('text', '')}")
        for c in conc:
            L.append(f"  Concerns [{c.get('id')}]: {c.get('text', '')}")
    if not earlier:
        L.append("None.")
    return "\n".join(L) + "\n"


def unit_input_texts(model, u, cells=False):
    """{input name: text} of the inputs of a unit's calls, and the chars of the cells given in place of trees."""
    trees, cell_chars = trees_text(model, u, cells=cells)
    return {"live-rows.md": live_rows_text(model), "product-tree.md": product_tree_text(model),
            "areas.md": areas_text(model), "section-map.md": section_map_text(model, u),
            "packet.md": packet_text(model, u), "trees.md": trees, "unit-issues.md": unit_issues_text(model, u)}, cell_chars


def unit_inputs(model, u, run_dir, cells=False):
    """The input files of the reconcile and propose calls of a unit, in their order (SYRA.R126, SYRA.R134, F9).
    Returns (paths, estimate): `estimate` is None, or, where a row had no tree and `cells` is given, the basis of
    the estimated size of `trees.md` (SYRA.R195)."""
    texts, cell_chars = unit_input_texts(model, u, cells=cells)
    paths = [prompt("codebook.md"), prompt("vocabularies.md")]
    paths += [write_input(run_dir, n, texts[n]) for n in (*SHARED_INPUTS, *UNIT_INPUTS)]
    est = None
    if cell_chars:
        f = model.cfg["dry_run"]["tree_factor"]
        trees = texts["trees.md"]
        est = {"trees.md": {"value": round(len(trees) - cell_chars + cell_chars * f),
                            "estimate": f"requirement cells of rows without a tree ({cell_chars} characters) times "
                                        f"dry_run.tree_factor {f} in place of their trees (SYRA.R195)"}}
    return paths, est


def unit_inputs_sig(model, u, run):
    """The signature of a unit's inputs as they would be built now (for the stage record of SYRA.R29), without
    writing them."""
    texts, _ = unit_input_texts(model, u)
    return [prompt("codebook.md"), prompt("vocabularies.md")] + \
        [(run.rel(Path(run.dir) / "inputs" / n), texts[n]) for n in (*SHARED_INPUTS, *UNIT_INPUTS)]


def unit_passage_ids(store, section):
    """The passages of a unit's packet (for the check `call.packet`)."""
    return Project(store).unit(section).passage_ids()


def quote_in(exact, text):
    """True when a quote is a part of a text, whitespace collapsed."""
    return bool(exact) and collapse(exact) in collapse(text)


def find_anchor(model, section, exact, role, prefer=None):
    """A text-quote anchor of `exact` in a passage of `section` (the passage `prefer` first), or None where no
    passage of the section holds it."""
    cands = [model.pid[prefer]] if prefer in model.pid else []
    cands += [p for p in model.passages if str(p["section"]) == str(section) and p["id"] != prefer]
    for p in cands:
        if str(p["section"]) != str(section):
            continue
        t = p["text"]
        i = t.find(exact)
        if i < 0:
            continue
        j = i + len(exact)
        a = {"section": str(section), "exact": exact, "prefix": t[max(0, i - 30):i], "suffix": t[j:j + 30], "role": role}
        if not a["suffix"]:
            del a["suffix"]
        return a
    return None


def sections_sorted(sections):
    return sorted(sections, key=sort_key)


def load_reply(path):
    return load_yaml(path)
