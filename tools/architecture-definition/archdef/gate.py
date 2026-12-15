"""`archdef gate <gate>` (specification §3.8; ADA.R69 to ADA.R79, ADA.R109, ADA.R113, ADA.R114, ADA.R122) and the G1
section of the proposals with its answers template (interface agreement with the `syr` agent, P5, D-6, D-10 to D-13).

  Gate(cfg, store, iss, gate, project_run).run()   one driver event: at G1 the proposals template made first, its
                       refusal before any call or write (ADA.R16); the doubts collected, merged by script,
                       checked against the last assembly, consolidated by one call (per group over its reply bound),
                       the model assembled, checked and generated again after the merges of the call, then spread,
                       class, group, rank, evidence, labels, prepared edits checked, Doubt form, the full form and the
                       consent list; written: `gate/<gate>-doubts.yaml`, `answers/<gate>.md` (the empty answers file,
                       one row per doubt), at G1 `answers/g1-proposals.md`, `gate/<gate>-sample.yaml`; the explorer
                       run on them; the summary lines of ADA.R78.
  proposals_template(cfg, store, units, project_run)  the G1 proposals template (D-12, D-13): one section per
                       unit of a request file, left out only where syr's `proposals-<unit>.applied.yaml` holds `q0: y`
                       and its `questions_sha256` equals the SHA-256 of the current questions file. In evaluation mode
                       with `stand_in` proposals (ADA.R48), no questions file of syr: one section per unit, its hash
                       line the request file's, one question per proposal the match calls gave, then Q0 (CA-11). In a
                       project run, a unit with no questions file of syr: a section stating that its requests stay
                       open, no question and no hash line (ADA.R45, ADA.R92; CA-18).

Inputs of the doubts: the doubts the calls raised (`gate/<gate>-doubts.yaml` `raised`, written by `levels.Merger`),
the lead's doubts (`gate/<gate>-lead.yaml` `doubts`, cause `lead`, ADA.R79) and, at G1, one doubt per unit grouping
its open requests (ADA.R122). The `raised` list is kept in the doubts file, so that the gate runs again from the same
inputs (ADA.R6).

Readings (named in REUSE.md §3):
- "Doubts of one cause" (ADA.R71): doubts with the same `cause` and the same `rule` (a check rule that raised them);
  doubts without `rule` are not merged by cause.
- A note (ADA.R71): a raised doubt with fewer than two options; kept under `notes` with its items, not a doubt.
- The premise (ADA.R69): a raised doubt carries `premise` (item id -> the item's hash when raised,
  `Model.premise_hash`, recorded by the merger, CA-13); a doubt is stale where an item it names is absent or an item
  it changes, a product-tree element included, has another hash now.
- Dependents (ADA.R73): the items that link to a changed item through any field, transitively.
- The explorer's page: the layout's `page` (default `architecture/<thread>/gate/<gate>.html`; explorer
  specification: "written to the project repository"); its inputs file and report in the run folder.
"""
import copy
import hashlib
import json
import random
import re
import subprocess
from pathlib import Path

from archdef import inputs as IN
from archdef.calls import Call, reply_schema
from archdef.checks import products as P, run as CR
from archdef.common import PKG, Refused, collapse, dump_yaml, load_yaml, uniq
from archdef.layout import Layout
from archdef.model import Model

GATES = {"g1": ("system",), "g2": ("pl", "ps")}
MAJOR = ("project-wide decision", "contradiction with the source", "operational scenario the source does not state")
GROUP = {"element": "elements", "external": "elements", "interface": "elements", "context": "behaviour",
         "scenario": "behaviour", "decision": "decisions", "issue": "holds", "parameter": "requirements",
         "requirement": "requirements"}
ID = re.compile(r"\b[A-Z2-9]{6}\b")


def answer_text(it):
    a = it.get("answer")
    return a.get("text") if isinstance(a, dict) else a


def norm_gate(g):
    g = str(g).lower()
    if g not in GATES:
        raise Refused(f"no gate {g!r} (G1, G2)")
    return g


# ---------------------------------------------------------------------------------------------- the G1 proposals

def sha_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def request_units(cfg, store):
    names = set()
    for b in ([store.out] if store.out else []) + [store.project]:
        d = b / Layout(cfg).requests()
        if d.is_dir():
            names |= {p.stem for p in d.glob("*.yaml")}
    return sorted(names)


def proposals_sections(cfg, store, units):
    """-> [(unit, questions doc or None, sha256 or None, included)] (D-12, D-13)."""
    out = []
    for u in units:
        q, sha, applied = IN.syr_review(cfg, u)
        keep = not (applied and str(applied.get("q0")).lower() == "y" and sha
                    and applied.get("questions_sha256") == sha)
        out.append((u, q, sha, keep))
    return out


def stand_in(cfg):
    """ADA.R48: evaluation mode with `stand_in` proposals, the match calls in place of the propose call of syr."""
    return bool(cfg.get("stand_in")) and cfg.evaluation


def request_path(cfg, store, u):
    rel = Layout(cfg).requests(u)
    base = store.out if store.out and (store.out / rel).is_file() else store.project
    return base / rel


