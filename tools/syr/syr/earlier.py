"""Outputs of an earlier method or pilot in a project (specification §3.9): SYRA.R219, SYRA.R172, SYRA.R170 at the
end of the import, SYRA.R173 at the end of the unit that completes a chapter; SYRA.R174 holds through the store,
which writes and removes only what §2.2 and §3.9 name.

Entry points:

- `import_earlier(imp)`: the function `importer.EARLIER_HOOK` that `syr import` (I2b's `importer.py`) calls inside its
  driver event, after it has staged the passage index, the graph files, the issue file and `reserved.yaml`, and
  before its checks; `imp` its `Import` (its docstring lists the attributes read here: `store`, `ids`, `date`,
  `book`, `issue_items`, `write_issue_file`, `adopted_children`, `info`). It runs `import_end` on them and writes its
  lines to the summary as information.
- `import_end(store, ids, date, book=None, items=None, children=None)`: the same on a store; `items` the staged list
  of issue items to extend (else the issue file is read and written through the store), `children` {identifier of a
  sentence child of the adopted graph file: `sid` of its row}. In this order: the answered findings of `earlier.findings` as issue items and issue rows (SYRA.R219), while
  the earlier graph files that map a sentence child to its row still exist; the rulings of `earlier.rulings`
  (SYRA.R172); then the removal of the files of `earlier.replace` and the reservation of their identifiers
  (SYRA.R170). `ids` is the import's `ids.Ids` (keys `earlier/<file>/<finding>`). Returns the summary lines. It is
  idempotent: a second import adds no issue row, no issue item and no ruling the first added.
- `chapter_done(store, chapter, date)`: called by `syr reconcile` in the event of the unit whose run completes the
  run of every unit of a chapter: removes the graph file of that chapter that `earlier.graphs` names and writes its
  identifiers to `reserved.yaml` (SYRA.R173). Returns the summary lines.
- `graphs_of_chapter(cfg, chapter)`: the files of `earlier.graphs` for a chapter.

The file of answered findings (made-up form of the fixtures, I2a): `findings`, each with `id`, `rows` (stated rows,
by `sid` or identifier, or sentence children of the earlier graph by identifier), `kind` (the mark), `quotes` (`ref`
a row by `sid` or identifier, or a passage by identifier, and `exact`), `question`, `options` (`key`, `text`),
`recommendation`, `reason`, optional `reworded`. Its answers file: a Markdown table whose rows give a finding and
the key of the option chosen (`| F1 | a |`).
"""
import re

from syr import forms, issues
from syr.common import Refused, collapse
from syr.forms import ID_PATTERN, SUBTYPE_OF_MARK, ids_in
from syr.ids import PASSAGES, reserve

RULINGS = "syr/rulings.yaml"


def graphs_of_chapter(cfg, chapter):
    return [g["file"] for g in (cfg.get("earlier") or {}).get("graphs") or [] if str(g["chapter"]) == str(chapter)]


def _is_yaml(rel):
    return str(rel).endswith((".yaml", ".yml"))


def _read_yaml_file(store, rel, role):
    """The parsed document of a YAML file named by `earlier.replace` or `earlier.graphs`; a file that does not parse is
    refused by name (exit 1), never a traceback."""
    try:
        return store.read_yaml(rel)
    except Exception as e:  # noqa: BLE001 - any read or parse error of the file is a refusal naming it
        why = " ".join(str(e).split())[:200]
        raise Refused(f"{role}: {rel} does not parse as YAML ({type(e).__name__}: {why}); nothing written",
                      [f"file {rel}"]) from None


def _file_ids(store, rel, role):
    """The identifiers a file of `earlier.replace` or `earlier.graphs` holds: only a `.yaml` or `.yml` file is read (every
    `id` value at any depth that is an identifier; a scalar or list document included); any other file holds none read."""
    if not _is_yaml(rel):
        return []
    return ids_in(_read_yaml_file(store, rel, role))


def _held_now(store, leaving=()):
    """The identifiers that a new file holds (SYRA.R170): every file the project holds after the import, in the working
    files as staged: the passage index, the configured graph files (areas, parameters, issues), the product-tree file,
    the files of `namespace` and of `earlier.graphs`, but not `leaving`, the files being removed."""
    cfg = store.cfg
    leaving = {str(x) for x in leaving}
    files = [PASSAGES, *store.graph_files(), cfg["tree"]]
    for g in cfg.get("namespace") or []:
        files += store.glob(g)
    files += [g["file"] for g in (cfg.get("earlier") or {}).get("graphs") or []]
    held = set()
    for rel in dict.fromkeys(files):
        if rel in leaving or not store.exists(rel):
            continue
        try:
            held |= set(ids_in(store.read_yaml(rel)))
        except Exception:  # noqa: BLE001 - a file that does not parse holds no identifier that can be read
            continue
    return held


def _reserve_file(store, rel, date, leaving=()):
    ids = _file_ids(store, rel, "earlier")
    held = _held_now(store, leaving=[rel, *leaving])
    pairs = [(i, rel) for i in dict.fromkeys(ids) if ID_PATTERN.fullmatch(i) and i not in held]
    return reserve(store, pairs, date)


