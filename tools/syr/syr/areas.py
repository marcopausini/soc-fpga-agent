"""Iteration 0 (specification §3.6): `syr areas --build <k>`, the proposal of the functional areas and the section map
of a new project, and `syr answers functional-area-gate --build <k>`, the application of its gate's answers.

`syr areas --build <k>` (SYRA.R151) runs the stages below in order, in the run folder `areas/<k>` (§1 Terms), and
writes `proposal.yaml`, `issues.md`, `questions.yaml` and `gate.md` to `syr/areas/compare/<k>/`, in one driver event
(§1 Terms: "one run of iteration 0"):

| Stage | Writes | Check after it |
|---|---|---|
| `sections` | `inputs/sections.md` (`sections_text`) | — |
| `facts` | `inputs/facts.md` (`facts_text`), the approved items only (SYRA.R204) | — |
| `areas` | `calls/areas.*`; `proposal.yaml` | `call.areas`, then `areas.*` on `proposal.yaml` |
| `doubts`, `gate` | `questions.yaml`, `gate.md` | — |
| `summary` | `summary.md` | — |

SYRA.R152: the call carries its fixed part (its system and task prompts) and the inputs `sections.md` and `facts.md`
only. SYRA.R153: when a check of the `areas` stage fails (`call.areas` and `areas.*` together, one corrective call,
SYRA-37), one corrective call of kind `areas-corrective` carries the failing sections by number, the failing areas by
identifier with every section mapped to them, the failing questions of the call by number, each check's message, the
rule texts and the inputs of the stage; its reply is merged by section number, area identifier and question number.
SYRA.R154: a change of the corrective reply to a part it does not carry is rejected and listed as information.
SYRA.R186: a check still failing after the corrective call adds a row to the run's `issues.md` per failing section or
area and check, naming it `` `section <n>` `` or `` `area <id>` ``, numbered over the issues files and that run
(SYRA.R221), raised by the check, with the default owner and `open`, and its question in `questions.yaml`; the run
goes on. SYRA.R162: the checks of a run's proposal read the run's `issues.md` as an issues file, so that its open rows
hold the findings they name (SYRA.R217). SYRA.R156: at most one doubt per section and area, of the first kind of the
table of doubts it meets. SYRA.R157, SYRA.R158: `gate.md` and `questions.yaml`.

Section numbers of the reply are read from the recorded YAML block with every mapping key kept as written
(`common.load_yaml_dups`), so that `2.10` is not read as the number `2.1`.

Resume (SYRA.R29): the stages `sections`, `facts`, `doubts` and `gate` are scripts whose outputs are the same for the
same inputs; they run again on every start, and the call of the stage `areas` is not issued again where its request
is unchanged and its reply recorded (`adapter.Adapter.issue`). `--from <stage>` discards the stage and those after it,
the call records among them (`runstate.Run.discard_from`). `--dry-run` runs the stages to the call and writes its
request and sizes (SYRA.R31).

`syr answers functional-area-gate --build <k>` (`run_gate_answers`, SYRA.R187, SYRA.R220, SYRA.R175): run folder
`answers/functional-area-gate/<k>`, one per build, so that SYRA.R149 and the rulings of earlier answers of the same
build (SYRA.R220) are read per build; the answers file is `syr/answers/functional-area-gate.md` for every build.
The effects of SYRA.R158 are applied by script to a fresh copy of the run's `proposal.yaml`, `proposal.yaml` in the
answers run folder; `areas.*` runs on the copy, reading the run's `issues.md`. Its `run.json` records, under `applied`,
per answers file applied in full: `sha256`, `file`, `date`, `time`, `q0`, `rulings` (question, sections, areas,
answer, date), `issue_answers` (issue, question, answer), `rows` (question id -> issue number of the row written for
it), `unanswered`, and on approval `written` (the areas file, the issue numbers appended, the ruling identifiers).

Readings of this build (each named in the report of I4):
- Stage `sections`: every row of a configured table is counted, a withdrawn row included (the stage reads the source
  as it stands, no status judged); a cited number that is no section of the source and whose form without its
  trailing letter is one counts for that section (SYRA.R205 read on the sections of the source, there being no map
  yet); the codes are those of the requirement rows that cite the section.
- A question of the call still failing after the corrective call is neither a section nor an area: it gets one row per
  check, naming the sections and areas of the question, and the question of that row stands for it at the gate.
- Effect `merge <a> <b>`: `a` merged into `b`: its sections mapped to `b`, its basis added to `b`'s, `a` removed.
  Effect `split <a> <new id> <name> <sections>`: the sections comma-separated in the last token; the new area takes
  `a`'s subject and basis.
- An answer to a question that is an issue (SYRA.R186) is an answer to that issue, recorded in the answers run
  folder; effect `issue`, or no answer, on such a question writes no second row: the issue stays open. A question
  given a row by an earlier answers file of the build gets no second row.
- On approval (SYRA.R220) the rows of the run's `issues.md` are appended with their numbers, a number already held
  by an issues file taking the next free one (listed as information), each row answered by a recorded answer
  `closed` with it (SYRA.R46).
"""
import copy
import dataclasses
import re
from collections import Counter

from syr import checks as C
from syr.adapter import Call
from syr.callrun import load_registry, rule_text
from syr.common import OK, Refused, collapse, dump_yaml, load_yaml_dups, sha256_bytes, write
from syr.forms import schema
from syr.importer import cites as cite_numbers, read_tables, source_passages, stub_sections
from syr.issues import DEFAULT_COLS, ORDER, IssueBook, cell, ref
from syr.packet import prompt, write_input
from syr.passages import HEADINGS
from syr.store import today

