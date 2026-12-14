"""Views and review page (specification §3.4): `views.md` (SYRA.R137), the review page of a gate and its questions
(SYRA.R210, SYRA.R38, SYRA.R139, SYRA.R140, SYRA.R197, SYRA.R142, SYRA.R192), and the command `syr review <gate>`.

Gates: `items-<section>` (the splits of the unit's rows and the unit's findings) and `proposals-<section>` (the unit's
proposals). The functional-area gate is iteration 0's (§3.6).

Entry points:

- `write_gate(store, record, run=None)`: called by `syr reconcile` and `syr propose` at the end of a unit, inside the
  unit's driver event. Stages `syr/review/<gate>.md`, `syr/review/<gate>.yaml` and `syr/views.md`, and keeps the
  record of the gate in `<calls>/review/<gate>/gate.yaml` (outside the project), so that `syr review <gate>` writes the
  page again from the graph files and that record alone. `run` is the unit's run: its seed draws the sampled section
  (SYRA.R38), written to its `run.json`.
- `write_views(store)`: stages `syr/views.md`.
- `run_review(ctx)`: the handler of `syr review <gate>`; run folder `review/<gate>`, one driver event.

The record of a gate is plain data, what no form of §2.4 holds:

    gate: items-2.1                  # items-<section> | proposals-<section>
    unit: '2.1'
    packet_rows: [<row id>, …]       # the live rows of the unit's packet, in source order (§3.2.4)
    first_rows: [<row id>, …]        # rows citing no section of the map whose first unit holding them is this one
    findings:                        # items gate: the call's findings, in reply order (SYRA.R128)
    - issue: ISS-14                  # the number of the finding's issue item
      question: <text>
      options: [{key: a, text: <text>, effect: close|reworded|supersede <id>|open}, …]
      recommendation: <key of an option>
      reason: <text>
    answered:                        # findings equal to an answered finding (SYRA.R129, SYRA.R197)
    - issue: ISS-3                   # the earlier issue
      mark: packed
      quotes: [{section: '3.2', exact: <text>}, …]
    areas:                           # SYRA.R131
    - {row: <row id>, area: <area id>}
    closes:                          # SYRA.R133: an earlier issue the reply proposes to close
    - {issue: ISS-4, reason: <text>}
    proposals:                       # proposals gate (SYRA.R135)
    - {id: <proposal id>, reason: <text>}
    chapter: '3'                     # only at the gate of the last unit run of that chapter (SYRA.R38)

The questions answered at earlier gates come from the answers run folders (`<calls>/answers/<gate>/run.json`,
`applied`, written by `syr answers`): a question is answered when an applied answers file chose an option of it or
gave it a ruling; a question asked at a gate whose answers are applied and not answered is carried (SYRA.R209,
SYRA.R210). A question is known across gates by its key: `split:<row>:<first-level nodes of its tree>` (a tree split
again, SYRA.R222, is a new question), `finding:<issue>`, `proposal:<id>`, `area:<row>:<area>`, `close:<issue>`.

The number of a question at a gate is kept when `syr review <gate>` writes the page again: `<calls>/review/<gate>/
numbers.yaml` maps each key to its `Q<k>` at that gate, and a question new to the gate takes the next number. A
second-round answers file therefore names other numbers than the first, and SYRA.R149 refuses only a file applied
before.

The gate's set of `Q0` (SYRA.R208) spans the answers files of the gate: each applied entry records the split and
proposal questions it answered (`set`: key, category, items) and the keys whose answer excluded them (`out`: split
again, rejected); `gate_set` gives the earlier ones still in the set.

Every list is in a fixed order and nothing of the run (date, run id, path) is written on the page or in the views, so
that they are byte-identical for the same inputs, recorded replies and seed (SYRA.R98).
"""
import json
import random
import re
from pathlib import Path

from syr import forms, issues
from syr.common import OK, Refused, collapse, dump_yaml, load_yaml, sort_key, write

VIEWS = "syr/views.md"
PASSAGES = "syr/stated/passages.yaml"
ITEMS, PROPOSALS = "items", "proposals"
SPLIT_CHECKS = ("graph.verbatim", "graph.condition", "graph.number")  # SYRA.R192
SPLIT_OPTIONS = [("a", "Approve the split", "approve"), ("b", "Split the row again", "resplit"),
                 ("c", "Raise an issue on the split", "issue")]
PROPOSAL_OPTIONS = [("a", "Approve the proposal", "approve"), ("b", "Reject the proposal", "reject"),
                    ("c", "Raise an issue on the proposal", "issue")]
Q0_OPTIONS = [{"letter": "y", "text": "Approve the gate's set of items", "effect": "approve"},
              {"letter": "n", "text": "Approve none; the items stay draft", "effect": "none"}]


# ====================================================================== gates


def gate_kind(gate):
    """(kind, unit) of a gate name: `items-<section>` or `proposals-<section>`."""
    m = re.fullmatch(r"(items|proposals)-(\S+)", str(gate))
    if not m:
        raise Refused(f"gate {gate}: not an items or proposals gate (items-<section>, proposals-<section>)")
    return m.group(1), m.group(2)


def record_path(calls_dir, gate):
    return Path(calls_dir) / "review" / gate / "gate.yaml"


def read_record(calls_dir, gate):
    p = record_path(calls_dir, gate)
    return load_yaml(p) if p.is_file() else None


def split_key(g, row):
    return f"split:{row}:" + "+".join(str(n["id"]) for n in (g.item(row) or {}).get("tree") or [])