# ------------------------------------------------------------------ SYRA.R170, SYRA.R173


def remove_replaced(store, date):
    """SYRA.R170: remove each file of `earlier.replace` and reserve its identifiers that no new file holds; the
    identifiers are read only from a `.yaml` or `.yml` file, any other file is removed with none read."""
    out = []
    names = (store.cfg.get("earlier") or {}).get("replace") or []
    for rel in names:
        if not store.exists(rel):
            continue
        added = _reserve_file(store, rel, date, leaving=names)
        store.remove(rel)
        out.append(f"{rel} removed (SYRA.R170); {len(added)} identifiers reserved")
    return out


def chapter_done(store, chapter, date):
    """SYRA.R173: remove the earlier graph file of a completed chapter and reserve its identifiers."""
    out = []
    for rel in graphs_of_chapter(store.cfg, chapter):
        if not store.exists(rel):
            continue
        added = _reserve_file(store, rel, date)
        store.remove(rel)
        out.append(f"{rel} removed with the last unit of chapter {chapter} (SYRA.R173); {len(added)} identifiers reserved")
    return out


# ------------------------------------------------------------------ SYRA.R172


def append_rulings(store):
    """SYRA.R172: the rulings of `earlier.rulings` appended to `rulings.yaml` once, unchanged."""
    rel = (store.cfg.get("earlier") or {}).get("rulings")
    if not rel or not store.exists(rel):
        return []
    theirs = (store.read_yaml(rel) or {}).get("rulings") or []
    data = store.read_yaml(RULINGS) or {"rulings": []}
    data.setdefault("rulings", [])
    added = [r for r in theirs if r not in data["rulings"]]
    if added:
        data["rulings"] += added
        store.write_yaml(RULINGS, data)
    return [f"{len(added)} rulings of {rel} appended to {RULINGS} (SYRA.R172)"] if added else []


# ------------------------------------------------------------------ SYRA.R219


def read_answers_table(text):
    """{finding: option key} of an answers file of an earlier run: the rows of its Markdown table, header and rule
    skipped."""
    out, header = {}, None
    for line in (text or "").splitlines():
        if not line.lstrip().startswith("|"):
            header = None
            continue
        cells = issues.split_cells(line)
        if header is None:
            header = cells
            continue
        if issues.is_rule(cells) or len(cells) < 2:
            continue
        if cells[0] and cells[1]:
            out[cells[0]] = cells[1]
    return out


class _Rows:
    """Stated rows of the new graph files, and the map of the earlier graph files' identifiers to `sid`s."""

    def __init__(self, store, children=None):
        from syr.review import Graph
        self.g = Graph(store)
        self.by_sid = {self.g.item(r).get("sid"): r for r in self.g.rows()}
        self.children = {str(k): str(v) for k, v in (children or {}).items()}
        self.earlier = {}
        e = store.cfg.get("earlier") or {}
        names = [(store.cfg.get("adopt") or {}).get("graph"), *(e.get("replace") or [])]
        for rel in [n for n in names if n]:
            if not store.exists(rel):
                continue
            if not _is_yaml(rel):
                continue
            d = _read_yaml_file(store, rel, "earlier")
            d = d if isinstance(d, dict) else {}
            for it in d.get("items") or []:
                if isinstance(it, dict) and it.get("id"):
                    self.earlier[str(it["id"])] = it

    def row(self, ref):
        """The new row of a reference: a row's `sid` or identifier; an earlier stated item by identifier; an earlier
        sentence child, by its `derives-from`."""
        ref = str(ref)
        if ref in self.by_sid:
            return self.by_sid[ref]
        child = re.fullmatch(r"(.+)/\d+", ref)  # SYRA.R219: a sentence child `<sid>/<n>` counts as its row
        if child and child.group(1) in self.by_sid:
            return self.by_sid[child.group(1)]
        if self.g.kind(ref) == forms.ROW:
            return ref
        if self.children.get(ref) in self.by_sid:
            return self.by_sid[self.children[ref]]
        it = self.earlier.get(ref)
        for _ in range(4):
            if it is None:
                return None
            if it.get("sid") and it["sid"] in self.by_sid:
                return self.by_sid[it["sid"]]
            if self.g.kind(str(it.get("id"))) == forms.ROW:
                return str(it["id"])
            parent = (it.get("derives-from") or [None])[0]
            it = self.earlier.get(str(parent)) if parent else None
        return None


def _anchor(store, rows, passages, q):
    """A quote of an earlier finding resolved as an anchor: in its row's requirement cell (role
    `requirement-table-row`), else in its passage (role `text`), else in the first passage that holds it."""
    exact = collapse(q.get("exact", ""))
    if not exact:
        return None
    r = rows.row(q.get("ref")) if q.get("ref") else None
    if r is not None:
        row = rows.g.item(r)
        cell = next((a for a in row.get("source") or [] if a.get("role") == "requirement-table-row"), None)
        if cell and exact in collapse(row.get("text", "")):
            return {"section": str(cell["section"]), "exact": exact, "role": "requirement-table-row"}
    for p in passages:
        if (q.get("ref") and p.get("id") == q.get("ref")) and exact in collapse(p.get("text", "")):
            return {"section": str(p["section"]), "exact": exact, "role": "text"}
    for p in passages:
        if exact in collapse(p.get("text", "")):
            return {"section": str(p["section"]), "exact": exact, "role": "text"}
    return None


