"""`syr import [--dry-run] [--reserve-history]`: iteration Import (specification §3.2.2). No call.

One driver event, `import` (§1 Terms, SYRA.R213), in the run folder `import/`. In this order, every write staged
through the store (so that a refusal writes nothing):

1. the source parsed into passages; a source with an element of a passage left unclosed is refused, exit 1
   (SYRA.R62);
2. with `--reserve-history`, `reserved.yaml` seeded from the project's Git history (SYRA.R206, `ids.reserve_history`);
3. the passage index (SYRA.R107), with the identifiers of the index that `adopt.passages` names, matched by section
   and text in document order (SYRA.R108); every unmatched record of either side listed in the summary;
4. the stated requirements: each row of the configured requirement tables (SYRA.R109), a withdrawn row `rejected`
   with the agent's note quoting its status cell (SYRA.R110), the identifier of the item of the same `sid` in the
   graph file that `adopt.graph` names (SYRA.R114), its area from the section map (SYRA.R211, with SYRA.R205 for a
   lettered section the map lacks);
5. the parameters: each row of the parameters index, each field its configured column verbatim (SYRA.R111), the
   identifier of the adopted parameter with the same anchor quote (SYRA.R114);
6. every other identifier of the adopted graph file written to `reserved.yaml` (SYRA.R114);
7. the issue items: the open rows of the open-issue table that bear on an item (SYRA.R193), one item of mark `stub`
   per stub section (SYRA.R113), one item of mark `check` per row that cites no section of the map (SYRA.R211); each
   numbered and its row appended to the file new issues go to (SYRA.R221);
8. every configured graph file written with the header of §2.4, `status: draft`, the configured source version and
   SHA-256, once per file (SYRA.R116);
9. the outputs of an earlier method or pilot (§3.9: SYRA.R170, SYRA.R172, SYRA.R219), by the function
   `EARLIER_HOOK` of `syr.earlier` when that module is built, given this module's `Import` (INFO where it is not);
10. the checks `graph.import`, `graph.schema`, `graph.quote`, `graph.id` on the staged files, their report printed
    and written to the summary.

Then the event ends: the files are written and, in a project run, committed. Exit 0, or 2 when a check of step 10
reports a failure that no open issue holds (the files are written, as `syr check graph` would then report them).

`--dry-run`: the import makes no call, so the dry run runs every step, writes no project file and no commit, and
writes `dry-run/sizes.json` (no call: an empty mapping) and the counts of what the import would write to the summary
(SYRA.R31).

A second import (the readings of this build, named in the report of I2b): an item already in a graph file keeps its
identifier and every field the import does not write, and stays in the file it stands in (a row moved by the
reconcile call, SYRA.R131, stays moved); the import's fields are written again from the source; an import issue
item already in the issue file (same mark and anchor) keeps its identifier and number, so no row is appended twice;
items the import does not write (trees, proposals, issue items of the calls) are kept as they are. Without
`adopt.passages`, the identifiers of the project's own passage index are kept as SYRA.R108 keeps those of an adopted
one.

Provenance: written for this revision; the reading of the tables follows the WI-025 trial `import_source.py`
(no code of it copied).
"""
import copy
import importlib
import re
from collections import defaultdict, deque

from syr import forms as F
from syr import ids as I
from syr import issues as IS
from syr import passages as P
from syr.common import OK, CHECKS, Refused, collapse, dump_json, load_yaml_dups, sha256_bytes, sha256_text, write
from syr.store import today

PASSAGES = I.PASSAGES
EARLIER_HOOK = ("syr.earlier", "import_earlier")  # the function of §3.9 the import calls (I2d's module)
IMPORT_CHECKS = ("graph.import", "graph.schema", "graph.quote", "graph.id")
TBX = re.compile(r"\b(TBD|TBR)\b")
ROW_ORDER = ("id", "sid", "text", "value", "apply", "source_cell", "source", "tbx", "type", "verification", "uses",
             "element", "ext-ref", "note", "status", "replaces", "subrequirements", "not_requirement", "reworded_subrequirements", "old_tree")
