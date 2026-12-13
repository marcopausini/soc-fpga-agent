"""Answers of a gate (specification §3.5, SYRA.R40 to SYRA.R47, SYRA.R67 to SYRA.R69, SYRA.R71).

`syr answers items-gate-<n>` reads `syr/answers/items-gate-<n>.md` verbatim and the questions of the chapter's review
page (`syr/graph/<n>/questions.yaml`). Tokens: `Q<k><option>` the choice of an option, `Q<k>: <text>` a ruling in the
architect's words (the rest of its line), `time: <minutes>` the review time. A file with a token naming an unknown
question or option, a question answered twice or a review time that is not a whole number is refused whole, and
nothing is written (exit 1).
"""
import copy
import datetime
import hashlib
import json
import re
from pathlib import Path

from syr import checks as C
from syr import ids as I
from syr import packet as PK
from syr.adapter import Adapter, Call
from syr.chapter import FIELDS, LINK_FIELDS, PROMPTS, system_prompt
from syr.common import PKG, Refused, Stop, collapse, dump_yaml, load_yaml, write
from syr.issues import IssueBook
from syr.runstate import Run, stop_report

CHOICE = re.compile(r"\b(Q\d+)([a-z])\b")
RULING = re.compile(r"^\s*(?:[-*]\s*)?(Q\d+)\s*:\s*(\S.*?)\s*$")
TIME = re.compile(r"^\s*(?:[-*]\s*)?time\s*:\s*(.*?)\s*$", re.I)
PLACEMENT_INPUTS = ["candidates", "passages", "rows", "earlier-issues", "areas", "product-tree", "rulings"]


def parse(text, questions):
    """-> (choices {Q: letter}, rulings {Q: text}, time) or Refused (SYRA.R71)."""
    qs = {q["id"]: q for q in questions}
    choices, rulings, time, errs, seen = {}, {}, None, [], {}

    def answer(q, what):
        if q not in qs:
            errs.append(f"{what} names the unknown question {q}")
            return False
        if q in seen:
            errs.append(f"{q} answered twice ({seen[q]}; {what})")
            return False
        seen[q] = what
        return True

    for ln in text.splitlines():
        m = TIME.match(ln)
        if m:
            if time is not None:
                errs.append("review time given twice")
            elif not re.fullmatch(r"\d+", m.group(1)):
                errs.append(f"review time '{m.group(1)}' is not a whole number")
            else:
                time = int(m.group(1))
            continue
        m = RULING.match(ln)
        if m:
            if answer(m.group(1), f"ruling '{m.group(1)}: …'"):
                rulings[m.group(1)] = m.group(2)
            continue
        for m in CHOICE.finditer(ln):
            q, opt = m.group(1), m.group(2)
            if q in qs and opt not in [o["letter"] for o in qs[q]["options"]]:
                errs.append(f"{q}{opt} names the unknown option {opt} of {q}")
                continue
            if answer(q, f"{q}{opt}"):
                choices[q] = opt
    if errs:
        raise Refused("answers refused, nothing written (SYRA.R71): " + "; ".join(errs), errs)
    return choices, rulings, time


def answer_of(qid, choices, rulings):
    """The answer to a question as the file gives it: the choice token or the ruling's words; None when unanswered."""
    if qid in choices:
        return f"{qid}{choices[qid]}"
    if qid in rulings:
        return f"{qid}: {rulings[qid]}"
    return None


