"""`archdef answers <gate>` (specification §3.9; ADA.R80 to ADA.R86, ADA.R114, ADA.R121) and `archdef answers
G1-proposals` (ADA.R104; interface agreement with the `syr` agent P4, D-7, D-9 to D-13).

  Answers(cfg, store, iss, gate, project_run).run()
      Reads `answers/<gate>.md` (a table `| Row | Answer |`, rows by doubt number, `consent`, `approval`, `review
      time`) against `gate/<gate>-doubts.yaml`; refuses the whole file, exit 1 and nothing written, when a doubt in
      full form has no answer, or names a doubt the file does not hold (ADA.R91: the session asks again). Each answer:
        an option's key        its prepared edit applied by script (ADA.R80), unless another answer's edit sets the
                               same field of the same item otherwise (invalidated: an amendment, ADA.R81)
        `keep ...`             written as `answer` of the issues its doubt names (ADA.R80)
        `status <value>`       the status of the items the doubt changes (ADA.R80)
        `ruling: <text>`, or an answer naming an item of a lower level: the rulings file of that level (ADA.R83)
        `ask <party>: <text>`  a new issue of subtype gap concerning the doubt's items, owner the party (ADA.R83)
        other text             new wording: one amendment call per batch (a cluster one batch; doubts on the same
                               items one batch), its reply applied under the guard of ADA.R82
      The guard (ADA.R82): a change of an item the doubt does not name, an added item the answer does not require (the
      answer does not say "add"), a field of an item outside the gate's levels or of an item of `SYR` other than
      `allocated-to`, or a change of `kind`, `type` or of the text of a stated item is not applied; an issue names it.
      Then the approval (ADA.R85, ADA.R86), the ledger `ledgers/applied-<gate>.yaml` with one row per answer (ADA.R84)
      and, at G1, the snapshot of the system level (ADA.R43); the checks run again and their failures written to
      `check/failures.yaml` (ADA.R121).
  apply_proposals(cfg, store, run, project_run, echo)
      `archdef answers G1-proposals`: every check of archdef's own part first (the file committed in a project run,
      its lines in the agreed forms, each section a unit of a request file with its hash line, ADA.R96, the lock of
      ADA.R120 free, the open-request issues present); then `syr answers proposals --file <file>` (`syr.command`):
      exit 1 on its refusal, nothing applied (D-7); "already applied" with exit 0 goes on (D-9); then, from the
      statuses syr recorded (read through the input adapter, ADA.R12), ADA.R104 per request.

Readings (named in REUSE.md §3): a `consent` row holds a plain affirmative token alone, and in a project run an
`approval` row that does not name a stand-in does too, else exit 1 naming the row (corrective actions of WI-033, AEP.R11);
the approval row of a stand-in names the stand-in ("stand-in" in its text); in
evaluation mode only such a row approves, and in a project run only a row that does not name a stand-in. An item
held by a draft decision is one that links to a decision left `draft`. An amendment reply is checked by the checks of
ADA.R121 after the application, not by corrective calls of its own.
"""
import copy
import fcntl
import re
import subprocess
from pathlib import Path

from archdef import gate as G
from archdef.assembly import IssueNumbers
from archdef.calls import Call, reply_schema
from archdef.common import PKG, Refused, collapse, dump_yaml, load_yaml
from archdef.layout import Layout

ROW = re.compile(r"^\|\s*([^|]+?)\s*\|\s*(.*?)\s*\|\s*$")
ID = re.compile(r"\b[A-Z2-9]{6}\b")
LOWER = {"g1": ("pl", "ps"), "g2": ()}


def parse(text):
    rows = {}
    for ln in (text or "").splitlines():
        m = ROW.match(ln.strip())
        if not m or m.group(1).lower() in ("row", "---") or set(m.group(1)) <= set("-: "):
            continue
        if m.group(2):
            rows[m.group(1).strip().lower()] = m.group(2).replace("\\|", "|").strip()
    return rows


AFFIRMATIVE = ("y", "yes", "approve", "approved", "consent")


def affirmative(s):
    """A plain affirmative token alone (ADA.R85): "yes except 4, 7" and "not yet" are not one."""
    return bool(s) and s.strip().lower().rstrip(".!") in AFFIRMATIVE