def question_key(q, g):
    """The key of a question across gates (module docstring); `g` the graph before the answers change it."""
    cat, items = q.get("category"), list(q.get("items") or [])
    if cat == "split":
        return split_key(g, items[0])
    if cat == "finding":
        return f"finding:{q['issue']}"
    if cat == "proposal":
        return f"proposal:{items[0]}"
    if cat == "area":
        eff = next((o["effect"] for o in q["options"] if o["effect"].startswith("area ")), "area ?")
        return f"area:{items[0]}:{eff.split()[1]}"
    if cat == "close":
        return f"close:{q['issue']}"
    return f"{cat}:{','.join(items)}"


def numbers_path(calls_dir, gate):
    return Path(calls_dir) / "review" / gate / "numbers.yaml"


def gate_set(calls_dir, gate):
    """The split and proposal questions answered by an earlier applied answers file of the gate and not excluded
    since (split again, rejected), in order of application: [{key, category, items}]."""
    p = Path(calls_dir) / "answers" / gate / "run.json"
    if not p.is_file():
        return []
    entries = json.loads(p.read_text(encoding="utf-8")).get("applied") or []
    out = {k for e in entries for k in e.get("out") or []}
    seen, res = set(), []
    for e in entries:
        for x in e.get("set") or []:
            if x["key"] not in out and x["key"] not in seen:
                seen.add(x["key"])
                res.append(x)
    return res


def answers_state(calls_dir):
    """(answered keys, {key: carried entry}) over every applied answers file of the call-records folder; a carried
    entry: `first_gate`, `q` (its number there), `kind` (`items` or `proposals`), `question` (as first asked)."""
    answered, asked = set(), {}
    root = Path(calls_dir) / "answers"
    for p in sorted(root.glob("*/run.json")) if root.is_dir() else []:
        d = json.loads(p.read_text(encoding="utf-8"))
        for a in d.get("applied") or []:
            answered |= set(a.get("answered") or [])
            for e in a.get("unanswered") or []:
                asked.setdefault(e["key"], e)
    return answered, {k: v for k, v in sorted(asked.items()) if k not in answered}


# ====================================================================== the graph


class Graph:
    """The configured graph files, read through the store, with an index of their items.

    `entries[id]`: (kind, item, holder id or None, file, row id or None); `status(id)` the effective status: the
    item's own, else that of the node or row above it, else the header's (SYRA-19)."""

    def __init__(self, store):
        self.store, self.cfg = store, store.cfg
        self.files = {rel: store.read_graph(rel) for rel in store.graph_files()}
        self._dumped = {rel: dump_yaml(g) if g is not None else None for rel, g in self.files.items()}
        self.reindex()

    def reindex(self):
        self.entries, self.order = {}, []
        self.__dict__.pop("_deps", None)
        for rel, g in self.files.items():
            if g is None:
                continue
            for kind, item, holder in forms.walk_graph(g, forms.graph_schema_name(self.cfg, rel)):
                if not isinstance(item, dict) or "id" not in item:
                    continue
                hid = str(holder["id"]) if isinstance(holder, dict) and "id" in holder else None
                row = str(item["id"]) if kind == forms.ROW else (self.entries[hid][4] if hid in self.entries else None)
                self.entries[str(item["id"])] = (kind, item, hid, rel, row)
                self.order.append(str(item["id"]))

    # ------------------------------------------------------------ lookups
    def item(self, i):
        e = self.entries.get(str(i))
        return e[1] if e else None

    def kind(self, i):
        e = self.entries.get(str(i))
        return e[0] if e else None

    def file_of(self, i):
        e = self.entries.get(str(i))
        return e[3] if e else None

    def row_of(self, i):
        e = self.entries.get(str(i))
        return e[4] if e else None

    def holder(self, i):
        e = self.entries.get(str(i))
        return e[2] if e else None

    def header_status(self, rel):
        g = self.files.get(rel) or {}
        return (g.get("header") or {}).get("status", "draft")

    def inherited(self, i):
        """The status an item takes from above it (holder, else header)."""
        h = self.holder(i)
        return self.status(h) if h else self.header_status(self.file_of(i))

    def status(self, i):
        it = self.item(i)
        if it is None:
            return None
        return it.get("status") or self.inherited(i)

    def set_status(self, i, status):
        """Write a status on an item, only where it differs from what it inherits (SYRA-19, SYRA.R41)."""
        it = self.item(i)
        if status == self.inherited(i):
            it.pop("status", None)
        else:
            it["status"] = status
        self._drop_repeated(i)

    def _drop_repeated(self, i):
        """The items below `i` whose own status now repeats the one they inherit lose it (SYRA-19): a reworded child
        approved under a draft row repeats it once the row is approved."""
        for c, e in self.entries.items():
            if e[2] != str(i):
                continue
            if e[1].get("status") and e[1]["status"] == self.status(i):
                e[1].pop("status")
            self._drop_repeated(c)

    def area_of(self, i):
        """The functional area of an item: the area of its file (rows, their trees, proposals), or its `area` field."""
        it = self.item(i)
        if it is not None and it.get("area"):
            return it["area"]
        g = self.files.get(self.file_of(i)) or {}
        return ((g.get("header") or {}).get("area") or {}).get("id")

    def path(self, i):
        """The nodes from the top of the row's tree down to the node (rows excluded)."""
        out, cur = [], str(i)
        while cur and self.kind(cur) in (forms.CHILD, forms.OLD):
            out.append(self.item(cur))
            cur = self.holder(cur)
        return list(reversed(out))

    def issue_items(self):
        g = self.files.get(self.cfg["graph"]["issues"]) or {}
        return [i for i in g.get("issues") or [] if isinstance(i, dict)]

    def issue_item(self, num):
        return next((i for i in self.issue_items() if i.get("iss") == num), None)

    def rows(self):
        return [i for i in self.order if self.kind(i) == forms.ROW]

    def tree_nodes(self, row_id):
        """The nodes of a row's live tree (not `old_tree`), depth first."""
        row = self.item(row_id)
        return [n for n, _, _ in forms.walk_children(row.get("tree"))]

    def dependants(self, i):
        """SYRA.R140: the items that depend on an item through the tree, `uses` and `concerns`, transitively."""
        if not hasattr(self, "_deps"):
            deps = {}
            for j in self.order:
                kind, it, hid, _, _ = self.entries[j]
                if hid and kind in (forms.CHILD, forms.REWORDED, forms.OLD):
                    deps.setdefault(hid, set()).add(j)
                for k in ("uses", "concerns"):
                    for t in it.get(k) or []:
                        deps.setdefault(str(t), set()).add(j)
            for it in self.issue_items():
                for t in it.get("concerns") or []:
                    deps.setdefault(str(t), set()).add(str(it.get("id")))
            self._deps = deps
        seen, todo = set(), [str(i)]
        while todo:
            for d in self._deps.get(todo.pop(), ()):
                if d not in seen and d != str(i):
                    seen.add(d)
                    todo.append(d)
        return seen

    # ------------------------------------------------------------ writes
    def changed(self):
        return [rel for rel, g in self.files.items() if g is not None and dump_yaml(g) != self._dumped[rel]]

    def save(self):
        """Stage every graph file that changed; returns their paths."""
        out = self.changed()
        for rel in out:
            self.store.write_yaml(rel, self.files[rel])
            self._dumped[rel] = dump_yaml(self.files[rel])
        return out