PARAM_ORDER = ("id", "name", "value", "unit", "resolution", "apply", "notes", "source_cell", "source", "status")
ISSUE_ORDER = ("id", "iss", "subtype", "mark", "concerns", "source", "area", "unit", "reworded", "status")
NONE = "none"
WITHDRAWN_NOTE = "Agent's note: the source withdraws this row; its status cell reads \"{}\"."

_PARSED = {}


# ------------------------------------------------------------------------------------------------ source and map

def source_passages(store, cfg=None):
    """The passages of the configured source, with the cells of each table row (`passages.parse_html(cells=True)`).
    A source with an unclosed element is refused (SYRA.R62, exit 1). Cached by the source's SHA-256."""
    cfg = cfg or store.cfg
    raw = store.read_bytes(cfg["source"]["file"])
    key = sha256_bytes(raw)
    if key not in _PARSED:
        _PARSED[key] = P.parse_html(raw, cells=True)
    return _PARSED[key]


def section_map(store, cfg=None):
    """{section number: {"area": …, "note": …}} of the functional-area file (keys as written, SYRA.R74); {} where the
    file is absent. Read with every key a string, so that `2.10` stays `2.10`."""
    cfg = cfg or store.cfg
    if not store.exists(cfg["areas"]):
        return {}
    data, _ = load_yaml_dups(store.read_text(cfg["areas"]))
    return {str(k): (v or {}) for k, v in ((data or {}).get("sections") or {}).items()}


def area_names(store, cfg=None):
    """{area id: name} of the functional-area file."""
    cfg = cfg or store.cfg
    if not store.exists(cfg["areas"]):
        return {}
    data, _ = load_yaml_dups(store.read_text(cfg["areas"]))
    return {str(a.get("id")): str(a.get("name")) for a in (data or {}).get("areas") or [] if isinstance(a, dict)}


def cite_res(cfg):
    return [re.compile(p) for p in cfg["cite_patterns"]]


def cites(text, cfg):
    """Section numbers that a text names by the `cite_patterns`, in order, without repeats."""
    return IS.cites(text or "", cite_res(cfg))


def map_section(sec, smap):
    """SYRA.R205: (section of the map, information line or None) for a cited number; a number the map lacks whose
    form without its trailing letter is a section of the map is taken as that section; else (None, None)."""
    if sec in smap:
        return sec, None
    m = re.fullmatch(r"(.+?)[a-z]", sec)
    if m and m.group(1) in smap:
        return m.group(1), f"cited section {sec} is not in the section map; taken as section {m.group(1)} (SYRA.R205)"
    return None, None


# ------------------------------------------------------------------------------------------------ tables

class Table:
    """A configured table of the source: its kind, its passages (header row first), the column of each field."""

    def __init__(self, kind, header, rows, cols, id_col, cite_col):
        self.kind, self.header, self.rows, self.cols, self.id_col, self.cite_col = kind, header, rows, cols, id_col, cite_col


def _heading_before(passages, n):
    for p in reversed(passages[:n - 1]):
        if p["tag"] in P.HEADINGS:
            return p["text"]
    return ""


def read_tables(cfg, passages):
    """The configured tables of the source (§2.3 `tables`), in document order: a table is of a kind when its header row
    holds a cell matching the kind's `id` pattern and one matching its `cite` pattern and, where `heading` is
    configured, the nearest heading above it matches `heading`. Returns {kind: [row]}; a row is a dict with
    `passage`, `cells` ({field: cell text}), `id` (the identifier cell), `cite` (the citation cell), `all` (every
    cell). A configured column missing from a table of the kind is refused (exit 1)."""
    by_table = defaultdict(list)
    for p in passages:
        if p["tag"] == "tr" and p.get("table"):
            by_table[p["table"]].append(p)
    out = {k: [] for k in cfg["tables"]}
    for t in sorted(by_table):
        prs = by_table[t]
        head = next((p for p in prs if p.get("header")), None)
        if head is None:
            continue
        hcells = head["cells"]
        for kind, conf in cfg["tables"].items():
            id_col = next((i for i, c in enumerate(hcells) if re.search(conf["id"], c)), None)
            cite_col = next((i for i, c in enumerate(hcells) if re.search(conf["cite"], c)), None)
            if id_col is None or cite_col is None:
                continue
            if conf.get("heading") and not re.search(conf["heading"], _heading_before(passages, head["n"])):
                continue
            cols = {}
            for field, name in conf["columns"].items():
                idx = next((i for i, c in enumerate(hcells) if collapse(c) == collapse(name)), None)
                if idx is None:
                    raise Refused(f"import: table of kind {kind} in section {head['section']} has no column "
                                  f"{name!r} (field `tables.{kind}.columns.{field}`)", [f"header: {head['text']}"])
                cols[field] = idx
            for p in prs:
                if p is head or p.get("header"):
                    continue
                cells = p["cells"]

                def cell(i):
                    return cells[i] if i is not None and i < len(cells) else ""

                rid = cell(id_col)
                if not rid:
                    continue
                out[kind].append({"passage": p, "cells": {f: cell(i) for f, i in cols.items()}, "id": rid,
                                  "cite": cell(cite_col), "all": list(cells)})
            break
    return out