def import_findings(store, ids, book=None, items=None, children=None):
    """SYRA.R219: each finding of `earlier.findings` an issue item with its mark, subtype, `concerns` its stated rows,
    `source` its quotes as anchors, and a row in the issues list with its question, raised by the file and finding:
    `closed` with the chosen option's text and the answers file named; or, unanswered, `closed` with the
    recommendation, marked as taken without an answer, where the configured rule takes it; or else `open`. A finding
    whose rows map to no row of the graph files concerns the rows its quotes name by `ref`. Returns (summary lines,
    True when an issue item was added)."""
    cfg = store.cfg
    entries = (cfg.get("earlier") or {}).get("findings") or []
    if not entries:
        return [], False
    rows = _Rows(store, children)
    passages = (store.read_yaml(PASSAGES) or {}).get("passages") or []
    book = book or issues.IssueBook(store)
    gfile, gdata = cfg["graph"]["issues"], None
    if items is None:
        gdata = store.read_yaml(gfile) or {"header": forms.header(cfg)}
        items = gdata.setdefault("issues", [])
    out, changed = [], False
    for e in entries:
        chosen = read_answers_table(store.read_text(e["answers"], default=""))
        for rel in e["files"]:
            for f in (store.read_yaml(rel) or {}).get("findings") or []:
                fid = str(f.get("id"))
                raised = f"{rel} {fid}"
                mark = f.get("kind") or f.get("mark")
                opts = {str(o.get("key")): o.get("text", "") for o in f.get("options") or []}
                key = chosen.get(fid)
                if key is not None and key in opts:
                    status, answer = "closed", f"{opts[key]} (answers file {e['answers']})"
                elif e["unanswered"] == "recommendation" and str(f.get("recommendation")) in opts:
                    status = "closed"
                    answer = (f"{opts[str(f['recommendation'])]} (recommendation taken without an answer, under the rule "
                              f"of answers file {e['answers']})")
                else:
                    status, answer = "open", ""
                num = next((r["id"] for _, r in book.rows() if r.get("raised_by") == raised), None)
                if num is None:
                    num = book.format(book.next_free())
                    book.append(num, f.get("question", ""), raised, status=status, answer=answer)
                    out.append(f"{num}: {raised}, {status}")
                if any(i.get("iss") == num for i in items if isinstance(i, dict)):
                    continue
                concerns, missing = [], []
                for ref in f.get("rows") or []:
                    r = rows.row(ref)
                    (concerns if r else missing).append(r or str(ref))
                if not concerns:
                    concerns = [r for r in (rows.row(q["ref"]) for q in f.get("quotes") or [] if q.get("ref")) if r]
                concerns = list(dict.fromkeys(concerns))
                source, unresolved = [], []
                for q in f.get("quotes") or []:
                    a = _anchor(store, rows, passages, q)
                    if a and a not in source:
                        source.append(a)
                    elif not a:
                        unresolved.append(collapse(q.get("exact", "")))
                it = {"id": ids.get(f"earlier/{rel}/{fid}"), "iss": num, "subtype": SUBTYPE_OF_MARK.get(mark, "gap"),
                      "mark": mark, "concerns": concerns}
                if source:
                    it["source"] = source
                area = next((rows.g.area_of(c) for c in concerns if rows.g.area_of(c)), None)
                if area:
                    it["area"] = area
                if status == "open" and f.get("reworded"):
                    it["reworded"] = f["reworded"]
                items.append(it)
                changed = True
                for m in missing:
                    out.append(f"{num} ({raised}): row {m} not found in the graph files, not in `concerns` (information)")
                for u in unresolved:
                    out.append(f"{num} ({raised}): quote \"{u}\" not found, no anchor (information)")
    if changed and gdata is not None:
        store.write_yaml(gfile, gdata)
    return out, changed


def import_end(store, ids, date, book=None, items=None, children=None):
    """SYRA.R219, then SYRA.R172, then SYRA.R170 (module docstring). Returns (summary lines, True when an issue item
    was added to `items`)."""
    out, changed = import_findings(store, ids, book, items, children)
    return out + append_rulings(store) + remove_replaced(store, date), changed


def import_earlier(imp):
    """The function the import calls (`importer.EARLIER_HOOK`, module docstring)."""
    lines, changed = import_end(imp.store, imp.ids, imp.date, book=getattr(imp, "book", None),
                                items=imp.issue_items, children=getattr(imp, "adopted_children", None))
    if changed:
        imp.write_issue_file()
    for line in lines:
        imp.info(f"earlier outputs (§3.9): {line}")
