"""Answers of a gate (specification §3.5): `syr answers <gate>` reads the answers file `syr/answers/<gate>.md`
verbatim and applies every effect by script (SYRA.R179, SYRA.R180, SYRA.R149, SYRA.R69, SYRA.R150, SYRA.R185,
SYRA.R145, SYRA.R41, SYRA.R44, SYRA.R65, SYRA.R208, SYRA.R46, SYRA.R209, SYRA.R148, SYRA.R147, SYRA.R68).

The answers file, read line by line (`parse`):
- a line of answer tokens: `Q<k><option>` (such as `Q2b`, `Q0y`), one or more, separated by spaces or commas;
- `Q<k>: <text>`: a ruling in the architect's words, the rest of the line;
- `time: <minutes>`: the review time, a whole number;
- `misses: <n>`, then one line `- <text>` per miss named at the sampled section (method §6 item 6);
- blank lines, Markdown headings (`#`) and HTML comments are skipped.
Any other line is refused with the whole file, as an unknown token: a line the script cannot read is not taken as
silence (a reading of SYRA.R180; GOV.R4).

The questions are those of `syr/review/<gate>.yaml` (SYRA.R139). The answers are applied to the staged copies of the
store and written only when every answer is applied, in one driver event with the answers file in its commit
(SYRA.R150, SYRA.R213). The run folder `answers/<gate>` records in `run.json`, under `applied`, per answers file
applied in full: its SHA-256, the review time, the misses, the keys of the questions answered and the questions
left unanswered with their first gate (read by `review.answers_state` to carry them, SYRA.R209, SYRA.R210).

`syr answers functional-area-gate --build <k>` (SYRA.R187) is iteration 0's: handed to `syr.areas:run_gate_answers`
when that is built.
"""
import importlib
import re

from syr import forms, issues
from syr.common import OK, Refused, collapse, sha256_bytes
from syr.ids import new_ids
from syr.review import (ITEMS, PROPOSALS, Graph, answers_state, gate_kind, gate_set, question_key, read_record,
                        split_key, write_views)
from syr.runstate import folder_name
from syr.store import today

RULINGS = "syr/rulings.yaml"
FAG = "functional-area-gate"
TOKEN = re.compile(r"Q(\d+)([a-z]+)")


# ====================================================================== reading the file (SYRA.R179, SYRA.R180)


class Answers:
    def __init__(self):
        self.choices, self.rulings, self.order = {}, {}, []
        self.time, self.misses, self.misses_count = None, [], None