# ====================================================================== readings and flags


def reading(path):
    """SYRA.R120: the `when` values of the path's nodes in order, then their `text` values in order, joined by one
    space; where a node of the path carries `reworded`, the reworded text of the deepest such node stands for the
    path down to it (it is read as one node holding that text, below which the general rule goes on)."""
    nodes = list(path)
    deepest = max((k for k, n in enumerate(nodes) if n.get("reworded")), default=None)
    if deepest is not None:
        rest = nodes[deepest + 1:]
        whens = [n["when"] for n in rest if n.get("when")]
        texts = [nodes[deepest]["reworded"]] + [n["text"] for n in rest if n.get("text")]
    else:
        whens = [n["when"] for n in nodes if n.get("when")]
        texts = [n["text"] for n in nodes if n.get("text")]
    return " ".join(collapse(x) for x in whens + texts if collapse(x))


def subject_flag(text, names):
    """SYRA.R122: the flag of a `reworded` text whose subject, the words before its first "shall", does not open with
    a name of `system_names`; None when it does. A leading condition clause ("When …,", "While …,", "If …,",
    "Where …,"), up to its comma, is not read as the subject; the names compared case aside."""
    subject = re.split(r"\bshall\b", str(text), maxsplit=1)[0].strip()
    m = re.match(r"(?i)(?:when|while|if|where)\b[^,]*,\s*", subject)
    if m:
        subject = subject[m.end():]
    if any(subject.lower().startswith(str(n).lower()) for n in names or []):  # "the DUT" after a clause
        return None
    return f"subject \"{subject}\" does not open with a name of `system_names` (SYRA.R122)"


# ====================================================================== sources and passages


class Passages:
    def __init__(self, store):
        d = store.read_yaml(PASSAGES) or {}
        self.records = [p for p in d.get("passages") or [] if isinstance(p, dict)]
        self.by_section = {}
        for p in self.records:
            self.by_section.setdefault(str(p.get("section")), []).append(p)

    def of_anchor(self, a):
        """The passages of an anchor: those of its section whose text holds its quote, whitespace collapsed."""
        exact = collapse(a.get("exact", ""))
        return [p for p in self.by_section.get(str(a.get("section")), []) if exact and exact in collapse(p.get("text", ""))]

    def n_of(self, a):
        ps = self.of_anchor(a)
        return min((int(p.get("n") or 0) for p in ps), default=10 ** 9)

    def sections(self):
        return sorted(self.by_section, key=sort_key)


def quote_line(a):
    return f"§{a.get('section')} \"{collapse(a.get('exact', ''))}\""


# ====================================================================== checks


def run_checks(store, graph=None):
    """The graph checks of the registry (SYRA.R32), run through the runner with the issues book (holding, SYRA.R217).
    Returns (names run, findings)."""
    from syr import checks
    checks.load_checks()
    ctx = checks.Context(store, issues.IssueBook(store))
    return checks.run("graph", ctx)


# ====================================================================== the page


