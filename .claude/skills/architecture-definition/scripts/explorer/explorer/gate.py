"""The gate view (specification §4, §5; EXP.R10 to EXP.R26, EXP.R45 to EXP.R52): the doubts file read, the values the
file lacks derived and marked, the groups, clusters, ranks, consent list, load bound and words to read, the
proposals, the answers and the ledger of the gate before.

Doubts file (`gate/<gate>-doubts.yaml`), as the capability writes it (specification §4.4; ADA.R72):

  gate: G1
  clusters: [{id, question}]            the question of each cluster, where the consolidation wrote one
  doubts:
  - number: D-1                         the row of the answers file
    question, recommendation, reason: <text>
    options: [<text> | {label, text, edit: {text, changes: [id], adds: [id | {kind, text}]}}]
    edits: [{option: <label>, text, changes, adds}]      the prepared edits, where not on the options
    changes: [id]   context: [id]       the items the answer changes; the items named as context
    spread: <n>   class: major|minor   group: <group>   rank: <n>   form: full|consent
    cluster: <id>   cause: <cause>   decision: <id>
    rulings: [{gate, row, text, date}]  against_ruling: {gate, row, text, date, why}
    evidence: [{passage: id} | {register: ref, text} | {placed: id, text} | {text, section}]
  withdrawn: [{number, question, reason}]

A file in the trial's form holds `items` (changed and context items together) and none of spread, class, group, rank
and form: the explorer derives them (specification §4.4) and marks each derived value.
"""
import re
from collections import Counter, defaultdict

from explorer.model import TREE_KINDS, as_list
from explorer.text import count_words, plain

def _msg_item(msg):
    """The item a failure message of the architecture-definition driver starts with (its identifier), or None."""
    m = re.match(r"([A-Z0-9]{6})\b", str(msg))
    return m.group(1) if m else None


GROUPS = [  # key, name on the page, the view it leads to, the mode of that view (specification §4.1)
    ("requirements", "Requirements and allocation", "Context and allocation", "alloc"),
    ("elements", "Elements and interfaces", "Interfaces", "ifaces"),
    ("behaviour", "Behaviour", "Scenarios", "scen"),
    ("decisions", "Decisions", "Decision card", "decision"),
    ("holds", "Holds, contradictions and requests", "Trace view", "trace"),
]
GROUP_ALIAS = {"2": "requirements", "requirements": "requirements", "allocation": "requirements",
               "requirements and allocation": "requirements", "3": "elements", "elements": "elements",
               "interfaces": "elements", "elements and interfaces": "elements", "4": "behaviour",
               "behaviour": "behaviour", "behavior": "behaviour", "scenarios": "behaviour", "5": "decisions",
               "decisions": "decisions", "holds": "holds", "requests": "holds",
               "holds, contradictions and requests": "holds", "contradictions": "holds"}
CAUSES = {  # cause as written -> cause as named (specification §4.4 `cause`)
    None: "agent's note", "note": "agent's note", "agent": "agent's note", "check": "check failure",
    "check failure": "check failure", "contradiction": "contradiction with the source",
    "unstated-scenario": "operational scenario the source does not state",
    "scenario not stated": "operational scenario the source does not state",
    "project-wide": "project-wide decision", "project-wide decision": "project-wide decision",
    "open-request": "request of proposals", "request": "request of proposals", "lead": "the lead",
    "old-decision": "old decision completed", "several-elements": "allocation on several elements",
    "info-case": "information case of the checks", "hsi-overlap": "overlapping interfaces"}
MAJOR_CAUSES = {"project-wide decision", "contradiction with the source",
                "operational scenario the source does not state"}
HOLD_CAUSES = {"contradiction with the source", "request of proposals", "check failure"}
KIND_GROUP = {"requirement": "requirements", "parameter": "requirements", "element": "elements",
              "external": "elements", "interface": "elements", "context": "behaviour", "scenario": "behaviour",
              "decision": "decisions", "issue": "holds", "passage": "holds"}
FORMS = ("keep", "change", "reject")
DATE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")


def num_key(n):
    m = re.search(r"(\d+)\s*$", str(n))
    return (int(m.group(1)) if m else 10 ** 6, str(n))