def anchor(passage, exact, role):
    """A text-quote selector on a passage (§2.4): section, exact, prefix and suffix of up to 30 characters, role."""
    text, ex = passage["text"], collapse(exact)
    i = text.find(ex)
    a = {"section": passage["section"], "exact": ex}
    if i >= 0:
        a["prefix"] = text[max(0, i - 30):i]
        a["suffix"] = text[i + len(ex):i + len(ex) + 30]
    a["role"] = role
    return a


def withdrawn(cfg, row):
    return bool(re.search(cfg["tables"]["requirement"]["withdrawn"], row["cells"].get("status", "")))


def stub_sections(cfg, passages):
    """[(section, stub passage)] of the sections whose first body passage (the first after its heading) matches
    `stub_pattern` at its start (§2.3, SYRA.R113), in document order."""
    rx = re.compile(cfg["stub_pattern"])
    out, seen = [], set()
    for i, p in enumerate(passages):
        if p["tag"] not in P.HEADINGS or p["section"] in seen:
            continue
        seen.add(p["section"])
        body = next((q for q in passages[i + 1:] if q["section"] == p["section"]), None)
        if body is not None and body["tag"] not in P.HEADINGS and rx.match(body["text"]):
            out.append((p["section"], body))
    return out


# ------------------------------------------------------------------------------------------------ the area of a row

def row_area(sid, source_cell, cfg, smap):
    """SYRA.R211, SYRA.R205: (area, provisional, cited sections of the map, information lines, no section)."""
    infos, mapped = [], []
    for s in cites(source_cell, cfg):
        m, info = map_section(s, smap)
        if info:
            infos.append(f"row {sid}: {info}")
        if m is not None and m not in mapped:
            mapped.append(m)
    if not mapped:
        return NONE, True, mapped, infos, True
    if len(mapped) == 1:
        return str(smap[mapped[0]].get("area") or NONE), False, mapped, infos, False
    for s in mapped:
        a = str(smap[s].get("area") or NONE)
        if a != NONE:
            return a, True, mapped, infos, False
    return NONE, True, mapped, infos, False


# ------------------------------------------------------------------------------------------------ adoption

def adopted_graph(data):
    """What the import adopts from a graph file (SYRA.R114): ({sid: id} of its stated requirements, {anchor quote: [id]}
    of its parameters, {id of a sentence child or node: sid of its row}, every identifier of the file). Reads the flat
    form of an earlier import (`items` with `kind` and `basis`) and the graph files of §2.4."""
    stated, params, children = {}, defaultdict(list), {}
    if not isinstance(data, dict):
        return stated, params, children, []
    if isinstance(data.get("items"), list):
        items = [i for i in data["items"] if isinstance(i, dict)]
        sid_of = {}
        for it in items:
            if it.get("kind") == "requirement" and it.get("basis", "stated") == "stated" and it.get("sid"):
                stated.setdefault(str(it["sid"]), str(it["id"]))
                sid_of[str(it["id"])] = str(it["sid"])
            elif it.get("kind") == "parameter":
                src = (it.get("source") or [{}])[0] or {}
                params[collapse(src.get("exact") or it.get("name") or "")].append(str(it["id"]))
        for it in items:
            if it.get("kind") == "requirement" and it.get("basis") not in (None, "stated"):
                up = it.get("derives-from")
                up = up[0] if isinstance(up, list) and up else up
                if up is not None and str(up) in sid_of:
                    children[str(it["id"])] = sid_of[str(up)]
    else:
        for kind, it, holder in F.walk_graph(data, "parameters" if "parameters" in data else
                                             "issues-graph" if "issues" in data else "graph"):
            if kind == F.ROW and it.get("sid"):
                stated.setdefault(str(it["sid"]), str(it["id"]))
            elif kind == F.PARAMETER:
                src = (it.get("source") or [{}])[0] or {}
                params[collapse(src.get("exact") or it.get("name") or "")].append(str(it["id"]))
        for r in data.get("rows") or []:
            if isinstance(r, dict) and r.get("sid"):
                for n, _, _ in F.walk_children(r.get("subrequirements")):
                    children[str(n.get("id"))] = str(r["sid"])
    return stated, dict(params), children, F.ids_in(data)