class Lock:
    """ADA.R120: the levels' lock, tried without waiting; exit 1 where the other command holds it."""

    def __init__(self, cfg):
        self.p = Path(cfg.calls_dir()) / f"{cfg.thread}-levels.lock"

    def __enter__(self):
        self.p.parent.mkdir(parents=True, exist_ok=True)
        self.fd = open(self.p, "w")
        try:
            fcntl.flock(self.fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.fd.close()
            raise Refused("a level holds the lock of the thread's files (ADA.R120); run again when it has ended")
        return self

    def __exit__(self, *a):
        fcntl.flock(self.fd, fcntl.LOCK_UN)
        self.fd.close()
        return False


def answer_issue_row(store, cfg, iss, text, status="answered"):
    """The issues list row of `iss` given its status and answer."""
    rel = Layout(cfg).issues()
    cur = store.read(rel)
    if not cur:
        return None
    out = []
    for ln in cur.splitlines():
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if cells and cells[0] == iss and len(cells) >= 6:
            cells[4], cells[5] = status, text.replace("|", "\\|")
            ln = "| " + " | ".join(cells) + " |"
        out.append(ln)
    return store.write(rel, "\n".join(out) + "\n")


class Answers:
    def __init__(self, cfg, store, iss, gate, project_run=False, echo=print):
        self.cfg, self.store, self.iss = cfg, store, iss
        self.gate = G.norm_gate(gate)
        self.levels = G.GATES[self.gate]
        self.project_run = project_run
        self.th = cfg.thread
        self.lay = Layout(cfg)
        self.echo = echo
        self.lines, self.warnings, self.refusals = [], [], []

    def load(self, rel, default=None):
        t = self.store.read(rel)
        return (load_yaml(t, text=True) or default) if t is not None else default

    # ---- the model files, through one Merger per level of the gate
    def mergers(self):
        from archdef.levels import Merger
        return {lv: Merger(self.cfg, self.store, self.iss.run, lv, self.project_run) for lv in self.levels}

    def find(self, mgs, iid):
        for lv, mg in mgs.items():
            lv2, it = mg.find(iid)
            if it is not None:
                return mg, lv2, it
        return None, None, None

    def guard(self, m, mgs, d, iid, fields, answer):
        """ADA.R82: -> the reason a change is refused, or None."""
        if iid not in set(d.get("changes") or []):
            return f"changes {iid}, which the doubt does not name"
        it = m.by.get(iid) or m.tree.by.get(iid) or {}
        for k in ("kind", "type"):
            if k in fields and fields[k] != it.get(k):
                return f"changes the {k} of {iid}"
        if "text" in fields and (it.get("basis") == "stated" or it.get("_syr")) and fields["text"] != it.get("text"):
            return f"changes the stated text of {iid}"
        if it.get("_syr") and set(fields) - {"allocated-to"}:
            return f"changes the fields {sorted(set(fields) - {'allocated-to'})} of {iid}, an item of SYR"
        lv = it.get("level") or "system"
        if iid in m.by and lv not in self.levels:
            return f"changes {iid} of level {lv}, a level the gate does not own"
        return None

    def apply_change(self, mgs, iid, fields):
        mg, lv, it = self.find(mgs, iid)
        if it is not None:
            it.update(copy.deepcopy(fields))
            return True
        mg = mgs[self.levels[0]]
        if "allocated-to" in fields and set(fields) == {"allocated-to"}:
            al = mg.levels["system"].setdefault("allocated", [])
            cur = next((x for x in al if x["id"] == iid), None)
            if cur:
                cur["allocated-to"] = list(fields["allocated-to"])
            else:
                al.append({"id": iid, "allocated-to": list(fields["allocated-to"])})
            return True
        for x in mg.tree["items"]:
            if x.get("id") == iid:
                x.update(copy.deepcopy(fields))
                return True
        mg.tree.setdefault("fields", {}).setdefault(iid, {}).update(copy.deepcopy(fields))
        return True

    def refuse(self, mgs, d, why, nums):
        q = f"The answer to doubt {d['number']} was not applied in full: it {why} (ADA.R82)."
        iss = nums.raise_issue(self.store, q, f"archdef answers {self.gate}")
        mg = mgs[self.levels[0]]
        iid = mg.ident("answers", f"refused/{d['number']}/{why}")
        mg.levels[self.levels[0]]["items"].append({"id": iid, "kind": "issue", "subtype": "gap", "iss": iss, "text": q,
                                                   "concerns": list(d.get("changes") or [])})
        self.refusals.append(q)
        return iid

    def classify(self, d, ans, m):
        a = ans.strip()
        keys = {o["key"].lower() for o in d.get("options") or []}
        mt = re.match(r"^(?:option\s+)?([a-z])\s*[.)]?\s*$", a, re.I)
        if mt and mt.group(1).lower() in keys:
            return "option", mt.group(1).lower()
        if re.match(r"^keep\b", a, re.I):
            return "keep", None
        mt = re.match(r"^status\s*:?\s*(draft|rejected|superseded)\b", a, re.I)
        if mt:
            return "status", mt.group(1).lower()
        mt = re.match(r"^ask\s+([^:]+):\s*(.+)$", a, re.I | re.S)
        if mt:
            return "party", (mt.group(1).strip(), mt.group(2).strip())
        lower = [i for i in ID.findall(a) if (m.by.get(i) or {}).get("level") in LOWER[self.gate]
                 or (i in m.tree.by and (m.tree.by[i].get("level") in LOWER[self.gate]))]
        if re.match(r"^ruling\s*:", a, re.I) or lower:
            lvs = sorted({(m.by.get(i) or m.tree.by.get(i) or {}).get("level") for i in lower} & set(LOWER[self.gate]))
            return "ruling", lvs or list(LOWER[self.gate])
        return "wording", None

    def run(self):
        dd = self.load(self.lay.gate_file(self.gate, "doubts"))
        if not dd or not dd.get("doubts"):
            raise Refused(f"no doubts file of {self.gate.upper()}: run `archdef gate {self.gate.upper()}` first")
        text = self.store.read(self.lay.answers(self.gate))
        if text is None:
            raise Refused(f"no answers file {self.lay.answers(self.gate)}")
        rows = parse(text)
        doubts = {d["number"]: d for d in dd["doubts"]}
        unknown = [k for k in rows if k.isdigit() and int(k) not in doubts]
        if rows.get("consent") and not affirmative(rows["consent"]):
            raise Refused(f"the answers file is refused, nothing applied: the row `consent` holds \"{rows['consent']}\", "
                          f"not a plain affirmative ({', '.join(AFFIRMATIVE)}); a doubt taken out of the consent list "
                          f"gets its own row")
        ap = rows.get("approval")
        if ap and not self.cfg.evaluation and "stand-in" not in ap.lower() and not affirmative(ap):
            raise Refused(f"the answers file is refused, nothing applied: the row `approval` holds \"{ap}\", not an "
                          f"explicit affirmative ({', '.join(AFFIRMATIVE)}); leave the row empty until the gate is "
                          f"approved (ADA.R85)")
        consent = affirmative(rows.get("consent"))
        answers, missing = {}, []
        for n, d in sorted(doubts.items()):
            a = rows.get(str(n))
            if not a and d.get("form") == "consent" and consent:
                a, by = d.get("recommendation"), "consent"
            else:
                by = "row"
            if not a:
                missing.append(n)
                continue
            answers[n] = (a, by)
        if missing or unknown:
            raise Refused("the answers file is refused, nothing applied; ask again (ADA.R91): "
                          + (f"doubts without an answer: {', '.join(map(str, missing))}" if missing else "")
                          + (f"; rows naming no doubt: {', '.join(unknown)}" if unknown else ""))
        with Lock(self.cfg):
            return self.apply(dd, doubts, answers, rows)

    def apply(self, dd, doubts, answers, rows):
        m = G.Gate(self.cfg, self.store, self.iss, self.gate, self.project_run).inputs().model
        mgs = self.mergers()
        nums = IssueNumbers(self.store.project, self.cfg, branch_texts=[] if not self.project_run else None, out=self.store.out)
        ledger, wording, by_option = [], [], {}
        kinds = {n: self.classify(doubts[n], a, m) for n, (a, _) in answers.items()}
        for n, (k, v) in kinds.items():                               # the edits other answers invalidate
            if k == "option":
                e = next((e for e in doubts[n].get("edits") or [] if str(e.get("option")).lower() == v), None)
                by_option[n] = e or {}
        sets = {}
        for n, e in by_option.items():
            for ch in e.get("changes") or []:
                for f, val in (ch.get("set") or {}).items():
                    sets.setdefault((ch["id"], f), {})[n] = repr(val)
        invalid = {n for vs in sets.values() if len(set(vs.values())) > 1 for n in vs}
        for n in sorted(answers):
            a, _ = answers[n]
            d = doubts[n]
            k, v = kinds[n]
            row = {"doubt": n, "answer": a}
            if k == "option" and n not in invalid:
                e = by_option[n]
                changed, added = [], []
                for ch in e.get("changes") or []:
                    why = self.guard(m, mgs, d, ch["id"], ch.get("set") or {}, a)
                    if why:
                        row.setdefault("refused", []).append(self.refuse(mgs, d, why, nums))
                        continue
                    self.apply_change(mgs, ch["id"], ch.get("set") or {})
                    changed.append(ch["id"])
                for x in e.get("adds") or []:
                    mg = mgs[self.levels[0]]
                    iid = x.get("id") or mg.ident("answers", f"add/{n}/{collapse(x.get('text') or '')}")
                    mg.levels[self.levels[0]]["items"].append({**x, "id": iid})
                    added.append(iid)
                row.update(applied="prepared-edit", changed=sorted(set(changed)), added=added)
            elif k == "option" or k == "wording":
                wording.append(n)
                row["applied"] = "amendment"
            elif k == "keep":
                iss = [i for i in d.get("changes", []) + d.get("context", []) if (m.by.get(i) or {}).get("kind") == "issue"]
                for i in iss:
                    self.apply_change(mgs, i, {"answer": {"text": a, "file": self.lay.answers(self.gate),
                                                          "row": n}})
                    if m.by[i].get("iss"):
                        answer_issue_row(self.store, self.cfg, m.by[i]["iss"], a)
                row.update(applied="answer", changed=iss)
            elif k == "status":
                ch = []
                for i in d.get("changes") or []:
                    if self.guard(m, mgs, d, i, {"status": v}, a) is None:
                        self.apply_change(mgs, i, {"status": v})
                        ch.append(i)
                row.update(applied="status", changed=ch)
            elif k == "ruling":
                for lv in v:
                    rel = self.lay.ruling(lv)
                    doc = self.load(rel, {}) or {}
                    doc.setdefault("level", lv)
                    rs = [r for r in doc.get("rulings") or [] if not (r.get("gate") == self.gate.upper()
                                                                       and r.get("row") == n)]
                    rs.append({"gate": self.gate.upper(), "row": n, "question": d["question"], "text": a,
                               "items": list(d.get("changes") or [])})
                    doc["rulings"] = rs
                    self.store.write(rel, dump_yaml(doc))
                row["applied"] = "ruling"
            elif k == "party":
                party, q = v
                text = f"Asked of {party} at {self.gate.upper()} (doubt {n}): {q}"
                iss = nums.raise_issue(self.store, text, f"archdef answers {self.gate}", owner=party)
                mg = mgs[self.levels[0]]
                iid = mg.ident("answers", f"party/{n}")
                mg.levels[self.levels[0]]["items"].append({"id": iid, "kind": "issue", "subtype": "gap", "iss": iss,
                                                           "text": text, "party": party,
                                                           "concerns": list(d.get("changes") or [])})
                row.update(applied="other-party", issue=iid, party=party)
            ledger.append(row)
        for mg in mgs.values():
            mg.write()
        if wording:
            self.amend(m, doubts, answers, wording, ledger, nums)
        approval = self.approve(rows)
        for r in ledger:
            ref = r.pop("refused", None)
            if ref:
                r["applied"] = "refused" if not r.get("changed") else r["applied"]
            for k in ("changed", "added"):
                if k in r and not r[k]:
                    r.pop(k)
        led = {"gate": self.gate, "answers": self.lay.answers(self.gate), "rows": ledger}
        if approval:
            led.update(approval)
        if self.gate == "g1":
            from archdef.levels import take_snapshot
            led["snapshot"] = take_snapshot(self.cfg, self.store, self.iss.run.dir / "snapshot-g1")
        self.store.write(self.lay.applied(self.gate), dump_yaml(led))
        self.checks_again()
        return {"answers": len(ledger), "amendment batches": self.batches if wording else 0,
                "refused": len(self.refusals), "approved": len(led.get("approved") or []),
                "left draft": len(led.get("left_draft") or [])}

    # ---- ADA.R81: one amendment call per batch
    def amend(self, m, doubts, answers, wording, ledger, nums):
        from archdef.levels import forms_text, task_text
        groups = []
        for n in wording:
            d = doubts[n]
            key = {f"c:{d['cluster']}"} if d.get("cluster") else set(d.get("changes") or []) or {f"n:{n}"}
            hit = [g for g in groups if g[0] & key]
            merged = (set().union(key, *(g[0] for g in hit)), sorted({n}.union(*(g[1] for g in hit))))
            groups = [g for g in groups if g not in hit] + [merged]
        task, kinds = task_text("amend")
        calls = []
        for i, (_, ns) in enumerate(sorted(groups, key=lambda g: g[1])):
            show = [{"number": n, "question": doubts[n]["question"], "changes": doubts[n].get("changes"),
                     "answer": answers[n][0]} for n in ns]
            items = sorted({x for n in ns for x in doubts[n].get("changes") or []})
            its = [{k: v for k, v in (m.by.get(x) or m.tree.by.get(x) or {}).items() if not k.startswith("_")}
                   for x in items]
            calls.append((ns, Call(reply_schema=reply_schema("amend"), name=f"{self.gate}-amend-{i + 1}", kind="amend", level=self.levels[0],
                                   stage="amend", system=PKG / "prompts/system.md",
                                   render=lambda _w, show=show, its=its: (task + "\n" + forms_text(kinds), [
                                       ("answers.yaml", dump_yaml({"answers": show})),
                                       ("items.yaml", dump_yaml({"items": its}))]))))
        self.batches = len(calls)
        replies = self.iss.issue_all([c for _, c in calls])
        mgs = self.mergers()
        for ns, c in calls:
            rep = replies.get(c.name) or {}
            union = {"number": ns[0], "changes": sorted({x for n in ns for x in doubts[n].get("changes") or []})}
            rows = {r["doubt"]: r for r in ledger if r["doubt"] in ns}
            for it in rep.get("items") or []:
                iid = it.get("id")
                fields = {k: v for k, v in it.items() if k not in ("id", "key")}
                owner = next((n for n in ns if iid in (doubts[n].get("changes") or [])), ns[0])
                if not iid or iid not in (m.by.keys() | m.tree.by.keys()):
                    if not any(re.search(r"\badd", answers[n][0], re.I) for n in ns):
                        rows[owner].setdefault("refused", []).append(self.refuse(
                            mgs, union, "adds an item its answer does not require", nums))
                        continue
                    mg = mgs[self.levels[0]]
                    nid = mg.ident("answers", f"amend/{c.name}/{it.get('key') or collapse(it.get('text') or '')}")
                    mg.levels[self.levels[0]]["items"].append({**fields, "id": nid})
                    rows[owner].setdefault("added", []).append(nid)
                    continue
                why = self.guard(m, mgs, union, iid, fields, answers[owner][0])
                if why:
                    rows[owner].setdefault("refused", []).append(self.refuse(mgs, union, why, nums))
                    continue
                self.apply_change(mgs, iid, fields)
                rows[owner].setdefault("changed", []).append(iid)
            tree = rep.get("tree") if isinstance(rep.get("tree"), dict) else {}
            for iid, fields in (tree.get("fields") or {}).items():     # CA-9, finding 5 c: an element's fields
                if not isinstance(fields, dict):
                    continue
                owner = next((n for n in ns if iid in (doubts[n].get("changes") or [])), ns[0])
                why = self.guard(m, mgs, union, iid, fields, answers[owner][0])
                if why:
                    rows[owner].setdefault("refused", []).append(self.refuse(mgs, union, why, nums))
                    continue
                self.apply_change(mgs, iid, fields)
                rows[owner].setdefault("changed", []).append(iid)
        for mg in mgs.values():
            mg.write()

    # ---- ADA.R85, ADA.R86
    def approve(self, rows):
        t = rows.get("approval")
        if not t:
            self.lines.append("- No approval row: no status changed")
            return {}
        stand = "stand-in" in t.lower()
        if self.cfg.evaluation and not stand:
            self.lines.append("- Evaluation mode: the approval row is not a stand-in's, marked as such; no status "
                              "changed (ADA.R86)")
            return {}
        if not self.cfg.evaluation and stand:
            self.lines.append("- A stand-in's approval row in a project run: no status changed (ADA.R85)")
            return {}
        m = G.Gate(self.cfg, self.store, self.iss, self.gate, self.project_run).inputs().model
        hold = {}
        for i in m.open_issues():
            for c in i.get("concerns") or []:
                hold.setdefault(c, set()).add(i["id"])
        own = [it for it in m.own() if (it.get("level") or "system") in self.levels and it.get("kind") != "issue"
               and it.get("status") not in ("rejected", "superseded")]
        draft_dec = {it["id"] for it in own if it.get("kind") == "decision" and it["id"] in hold}
        approved, left = [], []
        for it in own:
            by = set(hold.get(it["id"], set()))
            by |= {t for t in G.links(it) if t in draft_dec}
            if by:
                left.append({"id": it["id"], "held_by": sorted(by)})
            else:
                approved.append(it["id"])
        mgs = self.mergers()
        for i in approved:
            self.apply_change(mgs, i, {"status": "approved"})
        for mg in mgs.values():
            mg.write()
        who = "stand-in" if stand else "project-authority"
        self.lines.append(f"- Approval ({who}): {len(approved)} items approved, {len(left)} left draft"
                          + (" (stand-in approvals, reported as information by the check Approval record)"
                             if stand else ""))
        for x in left:
            self.lines.append(f"  - {x['id']} left draft, held by {', '.join(x['held_by'])}")
        return {"approval": {"by": who, "row": "approval", "text": t}, "approved": sorted(approved),
                "left_draft": sorted(left, key=lambda x: x["id"])}

    # ---- ADA.R121
    def checks_again(self):
        from archdef import correct
        from archdef.checks import run as CR
        from archdef.cli import check_inputs
        inp = check_inputs(self.store.project, self.cfg, self.store.out)
        res = CR.run(inp)
        out = correct.failures(None, res, inp.model)
        self.store.write(self.lay.failures(), dump_yaml(out))
        fails = CR.failing_rules(res)
        self.lines.append(f"- Checks after the answers: {'failing ' + ', '.join(fails) if fails else 'every rule passes or is held'}"
                          f" ({self.lay.failures()})")
        for k, v in res["info"].items():
            if v:
                self.lines.append(f"  - information {k}: {len(v)}")


# ---------------------------------------------------------------------------------------------- G1 proposals

# The one place of the reading of `all: recommendation` for `<section> Q0` (agreed with the syr agent, 2026-12-15):
# `all` answers Q0 with `y`; an explicit Q0 line wins.
ALL_COVERS_Q0 = True


def syr_issue_of(row, unit, rid):
    """D-11 B: a row of syr's issues list raised on a proposal of the unit that answers the request: the row names
    `request <id>` and was raised at `proposals-<unit> Q<k>` (matched together, never by a bare identifier)."""
    return f"`request {rid}`" in row["text"] and re.search(rf"(^|\s)proposals-{re.escape(unit)} Q\d+\b", row["text"])


LINE_FORMS = (re.compile(r"^(\S+) Q(\d+)([a-z])$"), re.compile(r"^(\S+) Q(\d+): (.+)$"),
              re.compile(r"^all: recommendation$"), re.compile(r"^(\S+) sha256: ([0-9a-f]{12})$"))


def parse_proposals(text):
    """-> (sections {unit: sha12}, answered {(unit, k)}, all_token, bad lines) in the agreed forms (D-10, D-11)."""
    secs, answered, every, bad = {}, set(), False, []
    for n, ln in enumerate(text.splitlines(), 1):
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        m = LINE_FORMS[3].match(s)
        if m:
            secs[m.group(1)] = m.group(2)
            continue
        if LINE_FORMS[2].match(s):
            every = True
            continue
        m = LINE_FORMS[0].match(s) or LINE_FORMS[1].match(s)
        if m and m.group(2) == "0" and (LINE_FORMS[1].match(s) or m.group(3) not in ("y", "n")):
            bad.append(f"line {n}: {s[:60]} (Q0 takes only y or n)")
            continue
        if m:
            answered.add((m.group(1), int(m.group(2))))
            continue
        bad.append(f"line {n}: {s[:60]}")
    return secs, answered, every, bad


def proposal_choices(text):
    """-> {(unit, k): option letter, or "text" for an answer in words} of the answers file of the proposals (D-10)."""
    out = {}
    for ln in text.splitlines():
        s = ln.strip()
        m = LINE_FORMS[0].match(s)
        if m:
            out[(m.group(1), int(m.group(2)))] = m.group(3)
            continue
        m = LINE_FORMS[1].match(s)
        if m:
            out[(m.group(1), int(m.group(2)))] = "text"
    return out


def stand_in_statuses(cfg, store, secs, text):
    """ADA.R104 in evaluation mode with `stand_in` proposals (ADA.R48; CA-14): the answers read by script, no call of
    the `syr` agent. Each section's hash line must be the SHA-256 of its request file (D-11). -> {(unit, request,
    proposal): status}: a approved, b rejected, c or an answer in words draft with an issue (the request's issue stays
    open); a question left unanswered takes Q0: y approves the set except the proposals answered c, n approves none."""
    choice = proposal_choices(text)
    stale = []
    out = {}
    for u in sorted(secs):
        _, q, sha = G.stand_in_questions(cfg, store, u)
        if not sha.startswith(secs[u]):
            stale.append(u)
            continue
        q0 = choice.get((u, 0))
        for x in q.get("questions") or []:
            k = int(str(x["id"])[1:])
            if k == 0:
                continue
            c = choice.get((u, k))
            st = {"a": "approved", "b": "rejected"}.get(c, "draft" if c else ("approved" if q0 == "y" else "draft"))
            if q0 == "n" and st == "approved":
                st = "draft"                                               # Q0 n approves none
            for rid in x.get("requests") or []:
                out[(u, rid, x["items"][0])] = st
    if stale:
        raise Refused(f"the request files of units {', '.join(stale)} changed since the page: their sha256 lines do not "
                      "match (D-11); nothing applied, run the gate again")
    return out


def syr_statuses(cfg, store, run, rel, project_run, echo):
    """(2) syr applies the file (P4, D-7, D-9); (3) the statuses syr recorded, read through the input adapter (ADA.R12).
    -> (already applied, {proposal: status}, live stated rows, syr's issues rows)."""
    from archdef import inputs as IN
    cmd = list((cfg.get("syr") or {}).get("command") or [])
    if not cmd:
        raise Refused("syr.command is not configured: the G1 proposals are applied by `syr answers proposals`")
    r = subprocess.run(cmd + ["answers", "proposals", "--file", rel], cwd=str(cfg.project), capture_output=True,
                       text=True)
    (run.dir / "syr-answers.log").write_text(f"exit {r.returncode}\n{r.stdout}{r.stderr}", encoding="utf-8")
    if r.returncode != 0:
        raise Refused(f"syr refused the G1 proposals file, nothing applied (D-7): {(r.stderr or r.stdout).strip()}")
    already = "already applied" in (r.stdout + r.stderr).lower()
    echo(f"syr answers proposals: {'already applied' if already else 'applied'}")
    form, *_ = IN.run(cfg, store, project_run=project_run)
    status = {p["id"]: p.get("status") for a in form.get("areas") or [] for p in a.get("proposals") or []}
    live = {row["id"] for a in form.get("areas") or [] for row in a.get("rows") or []
            if row.get("status") not in ("rejected", "superseded")}
    return already, status, live, IN.syr_issues(cfg)


def apply_proposals(cfg, store, run, project_run, echo=print):
    from archdef import gitops, inputs as IN
    from archdef.cli import check_inputs
    lay = Layout(cfg)
    rel = lay.proposals()
    # (1) every check of archdef's own part before syr (D-12 point 1)
    if project_run:
        gitops.require_branch(cfg, "answers")                                       # ADA.R96
        if gitops.git(cfg.project, "ls-files", "--error-unmatch", rel).returncode or \
                gitops.git(cfg.project, "diff", "--quiet", "HEAD", "--", rel).returncode:
            raise Refused(f"{rel} is not committed as it is (ADA.R88, D-9)")
    text = store.read(rel)
    if text is None:
        raise Refused(f"no G1 proposals answers file {rel}")
    secs, answered, every, bad = parse_proposals(text)
    if bad:
        raise Refused("the G1 proposals file holds lines in no agreed form (D-10): " + "; ".join(bad))
    if not secs:
        raise Refused("the G1 proposals file holds no sha256 line (D-11, D-13)")
    units = G.request_units(cfg, store)
    stray = sorted(set(secs) - set(units)) + sorted({u for u, _ in answered} - set(units))
    if stray:
        raise Refused(f"sections that are no unit of a request file of the thread (D-10): {', '.join(sorted(set(stray)))}")
    nohash = sorted({u for u, _ in answered} - set(secs))
    if nohash:
        raise Refused(f"sections without their sha256 line (D-11): {', '.join(nohash)}")
    unanswered = []                                       # D-7: every question answered, or the set token
    stand = G.stand_in(cfg)                                # ADA.R104, ADA.R48: the answers read by script (CA-14)
    for u in sorted(secs):
        q = G.stand_in_questions(cfg, store, u)[1] if stand else IN.syr_review(cfg, u)[0]
        for x in (q or {}).get("questions") or []:
            k = int(str(x.get("id"))[1:])
            if (u, k) in answered:
                continue
            if every and (x.get("recommendation") or (k == 0 and ALL_COVERS_Q0)):
                continue
            unanswered.append(f"{u} Q{k}")
    if unanswered:
        raise Refused(f"questions left unanswered (D-7), nothing applied; ask them again: {', '.join(unanswered)}")
    m = check_inputs(store.project, cfg, store.out).model
    reqs = {}
    for u in secs:
        doc = load_yaml(store.read(lay.requests(u)), text=True) or {}
        for r in doc.get("requests") or []:
            reqs[r["id"]] = (u, r)
    issues = {it.get("request"): it for it in m.items if it.get("kind") == "issue" and it.get("request")}
    missing = [rid for rid, (u, r) in reqs.items() if rid not in issues and (r.get("waiting") or r.get("proposals"))]
    if missing:
        raise Refused(f"no open-request issue for the requests {', '.join(sorted(missing))} (ADA.R46)")
    st_in = stand_in_statuses(cfg, store, secs, text) if stand else None
    with Lock(cfg):                                                                   # ADA.R120
        if stand:
            already, status, live, syr_issues = False, {}, set(), []
            echo("stand-in proposals: the answers read by script, no syr call (ADA.R104)")
        else:
            already, status, live, syr_issues = syr_statuses(cfg, store, run, rel, project_run, echo)
        from archdef.levels import Merger
        mg = Merger(cfg, store, run, "system", project_run)
        nums_rows, rows, released, kept = [], [], [], []
        for u in sorted(secs):
            q = None if stand else IN.syr_review(cfg, u)[0]
            got = {x.get("id"): x for x in (q or {}).get("requests") or []}
            for rid, (uu, req) in sorted(reqs.items()):
                if uu != u:
                    continue
                stat = (lambda p, u=u, rid=rid: st_in.get((u, rid, p))) if stand else status.get
                a = (got.get(rid) or {}).get("answer") or {}         # syr: {proposals} | {covered_by: {id, sid}} | {none}
                props = list(a.get("proposals") or req.get("proposals") or [])
                cov = a.get("covered_by")
                # D-15 (2), (6): `{id, sid}`; `sid: null` names a proposal (approved in syr's graph files, any unit),
                # a `sid` a stated row
                cov_prop = isinstance(cov, dict) and "sid" in cov and cov.get("sid") is None
                cov = cov.get("id") if isinstance(cov, dict) else cov
                _, iss = mg.find(issues[rid]["id"]) if rid in issues else (None, None)
                for p in props:
                    if stat(p) == "rejected":
                        al = mg.levels["system"].get("allocated") or []
                        mg.levels["system"]["allocated"] = [x for x in al if x["id"] != p]
                if props and all(stat(p) == "approved" for p in props):
                    ans = f"Answered at G1: proposals {', '.join(props)} approved."
                elif cov and not cov_prop and cov in live:
                    ans = f"Answered at G1: covered by the live stated row {cov}."
                elif cov and stat(cov) == "approved" and (cov_prop or cov not in live):
                    ans = f"Answered at G1: covered by the approved proposal {cov}."    # ADA.R104
                else:
                    ans = None
                if ans and iss is not None:
                    iss["answer"] = {"text": ans, "file": rel}
                    answer_issue_row(store, cfg, iss.get("iss"), ans)
                    released.append(rid)
                    rows.append({"answer": ans, "applied": "answer", "changed": [iss["id"]]})
                    continue
                kept.append(rid)
                cite = [s["number"] for s in syr_issues if syr_issue_of(s, u, rid)] if any(
                    stat(p) == "draft" for p in props) else []
                if iss is not None and cite:
                    iss["syr_issue"] = sorted(set(cite))
                    if "(syr issue" not in iss.get("text", ""):
                        iss["text"] = f"{iss['text']} (syr issue {', '.join(sorted(set(cite)))})"
                none = a.get("none")
                why = ("answered none: " + str(none.get("reason") if isinstance(none, dict) else none)) if none else (
                    "a proposal stays draft" if props else "no proposal approved")
                rows.append({"answer": f"Request {rid} left open: {why}.", "applied": "answer"})
        mg.write()
        led = {"gate": "g1-proposals", "answers": rel, "rows": rows}
        store.write(lay.applied("g1-proposals"), dump_yaml(led))
        g1 = store.read(lay.applied("g1"))
        if g1:                                     # ADA.R43: the snapshot as the G1 answers, proposals with them, left it
            from archdef.levels import take_snapshot
            d = load_yaml(g1, text=True) or {}
            d["snapshot"] = take_snapshot(cfg, store, run.dir / "snapshot-g1")
            store.write(lay.applied("g1"), dump_yaml(d))
    return {"syr": "not called, the stand-in answers read by script (ADA.R104), no syr call" if stand else
            "already applied" if already else "applied", "released": released, "left open": kept}