STAGES = ("sections", "facts", "areas", "doubts", "gate", "summary")
AREA_CHECKS = ("areas.mapped", "areas.used", "areas.basis", "areas.name")
COMPARE = "syr/areas/compare"
FAG = "functional-area-gate"
ANSWERS = f"syr/answers/{FAG}.md"
RULINGS = "syr/rulings.yaml"
NONE = "none"
EMPTY_ISSUES = ("# Issues of this run of iteration 0\n\n| " + " | ".join(DEFAULT_COLS[k] for k in ORDER) + " |\n|"
                + "---|" * len(ORDER) + "\n")

# the table of doubts of §3.6 (SYRA.R156, SYRA-36): kind -> (note of `none`, reason written)
DOUBTS = {
    "general-matter": "Method §2: front matter and a chapter header get none with a note",
    "stub": "Method §2: a stub gets none with a note (finding M10)",
    "table-section": "Method §2: a table chapter gets none with a note (finding M10)",
    "single-basis": ("Method §5 asks for an area based in the system context and product tree, which one element "
                     "meets; the call's result, marked as such"),
}


def run_paths(k):
    base = f"{COMPARE}/{k}"
    return {n: f"{base}/{n}" for n in ("proposal.yaml", "issues.md", "questions.yaml", "gate.md")}


# ====================================================================== stage `sections`


class Source:
    """The sections of the configured source as iteration 0 reads them (stage `sections`, the doubts)."""

    def __init__(self, store, cfg):
        self.cfg = cfg
        ps = source_passages(store, cfg)
        self.passages = ps
        self.sections = list(dict.fromkeys(str(p["section"]) for p in ps))
        self.heading, self.count, self.own = {}, Counter(), {}
        for p in ps:
            s = str(p["section"])
            self.count[s] += 1
            self.own.setdefault(s, []).append(p)
            if p["tag"] in HEADINGS and s not in self.heading:
                self.heading[s] = p["text"]
        self.tables = read_tables(cfg, ps)  # {kind: [row]}
        nums = {r["passage"].get("table") for rows in self.tables.values() for r in rows}
        self.table_passages = {p["n"] for p in ps if p.get("tag") == "tr" and p.get("table") in nums}
        self.stubs = [s for s, _ in stub_sections(cfg, ps)]
        self.infos = []
        self.lying = {k: Counter() for k in cfg["tables"]}
        self.citing = {k: Counter() for k in cfg["tables"]}
        self.codes = {}
        code = (cfg["tables"].get("requirement") or {}).get("code_pattern")
        code_re = re.compile(code) if code else None
        for kind, rows in self.tables.items():
            for r in rows:
                self.lying[kind][str(r["passage"]["section"])] += 1
                for s in self.cited(r):
                    self.citing[kind][s] += 1
                    if kind == "requirement" and code_re:
                        m = code_re.search(r["id"])
                        if m:
                            self.codes.setdefault(s, Counter())[m.group(1)] += 1

    def section_of(self, number):
        """A cited number as a section of the source: itself, or without its trailing letter where only that form is
        a section (SYRA.R205 on the source's sections); None where neither is."""
        if number in self.sections:
            return number
        m = re.fullmatch(r"(.+?)[a-z]", number)
        if m and m.group(1) in self.sections:
            line = f"cited section {number} is no section of the source; counted for section {m.group(1)} (SYRA.R205)"
            if line not in self.infos:
                self.infos.append(line)
            return m.group(1)
        return None

    def cited(self, row):
        out = []
        for n in cite_numbers(row["cite"], self.cfg):
            s = self.section_of(n)
            if s is not None and s not in out:
                out.append(s)
        return out

    def body(self, s):
        return [p for p in self.own.get(s, []) if p["tag"] not in HEADINGS]

    def chapter_header(self, s):
        """A section with subsections whose own passages are its heading only."""
        has_sub = any(x != s and x.startswith(s + ".") for x in self.sections)
        return has_sub and bool(self.own.get(s)) and not self.body(s)

    def table_section(self, s):
        """A section whose passages other than its heading are all rows of configured tables (at least one)."""
        b = self.body(s)
        return bool(b) and all(p["n"] in self.table_passages for p in b)


def sections_text(src):
    kinds = list(src.cfg["tables"])
    L = ["# Sections of the source", "",
         "One row per section, in document order. Passages: the passages of the section, its heading included. For each "
         "configured table kind, `in` counts the rows of its tables that lie in the section and `cites` the rows whose "
         "citation cell cites it. Stub: the first passage after the heading opens as a stub. Codes: the codes of the "
         "requirement identifiers of the rows that cite the section, with their row counts.", ""]
    head = ["Section", "Heading", "Passages"] + [f"{k} {w}" for k in kinds for w in ("in", "cites")] + ["Stub", "Codes"]
    L += ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for s in src.sections:
        codes = src.codes.get(s) or {}
        row = [s, cell(src.heading.get(s, "—")) or "—", str(src.count[s])]
        row += [str(c[s]) for k in kinds for c in (src.lying[k], src.citing[k])]
        row += ["yes" if s in src.stubs else "no", ", ".join(f"{c} {n}" for c, n in sorted(codes.items())) or "—"]
        L.append("| " + " | ".join(row) + " |")
    return "\n".join(L) + "\n"


# ====================================================================== stage `facts`


def approved(items):
    """SYRA.R204: the items of the product-tree file that are approved (no `status`, or `status: approved`)."""
    return [i for i in items if isinstance(i, dict) and i.get("status") in (None, "approved")]