def norm_row(n):
    return str(n).strip().upper().replace(" ", "")


# ---------------------------------------------------------------------- answers files
def read_answers(text):
    """An answers file: Markdown table rows `| row | answer | [date] |`, verbatim; the date of a row from its third
    column, else from a line `Date: YYYY-MM-DD` of the file. -> {row: {text, date}}, file date."""
    fdate = None
    rows = {}
    for ln in text.splitlines():
        m = re.match(r"^\s*\**date\**\s*:\s*\**\s*(\d{4}-\d{2}-\d{2})", ln, re.I)
        if m and not fdate:
            fdate = m.group(1)
        if not ln.strip().startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cells) < 2 or set(cells[0]) <= set("-: ") or cells[0].lower() in ("doubt", "row", "proposal", "item"):
            continue
        date = None
        if len(cells) >= 3 and DATE.fullmatch(cells[-1] or ""):
            date = cells[-1]
            cells = cells[:-1]
        ans = " | ".join(cells[1:]).strip()
        if ans:
            rows[norm_row(cells[0])] = {"row": cells[0], "text": ans, "date": date}
    for r in rows.values():
        r["date"] = r["date"] or fdate
    return rows, fdate


def answer_form(text):
    t = str(text or "")
    m = re.search(r"\b(keep|change|reject|open|consent)\w*", t[:80], re.I)
    f = m.group(1).lower() if m else "other"
    party = None
    if f == "open" or re.search(r"\bask(?:s|ed)?\b", t, re.I):
        pm = re.search(r"\bask(?:s|ed)?\s+(?:the\s+)?([^.;:,()]+)", t, re.I)
        if pm:
            party = pm.group(1).strip()
            f = "open" if f in ("open", "other") else f
    return f, party