class AnswersRun:
    def __init__(self, ws, cfg, gate, backends):
        m = re.fullmatch(r"items-gate-([0-9A-Z][0-9A-Z.]*)", gate)
        if not m:
            raise Refused(f"gate {gate}: this build applies the answers of an items gate (`items-gate-<n>`) only; "
                          "the border and functional-area gates are not held (specification §1, §5)")
        self.ws, self.cfg, self.gate, self.n = ws, cfg, gate, m.group(1)
        self.afile = ws.read(Path("syr", "answers", f"{gate}.md"))
        self.qfile = ws.read(Path("syr", "graph", self.n, "questions.yaml"))
        self.graph_rel = Path("syr", "graph", f"{self.n}.yaml")
        self.chapter_dir = ws.read(Path("syr", "graph", self.n))
        for p, what in ((self.afile, "answers file"), (self.qfile, "questions file"), (ws.read(self.graph_rel), "chapter graph")):
            if not p.is_file():
                raise Refused(f"{what} {p} not found")
        self.questions = (load_yaml(self.qfile) or {}).get("questions", [])
        self.text = self.afile.read_text(encoding="utf-8")
        self.backends = backends
        self.report = []
        self.today = datetime.date.today().isoformat()

    def item(self, iid):
        return next((i for i in self.graph["items"] if i["id"] == iid), None)

    def allowed(self, iid, q):
        """SYRA.R44, SYRA.R65: (allowed, reason)."""
        it = self.item(iid)
        if it is None:
            return False, f"{iid} is no item of chapter {self.n}"
        st = it.get("status")
        if st in ("baselined", "frozen"):
            return False, f"{iid} is {st}: the change needs a change request (method §4.5)"
        if st == "approved":
            iss = q.get("issue")
            conc = any(i.get("kind") == "issue" and i.get("iss") == iss and iid in (i.get("concerns") or []) for i in self.graph["items"]) if iss else False
            if not conc:
                return False, f"{iid} is approved: it changes only through an issue that concerns it"
        return True, ""

    def note(self, q, text):
        self.report.append(f"{q}: {text}")

    # -------------------------------------------------------------- effects
    def set_status(self, iid, status):
        it = self.item(iid)
        it["status"] = status  # SYRA.R41: no other field changes

    def effect(self, q, opt):
        e = opt["effect"]
        qid = q["id"]
        if e in ("keep", "none"):
            self.note(qid, f"{qid}{opt['letter']} ({e}): nothing changed")
        elif e.startswith("reject "):
            for iid in e.split()[1:]:
                ok, why = self.allowed(iid, q)
                if ok:
                    self.set_status(iid, "rejected")
                    self.note(qid, f"{iid} rejected")
                else:
                    self.note(qid, f"not applied: {why}")
        elif e.startswith("amend "):  # SYRA.R67
            self.ruling(q, opt["text"], token=f"{qid}{opt['letter']}", ids=e.split()[1:])
        elif e == "issue":  # SYRA.R68
            self.add_issue(q)
        elif e.startswith("supersede "):  # SYRA.R47
            old, new = e.split()[1], e.split()[3]
            ok, why = self.allowed(old, q)
            if not ok:
                self.note(qid, f"not applied: {why}")
                return
            r = self.add_ruling(qid, [old, new], f"{qid}{opt['letter']}", f"supersede {old} by {new}: {old} superseded once {new} is approved")
            r["supersede"] = {"old": old, "new": new, "done": False}
            self.note(qid, f"supersede {old} by {new} recorded in rulings.yaml")
        elif e == "approve":  # SYRA.R45
            k = 0
            for it in self.graph["items"]:
                if it.get("status") == "draft":
                    it["status"] = "approved"
                    k += 1
            self.note(qid, f"{k} draft items approved")

    def anchor_of(self, ids):
        for iid in ids:
            it = self.item(iid)
            if it and it.get("source"):
                return it["source"][0], it.get("area")
        return None, None

    def add_issue(self, q, text=None):
        conc = [i for i in q["items"] if self.item(i) and self.item(i).get("kind") != "issue"] or [i for i in q["items"] if self.item(i)]
        num = self.book.new_issue(text or q["doubt"], f"syr answers {self.gate}, {q['id']}")
        if not conc:
            self.note(q["id"], f"issue {num}: a row of the issues file")
            return num
        a, area = self.anchor_of(conc)
        iid = self.new_id(f"{self.gate}-{q['id']}-issue")
        it = {"id": iid, "kind": "issue", "iss": num}
        if area:
            it["area"] = area
        it.update({"text": text or q["doubt"], "source": [a], "concerns": conc, "status": "draft", "level": "system"})
        self.graph["items"].append(it)
        self.note(q["id"], f"issue item {iid} ({num}) concerning {', '.join(conc)}")
        return num

    def new_id(self, key):
        self.keymap = I.assign(self.keymap, [key], I.Drawer(self.run.seed, I.used_ids(self.cfg, self.ws) - set(self.keymap.values()), salt=key))
        write(self.ws.write(Path("syr", "graph", self.n, "keymap.yaml")), dump_yaml(self.keymap))
        return self.keymap[key]

    def add_ruling(self, qid, items, answer, applied):
        rel = Path("syr", "rulings.yaml")
        r = {"id": f"R{len(self.rulings['rulings']) + 1}", "gate": self.gate, "question": qid, "items": items,
             "answer": answer, "date": self.today, "applied": applied}
        self.rulings["rulings"].append(r)
        self.rulings_rel = rel
        return r

    # -------------------------------------------------------------- rulings (SYRA.R42, SYRA.R43, SYRA.R46)
    def ruling(self, q, text, token=None, ids=None):
        qid = q["id"]
        q_items = list(ids or q["items"])
        barred = [(i, self.allowed(i, q)[1]) for i in q_items if not self.allowed(i, q)[0]]
        approved = [i for i, _ in barred if (self.item(i) or {}).get("status") == "approved"]
        if q_items and len(barred) == len(q_items) and not approved:  # SYRA.R65: all baselined, frozen or unknown; no call
            for _, why in barred:
                self.note(qid, f"not applied: {why}")
            self.add_ruling(qid, q_items, token or text, "not applied: " + "; ".join(w for _, w in barred))
            return
        d = self.run.dir / "inputs"
        write(d / f"ruling-{qid}.yaml", dump_yaml({"question": qid, "doubt": q["doubt"], "ruling": text}))
        write(d / f"items-{qid}.yaml", dump_yaml([self.item(i) for i in q_items if self.item(i)]))
        ins = [d / f"ruling-{qid}.yaml", d / f"items-{qid}.yaml"]
        ins += [self.chapter_dir / "inputs" / f"{k}.yaml" for k in PLACEMENT_INPUTS if (self.chapter_dir / "inputs" / f"{k}.yaml").is_file()]
        reply = self.adapter.issue(Call(f"amendment-{qid}", "amendment", "amendment", system_prompt(), PROMPTS / "amendment.md", ins, "reply-amendment"))
        before = {i["id"]: dict(i) for i in self.graph["items"]}
        done = self.apply_amendment(q, q_items, reply)
        fails = self.new_failures(before, done)
        if fails:  # SYRA.R21
            self.fix_input(qid, fails)
            fix = self.adapter.issue(Call(f"amendment-{qid}-fix", "amendment", "corrective", system_prompt(), PROMPTS / "corrective.md",
                                          ins + [d / f"amendment-{qid}-fix.yaml"], "reply-amendment"))
            done += self.apply_amendment(q, q_items + done, fix, guard=before)
            fails = self.new_failures(before, done)
            for f in fails:  # SYRA.R23
                if f.item:
                    self.add_issue({"id": qid, "items": [f.item], "doubt": f"{f.check} still fails after the corrective call: {f.detail}"})
                else:
                    self.book.new_issue(f"{f.check} still fails after the corrective call: {f.detail}", f"syr answers {self.gate}, check {f.check}")
        applied = f"amendment call amendment-{qid}: " + (", ".join(sorted(set(done))) or "nothing changed")
        rejected = [x for x in self.report if x.startswith(f"{qid}: not applied")]
        if rejected:
            applied += "; " + "; ".join(r.split(": ", 1)[1] for r in rejected)
        self.add_ruling(qid, q_items, token or text, applied if token is None else applied + f" (option {token}: its text stands for the ruling)")
        if q.get("issue") and token is None:
            self.book.close(q["issue"], text, question=q["doubt"])
            self.note(qid, f"issue {q['issue']} closed with the answer")

    def resolve(self, s):
        if "passage" in s:
            u = self.units.get(int(s["passage"])) if str(s["passage"]).isdigit() else None
            if not u:
                return None
            a = {"version": self.cfg["source"]["version"], "section": u["section"], "exact": collapse(s.get("exact", "")), "role": s.get("role") or "text"}
        else:
            a = {k: s[k] for k in ("version", "section", "exact", "role") if k in s}
            a["exact"] = collapse(a.get("exact", ""))
        for k in ("prefix", "suffix"):
            if s.get(k):
                a[k] = s[k]
        return a

    def apply_amendment(self, q, q_items, reply, guard=None):
        qid, done = q["id"], []
        keymap_new = {}
        for r in reply.get("items") or []:
            rid = str(r.get("id"))
            if rid.startswith("new-"):
                keymap_new[rid] = self.new_id(f"{self.gate}-{qid}-{rid}")
        tomap = lambda t: keymap_new.get(str(t), t)  # noqa: E731
        for r in reply.get("items") or []:
            rid = str(r.get("id"))
            content = {k: r[k] for k in FIELDS if k in r and k not in ("id", "status", "level", "iss")}
            for f in LINK_FIELDS:
                if isinstance(content.get(f), list):
                    content[f] = [tomap(t) for t in content[f]]
            if isinstance(content.get("type"), str):
                content["type"] = content["type"].replace(" ", "-")
            if "source" in content:
                content["source"] = [a for a in (self.resolve(s) for s in content["source"] if isinstance(s, dict)) if a]
            if rid.startswith("new-"):
                iid = keymap_new[rid]
                it = {"id": iid, **content}
                if it.get("kind") == "issue":
                    it["iss"] = self.book.new_issue(it.get("text", ""), f"syr answers {self.gate}, amendment-{qid}")
                it["status"], it["level"] = "draft", "system"
                self.graph["items"].append({f: it[f] for f in FIELDS if f in it})
                done.append(iid)
                continue
            if rid not in q_items:  # SYRA.R43
                self.note(qid, f"not applied: the amendment changes {rid}, outside its question")
                continue
            ok, why = self.allowed(rid, q)
            if not ok:
                self.note(qid, f"not applied: {why}")
                continue
            it = self.item(rid)
            keep = {k: it[k] for k in ("id", "iss", "status", "level") if k in it}
            new = {**keep, **content}
            if new.get("kind") != "issue":
                new.pop("iss", None)
            it.clear()
            it.update({f: new[f] for f in FIELDS if f in new})
            done.append(rid)
        return done

    def ctx(self):
        return PK.graph_context(self.cfg, self.ws, self.n, self.pk, self.book)

    def new_failures(self, before, done):
        """Failures of the checks of §3.3 on the items the amendment touched, or new failures of no item."""
        old = {f.detail for f in C.failures(C.graph_checks({**self.graph, "items": list(before.values())}, self.ctx()))}
        return [f for f in C.failures(C.graph_checks(self.graph, self.ctx())) if (f.item in done) or (not f.item and f.detail not in old)]

    def fix_input(self, qid, fails):
        write(self.run.dir / "inputs" / f"amendment-{qid}-fix.yaml", dump_yaml({
            "failures": [{"check": f.check, **({"item": f.item} if f.item else {}), "message": f.detail} for f in fails],
            "rules": {c: C.RULES[c] for c in sorted({f.check for f in fails})},
            "items": [self.item(i) for i in sorted({f.item for f in fails if f.item}) if self.item(i)]}))

    def supersede_pending(self):
        for r in self.rulings["rulings"]:
            s = r.get("supersede")
            if s and not s["done"]:
                old, new = self.item(s["old"]), self.item(s["new"])
                if old and new and new.get("status") == "approved":
                    old["status"] = "superseded"
                    s["done"] = True
                    r["applied"] += f"; {s['old']} superseded on the approval of {s['new']} ({self.today})"
                    self.note(r["question"], f"{s['old']} superseded by {s['new']}")

    # -------------------------------------------------------------- run
    def apply(self):
        choices, rulings, time = parse(self.text, self.questions)  # refused before any write
        sha = hashlib.sha256(self.afile.read_bytes()).hexdigest()  # SYRA.R76, SYRA.R78: the bytes of the file
        prior = self.ws.read(Path("syr", "answers", f"{self.gate}-run", "run.json"))
        if prior.is_file() and sha in (json.loads(prior.read_text(encoding="utf-8")).get("applied_files") or []):  # SYRA.R76
            raise Refused(f"answers refused, nothing written (SYRA.R76): the answers file of {self.gate} (SHA-256 {sha}) "
                          f"is already applied in full", [sha])
        rec = (json.loads(prior.read_text(encoding="utf-8")).get("questions_applied") if prior.is_file() else None) or {}
        rec = rec if isinstance(rec, dict) else {}
        changed = [q for q, a in rec.items() if answer_of(q, choices, rulings) != a]
        if changed:  # SYRA.R81
            raise Refused(f"answers refused, nothing written (SYRA.R81): the answer to {', '.join(changed)} differs from the one "
                          f"applied before the run stopped", changed)
        rd = self.ws.write(Path("syr", "answers", f"{self.gate}-run"))
        self.run = Run(rd, f"answers {self.gate}", self.cfg)
        self.run.data["questions_applied"] = dict(rec)  # SYRA.R79, SYRA.R80
        done_qs = rec
        self.run.data.update({"gate": self.gate, "answers_file": str(Path("syr", "answers", f"{self.gate}.md")),
                              "time": time, "choices": choices, "rulings": rulings})
        self.run.save()
        self.adapter = Adapter(rd, self.cfg, f"syr answers {self.gate}", self.run.run_id, self.backends, self.cfg.bounds_run["answers"],
                               state=self.run.data["calls"], save=self.run.save)
        self.graph = load_yaml(self.ws.read(self.graph_rel))
        self.book = IssueBook(self.cfg, self.ws)
        pkf = self.chapter_dir / "packet.json"
        self.pk = json.loads(pkf.read_text(encoding="utf-8")) if pkf.is_file() else PK.build(self.cfg, self.ws, self.n)
        self.units = PK.units(self.pk)
        self.keymap = I.load_keymap(self.chapter_dir / "keymap.yaml")
        rp = self.ws.read(Path("syr", "rulings.yaml"))
        self.rulings = (load_yaml(rp) if rp.is_file() else None) or {"rulings": []}
        self.rulings_rel = None
        try:
            qs = {q["id"]: q for q in self.questions}
            for q in self.questions:  # SYRA.R69: every question but Q0, in order, then Q0
                if q["id"] == "Q0":
                    continue
                self.one(q, choices, rulings, done_qs)
            self.one(qs["Q0"], choices, rulings, done_qs)
            self.supersede_pending()
        except Stop as e:
            self.save()
            stop_report(rd, str(e), e.evidence, {"run sum": self.adapter.total(), "run bound (bounds.run.answers)": self.cfg.bounds_run["answers"]},
                        f"uv run --project {PKG.parent} syr answers {self.gate} --project {self.ws.project}" + (f" --out {self.ws.out}" if self.ws.out else ""))
            self.summary(stopped=str(e))
            raise
        self.run.data.setdefault("applied_files", []).append(sha)  # SYRA.R78: recorded on exit 0 only
        self.run.data["questions_applied"] = {}
        self.save()
        self.summary()
        return 0

    def one(self, q, choices, rulings, done_qs):
        """Apply the answer to one question; on a resume, skip a question applied before the stop (SYRA.R79)."""
        qid = q["id"]
        ans = answer_of(qid, choices, rulings)
        if ans is None:
            return
        if done_qs.get(qid) == ans:  # SYRA.R79
            self.note(qid, "applied before the stop; not applied again")
            return
        issues_path = self.ws.read(self.cfg["issues"]["new"])
        before = (copy.deepcopy(self.graph), copy.deepcopy(self.rulings), self.rulings_rel,
                  issues_path.read_text(encoding="utf-8") if issues_path.is_file() else None)
        try:
            if qid in choices:
                self.effect(q, next(o for o in q["options"] if o["letter"] == choices[qid]))
            else:
                self.ruling(q, rulings[qid])
        except Stop:  # SYRA.R82: the question's partial writes undone
            self.graph, self.rulings, self.rulings_rel, text = before
            if text is not None:
                write(self.ws.write(self.cfg["issues"]["new"], copy=True), text)
            raise
        self.run.data["questions_applied"][qid] = ans  # SYRA.R80
        self.save()

    def save(self):
        write(self.ws.write(self.graph_rel), dump_yaml(self.graph))
        if self.rulings["rulings"]:
            write(self.ws.write(Path("syr", "rulings.yaml"), copy=True), dump_yaml(self.rulings))
        self.run.data["applied"] = self.report
        self.run.save()

    def summary(self, stopped=None):
        L = [f"# Summary of `syr answers {self.gate}`", "", f"Review time: {self.run.data.get('time')} minutes.", ""]
        if stopped:
            L += [f"Stopped: {stopped}; see `stop.md`.", ""]
        L += ["Applied and not applied:", ""] + [f"- {r}" for r in self.report] + ["", f"Calls: {', '.join(self.adapter.issued) or 'none'}; "
                                                                                    f"{self.adapter.total()} summed tokens of the run bound {self.cfg.bounds_run['answers']}.", ""]
        write(self.run.dir / "summary.md", "\n".join(L))