def facts_text(tree):
    items = (tree or {}).get("items") or []
    ok = approved(items)
    by = {str(i.get("id")): i for i in ok}
    kind = {i: x.get("kind") for i, x in by.items()}

    def named(i):
        x = by.get(str(i))
        return f"[{i}] {x.get('name', '')}".rstrip() if x else f"[{i}]"

    def quotes(x):
        qs = [collapse(s.get("quote", "")) for s in x.get("sources") or [] if isinstance(s, dict) and s.get("quote")]
        return "; ".join(f'"{q}"' for q in qs) or "—"

    L = ["# Facts of the system context and product tree", "",
         "The approved items of the product-tree file; identifiers as in the file.", "", "## External items", ""]
    ext = [x for x in ok if x.get("kind") == "external"]
    L += [f"- {named(x['id'])}" for x in ext] or ["- none"]
    L += ["", "## Interfaces with an external end", ""]
    ifs = [x for x in ok if x.get("kind") == "interface" and any(kind.get(str(e)) == "external" for e in x.get("ends") or [])]
    for x in ifs:
        ends = " and ".join(named(e) for e in x.get("ends") or [])
        L.append(f"- {named(x['id'])}: ends {ends}." + (f" Note: {collapse(x['note'])}" if x.get("note") else ""))
    if not ifs:
        L.append("- none")
    L += ["", "## Developed elements", ""]
    dev = [x for x in ok if x.get("kind") == "element" and x.get("origin") == "developed"]
    for x in dev:
        line = f"- {named(x['id'])}; parent {named(x['parent']) if x.get('parent') else '—'}; function: {quotes(x)}"
        if x.get("note"):
            line += f"; note: {collapse(x['note'])}"
        L.append(line)
    if not dev:
        L.append("- none")
    return "\n".join(L) + "\n", len(items) - len(ok)


# ====================================================================== the reply


def normal(data, partial=False):
    """The reply in one form: `areas` [{id, name, subject, basis}], `sections` {number: {area, note?}} with the numbers
    as written, `questions` [question]. `partial` (a corrective reply): an area keeps only the fields it gives."""
    d = data if isinstance(data, dict) else {}
    areas = []
    for a in d.get("areas") or []:
        if not isinstance(a, dict):
            continue
        if partial:
            x = {k: v for k, v in a.items() if k in ("id", "name", "subject", "basis")}
            x["id"] = str(a.get("id"))
            if "basis" in x:
                x["basis"] = [str(b) for b in x["basis"] or []]
        else:
            x = {"id": str(a.get("id")), "name": str(a.get("name") or ""), "subject": str(a.get("subject") or ""),
                 "basis": [str(b) for b in a.get("basis") or []]}
        areas.append(x)
    secs = {}
    raw = d.get("sections") if isinstance(d.get("sections"), dict) else {}
    for s, v in raw.items():
        if isinstance(v, dict):
            e = {"area": str(v.get("area"))}
            if v.get("note"):
                e["note"] = str(v["note"])
        else:
            e = {"area": str(v)}
        secs[str(s)] = e
    qs = [dict(q) for q in d.get("questions") or [] if isinstance(q, dict)]
    return {"areas": areas, "sections": secs, "questions": qs}


def proposal_of(reply, src):
    """The functional-area file of a reply (`proposal.yaml`): the areas as given, the sections of the source in
    document order, then any other section the reply gives, in its order."""
    secs = {s: reply["sections"][s] for s in src.sections if s in reply["sections"]}
    secs.update({s: e for s, e in reply["sections"].items() if s not in secs})
    return {"areas": [{k: a.get(k) for k in ("id", "name", "subject", "basis")} for a in reply["areas"]], "sections": secs}


def recorded(ad, name):
    """(data, text) of the recorded YAML block of a call, every key as written."""
    text = (ad.dir / f"{name}.yaml").read_text(encoding="utf-8")
    data, _ = load_yaml_dups(text)
    return data, text


def corrective_schema():
    """The reply schema of the corrective call: the call's, no part required (it gives only the failing parts)."""
    s = copy.deepcopy(schema("reply-areas"))
    s.pop("required", None)
    s["properties"]["areas"]["items"]["required"] = ["id"]
    return s


def make_call(inputs):
    return Call(name="areas", kind="areas", stage="areas", system=prompt("system-areas.md"), task=prompt("areas.md"),
                inputs=inputs, reply_schema=schema("reply-areas"))


# ====================================================================== the command


def run_areas(ctx):
    """`syr areas --build <k>` (module docstring)."""
    store, cfg, a = ctx.store, ctx.cfg, ctx.args
    k = a.build
    if k < 1:
        raise Refused(f"syr areas: --build {k}: the build is a whole number from 1")
    run = ctx.run(f"areas/{k}")
    if getattr(a, "from_stage", None):
        run.discard_from(a.from_stage, STAGES)
    # stage `sections`
    src = Source(store, cfg)
    sec_path = write_input(run.dir, "sections.md", sections_text(src))
    for line in src.infos:
        ctx.info(line)
    run.finish("sections", [(f"project:{cfg['source']['file']}", store.read_bytes(cfg["source"]["file"])),
                            ("project:syr/config.yaml", store.read_bytes("syr/config.yaml"))], [sec_path])
    # stage `facts`
    tree_bytes = store.read_bytes(cfg["tree"])
    facts, others = facts_text(store.read_yaml(cfg["tree"]))
    if others:
        ctx.info(f"{others} items of the product-tree file are not approved: not read for the call (SYRA.R204)")
    facts_path = write_input(run.dir, "facts.md", facts)
    run.finish("facts", [(f"project:{cfg['tree']}", tree_bytes)], [facts_path])
    # stage `areas`
    ad = ctx.adapter(run, command="areas")
    call = make_call([sec_path, facts_path])
    if getattr(a, "dry_run", False):  # SYRA.R31
        rec = ad.dry(call)
        ctx.info(f"dry run: 1 areas request, {rec['request_chars']} characters, output estimated at "
                 f"{rec['output_tokens']['value']} tokens (dry_run.output.areas, SYRA.R195)")
        return OK
    b = Build(ctx, run, ad, src, call, k)
    with ctx.event(run, f"areas build {k}"):
        b.run()
    b.summary()
    return OK