def parse(text, questions, has_sample):
    """Read an answers file against the gate's questions; refuse the whole file (`Refused`) as SYRA.R180 states."""
    qs = {q["id"]: q for q in questions}
    a, errs, counted = Answers(), [], {}
    lines = text.splitlines()
    k = 0

    def answer(qid, what, line_no):
        counted[qid] = counted.get(qid, 0) + 1
        if counted[qid] == 2:
            errs.append(f"line {line_no}: {qid} gets two answers")
        if qid not in a.order:
            a.order.append(qid)

    while k < len(lines):
        no, s = k + 1, lines[k].strip()
        k += 1
        if not s or s.startswith("#") or (s.startswith("<!--") and s.endswith("-->")):
            continue
        m = re.fullmatch(r"time:\s*(.*)", s)
        if m:
            if a.time is not None:
                errs.append(f"line {no}: a second review time")
            elif not re.fullmatch(r"\d+", m.group(1).strip()):
                errs.append(f"line {no}: the review time `{m.group(1).strip()}` is not a whole number")
            else:
                a.time = int(m.group(1).strip())
            continue
        m = re.fullmatch(r"misses:\s*(.*)", s)
        if m:
            listed = []
            while k < len(lines) and lines[k].strip().startswith("- "):
                listed.append(lines[k].strip()[2:].strip())
                k += 1
            if not has_sample:
                errs.append(f"line {no}: a line `misses` at a gate whose page holds no sampled section")
            elif a.misses_count is not None:
                errs.append(f"line {no}: a second line `misses`")
            elif not re.fullmatch(r"\d+", m.group(1).strip()):
                errs.append(f"line {no}: the count of misses `{m.group(1).strip()}` is not a whole number")
            elif int(m.group(1).strip()) != len(listed):
                errs.append(f"line {no}: the count of misses {m.group(1).strip()} differs from the {len(listed)} misses listed")
            else:
                a.misses_count, a.misses = int(m.group(1).strip()), listed
            continue
        m = re.fullmatch(r"Q(\d+):\s*(.*)", s)
        if m:
            qid = f"Q{int(m.group(1))}"
            if qid not in qs:
                errs.append(f"line {no}: {qid} names no question of the gate")
            elif not m.group(2).strip():
                errs.append(f"line {no}: the ruling of {qid} is empty")
            else:
                a.rulings[qid] = m.group(2).strip()
                answer(qid, "ruling", no)
            continue
        for w in [w for w in re.split(r"[\s,;]+", s) if w]:
            t = TOKEN.fullmatch(w)
            if not t:
                errs.append(f"line {no}: `{w}` is no answer token (`Q<k><option>`, `Q<k>: <ruling>`, `time:`, `misses:`)")
                continue
            qid, letter = f"Q{int(t.group(1))}", t.group(2)
            if qid not in qs:
                errs.append(f"line {no}: {w} names no question of the gate")
            elif letter not in [o["letter"] for o in qs[qid]["options"]]:
                errs.append(f"line {no}: {w} names no option of {qid}")
            else:
                a.choices.setdefault(qid, letter)
                answer(qid, "choice", no)
    if errs:
        raise Refused("answers file refused, nothing written (SYRA.R180): " + "; ".join(errs), errs)
    return a


# ====================================================================== applying (SYRA.R69 and after)