def ordered(d, order):
    out = {k: d[k] for k in order if k in d}
    out.update({k: v for k, v in d.items() if k not in out})
    return out


# ------------------------------------------------------------------------------------------------ the import

class Import:
    """The state of one import, given to the function of §3.9 (`EARLIER_HOOK`), which may read and extend it:

    - `ctx`, `store`, `cfg`, `run` (the run folder `import/`), `date` (today, ISO);
    - `passages`: the records of the passage index written, with `id`; `passage_of`: {n: record};
    - `smap`: the section map; `ids`: the run's `ids.Ids` (use `key()` to draw by key, saved at the end);
    - `rows`: {sid: (graph file, row dict)} of the stated requirements written; `params`: [parameter dicts];
    - `adopted_children`: {identifier of a sentence child or node of the adopted graph file: sid of its row};
    - `adopted_ids`: every identifier of the adopted graph file; `reserved`: identifiers this import reserved;
    - `book`: an `issues.IssueBook` over the staged files; `info(line)`: an information line for the summary;
    - `issue_items`: the issue items of the issue file as staged (list of dicts), `write_issue_file()` stages it.
    """

    def __init__(self, ctx, run):
        self.ctx, self.store, self.cfg, self.run = ctx, ctx.store, ctx.cfg, run
        self.date = today()
        self.lines = []          # summary lines of the import
        self.reserved = []
        self.counts = {}

    def info(self, line):
        self.ctx.info(line)

    def key(self, k):
        """The identifier of a key of this run folder (SYRA.R183), drawn in call order; the key map saved at the end."""
        km = self.ids.keymap
        if k not in km:
            km[k] = self.ids.drawer.draw()
        return km[k]

    # ------------------------------------------------------------------ steps
    def build(self, reserve_history=False):
        st, cfg = self.store, self.cfg
        ps = source_passages(st, cfg)  # SYRA.R62 before any write
        self.smap = section_map(st, cfg)
        self.names = area_names(st, cfg)
        if reserve_history:  # SYRA.R206
            added = I.reserve_history(st, self.date)
            self.info(f"reserve history: {len(added)} identifiers of the Git history reserved (SYRA.R206)")

        adopt = cfg.get("adopt") or {}
        # SYRA.R108; without `adopt.passages`, the project's own passage index (a second import keeps its identifiers)
        idx_rel = adopt.get("passages") or PASSAGES
        old_index = st.read_yaml(idx_rel) if st.exists(idx_rel) else None
        old_graph = st.read_yaml(adopt["graph"]) if adopt.get("graph") and st.exists(adopt["graph"]) else None
        self.adopt_graph_file = adopt.get("graph") if old_graph is not None else None
        a_stated, a_params, self.adopted_children, self.adopted_ids = adopted_graph(old_graph)
        a_passage_ids = [str(r.get("id")) for r in ((old_index or {}).get("passages") or []) if isinstance(r, dict)]
        used = set(I.used_ids(st)) | set(self.adopted_ids) | set(a_passage_ids)
        self.ids = I.Ids(self.run.dir, self.run.seed, used)

        self.write_passages(ps, old_index)
        tables = read_tables(cfg, ps)
        self.write_rows_and_params(tables, a_stated, a_params)
        self.reserve_adopted(a_stated, a_params)
        self.write_issues(ps, tables)
        self.write_graph_files()
        before = len(self.issue_items)
        self.call_earlier()
        self.count_issue_items(len(self.issue_items) - before)
        self.ids.save()

    def write_passages(self, ps, old_index):
        """SYRA.R107, SYRA.R108."""
        recs = P.records(ps)
        groups = defaultdict(deque)
        for r in (old_index or {}).get("passages") or []:
            if isinstance(r, dict) and r.get("id"):
                groups[(str(r.get("section")), collapse(r.get("text", "")))].append(r)
        occ = defaultdict(int)
        new_unmatched = []
        for r in recs:
            k = (r["section"], r["text"])
            occ[k] += 1
            if groups.get(k):
                r["id"] = str(groups[k].popleft()["id"])
            else:
                r["id"] = self.key(f"passage/{r['section']}/{occ[k]}/{sha256_text(r['text'])[:16]}")
                if old_index is not None:
                    new_unmatched.append(r)
        out = []
        for r in recs:
            out.append({"id": r["id"], "n": r["n"], "section": r["section"], "block": r["block"], "text": r["text"],
                        "anchor": r["anchor"]})
        self.passages = out
        self.passage_of = {r["n"]: r for r in out}
        if old_index is not None:
            for r in new_unmatched:
                self.info(f"passage index: passage {r['n']} of section {r['section']} has no record of the adopted index; "
                          f"new identifier {r['id']}: '{r['text'][:80]}' (SYRA.R108)")
            left = [r for g in groups.values() for r in g]
            for r in sorted(left, key=lambda r: int(r.get("n") or 0)):
                self.info(f"passage index: record {r.get('id')} (passage {r.get('n')} of section {r.get('section')}) of the "
                          f"adopted index has no passage of the source: '{collapse(r.get('text', ''))[:80]}' (SYRA.R108)")
        cfg = self.cfg
        self.store.write_yaml(PASSAGES, {"source": {"version": cfg["source"]["version"], "sha256": cfg["source"]["sha256"]},
                                         "passages": out})
        self.counts["passages"] = len(out)

    def existing(self):
        """The graph files as they are: {rel: data}."""
        out = {}
        for rel in self.store.graph_files():
            g = self.store.read_graph(rel)
            if isinstance(g, dict):
                out[rel] = g
        return out

    def write_rows_and_params(self, tables, a_stated, a_params):
        """SYRA.R109 to SYRA.R111, SYRA.R114, SYRA.R211, SYRA.R205."""
        cfg, smap = self.cfg, self.smap
        self.old = self.existing()
        old_rows = {}  # sid -> (rel, row)
        for rel, g in self.old.items():
            if F.graph_schema_name(cfg, rel) == "graph":
                for r in g.get("rows") or []:
                    if isinstance(r, dict) and r.get("sid"):
                        old_rows.setdefault(str(r["sid"]), (rel, r))
        area_files = cfg.area_files()
        self.rows, self.row_list, self.new_rows = {}, [], defaultdict(list)
        self.area_check = []  # rows that cite no section of the map
        for t in tables.get("requirement", []):
            c, p, sid = t["cells"], t["passage"], t["id"]
            if sid in self.rows:
                self.info(f"row {sid}: identifier given twice in the requirement tables; the second row not imported")
                continue
            text = c.get("requirement", "")
            if not text:
                self.info(f"row {sid}: empty requirement cell; not imported")
                continue
            prev = old_rows.get(sid)
            rid = (prev[1].get("id") if prev else None) or a_stated.get(sid) or self.key(f"row/{sid}")
            row = copy.deepcopy(prev[1]) if prev else {}
            row.update({"id": str(rid), "sid": sid, "text": text, "value": c.get("value", ""), "apply": c.get("apply", ""),
                        "source_cell": c.get("source_cell", "")})
            anc = anchor(p, text, "requirement-table-row")
            row["source"] = [anc] + [a for a in row.get("source") or [] if isinstance(a, dict)
                                     and a.get("role") != "requirement-table-row"]
            marks = list(dict.fromkeys(TBX.findall(text)))
            if marks:
                tbx = {"markers": marks}
                if isinstance(row.get("tbx"), dict) and row["tbx"].get("issue"):
                    tbx["issue"] = row["tbx"]["issue"]
                row["tbx"] = tbx
            else:
                row.pop("tbx", None)
            wd = withdrawn(cfg, t)
            if wd:  # SYRA.R110
                row["status"] = "rejected"
                row["note"] = WITHDRAWN_NOTE.format(c.get("status", ""))
            row = ordered(row, ROW_ORDER)
            area, provisional, mapped, infos, no_section = row_area(sid, c.get("source_cell", ""), cfg, smap)
            for line in infos:
                self.info(line)
            if prev:
                rel = prev[0]
            else:
                if area not in area_files:
                    raise Refused(f"import: area {area} of row {sid} has no graph file in the configured `graph.areas`; "
                                  "nothing written", [f"row {sid}", f"area {area}"])
                rel = area_files[area]
            if provisional:
                why = ("cites no section of the section map" if no_section else
                       f"cites the sections {', '.join(mapped)}: the area of the first that has one")
                self.info(f"row {sid}: area {area}, provisional until the reconcile call of SYRA.R131 ({why}) (SYRA.R211)")
            if no_section and not wd:
                self.area_check.append((sid, row, p))
            self.rows[sid] = (rel, row)
            self.row_list.append(sid)
            self.new_rows[rel].append(row)
            self.lines.append(sid)
        self.counts["rows"] = len(self.rows)
        self.counts["withdrawn"] = sum(1 for _, r in self.rows.values() if r.get("status") == "rejected")

        # parameters (SYRA.R111, SYRA.R114)
        old_params = defaultdict(deque)
        rel_p = cfg["graph"]["parameters"]
        for q in (self.old.get(rel_p) or {}).get("parameters") or []:
            if isinstance(q, dict):
                src = (q.get("source") or [{}])[0] or {}
                old_params[collapse(src.get("exact") or q.get("name") or "")].append(q)
        a_left = {k: deque(v) for k, v in a_params.items()}
        occ = defaultdict(int)
        self.params, self.adopted_param_ids, self.param_rows = [], set(), []
        for t in tables.get("parameter", []):
            c, p = t["cells"], t["passage"]
            name = c.get("name", "")
            if not name:
                continue
            occ[name] += 1
            prev = old_params[name].popleft() if old_params.get(name) else None
            pid = None
            if prev:
                pid = prev.get("id")
            elif a_left.get(name):
                pid = a_left[name].popleft()
                self.adopted_param_ids.add(pid)
            pid = pid or self.key(f"parameter/{occ[name]}/{name}")
            q = copy.deepcopy(prev) if prev else {}
            q.update({"id": str(pid), "name": name})
            for f in ("value", "unit", "resolution", "apply", "notes", "source_cell"):
                q[f] = c.get(f, "")
            q["source"] = [anchor(p, name, "parameters-index-row")]
            q = ordered(q, PARAM_ORDER)
            self.params.append(q)
            self.param_rows.append((q, t))
        kept = [q for v in old_params.values() for q in v]  # parameters no longer in the source: kept
        self.params += kept
        self.counts["parameters"] = len(self.params) - len(kept)

    def reserve_adopted(self, a_stated, a_params):
        """SYRA.R114: every identifier of the adopted graph file that no stated requirement or parameter took."""
        if not self.adopt_graph_file:
            return
        took = {r["id"] for _, r in self.rows.values()} | set(self.adopted_param_ids)
        pairs = [(i, self.adopt_graph_file) for i in dict.fromkeys(self.adopted_ids) if i not in took]
        self.reserved = I.reserve(self.store, pairs, self.date)
        if self.reserved:
            self.info(f"{len(self.reserved)} identifiers of {self.adopt_graph_file} that no item adopted written to "
                      "reserved.yaml (SYRA.R114)")

    def write_issues(self, ps, tables):
        """SYRA.R193, SYRA.R113, SYRA.R211 (the issue of a row that cites no section), numbered as SYRA.R221."""
        cfg, smap = self.cfg, self.smap
        rel_i = cfg["graph"]["issues"]
        items = [copy.deepcopy(i) for i in (self.old.get(rel_i) or {}).get("issues") or [] if isinstance(i, dict)]

        def sig(it):
            a = (it.get("source") or [{}])[0] or {}
            return (it.get("mark"), a.get("role"), str(a.get("section")), collapse(a.get("exact", "")))

        by_sig = {sig(i): i for i in items}
        self.book = IS.IssueBook(self.store)
        made = []

        def add(key, mark, concerns, anc, area, question, raised_by):
            it = {"id": None, "iss": None, "subtype": F.SUBTYPE_OF_MARK[mark], "mark": mark, "concerns": concerns,
                  "source": [anc]}
            if area:
                it["area"] = area
            prev = by_sig.get(sig(it))
            it["id"] = str(prev["id"]) if prev and prev.get("id") else self.key(key)
            kind = {"issue/stub": "stub", "issue/area": "placement", "issue/open": "finding"}.get(key.rsplit("/", 1)[0])
            it["iss"] = self.book.number_for(prev.get("iss") if prev else None, question, raised_by, kind=kind)  # SYR-28
            if prev:
                prev.clear()
                prev.update(ordered(it, ISSUE_ORDER))
            else:
                items.append(ordered(it, ISSUE_ORDER))
            made.append(it)

        def area_of(section):
            return str((smap.get(str(section)) or {}).get("area") or NONE)

        # SYRA.R193: the open rows of the open-issue table
        live = [s for s in self.row_list if self.rows[s][1].get("status") != "rejected"]
        live_cites = {s: [m for m in (map_section(x, smap)[0] or x for x in cites(self.rows[s][1].get("source_cell"), cfg))]
                      for s in live}
        row_section = {t["id"]: t["passage"]["section"] for t in tables.get("requirement", [])}
        row_text = {t["id"]: t["passage"]["text"] for t in tables.get("requirement", [])}
        param_rows = self.param_rows
        oi = cfg["tables"]["open-issue"]
        flags, others = [], []
        for t in tables.get("open-issue", []):
            c, p = t["cells"], t["passage"]
            if not re.search(oi["open"], c.get("status", "")):
                continue
            num, text = c.get("number") or t["id"], p["text"]
            concerns = []

            def names(word, hay):
                return bool(word) and re.search(r"(?<![\w-])" + re.escape(word) + r"(?![\w-])", hay) is not None

            for s in self.row_list:  # a row's sid
                if names(s, text):
                    concerns.append(self.rows[s][1]["id"])
            for sec in cites(text, cfg):  # a section a live row cites or lies in
                for s in live:
                    if sec in live_cites[s] or sec == row_section.get(s):
                        concerns.append(self.rows[s][1]["id"])
            for s in live:  # its number named by the cells of a live row
                if names(num, row_text.get(s, "")):
                    concerns.append(self.rows[s][1]["id"])
            for q, pt in param_rows:  # or of a parameter
                if names(num, pt["passage"]["text"]):
                    concerns.append(q["id"])
            concerns = list(dict.fromkeys(concerns))
            if concerns:
                add(f"issue/open/{num}", "check", concerns, anchor(p, c.get("question") or text, "open-issue-row"),
                    area_of(p["section"]), f"Open issue {num} of the source: {c.get('question') or text}",
                    f"syr import: open-issue row {num}")
            elif any(names(q.get("name"), text) for q, _ in param_rows):
                flags.append(num)
                self.info(f"open-issue row {num} names only the name of a parameter: flagged, no issue item (SYRA.R193): "
                          f"'{text[:100]}'")
            else:
                others.append(num)
                self.info(f"open-issue row {num} names no stated requirement, section or parameter: no issue item "
                          f"(SYRA.R193): '{text[:100]}'")

        # SYRA.R113: one issue per stub section
        for sec, sp in stub_sections(cfg, ps):
            add(f"issue/stub/{sec}", "stub", [], anchor(sp, sp["text"], "text"), area_of(sec),
                f"Section {sec} is a stub: '{sp['text'][:120]}'. What does it state?", f"syr import: stub section {sec}")

        # SYRA.R211: a row that cites no section of the map
        for sid, row, p in self.area_check:
            add(f"issue/area/{sid}", "check", [row["id"]], anchor(p, row["text"], "requirement-table-row"), NONE,
                f"Row {sid} cites no section of the section map (source cell '{row.get('source_cell', '')}'): "
                "which functional area does it belong to?", "syr import: area of the row (SYRA.R211)")
        self.issue_items = items
        self.made_issues = made
        self.counts["issue items"] = len(made)

    def write_graph_files(self):
        """SYRA.R116: every configured graph file, its header once."""
        cfg = self.cfg
        for area, rel in cfg.area_files().items():
            old = self.old.get(rel) or {}
            status = ((old.get("header") or {}).get("status")) or "draft"
            name = self.names.get(area, area)
            g = {"header": F.header(cfg, status, {"id": area, "name": name})}
            mine = self.new_rows.get(rel, [])
            kept = [r for r in old.get("rows") or [] if not (isinstance(r, dict) and r.get("sid") in self.rows)]
            g["rows"] = mine + kept
            for k, v in old.items():
                if k not in ("header", "rows"):
                    g[k] = v
            self.store.write_yaml(rel, g)
        rel_p = cfg["graph"]["parameters"]
        old = self.old.get(rel_p) or {}
        g = {"header": F.header(cfg, (old.get("header") or {}).get("status") or "draft"), "parameters": self.params}
        self.store.write_yaml(rel_p, g)
        self.write_issue_file()

    def write_issue_file(self):
        rel_i = self.cfg["graph"]["issues"]
        old = self.old.get(rel_i) or {}
        g = {"header": F.header(self.cfg, (old.get("header") or {}).get("status") or "draft"), "issues": self.issue_items}
        self.store.write_yaml(rel_i, g)

    def count_issue_items(self, earlier):
        """The summary count of issue items (SYRA.R219): every item the issue file holds after the import; where earlier
        findings were imported, their number apart."""
        total = len(self.issue_items)
        self.counts["issue items"] = (f"{total} ({total - earlier} of the import, {earlier} earlier findings)" if earlier
                                      else total)

    def call_earlier(self):
        """§3.9 (SYRA.R170, SYRA.R172, SYRA.R219): the function `EARLIER_HOOK` of I2d's `syr.earlier`, given this import."""
        mod, fn = EARLIER_HOOK
        try:
            m = importlib.import_module(mod)
        except ModuleNotFoundError as e:
            if e.name and mod.startswith(e.name):
                if (self.cfg.get("earlier") or {}):
                    self.info(f"{mod} not built: the earlier outputs of §3.9 (SYRA.R170, SYRA.R172, SYRA.R219) not applied")
                return
            raise
        f = getattr(m, fn, None)
        if f is None:
            self.info(f"{mod}.{fn} not built: the earlier outputs of §3.9 not applied")
            return
        f(self)