class Build:
    """One run of iteration 0: the call, its checks and corrective call, the issues of SYRA.R186, the doubts, the
    gate page and its questions, staged through the store."""

    def __init__(self, ctx, run, ad, src, call, k):
        self.ctx, self.run_, self.ad, self.src, self.call, self.k = ctx, run, ad, src, call, k
        self.store, self.cfg = ctx.store, ctx.cfg
        self.paths = run_paths(k)
        self.stage_notes = {}
        self.rejected, self.issue_qs, self.dropped = [], [], set()
        self.findings, self.doubts = [], []

    # ------------------------------------------------------------ checks (SYRA.R151, SYRA.R162)
    def check(self, reply, reply_text=None, twice=()):
        """Stage `proposal.yaml` from the reply and run `call.areas`, then `areas.*` on it, the run's `issues.md`
        read as an issues file. Returns the findings, held as SYRA.R217 states."""
        load_registry()
        self.store.write_text(self.paths["proposal.yaml"], dump_yaml(proposal_of(reply, self.src)))
        book = IssueBook(self.store, extra=[self.paths["issues.md"]])
        cctx = C.Context(self.store, book, reply=reply, sections=self.src.sections, reply_text=reply_text,
                         areas_file=self.paths["proposal.yaml"])
        _, fs = C.run(None, cctx, names=["call.areas", *AREA_CHECKS])
        extra = [C.Finding("call.areas", f"section {s} given twice", section=s) for s in sorted(twice)]
        return fs + C.hold(extra, C.held_index(cctx))

    # ------------------------------------------------------------ the corrective call (SYRA.R153, SYRA.R154)
    def failures(self, fails, reply):
        by, carried = {}, {"sections": set(), "areas": set(), "questions": set()}
        for f in fails:
            if f.section is not None:
                key, s = f"section {f.section}", str(f.section)
                carried["sections"].add(s)
                item = {"section": s, "entry": reply["sections"].get(s)}
            elif f.area is not None:
                key, a = f"area {f.area}", str(f.area)
                carried["areas"].add(a)
                mapped = {s: e for s, e in reply["sections"].items() if e.get("area") == a}
                carried["sections"] |= set(mapped)
                item = {"area": next((x for x in reply["areas"] if x["id"] == a), None), "sections": mapped}
            elif f.key and str(f.key).startswith("question "):
                key = str(f.key)
                n = int(key.split()[1])
                carried["questions"].add(n)
                item = {"question": reply["questions"][n - 1]}
            else:
                key, item = "reply", None
            e = by.setdefault(key, {"key": key, "item": item, "checks": []})
            e["checks"].append({"check": f.check, "message": f.detail})
        rules = []
        for f in fails:
            r = f"{f.check}: {rule_text(f.check)}"
            if r not in rules:
                rules.append(r)
        return list(by.values()), rules, carried

    def merge(self, reply, corr, carried):
        out = copy.deepcopy(reply)
        for a in corr["areas"]:
            i = a["id"]
            if i not in carried["areas"]:
                self.rejected.append(f"area {i}")
                continue
            for x in out["areas"]:
                if x["id"] == i:
                    x.update(a)
        for s, e in corr["sections"].items():
            if s in carried["sections"]:
                out["sections"][s] = e
            else:
                self.rejected.append(f"section {s}")
        for q in corr["questions"]:
            n = q.get("number")
            if isinstance(n, int) and n in carried["questions"]:
                out["questions"][n - 1] = {k: v for k, v in q.items() if k != "number"}
            else:
                self.rejected.append(f"question {n}")
        return out

    # ------------------------------------------------------------ the run
    def run(self):
        st, ad = self.store, self.ad
        ad.issue(self.call)
        data, text = recorded(ad, self.call.name)
        reply = normal(data)
        st.write_text(self.paths["issues.md"], EMPTY_ISSUES)  # the run's issues file, written anew by each run
        fs = self.check(reply, text)
        fails = [f for f in fs if f.failure]
        self.stage_notes["areas"] = "done"
        if fails:
            twice = {f.section for f in fails if f.check == "call.areas" and f.detail.endswith("given twice")}
            failures, rules, carried = self.failures(fails, reply)
            ad.corrective(dataclasses.replace(self.call, reply_schema=corrective_schema()), failures, rules,
                          prompt("areas-corrective.md"))
            cdata, _ = recorded(ad, f"{self.call.name}-corrective")
            corr = normal(cdata, partial=True)
            reply = self.merge(reply, corr, carried)
            for r in self.rejected:
                self.ctx.info(f"areas-corrective: a change of {r}, which the corrective call does not carry, rejected (SYRA.R154)")
            fs = self.check(reply, twice=twice - set(corr["sections"]))
            fails = [f for f in fs if f.failure]
            self.stage_notes["areas"] = f"done; {len(failures)} failing parts given to the corrective call"
            if fails:  # SYRA.R186
                self.raise_issues(fails, reply)
                fs = self.check(reply, twice=twice - set(corr["sections"]))
                self.stage_notes["areas"] += f"; {len(self.issue_qs)} checks still failing, each an issue of the run (SYRA.R186)"
        self.findings = fs
        self.reply = reply
        self.doubts = doubts(self.src, reply)
        qs = self.questions()
        st.write_text(self.paths["questions.yaml"], dump_yaml({"questions": qs}))
        st.write_text(self.paths["gate.md"], self.gate(qs))
        self.stage_notes["doubts"] = f"{len(self.doubts)} doubts"
        self.stage_notes["gate"] = f"{len(qs)} questions, Q0 included"
        rd = self.run_.dir
        inputs = [rd / "inputs" / "sections.md", rd / "inputs" / "facts.md"]
        self.run_.finish("areas", inputs, [rd / "calls" / "areas.yaml", (f"project:{self.paths['proposal.yaml']}",
                                                                           st.read_bytes(self.paths["proposal.yaml"]))])
        self.run_.finish("doubts", inputs, [(f"project:{self.paths['questions.yaml']}", st.read_bytes(self.paths["questions.yaml"]))])
        self.run_.finish("gate", inputs, [(f"project:{self.paths['gate.md']}", st.read_bytes(self.paths["gate.md"]))])

    # ------------------------------------------------------------ SYRA.R186
    def raise_issues(self, fails, reply):
        st = self.store
        book = IssueBook(st, extra=[self.paths["issues.md"]])
        groups = {}
        for f in fails:
            if f.section is not None:
                tgt = ("section", str(f.section))
            elif f.area is not None:
                tgt = ("area", str(f.area))
            elif f.key and str(f.key).startswith("question "):
                tgt = ("question", str(f.key).split()[1])
            else:
                tgt = ("reply", "")
            g = groups.setdefault((tgt, f.check), [])
            if f.detail not in g:
                g.append(f.detail)
        for ((kind, value), check), msgs in groups.items():
            msg = "; ".join(msgs)
            if kind == "section":
                secs, areas, what = [value], [], f"Section {value}"
            elif kind == "area":
                secs, areas, what = [], [value], f"Area {value}"
            elif kind == "question":
                q = reply["questions"][int(value) - 1]
                self.dropped.add(int(value))
                secs, areas = [str(s) for s in q.get("sections") or []], [str(a) for a in q.get("areas") or []]
                what = f"Question {value} of the call (\"{collapse(q.get('question', ''))}\")"
            else:
                secs, areas, what = [], [], "The proposal"
            names = " ".join([ref("section", s) for s in secs] + [ref("area", a) for a in areas])
            text = f"{what} fails {check} after the corrective call: {msg}." + (f" {names}" if names else "")
            num = book.format(book.next_free())
            book.append(num, text, f"syr areas --build {self.k}; check {check}", to=self.paths["issues.md"])
            self.issue_qs.append({"category": "check", "doubt": text, "sections": secs, "areas": areas, "issue": num,
                                  "options": [{"letter": "a", "text": f"Keep {num} open for the project authority",
                                               "effect": "issue"},
                                              {"letter": "b", "text": f"Accept the proposal as it stands; {num} is answered",
                                               "effect": "keep"}],
                                  "recommendation": "a", "reason": f"{check}: {msg}", "source": "script"})

    # ------------------------------------------------------------ SYRA.R158
    def questions(self):
        qs = []
        for d in self.doubts:
            qs.append(d)
        qs += self.issue_qs
        for n, q in enumerate(self.reply["questions"], 1):
            if n in self.dropped:
                continue
            opts, letters = [], {}
            for i, o in enumerate(q.get("options") or []):
                letter = chr(ord("a") + i)
                letters[str(o.get("key", letter))] = letter
                opts.append({"letter": letter, "text": str(o.get("text") or ""), "effect": str(o.get("effect") or "")})
            x = {"category": "call", "doubt": collapse(q.get("question", "")),
                 "sections": [str(s) for s in q.get("sections") or []], "areas": [str(a) for a in q.get("areas") or []],
                 "options": opts, "recommendation": letters.get(str(q.get("recommendation"))),
                 "reason": collapse(q.get("reason") or ""), "source": "call"}
            qs.append(x)
        out = []
        for i, q in enumerate(qs, 1):
            out.append({"id": f"Q{i}", **{k: v for k, v in q.items() if v not in (None, [], "")}})
        out.append({"id": "Q0", "category": "approval",
                    "doubt": "Approve the list of functional areas and the section map as a set.",
                    "options": [{"letter": "y", "text": "Approve the list and the map: written as the functional-area "
                                                        "file where none exists (SYRA.R220)", "effect": "approve"},
                                {"letter": "n", "text": "Approve neither; nothing more is written", "effect": "none"}]})
        return out

    # ------------------------------------------------------------ SYRA.R157
    def gate(self, qs):
        k, reply = self.k, self.reply
        names = tree_names(self.store, self.cfg)
        L = [f"# Functional-area gate: build {k}", "",
             f"The functional areas and the section map that run {k} of iteration 0 proposes. Answer each question as "
             f"`Q<k><option>` or `Q<k>: <ruling>`, one or more per line, in `{ANSWERS}`, applied by "
             f"`syr answers {FAG} --build {k}`; a question left unanswered becomes an open issue of the run.", ""]
        L += ["## 1. What the checks hold", ""]
        lines = [f.line() for f in self.findings if not f.info]
        L += [f"- {x}" for x in lines] or ["- No failure."]
        smap = reply["sections"]
        per = Counter(e.get("area") for e in smap.values())
        L += ["", "## 2. Counts", "", f"- Areas: {len(reply['areas'])}"]
        L += [f"- Sections of area `{a['id']}`: {per.get(a['id'], 0)}" for a in reply["areas"]]
        L += [f"- Sections with `none`: {per.get(NONE, 0)}", ""]

        def block(title, items):
            out = [title, ""]
            if not items:
                return out + ["None.", ""]
            for q in items:
                cat = f" ({q['category']})" if q["category"] not in ("call", "check") else ""
                out += [f"### {q['id']}{cat}", "", q.get("doubt", ""), ""]
                out += [f"- `{o['letter']}`: {o['text']} (effect `{o['effect']}`)" for o in q["options"]]
                rec = next((o for o in q["options"] if o["letter"] == q.get("recommendation")), None)
                if rec:
                    out.append(f"- Recommendation: `{rec['letter']}`, written by the {q.get('source', 'script')}: "
                               f"{q.get('reason', '')}")
                out.append("")
            return out

        L += block("## 3. Doubts", [q for q in qs if q["category"] in DOUBTS])
        L += block("## 4. Questions of the checks (SYRA.R186)", [q for q in qs if q["category"] == "check"])
        L += block("## 5. Questions of the call", [q for q in qs if q["category"] == "call"])
        L += ["## 6. Areas", ""]
        for a in reply["areas"]:
            basis = ", ".join(f"[{b}] {names[b]}" if b in names else f"[{b}] (not in the product tree)" for b in a["basis"]) or "—"
            L.append(f"- `{a['id']}` {a['name']}: {a['subject']} Basis: {basis}.")
        L += ["", "## 7. Section map by area", ""]
        heads = self.src.heading
        for aid, title in [(a["id"], a["name"]) for a in reply["areas"]] + [(NONE, "no functional area")]:
            secs = [s for s, e in smap.items() if e.get("area") == aid]
            L += [f"### `{aid}` {title}", ""]
            for s in secs:
                note = smap[s].get("note")
                L.append(f"- {heads.get(s) or s + ' (before the first heading)'}" + (f": {note}" if note else ""))
            if not secs:
                L.append("- none")
            L.append("")
        other = [s for s, e in smap.items() if e.get("area") not in {a["id"] for a in reply["areas"]} | {NONE}]
        if other:
            L += ["### Sections mapped to no area of the list", ""] + [f"- {s}: `{smap[s].get('area')}`" for s in other] + [""]
        L += block("## 8. Approval of the list and the map", [q for q in qs if q["id"] == "Q0"])
        L += ["## 9. Review time", "", "time: ___ minutes", ""]
        return "\n".join(L)

    # ------------------------------------------------------------ the summary (stage `summary`)
    def summary(self):
        s, ad, cfg = self.run_.summary, self.ad, self.cfg
        for st in STAGES[:-1]:
            s.add("Stages", f"{st}: {self.stage_notes.get(st, 'done')}")
        s.add("Stages", "summary: done")
        s.add("Tokens", f"run sum {ad.total()} against the run bound {cfg.run_bound('areas')} (bounds.run.areas)")
        for kind in ("areas", "areas-corrective"):
            s.add("Tokens", f"call bound {kind}: {cfg.call_bound(kind)}")
        n = Counter("FAIL" if f.failure else "HELD" for f in self.findings if not f.info)
        s.add("Checks", f"{n.get('FAIL', 0)} failures, {n.get('HELD', 0)} held")
        for d in self.doubts:
            s.add("Doubts", f"{d['category']}: {d['doubt']}")
        if not self.doubts:
            s.add("Doubts", "none")
        out = self.store.out or self.store.project
        s.add("Gate page", str(out / self.paths["gate.md"]))