def stand_in_questions(cfg, store, u):
    """In stand-in mode (CA-11): -> (request doc, questions doc, sha256 of the request file). One question per
    proposal a match call gave a request of the unit (ADA.R47, ADA.R48), its text from the stand-in proposals file read
    in the request's unit, else in the one unit that holds its identifier, else shown as not found or ambiguous; then
    Q0, the set of the unit (D-6). The request file is the file the page shows: the hash line binds it (D-11)."""
    sp = store.project / (cfg["stand_in"].get("proposals") or next(iter(cfg["stand_in"].values())))
    props = ((load_yaml(sp) or {}).get("proposals") or []) if sp.is_file() else []
    rp = request_path(cfg, store, u)
    doc = load_yaml(rp) or {}
    qs = []
    for r in doc.get("requests") or []:
        for pid in r.get("proposals") or []:
            pid = str(pid)
            hits = [p for p in props if str(p.get("id")) == pid]
            own = [p for p in hits if str(p.get("unit")) == str(u)]
            hit = own[0] if len(own) == 1 else hits[0] if len(hits) == 1 else None
            if hit:
                text = collapse(hit.get("text") or "")
                q = f"Approve the stand-in proposal {pid} for the request {r.get('id')}: {text}"
            elif hits:
                text = None
                q = (f"Approve the stand-in proposal {pid} for the request {r.get('id')}? The stand-in proposals file "
                     f"holds {pid} in units {', '.join(sorted({str(p.get('unit')) for p in hits}))}; the match reply "
                     "does not say which")
            else:
                text = None
                q = (f"Approve the stand-in proposal {pid} for the request {r.get('id')}? The stand-in proposals file "
                     f"holds no proposal {pid}")
            qs.append({"id": f"Q{len(qs) + 1}", "doubt": q, "items": [pid], "requests": [r.get("id")], "text": text,
                       "options": [{"letter": "a", "text": "Approve the proposal"},
                                   {"letter": "b", "text": "Reject the proposal"},
                                   {"letter": "c", "text": "Raise an issue on the proposal"}]})
    if qs:
        qs.append({"id": "Q0", "doubt": "Approve the set of the unit's proposals.", "items": [x["items"][0] for x in qs],
                   "options": [{"letter": "y", "text": "Approve the set"},
                               {"letter": "n", "text": "Approve none; the proposals stay draft"}]})
    return doc, {"questions": qs}, sha_file(rp)


def proposals_template(cfg, store, units, project_run=False):
    """The answers template of the G1 proposals (D-10 line forms only, D-11 hash lines). -> (text, sections).
    In a project run the requests left open are not handed to the `syr` agent (ADA.R45, ADA.R92): a unit with no
    questions file of the agent gets a section stating that its requests stay open, with no question and no hash line
    (nothing to answer: the template stays unanswered, ADA.R77); elsewhere the questions file is required (CA-18)."""
    L = [f"# Answers of the proposals of G1, thread {cfg.thread}", "",
         "# Answer each question as `<section> Q<k><option>` or `<section> Q<k>: <text>`, or write `all: "
         "recommendation`; an explicit answer wins. Do not change the sha256 lines.", ""]
    if stand_in(cfg):
        L += ["# Stand-in proposals of evaluation mode (ADA.R48): the proposals the match calls gave each request; "
              "no recommendation.", ""]
        rows = [(u, *stand_in_questions(cfg, store, u)[1:], True) for u in units]
    else:
        rows = proposals_sections(cfg, store, units)
    secs = []
    for u, q, sha, keep in rows:
        if not keep:
            continue
        if q is None and project_run and not stand_in(cfg):
            secs.append(u)
            L += [f"## Unit {u}", "", f"# The requests of unit {u} stay open: in a project run they are not handed to the "
                  "syr agent (ADA.R45, ADA.R92); its waiting items stay held, and the unit is a doubt of G1 "
                  "(ADA.R122). No question.", ""]
            continue
        if q is None:
            raise Refused(f"G1 proposals: no questions file of the syr agent for unit {u} "
                          f"({IN.review_path(cfg, u)}); run `syr propose --request` for it first")
        secs.append(u)
        L += [f"## Unit {u}", "", f"{u} sha256: {sha[:12]}", ""]
        qs = sorted(q.get("questions") or [], key=lambda x: (x.get("id") == "Q0", x.get("id")))
        if not qs:
            L += [f"# No proposal answers the requests of unit {u}: they stay open.", ""]
        for x in qs:
            opts = "; ".join(f"{o.get('letter') or o.get('key')} {o.get('text')}" for o in x.get("options") or [])
            rec = f"; recommended {x['recommendation']}" if x.get("recommendation") else ""
            tag = " (answers no request)" if x.get("answers_no_request") else ""
            L.append(f"### {u} {x.get('id')}: {collapse(x.get('doubt') or x.get('question') or '')}{tag} "
                     f"[{opts}{rec}]")
        L.append("")
    return "\n".join(L).rstrip() + "\n", secs


# ---------------------------------------------------------------------------------------------- the model

def links(it):
    for k, v in it.items():
        if k.startswith("_") or k in ("id", "text", "name", "source", "status"):
            continue
        for x in (v if isinstance(v, list) else [v]):
            if isinstance(x, str) and ID.fullmatch(x):
                yield x


def dependents(m, ids):
    rev = {}
    for it in m.items + m.tree.items:
        for t in links(it):
            rev.setdefault(t, set()).add(it.get("id"))
    seen, todo = set(), list(ids)
    while todo:
        x = todo.pop()
        for d in rev.get(x, ()):
            if d not in seen and d not in ids:
                seen.add(d)
                todo.append(d)
    return seen