class Page:
    """Build the review page and its questions of one gate from the graph files, the record and the answers state."""

    def __init__(self, store, record, sample=None):
        self.store, self.cfg, self.rec = store, store.cfg, record
        self.gate = record["gate"]
        self.kind, self.unit = gate_kind(self.gate)
        self.g = Graph(store)
        self.book = issues.IssueBook(store)
        self.passages = Passages(store)
        self.tree = store.read_yaml(self.cfg["tree"]) or {}
        self.areas = store.read_yaml(self.cfg["areas"]) or {}
        self.section_map = {str(k): v for k, v in (self.areas.get("sections") or {}).items()}
        self.answered, self.carried = answers_state(self.cfg.calls_dir)
        self.names, self.findings = run_checks(store, self.g)
        self.sample = sample
        self.numbers = {str(k): str(v) for k, v in (load_yaml(numbers_path(self.cfg.calls_dir, self.gate))
                                                     if numbers_path(self.cfg.calls_dir, self.gate).is_file() else {}).items()}
        self.questions = []  # question dicts in page order, Q0 last
        self.L = []

    # ------------------------------------------------------------ helpers
    def first_cited(self, row):
        """The first section a row cites that the section map holds, the trailing letter dropped where only the number
        without it is a section of the map (SYRA.R205); None when it cites no section of the map."""
        rxs = [re.compile(p) for p in self.cfg["cite_patterns"]]
        for s in issues.cites(str(row.get("source_cell") or ""), rxs):
            if s in self.section_map:
                return s
            t = re.sub(r"[a-z]+$", "", s)
            if t != s and t in self.section_map:
                return t
        return None

    def split_rows(self):
        """SYRA.R210 item 3: the packet's rows whose first cited section is the unit's, then the rows citing no section
        of the map that the record names, each with a tree, not yet asked at an applied gate."""
        out = []
        for r in self.rec.get("packet_rows") or []:
            row = self.g.item(r)
            if row is not None and self.first_cited(row) == self.unit and r not in out:
                out.append(r)
        out += [r for r in self.rec.get("first_rows") or [] if r not in out and self.g.item(r) is not None]
        return [r for r in out if self.g.item(r).get("tree") and not self.asked(split_key(self.g, r))]

    def asked(self, key):
        return key in self.answered or key in self.carried

    def unit_items(self):
        """The unit's items: the packet's rows with their trees and reworded children, the items the unit's findings
        concern, and the unit's proposals."""
        ids = []
        for r in (self.rec.get("packet_rows") or []) + (self.rec.get("first_rows") or []):
            if self.g.item(r) is None:
                continue
            ids.append(r)
            ids += [str(n["id"]) for n in self.g.tree_nodes(r)]
            ids += [str(c["id"]) for c in self.g.item(r).get("reworded_children") or []]
            ids += [str(c["id"]) for n in self.g.tree_nodes(r) for c in n.get("reworded_children") or []]
        for f in self.rec.get("findings") or []:
            it = self.g.issue_item(f["issue"])
            ids += [str(c) for c in (it or {}).get("concerns") or []]
        if self.kind == PROPOSALS:
            ids += [i for i in self.g.order if self.g.kind(i) == forms.PROPOSAL and str(self.g.item(i).get("unit")) == self.unit]
        seen = []
        for i in ids:
            if i not in seen and self.g.item(i) is not None:
                seen.append(i)
        return seen

    def info_on(self, ids):
        ids = {str(i) for i in ids}
        return [f for f in self.findings if f.info and f.check == "graph.number" and ({f.item, *f.items} & ids)]

    def add_q(self, q):
        """A question of the page, numbered as the gate numbered it before, else with the next number free."""
        q = {k: v for k, v in q.items() if v not in (None, [], "")}
        key = question_key(q, self.g)
        if key not in self.numbers:
            used = [int(v[1:]) for v in self.numbers.values()]
            self.numbers[key] = f"Q{max(used, default=0) + 1}"
        q["id"] = self.numbers[key]
        self.questions.append(q)
        return q

    def options_lines(self, q):
        L = [f"- `{o['letter']}`: {o['text']} (effect `{o['effect']}`)" for o in q["options"]]
        rec = next((o for o in q["options"] if o["letter"] == q.get("recommendation")), None)
        if rec:
            L.append(f"- Recommendation: `{rec['letter']}`, written by the {q.get('source', 'script')}: {q.get('reason', '')}")
        return L

    # ------------------------------------------------------------ build
    def build(self):
        k, unit = self.kind, self.unit
        self.L = [f"# Review page: {self.gate}", "", f"Gate `{self.gate}`: {'items' if k == ITEMS else 'proposals'} of unit {unit}. "
                  "Answer each question as `Q<k><option>` or `Q<k>: <ruling>`, one or more per line, in "
                  f"`syr/answers/{self.gate}.md`; a question left unanswered stays open.", ""]
        self.part_checks()
        self.part_counts()
        if k == ITEMS:
            self.part_splits()
        self.part_questions()
        self.part_wrong()
        self.part_sample()
        self.part_items()
        if k == ITEMS:
            self.part_answered()
            self.part_area_close()
        self.part_q0()
        self.L += ["## Review time", "", "time: ___ minutes", ""]
        return "\n".join(self.L), {"questions": [self.q_out(q) for q in self.questions]}

    @staticmethod
    def q_out(q):
        order = ("id", "category", "doubt", "items", "options", "recommendation", "reason", "source", "issue")
        return {k: q[k] for k in order if k in q}

    def part_checks(self):
        ids = set(self.unit_items())
        secs = {self.unit}
        L = ["## 1. What a check holds", ""]
        rel = [f for f in self.findings if not f.info and (
            {f.item, *f.items} & ids or f.section in secs or (f.item is None and not f.items and f.section is None
                                                               and f.passage is None and f.area is None))]
        rel.sort(key=lambda f: (bool(f.held_by), f.check, f.detail))
        L += [f"- {f.line()}" for f in rel] or ["- No failure and no held item."]
        missing = [n for n in SPLIT_CHECKS if n not in self.names]
        if missing:
            L.append(f"- INFO checks not registered, not run: {', '.join(missing)}")
        self.L += L + [""]

    def part_counts(self):
        counts = {}
        for i in self.unit_items():
            kind = self.g.kind(i)
            if kind in (forms.ROW, forms.CHILD, forms.REWORDED, forms.PROPOSAL):
                key = (kind, self.g.item(i).get("type") or "(no type)")
                counts[key] = counts.get(key, 0) + 1
        self.L += ["## 2. Counts of items by basis and type", "", "| Basis | Type | Items |", "|---|---|---|"]
        self.L += [f"| {b} | {t} | {n} |" for (b, t), n in sorted(counts.items())] or ["| — | — | 0 |"]
        self.L.append("")

    def split_question(self, r, carried_from=None):
        row = self.g.item(r)
        flagged, reasons = [], []
        nodes = self.g.tree_nodes(r)
        for n in nodes:
            if n.get("reworded"):
                f = subject_flag(n["reworded"], self.cfg.get("system_names"))
                if f:
                    flagged.append(f"`{n['id']}`: {f}")
                for x in self.info_on([n["id"]]):
                    flagged.append(f"`{n['id']}`: INFO graph.number: {x.detail}")
                reasons.append(f"`{n['id']}` reworded: {n.get('reason', '')}")
        ids = {r, *(str(n["id"]) for n in nodes)}
        res = []
        for c in SPLIT_CHECKS:
            if c not in self.names:
                res.append(f"{c} not run")
                continue
            fs = [f for f in self.findings if f.check == c and not f.info and ({f.item, *f.items} & ids)]
            res.append(f"{c} " + ("passes" if not fs else "; ".join(f.line() for f in fs)))
        if flagged:
            rec, reason = "c", "Flagged: " + "; ".join(flagged)
        else:
            rec, reason = "a", "Checks of the row: " + "; ".join(res) + "." + (" " + " ".join(reasons) if reasons else "")
        return {"category": "split", "doubt": f"Split of row {row.get('sid')} ({r})", "items": [r],
                "options": [{"letter": a, "text": t, "effect": e} for a, t, e in SPLIT_OPTIONS],
                "recommendation": rec, "reason": reason, "source": "script"}

    def render_split(self, q, r):
        row = self.g.item(r)
        L = [f"### {q['id']}: split of {row.get('sid')} (`{r}`)", "", f"Row: \"{collapse(row.get('text', ''))}\"", "",
             "Children, each by its reading:", ""]
        for n in self.g.tree_nodes(r):
            line = f"- `{n['id']}` {reading(self.g.path(n['id']))}"
            if n.get("reworded"):
                line += f" — reworded, reason: {n.get('reason', '')}"
                f = subject_flag(n["reworded"], self.cfg.get("system_names"))
                if f:
                    line += f" — doubt: {f}"
            for x in self.info_on([n["id"]]):
                line += f" — {x.line()}"
            L.append(line)
        for no in row.get("no_obligation") or []:
            L.append(f"- no obligation: \"{no.get('exact')}\" ({no.get('why')})")
        return L + [""] + self.options_lines(q) + [""]

    def part_splits(self):
        self.L += ["## 3. Splits not yet answered", ""]
        rows = self.split_rows()
        for r in rows:
            q = self.add_q(self.split_question(r))
            self.L += self.render_split(q, r)
        if not rows:
            self.L += ["No split to answer.", ""]

    def finding_question(self, f):
        it = self.g.issue_item(f["issue"]) or {}
        opts, letters = [], {}
        for k, o in enumerate(f.get("options") or []):
            letter = chr(ord("a") + k)
            letters[str(o.get("key", letter))] = letter
            opts.append({"letter": letter, "text": o["text"], "effect": o["effect"]})
        return {"category": "finding", "doubt": f.get("question") or self.issue_question(f["issue"]),
                "items": [str(c) for c in it.get("concerns") or []], "options": opts,
                "recommendation": letters.get(str(f.get("recommendation"))), "reason": f.get("reason"),
                "source": "call", "issue": f["issue"]}

    def issue_question(self, num):
        r = self.book.new_file.get(num) or next((r for _, r in self.book.rows() if r["id"] == num), None)
        return (r or {}).get("question") or num

    def proposal_question(self, p):
        return {"category": "proposal", "doubt": f"Proposal {p['id']}", "items": [p["id"]],
                "options": [{"letter": a, "text": t, "effect": e} for a, t, e in PROPOSAL_OPTIONS],
                "recommendation": "a", "reason": p.get("reason") or "", "source": "call"}

    def quotes_of(self, q):
        if q["category"] == "finding":
            return list((self.g.issue_item(q["issue"]) or {}).get("source") or [])
        if q["category"] == "proposal":
            return list((self.g.item(q["items"][0]) or {}).get("source") or [])
        return []

    def rank_key(self, q):
        """SYRA.R140: more dependants first; ties in the source order of the first quote."""
        deps = set()
        for i in q.get("items") or []:
            deps |= self.g.dependants(i)
        deps -= set(q.get("items") or [])
        own = self.g.issue_item(q["issue"]) if q.get("issue") else None
        if own:
            deps.discard(str(own.get("id")))
        quotes = self.quotes_of(q)
        n = self.passages.n_of(quotes[0]) if quotes else 10 ** 9
        return (-len(deps), n), len(deps)

    def render_q(self, q, carried=None):
        first = (q.get("items") or ["?"])[0]
        title = {"finding": f"finding {q.get('issue')}", "proposal": f"proposal `{first}`",
                 "split": f"split of `{first}`", "area": f"area of `{first}`",
                 "close": f"close {q.get('issue')}"}.get(q["category"], q["category"])
        L = [f"### {q['id']}: {title}", ""]
        if carried:
            L += [f"Carried: first gate `{carried['first_gate']}` ({carried['q']}), unanswered there.", ""]
        if q["category"] == "split" and self.g.item(q["items"][0]) is not None:
            return L[:-1] + self.render_split(q, q["items"][0])[1:]
        L += [q.get("doubt", ""), ""]
        if q["category"] == "proposal":
            p = self.g.item(q["items"][0]) or {}
            L += [f"Proposed text: \"{collapse(p.get('text', ''))}\"", ""]
        it = self.g.issue_item(q["issue"]) if q.get("issue") else None
        if it and it.get("reworded"):
            L += [f"Reworded text proposed: \"{collapse(it['reworded'])}\"", ""]
        if q.get("items"):
            L += ["Concerns: " + ", ".join(f"`{i}`" for i in q["items"]), ""]
        quotes = self.quotes_of(q)
        if quotes:
            L += ["Quotes:", ""] + [f"- {quote_line(a)}" for a in quotes] + [""]
        infos = self.info_on(list(q.get("items") or []) + ([it["id"]] if it else []))
        if infos:
            L += ["Beside it:", ""] + [f"- {x.line()}" for x in sorted(infos, key=lambda x: x.detail)] + [""]
        return L + self.options_lines(q) + [""]

    def part_questions(self):
        self.L += [f"## 4. {'Findings' if self.kind == ITEMS else 'Proposals'}", ""]
        qs = []
        if self.kind == ITEMS:
            for f in self.rec.get("findings") or []:
                if not self.asked(f"finding:{f['issue']}"):
                    qs.append(self.finding_question(f))
        else:
            for p in self.rec.get("proposals") or []:
                if self.g.item(p["id"]) is not None and not self.asked(f"proposal:{p['id']}"):
                    qs.append(self.proposal_question(p))
        ranked = sorted(enumerate(qs), key=lambda kq: (self.rank_key(kq[1])[0], kq[0]))
        for _, q in ranked:
            deps = self.rank_key(q)[1]
            q = self.add_q(q)
            L = self.render_q(q)
            L.insert(2, f"Items that depend on it: {deps}.")
            L.insert(3, "")
            self.L += L
        if not qs:
            self.L += ["None.", ""]
        carried = [e for e in self.carried.values() if e.get("kind") == self.kind]
        carried.sort(key=lambda e: (sort_key(gate_kind(e["first_gate"])[1]), e["first_gate"], int(e["q"][1:])))
        self.L += ["### Questions still unanswered", ""]
        for e in carried:
            q = self.add_q(dict(e["question"]))
            self.L += self.render_q(q, carried=e)
        if not carried:
            self.L += ["None.", ""]

    def part_wrong(self):
        """SYRA.R142: by category."""
        tree_ids = {str(i.get("id")) for i in self.tree.get("items") or []
                    if i.get("status") in (None, "approved")}
        tree_names = [str(i.get("name")) for i in self.tree.get("items") or []
                      if i.get("status") in (None, "approved") and i.get("name")]
        elements, notes = [], []
        for i in self.unit_items():
            it = self.g.item(i)
            if it.get("element") and str(it["element"]) not in tree_ids:
                elements.append(f"`{i}`: element `{it['element']}` is no approved item of the product tree")
            if it.get("note") and not any(n.lower() in it["note"].lower() for n in tree_names):
                notes.append(f"`{i}`: note \"{collapse(it['note'])}\" names no item of the product tree")
        quoting = []  # (question id, [passage ids])
        for q in self.questions:
            if q["category"] in ("finding", "proposal"):
                ps = []
                for a in self.quotes_of(q):
                    for p in self.passages.of_anchor(a):
                        if p["id"] not in ps:
                            ps.append(p["id"])
                quoting.append((q["id"], ps))
        by_passage = {}
        for qid, ps in quoting:
            for p in ps:
                by_passage.setdefault(p, []).append(qid)
        split = [f"passage `{p}`: quoted by {', '.join(qs)}" for p, qs in sorted(by_passage.items()) if len(qs) > 1]
        merged = [f"{qid}: quotes passages {', '.join(f'`{p}`' for p in ps)}" for qid, ps in quoting if len(ps) > 1]
        self.L += ["## 5. What could have gone wrong", ""]
        for title, lines in (("Elements and subjects the product tree does not hold", elements + notes),
                             ("Passages quoted by more than one finding or proposal (split)", split),
                             ("Findings and proposals that quote more than one passage (merged)", merged)):
            self.L += [f"### {title}", ""] + ([f"- {x}" for x in lines] or ["- None."]) + [""]

    def part_sample(self):
        if not self.sample:
            return
        s = self.sample
        self.L += ["## 6. Sampled section", "",
                   f"Section {s['section']}, drawn from the sections of chapter {s['chapter']} that hold a passage, "
                   f"with seed {s['seed']} (SYRA.R38).", "", "Passages:", ""]
        self.L += [f"- `{p['id']}` {collapse(p.get('text', ''))}" for p in self.passages.by_section.get(s["section"], [])]
        self.L += ["", "Items with a quote in it:", ""]
        items = []
        for i in self.g.order:
            it = self.g.item(i)
            for a in it.get("source") or []:
                if str(a.get("section")) == s["section"]:
                    items.append(f"- `{i}` ({self.g.kind(i)}): {quote_line(a)}")
                    break
        self.L += (items or ["- None."]) + ["", "misses: ___ (then one line `- <text>` per miss)", ""]

    def part_items(self):
        self.L += ["## 7. Items by functional area", ""]
        groups = {}
        for i in self.unit_items():
            groups.setdefault(self.g.area_of(i) or "none", []).append(i)
        names = {a["id"]: a.get("name", a["id"]) for a in self.areas.get("areas") or []}
        for area in sorted(groups):
            self.L += [f"### {area}: {names.get(area, 'none' if area == 'none' else area)}", ""]
            for i in groups[area]:
                it = self.g.item(i)
                src = (it.get("source") or [{}])[0]
                what = reading(self.g.path(i)) if self.g.kind(i) == forms.CHILD else collapse(it.get("text", ""))
                self.L.append(f"- `{i}` {self.g.kind(i)}, {self.g.status(i)}: {what}"
                              + (f" — {quote_line(src)}" if src.get("exact") else ""))
            self.L.append("")
        if not groups:
            self.L += ["None.", ""]

    def part_answered(self):
        self.L += ["## Answered before", ""]
        rows = []
        for a in self.rec.get("answered") or []:
            r = self.book.new_file.get(a["issue"]) or next((r for _, r in self.book.rows() if r["id"] == a["issue"]), None) or {}
            rows += [f"### {a['issue']}: {r.get('question', '')}", "",
                     f"A finding of this unit ({a.get('mark', '')}) equals this answered issue (SYRA.R129); no question is asked.",
                     ""] + [f"- {quote_line(x)}" for x in a.get("quotes") or []] + [
                     "", f"Recommendation, the earlier answer: {r.get('answer', '')}", ""]
        self.L += rows or ["None.", ""]

    def part_area_close(self):
        self.L += ["## Questions on areas and earlier issues", ""]
        n = 0
        for a in self.rec.get("areas") or []:
            row = self.g.item(a["row"])
            if row is None or self.asked(f"area:{a['row']}:{a['area']}"):
                continue
            q = self.add_q({"category": "area", "doubt": f"The reconcile call of unit {self.unit} gives row "
                            f"{row.get('sid')} the area {a['area']}; the row is in area {self.g.area_of(a['row'])}.",
                            "items": [a["row"]],
                            "options": [{"letter": "a", "text": f"Move the row to area {a['area']}", "effect": f"area {a['area']}"},
                                        {"letter": "b", "text": "Keep the row's area", "effect": "keep"}],
                            "recommendation": "b", "reason": "The unit of the first cited section sets the area (SYRA.R131).",
                            "source": "script"})
            self.L += self.render_q(q)
            n += 1
        for c in self.rec.get("closes") or []:
            if self.asked(f"close:{c['issue']}"):
                continue
            it = self.g.issue_item(c["issue"]) or {}
            q = self.add_q({"category": "close", "doubt": self.issue_question(c["issue"]),
                            "items": [str(x) for x in it.get("concerns") or []],
                            "options": [{"letter": "a", "text": f"Closed: {c.get('reason', '')}", "effect": "close"},
                                        {"letter": "b", "text": "Kept open", "effect": "open"}],
                            "recommendation": "a", "reason": c.get("reason") or "", "source": "call", "issue": c["issue"]})
            self.L += self.render_q(q)
            n += 1
        if not n:
            self.L += ["None.", ""]

    def earlier_set(self):
        """The items of the gate's set answered by an earlier answers file of the gate and still `draft` (a split only
        while its tree is the one answered)."""
        out = []
        for x in gate_set(self.cfg.calls_dir, self.gate):
            for i in x.get("items") or []:
                if self.g.item(i) is None or self.g.status(i) != "draft":
                    continue
                if x["category"] == "split" and split_key(self.g, i) != x["key"]:
                    continue
                out.append(i)
        return out

    def part_q0(self):
        items = [i for q in self.questions if q["category"] in ("split", "proposal") for i in q["items"]]
        items += [i for i in self.earlier_set() if i not in items]
        q = {"category": "approval", "doubt": "Approve the gate's set of items: "
             + ("every draft row whose split this gate showed, with its tree" if self.kind == ITEMS
                else "every draft proposal whose question this gate showed")
             + ", answered on this page or by an earlier answers file of the gate"
             + "; those rejected, split again or left unanswered excepted (SYRA.R208).",
             "items": items,
             "options": [dict(o) for o in Q0_OPTIONS], "recommendation": "y",
             "reason": "The gate's set as the answers above leave it.", "source": "script"}
        q = {k: v for k, v in q.items() if v not in (None, [], "")}
        q["id"] = "Q0"
        self.questions.append(q)
        self.L += ["## Approval of the gate", "", f"### Q0: {q['doubt']}", ""] + self.options_lines(q) + [""]