def run_import(ctx):
    """The handler of `syr import` (`cli.COMMANDS`)."""
    from syr import checks as C
    store = ctx.store
    source_passages(store, ctx.cfg)  # SYRA.R62: refused before the run folder or any write
    run = ctx.run("import")
    imp = Import(ctx, run)
    if ctx.args.dry_run:  # SYRA.R31: no call; nothing written to the project
        imp.build(reserve_history=ctx.args.reserve_history)
        staged = store.pending()
        store.discard()
        write(run.dir / "dry-run" / "sizes.json", dump_json({}))
        for k, v in imp.counts.items():
            run.summary.add("Dry run: would write", f"{k}: {v}")
        for rel in staged:
            run.summary.add("Dry run: files", rel)
        print(f"OK import --dry-run: {', '.join(f'{k} {v}' for k, v in imp.counts.items())}; no file written")
        return OK
    code = OK
    with ctx.event(run, "import"):
        imp.build(reserve_history=ctx.args.reserve_history)
        C.load_checks()
        cctx = C.Context(store, book=IS.IssueBook(store))
        names, findings = C.run("graph", cctx, list(IMPORT_CHECKS))
        text = C.report(names, findings)
        print(text, end="")
        for line in text.splitlines():
            run.summary.add("Checks", line)
        code = C.exit_code(findings)
    for k, v in imp.counts.items():
        run.summary.add("Written", f"{k}: {v}")
    return CHECKS if code == CHECKS else OK