def label(m, iid, n=60):
    it = m.by.get(iid) or m.tree.by.get(iid)
    if it is None:
        return iid
    t = collapse(it.get("name") or it.get("text") or it.get("question") or it.get("kind") or "")
    if len(t) > n:
        t = t[:n].rsplit(" ", 1)[0]
    return f"{t} ({iid})" if t else iid


def labelled(m, text):
    """ADA.R75: each identifier of an item with its readable label beside it."""
    if not isinstance(text, str):
        return text

    def rep(mt):
        i = mt.group(0)
        s, e = mt.start(), mt.end()
        if s > 0 and text[s - 1] == "(" and text[e:e + 1] == ")":
            return i
        return label(m, i) if (i in m.by or i in m.tree.by) else i
    return ID.sub(rep, text)


def apply_edit(m, edit, level):
    """The model with a prepared edit applied, in memory (ADA.R113). -> Model."""
    graphs, inputs = [], []
    for name, doc, form in m.files:
        (graphs if form == "graph" else inputs).append((name, copy.deepcopy(doc)))
    adds = copy.deepcopy(m.tree.additions)
    sysdoc = next((d for n, d in graphs if d.get("level") == "system"), None)
    syr = {i.get("id") for i in m.items if i.get("_syr")}
    for ch in edit.get("changes") or []:
        done = False
        if ch["id"] in syr and sysdoc is not None:                # an item of SYR: its allocation only (AD §7)
            al = sysdoc.setdefault("allocated", [])
            al[:] = [x for x in al if x.get("id") != ch["id"]]
            if "allocated-to" in (ch.get("set") or {}):
                al.append({"id": ch["id"], "allocated-to": list(ch["set"]["allocated-to"])})
            continue
        for _, doc in graphs:
            for it in doc.get("items") or []:
                if it.get("id") == ch["id"]:
                    it.update(ch.get("set") or {})
                    done = True
        if not done:
            for a in adds:
                for it in a.get("items") or []:
                    if it.get("id") == ch["id"]:
                        it.update(ch.get("set") or {})
                        done = True
                if not done and ch["id"] in m.tree.by:
                    a.setdefault("fields", {}).setdefault(ch["id"], {}).update(ch.get("set") or {})
                    done = True
                    break
    target = next((d for n, d in graphs if d.get("level") == level), graphs[0][1] if graphs else None)
    if target is not None:
        target.setdefault("items", []).extend(copy.deepcopy(edit.get("adds") or []))
    return Model.from_docs(graphs, inputs, m.tree.approved, adds)


GRAPH_ONLY = None   # every rule; the product checks with absent inputs return None


def failing(inp):
    res = CR.run(inp)
    return {f"{r}: {x}" for r, fs in res["fail"].items() for x in (fs or [])}


# ---------------------------------------------------------------------------------------------- the gate