def tree_names(store, cfg):
    tree = store.read_yaml(cfg["tree"]) or {}
    return {str(i.get("id")): str(i.get("name", "")) for i in tree.get("items") or [] if isinstance(i, dict)}


# ====================================================================== SYRA.R156


def doubts(src, reply):
    """The doubts of §3.6, at most one per section and area, of the first kind of the table it meets."""
    out = []
    smap = reply["sections"]
    for s in src.sections:
        e = smap.get(s)
        if not e or e.get("area") in (NONE, None):
            continue
        a, head = e["area"], src.heading.get(s)
        where = f"Section {s}" + (f" ({head})" if head else "")
        if s == "0":
            kind, note, what = "general-matter", "front matter", "the front matter"
        elif src.chapter_header(s):
            kind, note, what = "general-matter", "chapter header", "a chapter header: its own passages are its heading only"
        elif s in src.stubs:
            kind, note, what = "stub", "stub", "a stub"
        elif src.table_section(s):
            kind, note, what = "table-section", "table section", "a section that holds only rows of the configured tables"
        else:
            continue
        out.append({"category": kind, "doubt": f"{where} is {what}, and is given the area `{a}`.", "sections": [s],
                    "areas": [a],
                    "options": [{"letter": "a", "text": f"Map section {s} to none with the note \"{note}\"",
                                 "effect": f"map {s} none {note}"},
                                {"letter": "b", "text": f"Keep section {s} in area {a}", "effect": "keep"},
                                {"letter": "c", "text": "Raise an issue", "effect": "issue"}],
                    "recommendation": "a", "reason": DOUBTS[kind], "source": "script"})
    for a in reply["areas"]:
        if len(a.get("basis") or []) == 1:
            out.append({"category": "single-basis",
                        "doubt": f"Area `{a['id']}` ({a.get('name', '')}) rests on one item of the product tree, "
                                 f"{a['basis'][0]}.", "areas": [a["id"]],
                        "options": [{"letter": "a", "text": f"Keep area {a['id']}", "effect": "keep"},
                                    {"letter": "b", "text": "Raise an issue", "effect": "issue"}],
                        "recommendation": "a", "reason": DOUBTS["single-basis"], "source": "script"})
    return out