# ====================================================================== entry points


def draw_sample(store, chapter, seed):
    """SYRA.R38: a section drawn uniformly, with the seed, from the chapter's sections that hold a passage."""
    secs = [s for s in Passages(store).sections() if s == str(chapter) or s.startswith(f"{chapter}.")]
    if not secs:
        return None
    return {"chapter": str(chapter), "section": random.Random(f"syr-sample-{seed}").choice(secs), "seed": seed}


def write_gate(store, record, run=None):
    """Stage the review page of a gate, its questions and the views; keep the record of the gate (module docstring).
    Returns (page path, questions)."""
    record = dict(record)
    gate_kind(record["gate"])
    if record.get("chapter") is not None and not record.get("sample"):
        seed = run.seed if run is not None else store.cfg.get("seed", 0)
        record["sample"] = draw_sample(store, record["chapter"], seed)
        if run is not None:
            run.data["sample"] = record["sample"]
            run.save()
    write(record_path(store.cfg.calls_dir, record["gate"]), dump_yaml(record))
    return render(store, record)


def render(store, record):
    page = Page(store, record, sample=record.get("sample"))
    text, questions = page.build()
    gate = record["gate"]
    write(numbers_path(store.cfg.calls_dir, gate), dump_yaml(dict(sorted(page.numbers.items()))))
    store.write_text(f"syr/review/{gate}.md", text)
    store.write_yaml(f"syr/review/{gate}.yaml", questions)
    write_views(store, page.g, page.findings)
    return f"syr/review/{gate}.md", questions