class Apply:
    """The application of one answers file to the staged copies of the files it changes."""

    def __init__(self, store, gate, questions, answers, run, sha):
        self.store, self.cfg, self.gate = store, store.cfg, gate
        self.kind, self.unit = gate_kind(gate)
        self.questions, self.a, self.run, self.sha = questions, answers, run, sha
        self.g = Graph(store)
        self.book = issues.IssueBook(store)
        self.ids = None
        self.rulings = store.read_yaml(RULINGS) or {"rulings": []}
        self.rulings.setdefault("rulings", [])
        self.rulings_changed = False
        self.excluded = set()   # items of the gate's set that Q0 leaves out (resplit, rejected)
        self.notes = {"Applied": [], "Not applied": [], "Rulings recorded, not applied to items": [], "Split again": [],
                      "Left unanswered": []}

    # ------------------------------------------------------------ helpers
    def new_id(self, key):
        if self.ids is None:
            self.ids = new_ids(self.store, self.run.dir, self.run.seed)
        return self.ids.get(f"{self.sha[:12]}/{key}")

    def concerns_of(self, num):
        it = self.g.issue_item(num) if num else None
        return {str(c) for c in (it or {}).get("concerns") or []}

    def may_change(self, q, targets, what):
        """SYRA.R65 and SYRA.R44: True when the answer may change every target; else reported as not applied."""
        for t in targets:
            st = self.g.status(t)
            if st == "baselined":
                self.notes["Not applied"].append(f"{q['id']} {what}: `{t}` is baselined; the change needs a change "
                                                 "request (method §4.5, SYRA.R65)")
                return False
        concerned = self.concerns_of(q.get("issue"))
        for t in targets:
            if self.g.status(t) == "approved" and not (q.get("issue") and self._under(t, concerned)):
                self.notes["Not applied"].append(f"{q['id']} {what}: `{t}` is approved and the question is no issue that "
                                                 "concerns it (SYRA.R44)")
                return False
        return True

    def _under(self, t, concerned):
        cur = str(t)
        while cur:
            if cur in concerned:
                return True
            cur = self.g.holder(cur)
        return False

    def issue_row_question(self, num):
        r = self.book.new_file.get(num) or next((r for _, r in self.book.rows() if r["id"] == num), None)
        return (r or {}).get("question") or ""

    def close_issue(self, num, answer):
        """SYRA.R46: the row in the file new issues go to, `closed`, the answer verbatim."""
        self.book.close(num, answer, self.issue_row_question(num))

    def add_to_row(self, num, text):
        """Effect `open`: the issue left open, the option's text added to its row (its answer cell)."""
        b = self.book
        if not b.new_file.get(num):
            src = next(((f, r) for f, r in b.rows() if r["id"] == num), None)
            raised = (src[1].get("raised_by") or src[0].rel) if src else ""
            b.append(num, self.issue_row_question(num), raised, status="open")
            b.created.remove(num)
        f = b.new_file
        r = f.get(num)
        row = dict(r["row"])
        old = row.get(f.cols["answer"], "").strip()
        row[f.cols["answer"]] = f"{old} {text}".strip() if old else text
        lines = list(f.lines)
        lines[r["line"]] = issues.table_line([row.get(h, "") for h in f.header])
        b._write_new(lines)

    def issues_graph(self):
        rel = self.cfg["graph"]["issues"]
        if self.g.files.get(rel) is None:
            self.g.files[rel] = {"header": forms.header(self.cfg)}
            self.g._dumped[rel] = ""
        return self.g.files[rel].setdefault("issues", [])

    # ------------------------------------------------------------ effects (SYRA.R185)
    def choose(self, q, letter):
        opt = next(o for o in q["options"] if o["letter"] == letter)
        verb, *args = opt["effect"].split()
        cat = q["category"]
        items = list(q.get("items") or [])
        what = f"{letter} ({opt['effect']})"
        if verb in ("approve", "keep"):
            self.notes["Applied"].append(f"{q['id']}{letter}: {opt['effect']}")
        elif verb == "resplit":
            r = items[0]
            nodes = [str(n["id"]) for n in (self.g.item(r) or {}).get("tree") or []]
            if not self.may_change(q, nodes or [r], what):
                self.excluded.add(r)
                return
            for n in nodes:
                self.g.set_status(n, "rejected")
            self.excluded.add(r)
            sid = self.g.item(r).get("sid")
            self.notes["Split again"].append(f"row {sid} (`{r}`): its tree set rejected; run `syr split --rows {sid}`")
            self.notes["Applied"].append(f"{q['id']}{letter}: resplit of `{r}`")
        elif verb == "issue":
            self.raise_issue(q)
            self.notes["Applied"].append(f"{q['id']}{letter}: issue raised")
        elif verb == "reject":
            p = items[0]
            if not self.may_change(q, [p], what):
                return
            self.g.set_status(p, "rejected")
            self.excluded.add(p)
            self.notes["Applied"].append(f"{q['id']}{letter}: `{p}` rejected")
        elif verb == "close" and cat in ("finding", "close"):
            self.close_issue(q["issue"], opt["text"])
            self.notes["Applied"].append(f"{q['id']}{letter}: {q['issue']} closed")
        elif verb == "reworded":
            if not self.reworded(q, what):
                return
            self.close_issue(q["issue"], opt["text"])
            self.notes["Applied"].append(f"{q['id']}{letter}: {q['issue']} closed, reworded child written")
        elif verb == "supersede":
            a = args[0]
            others = [i for i in sorted(self.concerns_of(q.get("issue"))) if i != a]
            if not others or a not in self.concerns_of(q.get("issue")):
                raise Refused(f"{q['id']}{letter}: `supersede {a}` on a finding that does not concern two items with {a}")
            b = others[0]
            if not self.may_change(q, [a, b], what):
                return
            it = self.g.item(b)
            it["replaces"] = sorted({*(it.get("replaces") or []), a})
            self.close_issue(q["issue"], opt["text"])
            self.notes["Applied"].append(f"{q['id']}{letter}: {q['issue']} closed; `{b}` replaces `{a}`")
        elif verb == "open":
            self.add_to_row(q["issue"], opt["text"])
            self.notes["Applied"].append(f"{q['id']}{letter}: {q['issue']} left open, the option's text added")
        elif verb == "area":
            self.move_row(q, items[0], args[0], what)
        else:
            raise Refused(f"{q['id']}{letter}: unknown effect `{opt['effect']}`")

    def raise_issue(self, q):
        """SYRA.R68: an issue item that concerns the items of the question, the question as its text, numbered and
        appended under SYRA.R221."""
        raised = f"{self.gate} {q['id']}"
        num = self.book.new_issue(q.get("doubt") or raised, raised)
        items = [str(i) for i in q.get("items") or []]
        it = {"id": self.new_id(f"{q['id']}/issue"), "iss": num, "subtype": "gap", "mark": "check", "concerns": items}
        area = next((self.g.area_of(i) for i in items if self.g.area_of(i)), None)
        if area:
            it["area"] = area
        it["unit"] = self.unit
        self.issues_graph().append(it)
        self.g.reindex()

    def reworded(self, q, what):
        """SYRA.R145: the finding's `reworded` text as a reworded child under the node it concerns, its quotes as
        `source`, `issue` its number, `status: approved`; the text then leaves the issue item (SYRA.R132)."""
        it = self.g.issue_item(q["issue"])
        if not it or not it.get("reworded"):
            raise Refused(f"{q['id']}: effect `reworded` on {q['issue']}, whose issue item holds no reworded text")
        concerned = [str(c) for c in it.get("concerns") or []]
        node = next((c for c in concerned if self.g.kind(c) == forms.CHILD), None) or \
            next((c for c in concerned if self.g.kind(c) == forms.ROW), None)
        if node is None:
            raise Refused(f"{q['id']}: {q['issue']} concerns no row or node for its reworded child")
        if not self.may_change(q, [node], what):
            return False
        holder = self.g.item(node)
        child = {"id": self.new_id(f"{q['id']}/reworded"), "text": it["reworded"], "source": list(it.get("source") or []),
                 "issue": q["issue"]}
        holder.setdefault("reworded_children", []).append(child)
        self.g.reindex()
        self.g.set_status(child["id"], "approved")
        it.pop("reworded", None)
        return True

    def move_row(self, q, r, area, what):
        """Effect `area <id>` (SYRA.R131): the row moved to the graph file of that area."""
        files = self.cfg.area_files()
        if area not in files:
            raise Refused(f"{q['id']}: area {area} has no graph file in the configured `graph` list (SYRA-17 b); nothing written",
                          [f"area {area}"])
        if not self.may_change(q, [r], what):
            return
        src = self.g.file_of(r)
        dst = files[area]
        if src == dst:
            return
        row = self.g.item(r)
        self.g.files[src]["rows"] = [x for x in self.g.files[src]["rows"] if x is not row]
        if self.g.files.get(dst) is None:
            spec = next((a for a in (self.store.read_yaml(self.cfg["areas"]) or {}).get("areas") or [] if a["id"] == area),
                        {"id": area, "name": area})
            self.g.files[dst] = {"header": forms.header(self.cfg, area=spec)}
            self.g._dumped[dst] = ""
        self.g.files[dst].setdefault("rows", []).append(row)
        self.g.reindex()
        self.notes["Applied"].append(f"{q['id']}: row `{r}` moved to {dst}")

    # ------------------------------------------------------------ rulings (SYRA.R46, SYRA.R148)
    def next_ruling_id(self):
        ids = [str(r.get("id")) for r in self.rulings["rulings"]]
        base = self.store.read_base(RULINGS)
        if base:
            from syr.common import load_yaml
            ids += [str(r.get("id")) for r in (load_yaml(base.decode("utf-8"), text=True) or {}).get("rulings") or []]
        n = max([int(m.group(1)) for i in ids if (m := re.fullmatch(r"R(\d+)", i))] or [0]) + 1
        return f"R{n}"

    def ruling(self, q, text):
        applied = "recorded, not applied to items (SYRA.R148)"
        if q.get("issue") and q["category"] in ("finding", "close"):
            self.close_issue(q["issue"], text)
            applied = f"recorded, not applied to items (SYRA.R148); {q['issue']} closed with it"
        self.rulings["rulings"].append({"id": self.next_ruling_id(), "gate": self.gate, "question": q["id"],
                                        "items": [str(i) for i in q.get("items") or []], "answer": text,
                                        "date": today(), "applied": applied})
        self.rulings_changed = True
        self.notes["Rulings recorded, not applied to items"].append(f"{q['id']}: {text}")

    # ------------------------------------------------------------ Q0 (SYRA.R208) and supersede (SYRA.R147)
    def approve_set(self, unanswered, keys):
        """SYRA.R208: the split and proposal questions of this file answered, and those answered by an earlier
        answers file of the gate (`review.gate_set`, a split only while its tree is the one answered); the rejected,
        those split again and those left unanswered excepted. `keys` the questions' keys before this file's effects."""
        todo = [(q["category"], q.get("items") or []) for q in self.questions
                if q["category"] in ("split", "proposal") and q["id"] not in unanswered]
        mine = {keys[q["id"]] for q in self.questions if q["id"] != "Q0"}
        for x in gate_set(self.cfg.calls_dir, self.gate):
            if x["key"] in mine:
                continue
            items = [i for i in x.get("items") or [] if self.g.item(i) is not None
                     and (x["category"] != "split" or split_key(self.g, i) == x["key"])]
            todo.append((x["category"], items))
        done = []
        for cat, items in todo:
            for i in items:
                if i in self.excluded or self.g.item(i) is None or self.g.status(i) != "draft":
                    continue
                self.g.set_status(i, "approved")
                done.append(i)
                if cat == "split":
                    for n in self.g.tree_nodes(i):
                        if n.get("status") == "draft":
                            self.g.set_status(str(n["id"]), "approved")
                        for rc in n.get("reworded_children") or []:
                            if rc.get("status") == "draft":
                                self.g.set_status(str(rc["id"]), "approved")
        self.notes["Applied"].append(
            f"Q0y: the gate's set approved: {', '.join(f'`{i}`' for i in done)}" if done
            else "Q0y: no draft item in the gate's set; no status changed")

    def supersede_pass(self):
        """SYRA.R147, SYRA.R222: an item named by `replaces` on an approved item is set `superseded`, with the nodes
        below it."""
        for i in list(self.g.order):
            it = self.g.item(i)
            if not it.get("replaces") or self.g.status(i) != "approved":
                continue
            for t in it["replaces"]:
                t = str(t)
                if self.g.item(t) is None or self.g.status(t) == "superseded":
                    continue
                if self.g.status(t) == "baselined":
                    self.notes["Not applied"].append(f"`{t}` replaced by `{i}` is baselined; the change needs a change "
                                                     "request (method §4.5, SYRA.R65)")
                    continue
                self.g.set_status(t, "superseded")
                for n, _, _ in forms.walk_children((self.g.item(t) or {}).get("children")):
                    if n.get("status") not in (None, "rejected", "superseded"):
                        self.g.set_status(str(n["id"]), "superseded")
                self.notes["Applied"].append(f"`{t}` superseded by `{i}`")

    # ------------------------------------------------------------ the whole file (SYRA.R69)
    def apply(self, keys):
        unanswered = []
        qs = sorted([q for q in self.questions if q["id"] != "Q0"], key=lambda q: int(q["id"][1:]))
        for q in qs:
            if q["id"] in self.a.choices:
                self.choose(q, self.a.choices[q["id"]])
            elif q["id"] in self.a.rulings:
                self.ruling(q, self.a.rulings[q["id"]])
            else:
                unanswered.append(q["id"])  # SYRA.R209: no option, no recommendation; its issue stays open
                self.notes["Left unanswered"].append(f"{q['id']}: {collapse(q.get('doubt', ''))}")
        q0 = next((q for q in self.questions if q["id"] == "Q0"), None)
        if q0 is not None:
            if self.a.rulings.get("Q0"):
                self.ruling(q0, self.a.rulings["Q0"])
            if self.a.choices.get("Q0") == "y":
                self.approve_set(set(unanswered), keys)
            elif self.a.choices.get("Q0") == "n":
                self.notes["Applied"].append("Q0n: no status changed")
        self.supersede_pass()
        self.g.save()
        if self.rulings_changed:
            self.store.write_yaml(RULINGS, self.rulings)
        write_views(self.store)
        return unanswered