# ====================================================================== the gate's answers (SYRA.R187, R220, R175)


class GateApply:
    """The application of one answers file of the functional-area gate of build `k` to a copy of its proposal."""

    def __init__(self, store, k, questions, answers, run, book):
        self.store, self.cfg, self.k = store, store.cfg, k
        self.questions, self.a, self.run, self.book = questions, answers, run, book
        self.paths = run_paths(k)
        data, _ = load_yaml_dups(store.read_text(self.paths["proposal.yaml"]))
        self.copy = {"areas": [dict(x) for x in (data or {}).get("areas") or []],
                     "sections": {str(s): dict(e or {}) for s, e in ((data or {}).get("sections") or {}).items()}}
        self.prior_rows = {}
        for e in run.data.get("applied") or []:
            self.prior_rows.update(e.get("rows") or {})
        self.rows, self.rulings, self.issue_answers, self.unanswered = {}, [], [], []
        self.notes = []

    def area(self, q, aid):
        a = next((x for x in self.copy["areas"] if str(x.get("id")) == aid), None)
        if a is None:
            raise Refused(f"answers file refused, nothing written: {q['id']} names area {aid}, which the proposal of "
                          f"build {self.k} does not hold")
        return a

    def remap(self, old, new):
        for e in self.copy["sections"].values():
            if e.get("area") == old:
                e["area"] = new

    def effect(self, q, eff):
        t = eff.split()
        verb = t[0] if t else ""
        if verb == "map" and len(t) >= 3:
            e = {"area": t[2]}
            if t[2] == NONE:
                e["note"] = " ".join(t[3:])
            self.copy["sections"][t[1]] = e
        elif verb == "keep":
            pass
        elif verb == "rename" and len(t) >= 3:
            self.area(q, t[1])["name"] = " ".join(t[2:])
        elif verb == "merge" and len(t) == 3:
            a, b = self.area(q, t[1]), self.area(q, t[2])
            b["basis"] = list(dict.fromkeys([*(b.get("basis") or []), *(a.get("basis") or [])]))
            self.copy["areas"] = [x for x in self.copy["areas"] if x is not a]
            self.remap(t[1], t[2])
        elif verb == "split" and len(t) >= 5:
            a = self.area(q, t[1])
            new = {"id": t[2], "name": " ".join(t[3:-1]), "subject": a.get("subject", ""), "basis": list(a.get("basis") or [])}
            i = self.copy["areas"].index(a)
            self.copy["areas"].insert(i + 1, new)
            for s in [x for x in t[-1].split(",") if x]:
                self.copy["sections"][s] = {"area": t[2]}
        else:
            raise Refused(f"answers file refused, nothing written: {q['id']}: effect `{eff}` is no effect of SYRA.R158")
        return verb

    def row(self, q, why):
        """A row of the run's `issues.md` for a question (effect `issue`, or left unanswered), naming its sections and
        areas; none for a question that is an issue already, or that has a row from an earlier answers file."""
        if q.get("issue"):
            self.notes.append(f"{q['id']}: {why}; {q['issue']} stays open")
            return None
        if q["id"] in self.prior_rows:
            self.rows[q["id"]] = self.prior_rows[q["id"]]
            self.notes.append(f"{q['id']}: {why}; its row {self.prior_rows[q['id']]} is there already")
            return self.prior_rows[q["id"]]
        names = " ".join([ref("section", s) for s in q.get("sections") or []] + [ref("area", a) for a in q.get("areas") or []])
        text = collapse(f"{q.get('doubt', '')} {names}")
        num = self.book.format(self.book.next_free())
        self.book.append(num, text, f"{FAG} build {self.k} {q['id']}", to=self.paths["issues.md"])
        self.rows[q["id"]] = num
        self.notes.append(f"{q['id']}: {why}; row {num}")
        return num

    def apply(self):
        """SYRA.R69: the options and rulings of every question other than `Q0`, in the order of the questions, then
        `Q0`."""
        qs = sorted([q for q in self.questions if q["id"] != "Q0"], key=lambda q: int(q["id"][1:]))
        for q in qs:
            qid = q["id"]
            if qid in self.a.choices:
                opt = next(o for o in q["options"] if o["letter"] == self.a.choices[qid])
                if opt["effect"].split()[:1] == ["issue"]:
                    self.row(q, "effect issue")
                else:
                    self.effect(q, opt["effect"])
                    self.notes.append(f"{qid}{opt['letter']}: {opt['effect']} applied to the copy")
                    if q.get("issue"):
                        self.issue_answers.append({"issue": q["issue"], "question": qid, "answer": opt["text"]})
            elif qid in self.a.rulings:
                self.ruling(q, self.a.rulings[qid])
            else:
                self.unanswered.append(qid)
                self.row(q, "left unanswered")
        if "Q0" in self.a.rulings:
            q0 = next(q for q in self.questions if q["id"] == "Q0")
            self.ruling(q0, self.a.rulings["Q0"])

    def ruling(self, q, text):
        self.rulings.append({"question": q["id"], "sections": [str(s) for s in q.get("sections") or []],
                             "areas": [str(a) for a in q.get("areas") or []], "answer": text, "date": today()})
        if q.get("issue"):
            self.issue_answers.append({"issue": q["issue"], "question": q["id"], "answer": text})
        self.notes.append(f"{q['id']}: ruling recorded in the run folder, not applied to the copy")