class Gate:
    def __init__(self, cfg, store, iss, gate, project_run=False, echo=print):
        self.cfg, self.store, self.iss = cfg, store, iss
        self.gate = norm_gate(gate)
        self.levels = GATES[self.gate]
        self.project_run = project_run
        self.echo = echo
        self.th = cfg.thread
        self.lay = Layout(cfg)
        self.g = cfg.get("gate") or {}
        self.lines = []
        self.warnings = []

    def inputs(self):
        from archdef.cli import check_inputs
        return check_inputs(self.store.project, self.cfg, self.store.out)

    def load(self, rel, default=None):
        t = self.store.read(rel)
        return (load_yaml(t, text=True) or default) if t is not None else default

    # ---- collect (ADA.R79, ADA.R122)
    def collect(self, m):
        doc = self.load(self.lay.gate_file(self.gate, "doubts"), {}) or {}
        raised = [dict(d) for d in doc.get("raised") or []]
        lead = self.load(self.lay.gate_file(self.gate, "lead"), {}) or {}
        for d in lead.get("doubts") or []:
            raised.append({**d, "cause": "lead", "raised_by": "lead"})
        if self.gate == "g1":
            by = {}
            for it in m.open_issues():
                if it.get("request") and it.get("unit"):
                    by.setdefault(str(it["unit"]), []).append(it)
            for u in sorted(by):
                its = by[u]
                waits = sorted({c for it in its for c in it.get("concerns") or []})
                raised.append({
                    "question": f"The open requests of proposals of unit {u} hold {len(waits)} items: answer each "
                                "request, or keep them held?",
                    "items": [it["id"] for it in its], "context": waits, "unit": u, "cause": "open request",
                    "options": [{"name": "a", "text": "Keep the requests open; their items stay held."},
                                {"name": "b", "text": "Close the requests; their items are released as they are."}],
                    "edits": [{"option": "a", "changes": []},
                              {"option": "b", "changes": [{"id": it["id"], "set": {"answer": {
                                  "text": "Closed at G1 by the project authority.",
                                  "file": self.lay.answers("g1")}}} for it in its]}],
                    "recommendation": "a", "reason": "No proposal approved at G1 answers these requests yet.",
                    "raised_by": "gate"})
        return doc, raised

    @staticmethod
    def norm(d):
        opts = [{"key": str(o.get("key") or o.get("name") or "abcdefgh"[i]), "text": o.get("text")}
                for i, o in enumerate(d.get("options") or []) if isinstance(o, dict)]
        x = {"question": collapse(d.get("question") or ""), "options": opts,
             "recommendation": str(d.get("recommendation") or "") or None, "reason": d.get("reason"),
             "changes": list(dict.fromkeys(d.get("changes") or d.get("items") or [])),
             "context": list(dict.fromkeys(d.get("context") or [])),
             "cause": d.get("cause") or "agent's note", "edits": copy.deepcopy(d.get("edits") or []),
             "premise": d.get("premise") or {}, "rule": d.get("rule"), "decision": d.get("decision"),
             "unit": d.get("unit"), "rulings": d.get("rulings") or [], "evidence": d.get("evidence") or []}
        return x

    # ---- script merges (ADA.R71)
    def script_merge(self, raw):
        notes, ds = [], []
        for d in map(self.norm, raw):
            if len(d["options"]) < 2:
                notes.append({"items": d["changes"] + d["context"], "text": d["question"] or d.get("reason")})
                continue
            same = next((e for e in ds if collapse(e["question"]).lower() == d["question"].lower()
                         or (d["decision"] and e["decision"] == d["decision"])
                         or (d["rule"] and e["rule"] == d["rule"] and e["cause"] == d["cause"])), None)
            if same is not None:
                same["changes"] = list(dict.fromkeys(same["changes"] + d["changes"]))
                same["context"] = [c for c in dict.fromkeys(same["context"] + d["context"])
                                   if c not in same["changes"]]
                same.setdefault("merged", []).append(d["question"])
                same["premise"] = {**d["premise"], **same["premise"]}
                continue
            ds.append(d)
        for n, d in enumerate(ds, 1):
            d["number"] = n
        return ds, notes

    # ---- premise (ADA.R69)
    def stale(self, m, d):
        known = set(m.by) | set(m.tree.by)
        gone = [i for i in d["changes"] + d["context"] if i not in known]
        if gone:
            return f"names {', '.join(gone)}, absent at the last assembly"
        moved = [i for i, h in (d["premise"] or {}).items() if i in d["changes"]   # tree elements too (CA-13)
                 and (now := m.premise_hash(i)) is not None and now != h]
        return f"{', '.join(moved)} changed since it was raised" if moved else None

    # ---- consolidation call (ADA.R70)
    def consolidate(self, m, ds, stale):
        from archdef.levels import forms_text, task_text
        task, kinds = task_text("consolidate")
        rulings = [{"issue": i.get("iss") or i.get("id"), "text": i.get("text"), "answer": answer_text(i)}
                   for i in m.items if i.get("kind") == "issue" and i.get("answer")]
        issues = [{"id": i["id"], "text": i.get("text")} for i in m.open_issues()]
        params = [{"id": i["id"], "name": i.get("name"), "text": i.get("text")} for i in m.of_kind("parameter")]

        def render(work):
            nums = {d["number"] for d in work}
            show = [{k: d[k] for k in ("number", "question", "options", "recommendation", "reason", "changes",
                                       "context", "cause")} for d in work]
            return task + "\n" + forms_text(kinds), [
                ("doubts.yaml", dump_yaml({"doubts": show})),
                ("stale.yaml", dump_yaml({"stale": [{"number": n, "why": w} for n, w in stale.items() if n in nums]})),
                ("rulings.yaml", dump_yaml({"rulings": rulings})),
                ("issues.yaml", dump_yaml({"issues": issues})), ("parameters.yaml", dump_yaml({"parameters": params}))]
        c = Call(reply_schema=reply_schema("consolidate"), name=f"{self.gate}-consolidate", kind="consolidate", level=self.levels[0], stage="consolidate",
                 system=PKG / "prompts/system.md", render=render, work=list(ds), bound_item="doubt")
        return self.iss.issue_all([c]).get(c.name) or {}

    def apply_consolidation(self, m, ds, stale, reply):
        by = {d["number"]: d for d in ds}
        clusters = []
        for c in reply.get("clusters") or []:
            members = [n for n in c.get("doubts") or [] if n in by]
            for n in members:
                by[n]["cluster"] = str(c.get("id"))
            if members:
                clusters.append({"id": str(c.get("id")), "question": c.get("question"), "doubts": members})
        withdrawn, verdict = [], {}
        for v in reply.get("verdicts") or []:
            verdict[v.get("number")] = v
        for n, why in stale.items():
            v = verdict.get(n) or {"verdict": "withdraw", "reason": f"Its premise is not confirmed: {why}."}
            d = by[n]
            if v.get("verdict") == "withdraw":
                withdrawn.append({"number": n, "question": d["question"], "reason": v.get("reason") or why})
                d["withdrawn"] = v.get("reason") or why
            elif v.get("verdict") == "rewrite":
                for k in ("question", "recommendation", "reason"):
                    if v.get(k):
                        d[k] = v[k]
                if v.get("options"):
                    d["options"] = self.norm({"options": v["options"]})["options"]
            d.pop("premise", None)
        for a in reply.get("against") or []:
            if a.get("number") in by:
                by[a["number"]]["against_ruling"] = {k: a.get(k) for k in ("gate", "row", "text")}
        merges = reply.get("merges") or {}
        return clusters, withdrawn, merges

    def apply_merges(self, merges):
        """ADA.R70: the open issues of one question and the parameters of one quantity merged in the level files;
        then a new assembly, the checks and the generation of the views and the `spec.yaml`."""
        if not (merges.get("issues") or merges.get("parameters")):
            return []
        from archdef.calls import RunFolder  # noqa: F401  (the gate's run folder is the issuer's)
        from archdef.levels import Level, Merger
        done = []
        for lv in self.levels:
            level = Level(self.cfg, self.store, self.iss, lv, project_run=self.project_run, echo=lambda s: None)
            mg = Merger(self.cfg, self.store, self.iss.run, lv, self.project_run)
            for kind in ("issues", "parameters"):
                for g in merges.get(kind) or []:
                    keep = g.get("keep")
                    for x in g.get("merge") or []:
                        _, it = mg.find(x)
                        if it is None:
                            continue
                        if kind == "issues":
                            it["answer"] = {"text": f"Merged into the issue {keep} at {self.gate.upper()} (same question).",
                                            "file": self.lay.gate_file(self.gate, "doubts")}
                            # AD §9 step 2 "merged into one", as doubts are merged "with the items of all" (step 1):
                            # the kept issue takes the items and the checks of the merged one, so that the failures
                            # it held stay held (ADA.R60; CA-13)
                            _, kept = mg.find(keep)
                            if kept is not None:
                                for f in ("concerns", "check"):
                                    if it.get(f):
                                        kept[f] = uniq(list(kept.get(f) or []) + list(it[f]))
                        else:                   # AD §5 "Replaced items": the kept one `replaces` it (CA-9, 4)
                            _, kept = mg.find(keep)
                            if kept is not None:
                                mg.replace_item(it, kept)
                            it["status"] = "superseded"     # kept in the input form: no `replaces` written there
                            for doc in mg.levels.values():
                                for y in doc["items"]:
                                    for k, v in list(y.items()):
                                        if k != "replaces" and isinstance(v, list) and x in v:
                                            y[k] = uniq([keep if z == x else z for z in v])
                        done.append(f"{kind[:-1]} {x} merged into {keep}")
            mg.write()
            level.assemble(Merger(self.cfg, self.store, self.iss.run, lv, self.project_run))
        from archdef.cli import generate_all
        generate_all(self.store.project, self.cfg, self.store.out, store=self.store)
        return done

    # ---- evidence, spread, class, rank (ADA.R73, ADA.R74)
    def evidence(self, m, d):
        ev = []
        for i in d["changes"] + d["context"]:
            it = m.by.get(i) or m.tree.by.get(i) or {}
            for a in it.get("source") or []:
                if not isinstance(a, dict):
                    continue
                if a.get("role") == "placed":
                    ev.append({"placed": a.get("ref") or a.get("anchor") or a.get("doc") or i, "text": a.get("exact") or a.get("quote")})
                elif a.get("passage"):
                    p = m.passage_by.get(a["passage"]) or {}
                    ev.append({"passage": a["passage"], "section": str(p.get("section") or a.get("section")),
                               "text": p.get("text") or a.get("exact")})
            for r in it.get("registers") or ([it["register"]] if it.get("register") else []):
                ev.append({"register": r if isinstance(r, str) else json.dumps(r, sort_keys=True)})
        seen, out = set(), []
        for e in list(d.get("evidence") or []) + ev:
            k = json.dumps(e, sort_keys=True)
            if k not in seen:
                seen.add(k)
                out.append(e)
        return out

    def rulings(self, m, d):
        ids = set(d["changes"]) | set(d["context"])
        out = list(d.get("rulings") or [])
        for i in m.items:
            if i.get("kind") == "issue" and i.get("answer") and ids & set(i.get("concerns") or []):
                out.append({"gate": "SYR" if i.get("_syr") else self.gate.upper(), "row": i.get("iss") or i["id"],
                            "text": answer_text(i)})
        return out

    def rank(self, m, ds):
        thr = int(self.g.get("class_threshold") or 50)
        for d in ds:
            d["spread"] = len(set(d["changes"]) | dependents(m, set(d["changes"])))
            major = (d["cause"] in MAJOR or d.get("against_ruling") or d["spread"] >= thr)
            d["class"] = "major" if major else "minor"
            first = next((m.by.get(i) or m.tree.by.get(i) for i in d["changes"] if (m.by.get(i) or m.tree.by.get(i))),
                         None)
            d["group"] = "holds" if d["cause"] == "open request" else GROUP.get((first or {}).get("kind"), "requirements")
        live = [d for d in ds if not d.get("withdrawn")]
        live.sort(key=lambda d: (d["class"] != "major", -d["spread"], d["number"]))
        full = int(self.g.get("full_form") or 20)
        # ADA.R109 (CA-13, the lead's reading of CA-12 Q7): the bound counts doubts, a cluster its members, and the page
        # shows a cluster as one entry in the form of its lead. The full form is filled by entries in rank order up to
        # the bound; the first entry that would cross it, a cluster whole, and every entry after it go on the consent
        # list (EXP §4.3: "the first by rank").
        members = {}
        for d in live:
            if d.get("cluster"):
                members.setdefault(d["cluster"], []).append(d)
        used, open_, done = 0, True, set()
        for r, d in enumerate(live, 1):
            d["rank"] = r
        for d in live:
            if d["number"] in done:
                continue
            entry = members.get(d.get("cluster")) or [d]
            open_ = open_ and used + len(entry) <= full
            used += len(entry) if open_ else 0
            for x in entry:
                x["form"] = "full" if open_ else "consent"
                done.add(x["number"])
        return live

    # ---- prepared edits checked (ADA.R113)
    def prepare_edits(self, inp, d):
        base = failing(inp)
        have = {str(e.get("option")): e for e in d["edits"] if isinstance(e, dict)}
        out = []
        for o in d["options"]:
            e = have.get(o["key"])
            if e is None:
                continue
            e = {"option": o["key"], "changes": list(e.get("changes") or []), **({"adds": e["adds"]} if e.get("adds")
                                                                                  else {})}
            m2 = apply_edit(inp.model, e, self.levels[0])
            inp2 = copy.copy(inp)
            inp2.model = m2
            new = sorted(failing(inp2) - base)
            e["checked"] = not new
            if new:
                e["failures"] = new
            out.append(e)
        d["edits"] = out

    # ---- the run
    def run(self):
        # ADA.R16: the answers template of the G1 proposals, the one refusal of the gate that its inputs settle, made
        # before the consolidation call and before any write (CA-11); written with the answers file
        self.prop = None
        if self.gate == "g1":
            units = request_units(self.cfg, self.store)
            if units:
                self.prop = (units,) + proposals_template(self.cfg, self.store, units, self.project_run)
        inp = self.inputs()
        m = inp.model
        doc, raw = self.collect(m)
        ds, notes = self.script_merge(raw)
        stale = {d["number"]: w for d in ds if (w := self.stale(m, d))}
        reply = self.consolidate(m, ds, stale) if ds else {}
        clusters, withdrawn, merges = self.apply_consolidation(m, ds, stale, reply)
        merged = self.apply_merges(merges)
        if merged:
            inp = self.inputs()
            m = inp.model
        for d in ds:
            d["evidence"] = self.evidence(m, d)
            d["rulings"] = self.rulings(m, d)
        live = self.rank(m, ds)
        for d in live:
            self.prepare_edits(inp, d)
        out = []
        for d in live:
            x = {k: d[k] for k in ("number", "question", "options", "recommendation", "reason", "edits", "changes",
                                   "context", "spread", "class", "rank", "form", "group", "cause") if d.get(k) is not None}
            for k in ("cluster", "rulings", "evidence", "decision", "unit", "against_ruling"):
                if d.get(k):
                    x[k] = d[k]
            x["question"] = labelled(m, x["question"])
            x["reason"] = labelled(m, x.get("reason"))
            x["options"] = [{"key": o["key"], "text": labelled(m, o["text"])} for o in x["options"]]
            out.append(x)
        changed = self.changed_since_approval()
        new = {"gate": self.gate, "thread": self.th, "assembly": self.assembly_sha(),
               "bound": {"full": int(self.g.get("full_form") or 20), "threshold": int(self.g.get("class_threshold") or 50)},
               "doubts": out, "clusters": clusters, "withdrawn": withdrawn, "notes": notes,
               "changed_since_approval": changed, "raised": doc.get("raised") or []}
        new = {k: v for k, v in new.items() if v not in ([], None) or k in ("doubts", "raised")}
        inp.doubts = [("doubts", new)]
        lack = {}
        for _, msg in P.doubt_form_failures(inp, inp.doubts):         # ADA.R76: marked as lacking
            mt = re.match(r"doubts doubt (\d+): (.*)", msg)
            if mt:
                lack.setdefault(int(mt.group(1)), []).append(mt.group(2))
        for x in out:
            if x["number"] in lack:
                x["lacking"] = lack[x["number"]]
        written = [self.store.write(self.lay.gate_file(self.gate, "doubts"), dump_yaml(new))]
        written += self.write_answers(out)
        written.append(self.write_sample(m))
        if merged:                              # ADA.R70: the checks after the merges, before the page (CA-12)
            written.append(self.checks_after_merges())
        try:                                    # ADA.R78: the counts against the explorer's bound, from its report
            page = self.explorer(m)
        finally:
            self.summary(out, withdrawn, notes, merged, lack, self.explorer_report())
        if page:
            written.append(page)
        return {"doubts": len(out), "withdrawn": len(withdrawn), "notes": len(notes), "merged": merged,
                "written": [str(p) for p in written]}

    def assembly_sha(self):
        h = hashlib.sha256()
        for lv in ("system", "pl", "ps", "tree"):
            t = self.store.read(self.lay.graph(lv)) or ""
            h.update(t.encode())
        return h.hexdigest()[:12]

    def changed_since_approval(self):
        """ADA.R114: the items an earlier gate's answers changed or added."""
        out = set()
        for g in GATES:
            led = self.load(self.lay.applied(g), {}) or {}
            for r in led.get("rows") or []:
                out |= set(r.get("changed") or []) | set(r.get("added") or [])
        return sorted(out)

    def write_answers(self, out):
        th = self.th
        rel = self.lay.answers(self.gate)
        written = []
        cur = self.store.read(rel)
        if cur is None or not re.search(r"^\|\s*[^|\s][^|]*\|\s*[^|\s-][^|]*\|\s*$", "\n".join(
                ln for ln in cur.splitlines()[2:] if not ln.startswith("| Row")), re.M):
            L = [f"# Answers of {self.gate.upper()}, thread {th}", "",
                 "Each answer verbatim: an option's key; `keep`; new wording; `ruling: <text>` for a lower level; "
                 "`ask <party>: <text>`; `status <value>`. The consent row takes every doubt on the consent list at its "
                 "recommendation, except one answered in its own row.", "", "| Row | Answer |", "|---|---|"]
            L += [f"| {x['number']} | |" for x in sorted(out, key=lambda x: x["number"])]
            L += ["| consent | |", "| approval | |", "| review time | |"]
            written.append(self.store.write(rel, "\n".join(L) + "\n"))
        else:
            self.lines.append(f"- {rel} holds answers already: not written again")
        if self.gate == "g1" and self.prop:
            units, text, secs = self.prop
            written.append(self.store.write(self.lay.proposals(), text))
            self.lines.append(f"- G1 proposals: sections {', '.join(secs) or 'none'} of units "
                              f"{', '.join(units)} (D-12, D-13)")
        return written

    def write_sample(self, m):
        units = [str(u) for u in (self.cfg["thread"].get("units") or [])]
        n = min(int(self.g.get("sample") or 3), len(units))
        rnd = random.Random(int(self.g.get("seed") or self.cfg.get("seed") or 0))
        secs = sorted(rnd.sample(units, n)) if n else []
        doc = {"gate": self.gate, "seed": int(self.g.get("seed") or self.cfg.get("seed") or 0),
               "sections": [{"section": s, "passages": [p["id"] for p in m.passages
                                                        if str(p.get("unit") or p.get("section")) == s]} for s in secs]}
        return self.store.write(self.lay.gate_file(self.gate, "sample"), dump_yaml(doc))

    def checks_after_merges(self):
        """ADA.R70: the merges "are followed by a new assembly, the checks and the generation": the checks of ADA.R55
        on the merged model and the gate's files, written to the check file as ADA.R61 states, no corrective call
        (AD §9 step 2 runs the checks of §8). Before CA-12 the gate assembled and generated again but kept the check
        file of the level runs: the page showed the failures before the merges (L2 G2: a step-call failure held by a
        merged issue shown held)."""
        from archdef import correct
        from archdef.checks import run as CR
        from archdef.cli import check_inputs
        inp = check_inputs(self.store.project, self.cfg, self.store.out)
        res = CR.run(inp)
        p = self.store.write(self.lay.failures(), dump_yaml(correct.failures(None, res, inp.model)))
        fails = CR.failing_rules(res)
        self.lines.append(f"- Checks after the merges: {'failing ' + ', '.join(fails) if fails else 'every rule passes or is held'}"
                          f" ({self.lay.failures()})")
        return p

    def explorer_report(self):
        """The explorer's generation report of this run (JSON), or None where it holds no gate counts."""
        p = self.iss.run.dir / "explorer-report.yaml"
        try:
            rep = json.loads(p.read_text(encoding="utf-8")) if p.is_file() else None
        except ValueError:
            return None
        return rep if isinstance(rep, dict) and "words_to_read" in rep else None

    def summary(self, out, withdrawn, notes, merged, lack, report=None):
        """ADA.R78: words to read, full form, consent list, major doubts against the explorer's load bound: the words
        to read as EXP §4.3 counts them and each major doubt against its bound (EXP §4.3 "One major doubt"), the
        major doubts against the bound of the doubts answered one by one (EXP.R17). The explorer's report gives the
        counts of the page; without it the driver counts question, options, recommendation and reason (CA-12)."""
        def words(x):
            parts = [x["question"], x.get("reason") or "", x.get("recommendation") or ""] + [o["text"] for o in x["options"]]
            return sum(len(str(p).split()) for p in parts)
        g = self.g
        wb, mb, fb = int(g.get("words") or 6000), int(g.get("major_words") or 250), int(g.get("full_form") or 20)
        major = [x for x in out if x["class"] == "major"]
        full = [x for x in out if x["form"] == "full"]
        self.lines.append(f"- Doubts: {len(out)}, {len(full)} in full form, {len(out) - len(full)} on the consent list, "
                          f"{len(major)} major; {len(withdrawn)} withdrawn; {len(notes)} notes")
        if report:
            mw = report.get("major_doubt_words") or {}
            total, n_major = int(report["words_to_read"]), int(report.get("major") or 0)
            longest, above = int(mw.get("max") or 0), [str(n) for n in mw.get("above") or []]
            fb = int((report.get("load") or {}).get("full_form_bound") or fb)
            self.lines.append(f"- Explorer's report: {report.get('entries')} entries on the page (a cluster one "
                              f"entry); {report.get('full_form')} doubts answered one by one, "
                              f"{report.get('consent_list')} on the consent list (a cluster its members), {n_major} major")
            how = "as the explorer counts them (EXP §4.3)"
        else:
            total, n_major = sum(words(x) for x in out), len(major)
            mws = {str(x["number"]): words(x) for x in major}
            longest, above = max(mws.values(), default=0), [n for n, w in mws.items() if w > mb]
            how = "as the driver counts them: question, options, recommendation and reason (no explorer's report)"
        self.lines += [f"- Words to read: {total} (bound {wb}), {how}",
                       f"- Longest major doubt: {longest} words (bound {mb}); major doubts: {n_major} (bound of the "
                       f"doubts answered one by one {fb})"]
        if merged:
            self.lines.append(f"- Merged by the consolidation call: {'; '.join(merged)}; assembled, checked and "
                              "generated again")
        if lack:
            self.lines.append(f"- Doubts marked lacking (ADA.R76): {', '.join(map(str, sorted(lack)))}")
        if total > wb:
            self.warnings.append(f"WARNING load bound: {total} words to read, bound {wb}")
        if n_major > fb:
            self.warnings.append(f"WARNING load bound: {n_major} major doubts, above the bound of {fb} doubts "
                                 "answered one by one")
        if above:
            self.warnings.append(f"WARNING load bound: major doubts above {mb} words: {', '.join(above)} "
                                 f"(longest {longest})")
        if len(full) > int(g.get("full_form") or 20):
            self.warnings.append(f"WARNING load bound: {len(full)} doubts in full form")

    def explorer(self, m):
        cmd = self.cfg.get("explorer")
        if not cmd:
            self.warnings.append("WARNING explorer not configured: the page is not written")
            return None
        root = self.store.out or self.store.project

        def eff(rel):
            p = self.store.out / rel if self.store.out and (self.store.out / rel).exists() else self.store.project / rel
            return str(p.resolve())

        def ok(rel):
            return (self.store.out and (self.store.out / rel).exists()) or (self.store.project / rel).exists()
        ly = self.lay
        lv = list(self.levels)
        ins = {"thread": self.th, "gate": self.gate.upper(), "levels": lv, "tree": eff(self.cfg["tree"]),
               "tree_additions": [eff(ly.graph("tree"))] if ok(ly.graph("tree")) else [],
               "graphs": [eff(ly.graph(x)) for x in ("system", "pl", "ps")
                          if ok(ly.graph(x))] + [eff(ly.input_form())],
               "passages": [eff(ly.input_form())],
               "doubts": eff(ly.gate_file(self.gate, "doubts")), "answers": eff(ly.answers(self.gate)),
               "sample": eff(ly.gate_file(self.gate, "sample")),
               "bound": {"full_form": int(self.g.get("full_form") or 20), "words": int(self.g.get("words") or 6000),
                         "major_words": int(self.g.get("major_words") or 250), "groups": int(self.g.get("groups") or 7),
                         "class_threshold": int(self.g.get("class_threshold") or 50)},
               "id_form": "[A-Z2-9]{6}"}
        for key, rel in (("design_statements", ly.ledger("design-statements.yaml")), ("checks", ly.failures())):
            if ok(rel):
                ins[key] = eff(rel)
        ins["earlier_answers"] = [eff(ly.answers(g)) for g in GATES if g < self.gate and ok(ly.answers(g))]
        ins["ledgers"] = [eff(ly.applied(g)) for g in GATES if ok(ly.applied(g))]
        ins["rulings"] = [eff(ly.ruling(x)) for x in ("system", "pl", "ps") if ok(ly.ruling(x))]
        if self.gate == "g1":
            ins["proposals"] = [eff(ly.requests(u)) for u in request_units(self.cfg, self.store)]
            if stand_in(self.cfg):           # ADA.R47: each stand-in proposal shown with its text and its question
                d = self.iss.run.dir / "explorer-requests"
                d.mkdir(exist_ok=True)
                ins["proposals"] = []
                for u in request_units(self.cfg, self.store):
                    doc, q, _ = stand_in_questions(self.cfg, self.store, u)
                    qs = iter(x for x in q["questions"] if x["id"] != "Q0")
                    for r in doc.get("requests") or []:
                        r["proposals"] = [{"id": str(p), "number": f"{u} {x['id']}", "text": x["text"] or x["doubt"]}
                                          for p, x in zip(r.get("proposals") or [], qs)]
                    (d / f"{u}.yaml").write_text(dump_yaml(doc), encoding="utf-8")
                    ins["proposals"].append(str(d / f"{u}.yaml"))
            if ok(ly.proposals()):
                ins["proposals_answers"] = eff(ly.proposals())
        from archdef.generate import spec as S
        from archdef.cli import spec_dir
        ins["specs"] = [{"spec": eff(spec_dir(self.cfg, k) + "/spec.yaml"), "trace": eff(spec_dir(self.cfg, k) + "/spec.trace.yaml")}
                        for k in S.modules(m, self.cfg) if ok(spec_dir(self.cfg, k) + "/spec.yaml")]
        run = self.iss.run.dir
        (run / "explorer-inputs.yaml").write_text(dump_yaml(ins), encoding="utf-8")
        rel = ly.page(self.gate)
        self.store.check(rel)
        page = root / rel
        page.parent.mkdir(parents=True, exist_ok=True)
        argv = list(cmd) + ["build", str(run / "explorer-inputs.yaml"), "--out", str(page), "--report",
                            str(run / "explorer-report.yaml")]
        r = subprocess.run(argv, capture_output=True, text=True)
        (run / "explorer.log").write_text(r.stdout + r.stderr, encoding="utf-8")
        if r.returncode != 0 or not page.is_file():
            raise Refused(f"the explorer stopped with exit {r.returncode}: {(r.stderr or r.stdout).strip()[-400:]}")
        self.store.trace.append((rel, sha_file(page)))
        self.lines.append(f"- Explorer's page: {rel}")
        return page