# ====================================================================== the command


def run_answers(ctx):
    """`syr answers <gate>`: refuse or apply the answers file of the gate (module docstring)."""
    gate = ctx.args.gate
    if gate == FAG:
        try:
            fn = getattr(importlib.import_module("syr.areas"), "run_gate_answers")
        except (ModuleNotFoundError, AttributeError):
            raise Refused(f"syr answers {FAG}: not built (iteration 0, §3.6)")
        return fn(ctx)
    kind, _ = gate_kind(gate)
    store, cfg = ctx.store, ctx.cfg
    rel = f"syr/answers/{gate}.md"
    if not store.exists(rel):
        raise Refused(f"syr answers {gate}: no answers file {rel}")
    data = store.read_bytes(rel)
    sha = sha256_bytes(data)
    run = ctx.run(folder_name("answers", gate))
    if sha in [x.get("sha256") for x in run.data.get("applied") or []]:
        raise Refused(f"syr answers {gate}: the answers file {rel} (SHA-256 {sha}) is already applied in full (SYRA.R149); "
                      "nothing written")
    qdata = store.read_yaml(f"syr/review/{gate}.yaml")
    if not qdata:
        raise Refused(f"syr answers {gate}: no questions file syr/review/{gate}.yaml")
    questions = qdata.get("questions") or []
    record = read_record(cfg.calls_dir, gate) or {}
    a = parse(data.decode("utf-8"), questions, bool(record.get("sample")))
    _, carried = answers_state(cfg.calls_dir)
    ap = Apply(store, gate, questions, a, run, sha)
    keys = {q["id"]: question_key(q, ap.g) for q in questions}  # before the answers change the trees
    with ctx.event(run, f"answers {gate}", extra=[rel]):
        unanswered = ap.apply(keys)
    answered = [keys[q["id"]] for q in questions if q["id"] != "Q0" and q["id"] not in unanswered]
    in_set = [{"key": keys[q["id"]], "category": q["category"], "items": list(q.get("items") or [])}
              for q in questions if q["category"] in ("split", "proposal") and q["id"] not in unanswered
              and not set(q.get("items") or []) & ap.excluded]
    out = [keys[q["id"]] for q in questions if q["category"] in ("split", "proposal")
           and set(q.get("items") or []) & ap.excluded]
    left = []
    for q in questions:
        if q["id"] in unanswered:
            key = keys[q["id"]]
            prev = carried.get(key)
            left.append(prev or {"key": key, "first_gate": gate, "q": q["id"], "kind": kind,
                                 "question": {k: v for k, v in q.items() if k != "id"}})
    entry = {"sha256": sha, "file": rel, "date": today(), "time": a.time, "misses_count": a.misses_count,
             "misses": a.misses, "answered": answered, "unanswered": left, "set": in_set, "out": out}
    run.data.setdefault("applied", []).append(entry)
    run.save()
    s = run.summary
    s.add("Answers file", f"{rel}, SHA-256 {sha}, applied in full")
    s.add("Review", f"time: {a.time if a.time is not None else 'not given'} minutes")
    if a.misses_count is not None:
        s.add("Review", f"misses named at the sampled section: {a.misses_count}")
        for m in a.misses:
            s.add("Review", f"miss: {m}")
    for title, lines in ap.notes.items():
        for line in lines:
            s.add(title, line)
            if title in ("Not applied", "Split again"):
                print(f"INFO {title}: {line}")
    return OK