def check_copy(store, path, issues_rel):
    """`areas.*` on the copy, the run's `issues.md` read as an issues file (SYRA.R162): the findings."""
    load_registry()
    book = IssueBook(store, extra=[issues_rel])
    cctx = C.Context(store, book, areas_file=str(path))
    _, fs = C.run(None, cctx, names=list(AREA_CHECKS))
    return fs


def next_ruling(ids):
    n = max([int(m.group(1)) for i in ids if (m := re.fullmatch(r"R(\d+)", str(i)))] or [0]) + 1
    return f"R{n}"


def write_approved(ctx, g, entries, current):
    """SYRA.R220: the copy at the configured `areas` path; the rows of the run's `issues.md` appended to the file new
    issues go to; the rulings recorded by this answers file and by the earlier ones of the build, none applied before,
    appended to `rulings.yaml`. Returns the record of the three."""
    store, cfg = ctx.store, ctx.cfg
    store.allow_areas()
    store.write_text(cfg["areas"], dump_yaml(g.copy))
    answers = {}
    for e in [*entries, current]:
        for x in e.get("issue_answers") or []:
            answers[x["issue"]] = x["answer"]
    run_rows = g.book.file(g.paths["issues.md"]).rows
    nb = IssueBook(store)
    nums = []
    for r in run_rows:
        num = r["id"]
        if nb.known(num):
            new = nb.format(nb.next_free())
            ctx.info(f"issue {num} of build {g.k}: the number is held by an issues file; appended as {new}")
            num = new
        ans = answers.get(r["id"])
        owner = r["row"].get(DEFAULT_COLS["owner"]) or None
        nb.append(num, r["question"], r["raised_by"], owner=owner, status="closed" if ans else "open", answer=ans or "")
        nums.append(num)
    data = store.read_yaml(RULINGS) or {"rulings": []}
    data.setdefault("rulings", [])
    ids = [r.get("id") for r in data["rulings"]]
    base = store.read_base(RULINGS)
    if base:
        from syr.common import load_yaml
        ids += [r.get("id") for r in (load_yaml(base.decode("utf-8"), text=True) or {}).get("rulings") or []]
    added = []
    for e in [*entries, current]:
        for x in e.get("rulings") or []:
            rid = next_ruling(ids)
            ids.append(rid)
            data["rulings"].append({"id": rid, "gate": FAG, "question": x["question"], "sections": x["sections"],
                                    "areas": x["areas"], "answer": x["answer"], "date": x["date"],
                                    "applied": f"recorded at the functional-area gate of build {g.k}; no item changed"})
            added.append(rid)
    if added:
        store.write_yaml(RULINGS, data)
    return {"areas": cfg["areas"], "issues": nums, "rulings": added}