def run_review(ctx):
    """`syr review <gate>`: the views and the review page of the gate written again from the graph files and the
    record of the gate, in one driver event (SYRA.R213)."""
    gate = ctx.args.gate
    gate_kind(gate)
    record = read_record(ctx.cfg.calls_dir, gate)
    if record is None:
        raise Refused(f"syr review {gate}: no record of the gate in {record_path(ctx.cfg.calls_dir, gate)}; "
                      "the gate's page is first written by `syr reconcile` or `syr propose`")
    from syr.runstate import folder_name
    run = ctx.run(folder_name("review", gate))
    with ctx.event(run, f"review {gate}"):
        render(ctx.store, record)
    run.summary.add("Pages", f"syr/review/{gate}.md, syr/review/{gate}.yaml, {VIEWS}")
    return OK


# ====================================================================== views (SYRA.R137)


def write_views(store, g=None, findings=None):
    """Stage `views.md`, generated from every graph file: the open issues first with the items they concern, the held
    items and the assumptions; then the items by functional area, by type and by derivation (each stated requirement
    with its tree and its reworded children, each child by its reading); then the parameters, the proposals and the
    `ext-ref` documents with their items."""
    g = g or Graph(store)
    if findings is None:
        _, findings = run_checks(store, g)
    book = issues.IssueBook(store)

    def label(i):
        it = g.item(i)
        if it is None:
            return f"`{i}` (no item of the graph files)"
        k = g.kind(i)
        text = reading(g.path(i)) if k == forms.CHILD else collapse(it.get("text") or it.get("name") or "")
        sid = f" {it['sid']}" if it.get("sid") else ""
        return f"`{i}`{sid} ({k}, {g.status(i)}): {text}"

    L = ["# Views of the requirement graph", "", "Generated from every graph file by `syr`; never edited.", ""]
    L += ["## Open issues", ""]
    opened = [it for it in g.issue_items() if book.is_open(it.get("iss"))]
    opened.sort(key=lambda it: (book.value(it.get("iss")) or 0, str(it.get("id"))))
    for it in opened:
        r = book.new_file.get(it["iss"]) or next((r for _, r in book.rows() if r["id"] == it["iss"]), None) or {}
        L += [f"### {it['iss']} ({it.get('mark')}, {it.get('subtype')}): {r.get('question', '')}", ""]
        L += [f"- {label(str(c))}" for c in it.get("concerns") or []] or ["- (no item)"]
        L.append("")
    if not opened:
        L += ["None.", ""]
    L += ["## Held items", ""]
    held = sorted({(f.item or "", f.check, f.held_by) for f in findings if f.held_by and f.item})
    L += [f"- {label(i)} — {c} held by {h}" for i, c, h in held] or ["None."]
    L += ["", "## Assumptions", ""]
    ass = [it for it in g.issue_items() if it.get("subtype") == "assumption"]
    L += [f"- {it.get('iss')}: concerns " + ", ".join(f"`{c}`" for c in it.get("concerns") or []) for it in ass] or ["None."]
    L += ["", "## Items by functional area", ""]
    by_area = {}
    for i in g.order:
        if g.kind(i) in (forms.ROW, forms.PROPOSAL):
            by_area.setdefault(g.area_of(i) or "none", []).append(i)
    for area in sorted(by_area):
        L += [f"### {area}", ""] + [f"- {label(i)}" for i in by_area[area]] + [""]
    L += ["## Items by type", ""]
    by_type = {}
    for i in g.order:
        if g.kind(i) in (forms.ROW, forms.CHILD, forms.REWORDED, forms.PROPOSAL):
            by_type.setdefault(g.item(i).get("type") or "(no type)", []).append(i)
    for t in sorted(by_type):
        L += [f"### {t}", ""] + [f"- {label(i)}" for i in by_type[t]] + [""]
    L += ["## Items by derivation", ""]
    for r in g.rows():
        row = g.item(r)
        L.append(f"- {label(r)}")
        for rc in row.get("reworded_children") or []:
            L.append(f"  - reworded child {label(str(rc['id']))}")
        for n, path, _ in forms.walk_children(row.get("tree")):
            pad = "  " * len(path)
            L.append(f"{pad}- {label(str(n['id']))}")
            for rc in n.get("reworded_children") or []:
                L.append(f"{pad}  - reworded child {label(str(rc['id']))}")
    L += ["", "## Parameters", ""]
    params = [i for i in g.order if g.kind(i) == forms.PARAMETER]
    for i in params:
        p = g.item(i)
        L.append(f"- `{i}` {p.get('name')}: {p.get('value')} {p.get('unit') or ''}".rstrip())
    L += ([] if params else ["None."]) + ["", "## Proposals", ""]
    props = [i for i in g.order if g.kind(i) == forms.PROPOSAL]
    L += [f"- {label(i)} (unit {g.item(i).get('unit')})" for i in props] or ["None."]
    L += ["", "## External documents", ""]
    docs = {}
    for i in g.order:
        for ref in g.item(i).get("ext-ref") or []:
            name = ref.get("doc") + (f" §{ref['section']}" if ref.get("section") else "")
            docs.setdefault(ref.get("doc"), []).append(f"`{i}` ({name})")
    for d in sorted(docs):
        L.append(f"- {d}: " + ", ".join(docs[d]))
    if not docs:
        L.append("None.")
    L.append("")
    store.write_text(VIEWS, "\n".join(L))
    return VIEWS