# ---------------------------------------------------------------------- gate
class Gate:
    def __init__(self, inputs, model, reader, scanner):
        self.inp, self.m, self.reader, self.sc = inputs, model, reader, scanner
        self.bound = inputs.bound
        self.gate = inputs.gate
        self.derived = Counter()       # field -> doubts whose value was derived
        self.ignored_spread = 0        # doubts of a file in the trial's form whose `spread` was counted otherwise
        self.findings = []
        self.doubts, self.withdrawn, self.clusters = [], [], {}
        if inputs.doubts:
            self._doubts(reader.yaml(inputs.doubts, "doubts"))
        self.answers, self.answers_date = ({}, None)
        if inputs.answers:
            self.answers, self.answers_date = read_answers(reader.text(inputs.answers, "answers"))
        self.earlier = []
        for p in inputs.earlier_answers:
            rows, d = read_answers(reader.text(p, "earlier_answers"))
            self.earlier.append({"file": p.name, "rows": rows, "date": d})
        self._ledgers()
        self._rulings()
        self._proposals()
        self._checks()
        self._sample()
        self._apply_answers()

    # ------------------------------------------------------------------ doubts
    def _ids(self, xs):
        out = []
        for x in as_list(xs):
            r = self.m.resolve(str(x))
            out.append(r or str(x))
        return out

    def _option(self, o, i, edits):
        if isinstance(o, dict):
            label = str(o.get("label") or o.get("name") or "abcdefgh"[i])
            text = o.get("text") or ""
            edit = o.get("edit")
        else:
            label, text, edit = "abcdefgh"[i], str(o), None
            m = re.match(r"^\s*([a-h])[\.\)]\s+(.*)$", text, re.S)
            if m:
                label, text = m.group(1), m.group(2)
        if edit is None:
            edit = edits.get(label.lower()) or edits.get(str(i + 1))
        if isinstance(edit, dict):
            edit = {"text": edit.get("text") or "", "changes": self._ids(edit.get("changes")),
                    "adds": [a if isinstance(a, dict) else (self.m.resolve(str(a)) or str(a))
                             for a in as_list(edit.get("adds"))]}
        elif isinstance(edit, str):
            edit = {"text": edit, "changes": [], "adds": []}
        return {"label": label, "text": str(text), "edit": edit}

    @staticmethod
    def _rec_index(rec, opts):
        r = " ".join(str(rec or "").split())
        if not r or not opts:
            return None
        m = re.match(r"^\(?([a-h])\b[\.\):]?(\s|$)", r, re.I)
        if m:
            for i, o in enumerate(opts):
                if o["label"].lower() == m.group(1).lower():
                    return i
        m = re.match(r"^option\s+(\d)", r, re.I)
        if m and int(m.group(1)) <= len(opts):
            return int(m.group(1)) - 1
        low = r.lower()
        for i, o in enumerate(opts):
            t = " ".join(o["text"].split()).lower()
            if t and (t.startswith(low[:40]) or low.startswith(t[:40])):
                return i
        best, bi = 0.0, None
        rw = set(re.findall(r"\w+", low))
        for i, o in enumerate(opts):
            ow = set(re.findall(r"\w+", o["text"].lower()))
            if rw and ow:
                j = len(rw & ow) / len(rw | ow)
                if j > best:
                    best, bi = j, i
        return bi if best >= 0.35 else None

    def _doubts(self, doc):
        self.file_gate = doc.get("gate")
        for c in doc.get("clusters") or []:
            if isinstance(c, dict) and c.get("id"):
                self.clusters[str(c["id"])] = {"id": str(c["id"]), "question": c.get("question")}
        raw = [d for d in doc.get("doubts") or [] if isinstance(d, dict)]
        elems = {i for i, it in self.m.items.items() if it.get("kind") in ("element", "external")}
        ds = []
        for d in raw:
            n = str(d.get("number") or f"D-{len(ds) + 1}")
            edits = {}
            for e in as_list(d.get("edits")):
                if isinstance(e, dict):
                    edits[str(e.get("option") or "").lower()] = e
            opts = [self._option(o, i, edits) for i, o in enumerate(as_list(d.get("options")))]
            x = {"n": n, "q": d.get("question") or "", "opts": opts, "rec": d.get("recommendation") or "",
                 "why": d.get("reason") or "", "cause": CAUSES.get(d.get("cause"), str(d.get("cause"))),
                 "decision": d.get("decision"), "derived": [], "rulings": [], "against": None,
                 "evidence": [], "cluster": str(d["cluster"]) if d.get("cluster") else None}
            x["rec_i"] = self._rec_index(x["rec"], opts)
            x["lacks"] = [p for p, ok in (("question", x["q"]), ("two options", len(opts) >= 2),
                                          ("recommendation", x["rec"]), ("reason", x["why"])) if not ok]
            # changed and context items (specification §4.4)
            if "changes" in d:
                x["changes"] = self._ids(d.get("changes"))
                x["context"] = self._ids(d.get("context"))
            else:
                items = self._ids(d.get("items"))
                known = [i for i in items if i in self.m.items or i in self.m.passages]
                ch = [i for i in known if i not in elems] or known
                x["changes"] = ch
                x["context"] = [i for i in known if i not in ch]
                x["derived"].append("changes")
                self.derived["changes"] += 1
            x["changes"] = list(dict.fromkeys(x["changes"]))
            for r in as_list(d.get("rulings")):
                if isinstance(r, dict):
                    x["rulings"].append({k: r.get(k) for k in ("gate", "row", "text", "date")})
            if isinstance(d.get("against_ruling"), dict):
                a = d["against_ruling"]
                x["against"] = {k: a.get(k) for k in ("gate", "row", "text", "date", "why")}
            for e in as_list(d.get("evidence")):
                x["evidence"].append(self._evidence(e))
            for k in ("spread", "class", "group", "rank", "form"):
                x["file_" + k] = d.get(k)
            if "changes" not in d and d.get("spread") is not None:
                # a file in the trial's form counts its spread over all the items it names, context items included:
                # not the spread of specification §4.2; derived again from the derived changes (§4.4)
                x["file_spread"] = None
                self.ignored_spread += 1
            # unresolved identifiers (EXP.R6)
            where = f"doubt {n}"
            for t in [x["q"], x["rec"], x["why"]] + [o["text"] for o in opts] + \
                    [(o["edit"] or {}).get("text") for o in opts] + [r.get("text") for r in x["rulings"]]:
                self.sc.scan(t, where)
            for i in as_list(d.get("changes")) + as_list(d.get("context")) + as_list(d.get("items")):
                if self.m.resolve(str(i)) is None:
                    self.sc.unresolved.setdefault(str(i), [])
                    if where not in self.sc.unresolved[str(i)]:
                        self.sc.unresolved[str(i)].append(where)
            ds.append(x)
        for w in doc.get("withdrawn") or []:
            if isinstance(w, dict):
                self.withdrawn.append({"n": str(w.get("number") or ""), "q": w.get("question") or "",
                                       "why": w.get("reason") or ""})
                self.sc.scan(w.get("question"), f"withdrawn {w.get('number')}")
        self._classify(ds)
        self.doubts = ds

    def _evidence(self, e):
        if isinstance(e, str):
            r = self.m.resolve(e)
            e = {"passage": e} if r in self.m.passages else {"item": e} if r else {"text": e}
        out = {"kind": "text", "text": e.get("text"), "section": e.get("section"), "ref": None}
        if e.get("passage"):
            p = self.m.passages.get(str(e["passage"]))
            out.update(kind="passage", ref=str(e["passage"]), section=(p or {}).get("section") or e.get("section"),
                       text=(p or {}).get("text") or e.get("text"), unresolved=p is None)
        elif e.get("register"):
            out.update(kind="register", ref=str(e["register"]))
        elif e.get("placed"):
            out.update(kind="placed", ref=str(e["placed"]), text=e.get("text") or self.m.label(str(e["placed"]), 200))
        elif e.get("item"):
            out.update(kind="item", ref=str(e["item"]))
        return out

    def _classify(self, ds):
        m, thr = self.m, self.bound["class_threshold"]
        for x in ds:
            sp = m.spread(x["changes"])
            x["dep_ids"] = sp - set(x["changes"])
            by = Counter((m.kind(i), m.level(i)) for i in x["dep_ids"])
            x["deps"] = sorted([[k, lv, c] for (k, lv), c in by.items()], key=lambda r: (-r[2], r[0], r[1]))
            if x["file_spread"] is not None:
                x["spread"] = int(x["file_spread"])
            else:
                x["spread"] = len(sp)
                x["derived"].append("spread")
                self.derived["spread"] += 1
            why = []
            if x["cause"] == "project-wide decision" or x["decision"]:
                why.append("project-wide decision")
            if x["cause"] == "contradiction with the source":
                why.append("contradiction with the source")
            if x["cause"] == "operational scenario the source does not state":
                why.append("operational scenario the source does not state")
            if x["against"]:
                why.append("recommendation against a ruling of an earlier gate")
            if x["spread"] >= thr:
                why.append(f"spread {x['spread']}, at or above the threshold of {thr} items")
            x["why_major"] = why
            if x["file_class"] in ("major", "minor"):
                x["cls"] = x["file_class"]
            else:
                x["cls"] = "major" if why else "minor"
                x["derived"].append("class")
                self.derived["class"] += 1
            g = GROUP_ALIAS.get(str(x["file_group"]).lower()) if x["file_group"] is not None else None
            if g:
                x["group"] = g
            else:
                if x["cause"] in HOLD_CAUSES:
                    g = "holds"
                else:
                    c = Counter(KIND_GROUP.get(m.kind(i), "holds") for i in x["changes"])
                    order = [k for k, *_ in GROUPS]
                    g = sorted(c.items(), key=lambda kv: (-kv[1], order.index(kv[0])))[0][0] if c else "holds"
                x["group"] = g
                x["derived"].append("group")
                self.derived["group"] += 1
        ranked = all(x["file_rank"] is not None for x in ds)
        if ranked:
            ds.sort(key=lambda x: (int(x["file_rank"]), num_key(x["n"])))
            for x in ds:
                x["rank"] = int(x["file_rank"])
        else:
            ds.sort(key=lambda x: (x["cls"] != "major", -x["spread"], num_key(x["n"])))
            for r, x in enumerate(ds, 1):
                x["rank"] = r
                x["derived"].append("rank")
            self.derived["rank"] += len(ds)
        formed = all(x["file_form"] in ("full", "consent") for x in ds)
        for i, x in enumerate(ds):
            if formed:
                x["form"] = x["file_form"]
            else:
                x["form"] = "full" if i < self.bound["full_form"] else "consent"
                x["derived"].append("form")
        if not formed:
            self.derived["form"] += len(ds)

    # ------------------------------------------------------------------ the rest of the gate's inputs
    def _ledgers(self):
        self.ledgers = []
        self.changed_since = defaultdict(list)    # item -> [{gate, row}]
        self.item_answers = defaultdict(list)     # item -> [{gate, row, text, date}]
        for p in self.inp.ledgers:
            doc = self.reader.yaml(p, "ledgers")
            # a ledger that does not state its gate is, on a page of G2, the ledger of the gate before
            g = str(doc.get("gate") or "").upper() or ({"G2": "G1"}.get(self.gate))
            rows = []
            for r in doc.get("rows") or doc.get("answers") or doc.get("doubts") or []:
                if not isinstance(r, dict):
                    continue
                row = {"row": str(r.get("doubt") or r.get("row") or ""), "answer": r.get("answer") or "",
                       "outcome": r.get("outcome") or "", "changed": self._ids(r.get("changed") or r.get("edited")),
                       "added": self._ids(r.get("added") or r.get("new")), "party": r.get("party"),
                       "issue": (self.m.resolve(str(r.get("issue") or r.get("open-issue")))
                                 or r.get("issue") or r.get("open-issue")),
                       "date": r.get("date") or doc.get("date"), "why": r.get("why")}
                if not row["date"]:
                    for e in self.earlier:
                        if norm_row(row["row"]) in e["rows"]:
                            row["date"] = e["rows"][norm_row(row["row"])]["date"]
                rows.append(row)
                if g != self.gate:
                    for i in row["changed"] + row["added"]:
                        self.changed_since[i].append({"gate": g, "row": row["row"]})
                    for i in row["changed"] + row["added"]:
                        self.item_answers[i].append({"gate": g, "row": row["row"], "text": row["answer"],
                                                     "date": row["date"], "outcome": row["outcome"]})
                self.sc.scan(row["answer"], f"ledger {g} {row['row']}")
            self.ledgers.append({"gate": g, "file": p.name, "rows": rows, "current": g == self.gate})

    def _rulings(self):
        self.rulings = []
        for p in self.inp.rulings:
            doc = self.reader.yaml(p, "rulings")
            for r in doc.get("rulings") or []:
                if isinstance(r, dict):
                    self.rulings.append({"gate": r.get("gate"), "row": r.get("id") or r.get("row"),
                                         "text": r.get("answer") or r.get("text"), "date": r.get("date"),
                                         "items": self._ids(r.get("items")), "question": r.get("question")})

    def _proposals(self):
        self.proposals, self.prop_answers, self.prop_set = [], {}, None
        if self.inp.proposals_answers:
            rows, _ = read_answers(self.reader.text(self.inp.proposals_answers, "proposals_answers"))
            for k, v in rows.items():
                if k in ("SET", "ALL", "*", "EVERY", "ALLPROPOSALS", "THESET"):
                    self.prop_set = v
                else:
                    self.prop_answers[k] = v
        for p in self.inp.proposals:
            doc = self.reader.yaml(p, "proposals")
            # one request per file (`request`, `proposals` as entries), or the driver's form: `unit` and `requests`,
            # each with `id`, `need`, `passages`, `waiting`, `proposals` by identifier and `earlier`, the carried drafts
            # among them (D-15 of the interface agreement with the syr agent)
            reqs = [dict(r, unit=doc.get("unit")) for r in doc.get("requests") or [] if isinstance(r, dict)] \
                if isinstance(doc.get("requests"), list) else [doc]
            for r in reqs:
                self._request_proposals(r)

    def _request_proposals(self, doc):
        issue = doc.get("issue")
        if not issue and doc.get("id"):                  # the open-request issue of the request (ADA.R46)
            issue = next((i for i, it in self.m.items.items() if it.get("request") == doc["id"]), None)
        req = {"unit": doc.get("unit"), "text": doc.get("request") or doc.get("need") or "",
               "passages": [str(x) for x in as_list(doc.get("passages"))],
               "waits": self._ids(doc.get("waits") or doc.get("waiting")),
               "issue": self.m.resolve(str(issue)) if issue else None}
        self.sc.scan(req["text"], f"request of unit {req['unit']}")
        earlier = {str(x) for x in as_list(doc.get("earlier"))}
        for pr in doc.get("proposals") or []:
            if isinstance(pr, str):
                pr = {"id": pr}
            if not isinstance(pr, dict):
                continue
            pid = str(pr.get("id") or pr.get("number"))
            it = self.m.items.get(pid) or {}
            alloc = self._ids(pr.get("allocation") or pr.get("allocated-to")) or \
                as_list(it.get("allocated-to")) or as_list(it.get("element"))
            ans = self.prop_answers.get(norm_row(pid)) or self.prop_answers.get(norm_row(pr.get("number") or ""))
            self.proposals.append({"id": pid, "row": pr.get("number") or pid, "text": pr.get("text") or it.get("text") or "",
                                   "in_model": pid in self.m.items, "alloc": alloc, "request": req,
                                   "earlier": bool(pr.get("earlier")) or pid in earlier,
                                   "answer": ans, "one_by_one": bool(ans)})

    def _checks(self):
        """Check outputs (`check/failures.yaml`): failures under `failures`, or under `list` beside their counts; each
        with its rule, its item or items, and the issue or issues that hold it. Or in the form of the
        architecture-definition driver (ADA.R61): `rules: {rule: {placed|written: {failing: [message], held: {cause:
        [message "(ISS-n)"]}}}}`, a message starting with its item (CA-12 of WI-033)."""
        self.failures = []
        if self.inp.checks:
            doc = self.reader.yaml(self.inp.checks, "checks")
            if isinstance(doc, dict) and isinstance(doc.get("rules"), dict):
                fs = []
                for rule, grp in doc["rules"].items():
                    for part, g in (grp or {}).items():
                        if not isinstance(g, dict):
                            continue
                        placed = part == "placed"
                        for msg in g.get("failing") or []:
                            fs.append({"rule": rule, "item": _msg_item(msg), "placed": placed})
                        for cause, msgs in (g.get("held") or {}).items():
                            for msg in msgs or []:
                                iss = re.findall(r"\((ISS-\d+)\)\s*$", str(msg))
                                fs.append({"rule": rule, "item": _msg_item(msg), "placed": placed, "cause": cause,
                                           "issue": iss[-1] if iss else None})
            elif isinstance(doc, dict):
                fs = doc.get("failures") if isinstance(doc.get("failures"), list) else doc.get("list") or []
            else:
                fs = doc or []
            for f in fs:
                if isinstance(f, dict):
                    holds = [self.m.resolve(str(h)) or str(h) for h in as_list(f.get("issue") or f.get("held_by"))]
                    hold = holds[0] if holds else None
                    cause = f.get("cause") or ((self.m.items.get(hold) or {}).get("subtype") if hold else None)
                    self.failures.append({"rule": f.get("rule"), "item": f.get("item") or (as_list(f.get("items")) or [None])[0],
                                          "issue": hold, "cause": cause or "not held", "placed": bool(f.get("placed"))})

    def _sample(self):
        self.sample = []
        if not self.inp.sample:
            return
        doc = self.reader.yaml(self.inp.sample, "sample")
        secs = doc.get("sections") or ([{"section": doc["section"]}] if doc.get("section") else [])
        for s in secs:
            s = s if isinstance(s, dict) else {"section": s}
            sec = str(s.get("section"))
            ps = [p for p in self.m.passages.values() if str(p.get("section")) == sec]
            items = self._ids(s.get("items"))
            if not items:
                for i in self.m.order:
                    if any(isinstance(a, dict) and str(a.get("section")) == sec
                           for a in as_list(self.m.items[i].get("source"))):
                        items.append(i)
            self.sample.append({"section": sec, "what": s.get("what") or s.get("name"),
                                "passages": [p["id"] for p in ps], "items": items, "seed": doc.get("seed")})

    def _apply_answers(self):
        consent = None
        for k, v in self.answers.items():
            if k.startswith("CONSENT"):
                consent = v
        self.consent_answer = consent
        byn = {norm_row(x["n"]): x for x in self.doubts}
        for x in self.doubts:
            a = self.answers.get(norm_row(x["n"]))
            if a:
                x["answer"] = dict(a, by="row")
            elif consent and x["form"] == "consent":
                x["answer"] = dict(consent, by="consent")
            else:
                x["answer"] = None
        # a cluster is answered on the row of its lead
        for c in self.cluster_list():
            lead = byn[norm_row(c["lead"])]
            for n in c["members"]:
                d = byn[norm_row(n)]
                if not d["answer"] and lead["answer"]:
                    d["answer"] = dict(lead["answer"], by=f"cluster, row {lead['n']}")
        for x in self.doubts:
            if x["answer"]:
                f, party = answer_form(x["answer"]["text"])
                if x["answer"]["by"] == "consent":
                    f = "keep"
                for lg in self.ledgers:
                    if lg["current"]:
                        for r in lg["rows"]:
                            if norm_row(r["row"]) == norm_row(x["n"]) and (r["party"] or r["outcome"] == "open"):
                                f = "open"
                                party = r["party"] or (self.m.label(r["issue"]) if r["issue"] in self.m.items else r["issue"])
                x["answer"]["form"], x["answer"]["party"] = f, party
                for i in x["changes"]:
                    self.item_answers[i].append({"gate": self.gate, "row": x["n"], "text": x["answer"]["text"],
                                                 "date": x["answer"]["date"], "outcome": f, "current": True})
                self.sc.scan(x["answer"]["text"], f"answer {x['n']}")

    # ------------------------------------------------------------------ derived views of the gate
    def cluster_list(self):
        groups = defaultdict(list)
        for x in self.doubts:
            if x["cluster"]:
                groups[x["cluster"]].append(x)
        out = []
        for cid, xs in groups.items():
            if len(xs) < 2:
                continue
            xs.sort(key=lambda x: x["rank"])
            recs = Counter(x["rec_i"] if x["rec_i"] is not None else " ".join(x["rec"].lower().split()) for x in xs)
            main = recs.most_common(1)[0][0]
            differ = [x["n"] for x in xs if (x["rec_i"] if x["rec_i"] is not None else " ".join(x["rec"].lower().split())) != main]
            out.append({"id": cid, "question": (self.clusters.get(cid) or {}).get("question"), "lead": xs[0]["n"],
                        "members": [x["n"] for x in xs], "differ": differ})
        return out

    def entries(self):
        """The doubts as the outline shows them: a cluster as one entry at the place of its lead."""
        cl = {c["lead"]: c for c in self.cluster_list()}
        member = {n for c in cl.values() for n in c["members"][1:]}
        out = []
        for x in self.doubts:
            if x["n"] in member:
                continue
            out.append({"n": x["n"], "cluster": cl.get(x["n"]), "form": x["form"], "group": x["group"]})
        return out

    @staticmethod
    def count_doubts(entries, form):
        """The doubts of the entries of a form: a cluster counts its members (ADA.R109, EXP §4.3 "Count of the doubts
        in full form"; CA-13), not one entry."""
        return sum(len(e["cluster"]["members"]) if e.get("cluster") else 1 for e in entries if e["form"] == form)

    def words(self):
        """Words to read (specification §4.3): what is asked and how to answer; for each doubt, answered one by one
        or on the consent list, its question, options, recommendation and reason, as the page renders them."""
        m = self.m
        byn = {x["n"]: x for x in self.doubts}

        def doubt_words(x, q=True):
            parts = ([x["q"]] if q else []) + [o["text"] for o in x["opts"]] + [x["rec"], x["why"]]
            return sum(count_words(plain(t, m)) for t in parts)
        per = {}
        for e in self.entries():
            c = e["cluster"]
            if c:
                w = count_words(plain(c["question"], m)) if c["question"] else 0
                w += sum(doubt_words(byn[n]) for n in c["members"])
            else:
                w = doubt_words(byn[e["n"]])
            per[e["n"]] = w
        return per

    def asked(self):
        lv = " and ".join(self.inp.levels) or "the"
        full = self.count_doubts(self.entries(), "full")
        asked = (f"Answer the doubts of gate {self.gate} and approve the items of the {lv} "
                 f"level{'s' if len(self.inp.levels) > 1 else ''} as a set. The doubts are grouped by the part their "
                 f"answer changes and ranked, major first: the first {full} doubts are answered one by one, the others "
                 f"on the consent list.")
        how = (f"Answer on the row of each doubt in the answers file "
               f"{self.inp.answers.name if self.inp.answers else 'of the gate'}, in Plannotator or the chat: keep, change "
               f"with your wording, or reject with the reason. Consent to the consent list on its row, or answer a doubt "
               f"of it on its own row.")
        return asked, how

    def outcome(self):
        """EXP.R48: when every doubt has an answer."""
        if not self.doubts or any(not x["answer"] for x in self.doubts):
            return None
        c = Counter(x["answer"]["form"] for x in self.doubts)
        status, content = [], []
        for x in self.doubts:
            f = x["answer"]["form"]
            if f == "keep":
                status += x["changes"]
            elif f == "change":
                content += x["changes"]
        opened = [{"n": x["n"], "party": x["answer"]["party"]} for x in self.doubts if x["answer"]["form"] == "open"]
        return {"kept": c.get("keep", 0), "changed": c.get("change", 0), "rejected": c.get("reject", 0),
                "open": c.get("open", 0), "other": c.get("other", 0), "opened": opened,
                "status_items": list(dict.fromkeys(status)), "content_items": list(dict.fromkeys(content))}

    def status_counts(self):
        m = self.m
        rows = Counter((it.get("kind"), it.get("level") or "system") for it in m.items.values()
                       if it.get("kind") not in TREE_KINDS and not it.get("from_field"))
        tree = Counter((it.get("kind"), it.get("level") or "system") for it in m.items.values()
                       if it.get("kind") in TREE_KINDS and not it.get("from_field"))
        graph = [i for i in m.order if m.items[i].get("kind") not in TREE_KINDS]
        st = Counter(m.status(i) for i in graph if m.kind(i) != "issue")
        held = [i for i in m.order if m.holders.get(i)]
        open_issues = [i for i in m.order if m.is_open_issue(i)]
        once = []   # holds on elements of the level, stated once (architecture definition §9 rules of form)
        for i in open_issues:
            on = [t for t in m.items[i].get("concerns") or [] if m.kind(t) in ("element", "external")]
            if on:
                once.append({"issue": i, "on": on})
        by_rule = Counter(f["rule"] for f in self.failures)
        by_cause = Counter(f["cause"] for f in self.failures)
        return {"kinds": sorted({k for k, _ in rows}), "levels": [lv for lv in ("system", "pl", "ps")
                                                                   if any(l == lv for _, l in list(rows) + list(tree))],
                "rows": [[k, lv, c] for (k, lv), c in rows.items()],
                "tree": [[k, lv, c] for (k, lv), c in tree.items()],
                "items": len(graph), "status": dict(st), "held": len(held), "open_issues": len(open_issues),
                "once": once, "fail_rule": dict(by_rule), "fail_cause": dict(by_cause),
                "fail_placed": sum(1 for f in self.failures if f["placed"]), "failures": len(self.failures)}

    def sources(self):
        out = []
        for k, v in (self.m.documents or {}).items():
            v = v if isinstance(v, dict) else {"file": v}
            out.append({"name": k, "file": v.get("file"), "hash": v.get("sha256") or v.get("hash"),
                        "version": v.get("version")})
        seen = set()
        for h in self.m.headers:
            s = h.get("source") or {}
            if isinstance(s, dict) and (s.get("version"), s.get("hash") or s.get("sha256")) not in seen:
                seen.add((s.get("version"), s.get("hash") or s.get("sha256")))
                out.append({"name": f"source of the graph files, version {s.get('version')}", "file": None,
                            "hash": s.get("hash") or s.get("sha256"), "version": s.get("version")})
        return out