def run_gate_answers(ctx):
    """`syr answers functional-area-gate --build <k>` (module docstring)."""
    from syr.answers import parse
    store, cfg = ctx.store, ctx.cfg
    k = ctx.args.build
    paths = run_paths(k)
    for n in ("proposal.yaml", "questions.yaml", "issues.md"):
        if not store.exists(paths[n]):
            raise Refused(f"syr answers {FAG} --build {k}: no {paths[n]}: run `syr areas --build {k}` first; nothing written")
    if not store.exists(ANSWERS):
        raise Refused(f"syr answers {FAG}: no answers file {ANSWERS}")
    data = store.read_bytes(ANSWERS)
    sha = sha256_bytes(data)
    run = ctx.run(f"answers/{FAG}/{k}")
    entries = list(run.data.get("applied") or [])
    if sha in [e.get("sha256") for e in entries]:  # SYRA.R149
        raise Refused(f"syr answers {FAG} --build {k}: the answers file {ANSWERS} (SHA-256 {sha}) is already applied in "
                      "full (SYRA.R149); nothing written")
    questions = (store.read_yaml(paths["questions.yaml"]) or {}).get("questions") or []
    a = parse(data.decode("utf-8"), questions, False)  # SYRA.R179, SYRA.R180
    book = IssueBook(store, extra=[paths["issues.md"]])
    g = GateApply(store, k, questions, a, run, book)
    g.apply()
    copy_path = write(run.dir / "proposal.yaml", dump_yaml(g.copy))
    fs = check_copy(store, copy_path, paths["issues.md"])
    q0 = a.choices.get("Q0")
    entry = {"sha256": sha, "file": ANSWERS, "date": today(), "time": a.time, "q0": q0, "rulings": g.rulings,
             "issue_answers": g.issue_answers, "rows": g.rows, "unanswered": g.unanswered}
    if q0 == "y":
        unheld = [f for f in fs if f.failure]
        if store.exists(cfg["areas"]) or unheld:  # SYRA.R175
            store.discard()
            why = (f"a file exists at the configured `areas` path {cfg['areas']}" if store.exists(cfg["areas"])
                   else "areas.* on the copy reports a failure that no open issue holds")
            raise Refused(f"syr answers {FAG} --build {k}: Q0y, but {why} (SYRA.R175); nothing written",
                          [f.line() for f in unheld])
        earlier = [e for e in entries if e.get("q0") != "y"]
        entry["written"] = write_approved(ctx, g, earlier, entry)
    with ctx.event(run, f"answers {FAG} build {k}", extra=[ANSWERS]):
        pass  # the staged rows, and on approval the areas file, the issue rows and the rulings
    run.data.setdefault("applied", []).append(entry)
    run.save()
    s = run.summary
    s.add("Answers file", f"{ANSWERS}, SHA-256 {sha}, applied in full to the copy {copy_path}")
    s.add("Review", f"time: {a.time if a.time is not None else 'not given'} minutes")
    for line in g.notes:
        s.add("Applied", line)
    for f in fs:
        s.add("Checks of the copy", f.line())
    if q0 == "y":
        w = entry["written"]
        s.add("Written", f"{w['areas']}; issue rows {', '.join(w['issues']) or 'none'}; rulings {', '.join(w['rulings']) or 'none'}")
    else:
        s.add("Written", f"Q0{q0 or ' unanswered'}: no areas file; the rulings and answers to issues stay in this run folder")
    return OK
