#!/usr/bin/env python3
"""Migrate the records of a SYR workspace made under process.md revision 3 to revision 4 (gate G1).

Usage: migrate_rev4.py WS [--packets DIR] [--methodology REV] [--write] [--report FILE]

- WS is a copy of the workspace (a clone at the tag of the suspended run): the script never commits, and writes only with
  --write, into WS/syr/records, refusing a WS whose records have changes not committed.
- Dry run (default): per row G1-01 to G1-44 of the gate record (records/me-01/rev4-g1-summary.md §2) the records the script
  changes (M) and the records it lists for a reading or judgement again (J), beside the gate record's counts; per record file
  the distinct records hit, beside the gate's table.
- M: the mechanical changes of §2, made from data already in the records: kind renamed (G1-03); `rests_on` from the statements
  the writer's reason names (G1-01); a deferral as an act with its disposing event and condition, the issue `open` (G1-18,
  G1-19, G1-23); `answer` as the act `answer` (form); the admissible answers parsed from the analysis with the one that
  leaves the issue open marked and the recommendation named (G1-24); dispositions `stands` for the items in question of an
  issue closed by an answer, as typed after it (G1-06); a dropped row `withdrawn` with its issue, a topic row's tailoring from
  the confirmation's words (G1-13); every revision named by its full identifier, the methodology pinned to revision 4
  (G1-17).
- J: the candidates of §2 (the verdict needs the source or the authority's words), with their consequences: the live
  requirements citing a candidate part, the requirement readings of those requirements, the source readings of the
  candidate parts' statements.
- --packets: the reading packets of the run (they are git-ignored, absent from a clone); G1-43 needs them.

The selectors mirror records/me-01/rev4-data/g1_count.py at the gate; a difference of count is printed beside the gate's."""
import argparse
import collections
import copy
import json
import re
import subprocess
import sys
from pathlib import Path

REV4 = "6860ab83b5b618adc2d0187c5cdee963dd6cfb43"
FILES = ["statements", "sources", "start", "topics", "context", "conditions", "items", "parts", "issues", "requirements",
         "settlements", "findings", "approvals"]

# the gate record's counts (rev4-g1-summary.md §2 at c8d0870): per row, per file (M, J)
GATE = {
    "G1-01": {"parts": (510, 160)}, "G1-02": {"parts": (0, 282), "requirements": (0, 9)}, "G1-03": {"parts": (160, 155)},
    "G1-05": {"issues": (0, 4), "parts": (0, 14)}, "G1-06": {"issues": (2, 0)}, "G1-08": {"parts": (0, 1)},
    "G1-10": {"parts": (0, 40), "requirements": (0, 1)}, "G1-13": {"context": (3, 0), "topics": (15, 0)},
    "G1-14": {"conditions": (0, 2), "sources": (0, 1)},
    "G1-17": {"approvals": (1, 0), "issues": (20, 0), "start": (1, 0)}, "G1-18": {"issues": (4, 2)},
    "G1-19": {"issues": (5, 0)}, "G1-20": {"findings": (0, 56)}, "G1-21": {"findings": (0, 56)}, "G1-23": {"issues": (5, 0)},
    "G1-24": {"issues": (113, 0)}, "G1-26": {"issues": (0, 8)}, "G1-27": {"issues": (0, 23)}, "G1-29": {"issues": (0, 98)},
    "G1-33": {"approvals": (0, 1)},
    "G1-43": {"readings/requirement-1.jsonl": (0, 2), "readings/requirement-2.jsonl": (0, 1)},
}
GATE_FILES = {"statements": (1375, 0, 0), "sources": (2, 0, 1), "start": (9, 1, 0), "topics": (15, 15, 0),
              "context": (32, 3, 0), "conditions": (14, 0, 2), "items": (295, 0, 0), "parts": (2074, 433, 481),
              "issues": (113, 13, 100), "requirements": (10, 0, 9), "settlements": (498, 0, 0), "findings": (56, 0, 56),
              "approvals": (1, 0, 1), "readings": (397, 0, 3)}


class Refused(Exception):
    pass


def git(ws, *a, check=True):
    p = subprocess.run(["git", *a], cwd=ws, capture_output=True, text=True)
    if check and p.returncode:
        raise Refused(f"git {' '.join(a)}: {p.stderr.strip()}")
    return p.stdout.strip()


def load(ws):
    rec = Path(ws) / "syr" / "records"
    R = {f: [json.loads(x) for x in (rec / f"{f}.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
         if (rec / f"{f}.jsonl").exists() else [] for f in FILES}
    READ = {f"readings/{p.name}": [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()]
            for p in sorted((rec / "readings").glob("*.jsonl"))}
    return R, READ


# ---------------------------------------------------------------- selection (mirrors g1_count.py)

class Sel:
    def __init__(self, ws, R, READ, packets=None):
        self.ws, self.R, self.READ, self.packets = ws, R, READ, packets
        self.P, self.I, self.C, self.K = R["parts"], R["issues"], R["context"], R["conditions"]
        self.REQ, self.F = R["requirements"], R["findings"]
        self.S = {s["id"]: s for s in R["statements"]}
        self.ISS = {i["id"]: i for i in self.I}
        self.IDX = {"issues": {i["id"]: n for n, i in enumerate(self.I)},
                    "requirements": {r["id"]: n for n, r in enumerate(self.REQ)}}
        self.by_stmt = collections.defaultdict(list)
        for n, p in enumerate(self.P):
            self.by_stmt[p["statement"]].append(n)
        pre = sorted({s["id"].split("-")[0] for s in R["statements"]})
        self.IDRX = re.compile(r"(?:%s)-[0-9][0-9.]*-[A-Z]?[0-9][0-9.]*" % "|".join(map(re.escape, pre or ["STM"])))
        self.rows = {}

    def item_parts(self, item):
        ws = item.get("words") or []
        return {n for n in self.by_stmt.get(item.get("ref"), [])
                if not ws or any(w in x or x in w for w in ws for x in self.P[n]["words"])}

    @staticmethod
    def q(i):
        return [x for x in i.get("items") or [] if x.get("as") == "question"]

    def from_parts(self, r):
        out = set()
        for c in r.get("citations") or []:
            if c.get("role") == "from" and "statement" in c:
                out |= self.item_parts({"ref": c["statement"], "words": c.get("words")})
        return out

    @staticmethod
    def has_act(i):
        return bool(i.get("answer"))

    def row(self, rid, why, **kw):
        hits = {}
        for f, groups in kw.items():
            f = f.replace("__", "/").replace("_jsonl", ".jsonl")
            d = hits.setdefault(f, {})
            for idxs, cls in groups:
                for n in idxs:
                    if d.get(n) != "J":
                        d[n] = cls
        self.rows[rid] = {"why": why, "hits": hits}

    def named_other(self, p):
        return {m.rstrip(".") for m in self.IDRX.findall(p.get("reason") or "")} - {p["statement"]}

    def run(self):
        P, I, C, K, REQ, F, R = self.P, self.I, self.C, self.K, self.REQ, self.F, self.R
        ic = {k for k, p in enumerate(P) if p.get("kind") == "interface condition"}
        named = {k for k, p in enumerate(P) if self.named_other(p)}
        self.row("G1-01", "kind `interface condition` J; `rests_on` from the reason M", parts=[(named - ic, "M"), (ic, "J")])

        inrows = {c["name"] for c in C if any(e.get("direction") == "in" for e in c.get("entries") or [])}
        rxin = re.compile(r"defines (?:the \w+ of )?what crosses|`in` entr|stated of the (?:system's )?(?:own )?(?:input|port)|"
                          r"own (?:input|port)|system's (?:own )?(?:input|port)|key of the row|by the heading|receiving path|"
                          r"input rule|must accept|at its input|of the port", re.I)
        own_port = {k for k, p in enumerate(P) if p["type"] == "requirement" and set(p.get("names") or []) & inrows
                    and rxin.search(p.get("reason") or "") and "direction `both`" not in (p.get("reason") or "")}
        sender = {k for k, p in enumerate(P) if p.get("kind") == "interface condition" and set(p.get("names") or []) & inrows}
        req02 = {self.IDX["requirements"][r["id"]] for r in REQ if self.from_parts(r) & own_port}
        self.row("G1-02", "input parts and the requirements citing them", parts=[(own_port | sender, "J")],
                 requirements=[(req02, "J")])

        assum = {k for k, p in enumerate(P) if p.get("kind") == "assumption"}
        self.row("G1-03", "kind renamed M; assumptions J", parts=[(ic, "M"), (assum, "J")])

        mech = [i for i in I if i["family"].startswith("mechanism")]
        mparts = set()
        for i in mech:
            for x in self.q(i):
                mparts |= {k for k in self.item_parts(x) if P[k]["type"] == "requirement"}
        self.row("G1-05", "mechanism issues and their requirement parts", issues=[({self.IDX["issues"][i["id"]] for i in mech}, "J")],
                 parts=[(mparts, "J")])

        closed_ans = [i for i in I if i["status"] == "closed" and self.has_act(i)]
        self.need_disp = [i for i in closed_ans if any(self.item_parts(x) or x["ref"].startswith("item:") for x in self.q(i))]
        self.row("G1-06", "dispositions at the issue", issues=[({self.IDX["issues"][i["id"]] for i in self.need_disp}, "M")])

        log = git(self.ws, "log", "--format=@@%s", "--name-only", check=False)
        a13 = [b for b in log.split("@@") if b.startswith("[A13]") and "syr/records/parts.jsonl" in b]
        self.a13_parts = len(a13)

        ans_info = set()
        for i in I:
            if self.has_act(i) and not i["answer"].get("deferral"):
                for x in self.q(i):
                    ans_info |= {k for k in self.item_parts(x) if P[k]["type"] == "information"}
        self.row("G1-08", "information parts an answer decides on", parts=[(ans_info, "J")])

        op = re.compile(r"\d[\d.,]*\s*(?:[A-Za-z-]+\s*)?[×*/+÷]\s*\(?\d")
        comp = {k for k, p in enumerate(P) if p["type"] != "information" and
                (("=" in " ".join(p["words"]) and op.search(" ".join(p["words"]))) or re.search(r"comput|derivation", p.get("reason") or ""))}
        req10 = {self.IDX["requirements"][r["id"]] for r in REQ if self.from_parts(r) & comp}
        self.row("G1-10", "computed values", parts=[(comp, "J")], requirements=[(req10, "J")])

        dropped = {k for k, c in enumerate(C) if c["status"] not in ("confirmed", "undecided", "withdrawn", "draft")}
        named_dropped = {k for k, p in enumerate(P) if set(p.get("names") or []) & {C[d]["name"] for d in dropped}}
        topics = {k for k, t in enumerate(R["topics"]) if not t.get("words") and not t.get("tailoring")}
        self.row("G1-13", "rows withdrawn, topics' tailoring", context=[(dropped, "M")], topics=[(topics, "M")],
                 parts=[(named_dropped, "J")])

        def walk(o, path=""):
            if isinstance(o, dict):
                for k2, v in o.items():
                    yield from walk(v, path + "." + k2)
            elif isinstance(o, list):
                for v in o:
                    yield from walk(v, path + "[]")
            elif isinstance(o, str):
                yield path, o

        def prose(r):
            return any(len(s.split()) >= 18 and not pth.endswith("words") for pth, s in walk(r))
        self.row("G1-14", "long prose fields", context=[({k for k, c in enumerate(C) if prose(c)}, "J")],
                 conditions=[({k for k, c in enumerate(K) if prose(c)}, "J")],
                 sources=[({k for k, s in enumerate(R["sources"]) if prose(s)}, "J")])

        tags = set(git(self.ws, "tag", "-l", check=False).split())
        self.tags = tags
        tag_rx = re.compile(r"\b(?:%s)\b" % "|".join(map(re.escape, sorted(tags, key=len, reverse=True)))) if tags else None
        rev17 = collections.defaultdict(set)
        for f in ("approvals", "issues", "start"):
            for k, r in enumerate(R[f]):
                for pth, s in walk(r):
                    if pth.endswith(".input") or pth.endswith(".words"):
                        continue
                    if (pth.endswith("revision") and not re.fullmatch(r"[0-9a-f]{40}", s)) or (tag_rx and tag_rx.search(s)):
                        rev17[f].add(k)
        self.row("G1-17", "revisions by their full identifier", **{f: [(v, "M")] for f, v in rev17.items()})

        self.deferred = [i for i in I if i["status"] == "answered" and i.get("answer") and i["answer"].get("deferral")]
        conf = next((a for a in R["approvals"] if a.get("kind") == "confirmation"), None)
        v1 = ""
        if conf:
            p = Path(self.ws) / "syr" / "inputs" / conf["input"]
            v1 = p.read_text(encoding="utf-8") if p.exists() else ""
        fwd = [i for i in I if self.has_act(i) and conf and i["answer"]["input"] != conf["input"]
               and re.search(r"\*\*" + i["id"] + r"\.\*\*[^\n]*Forward it", v1)]
        self.forward_candidates = fwd
        dix = {self.IDX["issues"][i["id"]] for i in self.deferred}
        self.row("G1-18", "deferrals as acts; forwardings recorded as no act", issues=[(dix, "M"),
                                                                                       ({self.IDX["issues"][i["id"]] for i in fwd}, "J")])
        self.row("G1-19", "conditions for reconsideration", issues=[(dix, "M")])
        allf = set(range(len(F)))
        self.row("G1-20", "finding references: owner and identifier", findings=[(allf, "J")])
        self.row("G1-21", "finding references: placed by §8.2", findings=[(allf, "J")])
        self.row("G1-23", "a deferral is no answer to apply", issues=[(dix, "M")])
        self.parsed = {i["id"]: parse_analysis(i.get("analysis") or "") for i in I}
        ok = {k for k, i in enumerate(I) if self.parsed[i["id"]]["open"]}
        self.row("G1-24", "the open answer marked", issues=[(ok, "M"), (set(range(len(I))) - ok, "J")])

        def key(r):
            if r.startswith("context:"):
                return "row:" + r[8:].split(".")[0]
            if r.startswith("condition:"):
                return "cond:" + r[10:]
            return r if r.startswith(("start:", "source:")) else None
        acts = [i for i in I if self.has_act(i)]
        first = conf["input"] if conf else None
        c26 = set()
        for x in I:
            if self.has_act(x) and x["answer"]["input"] == first:
                continue
            earlier = [y for y in acts if y is not x and (not self.has_act(x) or y["answer"]["input"] == first)]
            qx = {key(t["ref"]) for t in self.q(x)} - {None}
            for y in earlier:
                ay = {key(t["ref"]) for t in y["items"]} - {None}
                same = x["family"] == y["family"] and len(x["family"].split(":", 1)[-1].split()) > 1
                if qx & ay or same:
                    c26.add(x["id"])
        c26 |= {i["id"] for i in fwd}
        self.row("G1-26", "settled from an earlier act", issues=[({self.IDX["issues"][k] for k in c26}, "J")])
        wait = set()
        for k, i in enumerate(I):
            if i["status"] == "closed":
                continue
            others = set(re.findall(r"I-[0-9a-f]{4}", i.get("analysis") or "")) - {i["id"]}
            if any(o in self.ISS and self.ISS[o]["status"] != "closed" for o in others):
                wait.add(k)
        self.row("G1-27", "waiting", issues=[(wait, "J")])
        self.row("G1-29", "what each admissible answer changes, with how",
                 issues=[({k for k, i in enumerate(I) if i["status"] != "closed"}, "J")])
        self.row("G1-33", "the authority's words against the forms of §11", approvals=[(set(range(len(R["approvals"]))), "J")])

        where_req = {r["id"] for r in REQ if r["text"].startswith("Where ")}
        lines43 = collections.defaultdict(set)
        self.packets_read = bool(self.packets and Path(self.packets).is_dir())
        if self.packets_read:
            for d in sorted(Path(self.packets).glob("requirement-*")):
                pk = json.loads((d / "packet.json").read_text(encoding="utf-8"))
                for r in pk.get("requirements") or []:
                    if r["id"] in where_req and not any("condition" in k2 for k2 in r):
                        f = f"readings/{d.name}.jsonl"
                        for k, line in enumerate(self.READ.get(f, [])):
                            if line.get("item") == r["id"]:
                                lines43[f].add(k)
        self.row("G1-43", "requirement readings shown no condition row",
                 **{f.replace("/", "__").replace(".jsonl", "_jsonl"): [(v, "J")] for f, v in lines43.items()})
        return self.rows


# ---------------------------------------------------------------- the analysis of an issue (G1-24)

def parse_analysis(t):
    """The admissible answers of a revision-3 analysis written "(a) …; (b) …; (c) left open or deferred …
    Recommendation: (x)": labels in order from (a), the one that leaves the issue open marked by its words, the
    recommendation named. Returns {admissible, open, recommended, rationale_from}; `open` None where no answer has the
    words. The rationale is the text after the recommendation; where nothing follows it (76 issues of the L4 run, increment 4),
    the analysis gives its reason in the recommended answer's own text ("(a) … Follows the words …"), and the rationale is
    that text, verbatim: `rationale_from` "answer" (else "after")."""
    rec = re.search(r"(?:Recommendation:|No recommendation beyond)\s*\(([a-z])\)\s*[.:]?\s*(.*)$", t, re.S)
    body = t[: rec.start()] if rec else t
    marks, want = [], "a"
    for m in re.finditer(r"\(([a-z])\)\s", body):
        if m.group(1) == want:
            marks.append(m)
            want = chr(ord(want) + 1)
    adm = []
    for n, m in enumerate(marks):
        end = marks[n + 1].start() if n + 1 < len(marks) else len(body)
        text = body[m.end():end].strip().rstrip(";").strip()
        adm.append({"label": m.group(1), "text": text, "open": bool(re.match(r"left open or deferred", text, re.I))})
    opn = next((a["label"] for a in adm if a["open"]), None)
    recommended = {"label": rec.group(1), "rationale": rec.group(2).strip()} if rec else None
    if recommended and not any(a["label"] == recommended["label"] for a in adm):
        recommended = None
    frm = None
    if recommended:
        frm = "after"
        if not recommended["rationale"]:
            recommended["rationale"] = next(a["text"] for a in adm if a["label"] == recommended["label"])
            frm = "answer"
    return {"admissible": adm, "open": opn, "recommended": recommended, "rationale_from": frm}


BASIS = re.compile(r"\b(?:[Ff]ollow(?:s|ing)?|[Bb]ecause|[Ss]ince)\b")


# ---------------------------------------------------------------- the M changes

def migrate(ws, R, sel, methodology=REV4):
    """The records after the M changes, and the list of changes made (file, key, what)."""
    R = copy.deepcopy(R)
    done = []
    S = sel.S

    def resolve(ref):
        return git(ws, "rev-parse", f"{ref}^{{commit}}", check=False) or None

    def full_where(s):
        if not s or not sel.tags:
            return s
        return re.sub(r"\b(%s)\b" % "|".join(map(re.escape, sorted(sel.tags, key=len, reverse=True))),
                      lambda m: resolve(m.group(1)) or m.group(1), s)

    for p in R["parts"]:
        if p.get("kind") == "interface condition":
            p["kind"] = "interface characteristic"
            done.append(("parts", p["statement"], "kind renamed interface characteristic (G1-03)"))
        rests = sorted(x for x in sel.named_other(p) if x in S)
        if rests and not p.get("rests_on"):
            p["rests_on"] = rests
            done.append(("parts", p["statement"], f"rests_on {rests} from the reason (G1-01)"))
    for x in R["start"]:
        if x.get("field") == "methodology" and x.get("revision") != methodology:
            done.append(("start", "methodology", f"revision {x.get('revision')} -> {methodology} (G1-17; pinned to revision 4)"))
            x["revision"] = methodology
    conf = next((a for a in R["approvals"] if a.get("kind") == "confirmation"), None)
    for a in R["approvals"]:
        if not re.fullmatch(r"[0-9a-f]{40}", str(a.get("revision", ""))):
            full = a.get("commit") or resolve(a["revision"])
            a["tag"], a["revision"] = a["revision"], full
            done.append(("approvals", a["tag"], f"revision by its full identifier {full} (G1-17)"))
        for k in ("where", "shown"):
            if a.get(k) and full_where(a[k]) != a[k]:
                a[k] = full_where(a[k])
    for t in R["topics"]:
        if not t.get("tailoring") and conf:
            t["tailoring"] = {k: conf[k] for k in ("words", "input", "span", "who", "when", "where")}
            t["tailoring"]["where"] = full_where(t["tailoring"]["where"])
            done.append(("topics", t["topic"], "tailoring: the words of the V1 confirmation (G1-13)"))
    for c in R["context"] + R["conditions"]:
        if c.get("status") == "dropped":
            ref = ("context:" + c["name"]) if "name" in c else ("condition:" + c["dimension"])
            iss = c.get("issue") or next((i["id"] for i in R["issues"] if i.get("answer") and any(
                str(x.get("ref", "")).split(".")[0] == ref and x.get("as") == "question" for x in i.get("items") or [])), None)
            c["status"], c["issue"] = "withdrawn", iss
            done.append(("context", c.get("name") or c.get("dimension"), f"dropped -> withdrawn with {iss} (G1-13)"))
    for i in R["issues"]:
        had_answer, had_acts = "answer" in i, "acts" in i
        a = i.pop("answer", None)
        if had_answer and a is None:
            done.append(("issues", i["id"], "null `answer` dropped (form)"))
        acts = list(i.get("acts") or [])
        if a:
            act = {k: a.get(k) for k in ("words", "input", "span", "who", "when", "where")}
            act["where"] = full_where(act.get("where"))
            if a.get("deferral"):
                act.update(act="deferral", disposing=a["deferral"],
                           conditions=[{"kind": "authority states", "words": a["deferral"]}])
                done.append(("issues", i["id"], "deferral as an act, its disposing event a condition; resolution open "
                                                "(G1-18, G1-19, G1-23)"))
            else:
                act["act"] = "answer"
                done.append(("issues", i["id"], "answer as the act `answer` (form)"))
            if act["where"] != a.get("where"):
                done.append(("issues", i["id"], "act's where by the full identifier (G1-17)"))
            acts.append(act)
        i["acts"] = acts
        if not had_acts and not acts:
            done.append(("issues", i["id"], "`acts` [] added (form)"))
        if i.get("status") == "answered":
            i["status"] = "open"
        if isinstance(i.get("proposes"), dict):
            i["proposes"] = [i["proposes"]]
        elif not i.get("proposes"):
            if i.get("proposes") != []:
                done.append(("issues", i["id"], "`proposes` null -> [] (form)"))
            i["proposes"] = []
        pa = sel.parsed.get(i["id"]) or {}
        if pa.get("open") and not i.get("admissible"):
            i["admissible"] = pa["admissible"]
            if pa.get("recommended"):
                i["recommended"] = pa["recommended"]
            done.append(("issues", i["id"], f"admissible answers {[x['label'] for x in pa['admissible']]}, ({pa['open']}) "
                                            f"marked open, recommendation {(pa.get('recommended') or {}).get('label')} (G1-24)"))
    need = {i["id"] for i in sel.need_disp}
    for i in R["issues"]:
        if i["id"] in need and not i.get("dispositions"):
            disp = []
            for x in [y for y in i.get("items") or [] if y.get("as") == "question"]:
                ref = x.get("ref", "")
                if ref.startswith("item:"):
                    disp.append({"ref": ref, "disposition": "stands"})
                elif sel.item_parts(x):
                    d = {"ref": ref, "disposition": "stands"}
                    if x.get("words"):
                        d["words"] = x["words"]
                    disp.append(d)
            i["dispositions"] = disp
            done.append(("issues", i["id"], f"{len(disp)} dispositions `stands`, from the parts as typed after the answer (G1-06)"))
    return R, done


# ---------------------------------------------------------------- J, with consequences

def judged(sel, rows):
    R, P, REQ = sel.R, sel.P, sel.REQ
    jparts = {k for r in rows.values() for k, c in r["hits"].get("parts", {}).items() if c == "J"}
    stmts = {P[k]["statement"] for k in jparts}
    cites = {}
    for r in REQ:
        if r.get("withdrawn"):
            continue
        roles = {c.get("role") for c in r.get("citations") or [] if c.get("statement") in stmts and
                 any(sel.item_parts({"ref": c["statement"], "words": c.get("words")}) & jparts for _ in [0])}
        if roles:
            cites[r["id"]] = sorted(x for x in roles if x)
    reqs = set(cites)
    req_readings = sorted({f for f, lines in sel.READ.items() if lines and lines[0].get("kind") == "requirement"
                           for x in lines[1:] if x.get("item") in reqs})
    src_readings = sorted({f for f, lines in sel.READ.items() if lines and lines[0].get("kind") == "source"
                           for x in lines[1:] if x.get("item") in stmts})
    per_row = {}
    for rid, r in rows.items():
        js = {f: sorted(k for k, c in d.items() if c == "J") for f, d in r["hits"].items()}
        js = {f: v for f, v in js.items() if v}
        if js:
            per_row[rid] = {f: [key_of(sel, f, k) for k in v] for f, v in js.items()}
    return {"rows": per_row, "consequences": {
        "requirements citing a candidate part": cites,
        "requirement readings of them (not current once a cited part is retyped)": req_readings,
        "source readings of the candidate parts' statements (differences computed again)": src_readings}}


def key_of(sel, f, k):
    if f == "parts":
        p = sel.P[k]
        return f"{p['statement']} «{(p['words'] or [''])[0][:40]}»"
    rows = sel.R.get(f) or sel.READ.get(f) or []
    x = rows[k] if k < len(rows) else {}
    return x.get("id") or x.get("name") or x.get("dimension") or x.get("item") or x.get("topic") or x.get("revision") or k


# ---------------------------------------------------------------- counts

def counts(rows):
    per_row = {}
    agg = collections.defaultdict(dict)
    for rid, r in rows.items():
        per_row[rid] = {}
        for f, d in r["hits"].items():
            m = sum(1 for c in d.values() if c == "M")
            j = sum(1 for c in d.values() if c == "J")
            if m or j:
                per_row[rid][f] = (m, j)
            fk = "readings" if f.startswith("readings/") else f
            for k, c in d.items():
                if agg[fk].get((f, k)) != "J":
                    agg[fk][(f, k)] = c
    files = {f: (sum(1 for c in d.values() if c == "M"), sum(1 for c in d.values() if c == "J")) for f, d in agg.items()}
    return per_row, files


def report(ws, R, READ, sel, rows, done, packets):
    per_row, files = counts(rows)
    L = [f"migrate_rev4 dry run on {ws} at {git(ws, 'rev-parse', 'HEAD', check=False)[:12]}"
         + ("" if sel.packets_read else " (no packets: G1-43 not selected)"), "",
         "Per row of the gate record §2: M and J by file, this run beside the gate's (M, J).", "",
         "| Row | File | This run M | This run J | Gate M | Gate J |", "|---|---|---|---|---|---|"]
    for rid in sorted(set(per_row) | set(GATE)):
        fs = sorted(set(per_row.get(rid, {})) | set(GATE.get(rid, {})))
        for f in fs:
            m, j = per_row.get(rid, {}).get(f, (0, 0))
            gm, gj = GATE.get(rid, {}).get(f, (0, 0))
            flag = "" if (m, j) == (gm, gj) else " ≠"
            L.append(f"| {rid}{flag} | {f} | {m} | {j} | {gm} | {gj} |")
    L += ["", "Per record file, distinct records hit (J over M), beside the gate's table.", "",
          "| File | Records | M | J | Gate records | Gate M | Gate J |", "|---|---|---|---|---|---|---|"]
    tot = [0, 0, 0, 0, 0, 0]
    for f in FILES + ["readings"]:
        n = sum(len(v) for v in READ.values()) if f == "readings" else len(R[f])
        m, j = files.get(f, (0, 0))
        gn, gm, gj = GATE_FILES[f]
        flag = "" if (n, m, j) == (gn, gm, gj) else " ≠"
        L.append(f"| {f}{flag} | {n} | {m} | {j} | {gn} | {gm} | {gj} |")
        tot = [a + b for a, b in zip(tot, [n, m, j, gn, gm, gj])]
    L.append(f"| All | {tot[0]} | {tot[1]} | {tot[2]} | {tot[3]} | {tot[4]} | {tot[5]} |")
    made = collections.Counter(re.search(r"\((G1-[\d, G1-]+|form|form only)[^)]*\)$", w).group(1) if re.search(
        r"\((G1-[\d, G1-]+|form)[^)]*\)$", w) else w for _, _, w in done)
    L += ["", f"Changes made by the migration: {len(done)}; by rule: {dict(sorted(made.items()))}",
          f"Commits [A13] touching parts (G1-07 expects 0): {sel.a13_parts}"]
    unparsed = [i["id"] for i in R["issues"] if not sel.parsed[i["id"]]["open"]]
    norec = [i["id"] for i in R["issues"] if sel.parsed[i["id"]]["open"] and not sel.parsed[i["id"]]["recommended"]]
    inline = [i["id"] for i in R["issues"] if sel.parsed[i["id"]].get("rationale_from") == "answer"]
    basis = [x for x in inline if BASIS.search(sel.parsed[x]["recommended"]["rationale"])]
    empty = [i["id"] for i in R["issues"] if (sel.parsed[i["id"]]["recommended"] or {}).get("rationale") == ""]
    L += [f"Analyses whose admissible answers are not parsed (J under G1-24): {len(unparsed)} {unparsed}",
          f"Analyses parsed without a recommendation naming an answer: {len(norec)} {norec}",
          f"Recommendations with nothing after them, the rationale taken from the recommended answer's text: {len(inline)} "
          f"(a basis stated in it, 'follows', 'following', 'because' or 'since': {len(basis)}; none: {len(inline) - len(basis)})",
          f"Empty rationales after the migration: {len(empty)}"]
    return "\n".join(L) + "\n", per_row, files


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("ws")
    ap.add_argument("--packets")
    ap.add_argument("--methodology", default=REV4)
    ap.add_argument("--write", action="store_true", help="write the M changes into WS/syr/records (never commits)")
    ap.add_argument("--report", help="write the counts and the J list with its consequences as JSON")
    a = ap.parse_args(argv)
    ws = str(Path(a.ws).resolve())
    try:
        R, READ = load(ws)
        sel = Sel(ws, R, READ, a.packets)
        rows = sel.run()
        R2, done = migrate(ws, R, sel, a.methodology)
        text, per_row, files = report(ws, R, READ, sel, rows, done, a.packets)
        sys.stdout.write(text)
        if a.report:
            Path(a.report).write_text(json.dumps({
                "per_row": {k: {f: list(v) for f, v in d.items()} for k, d in per_row.items()},
                "per_file": {f: list(v) for f, v in files.items()},
                "changes": [list(x) for x in done], "judged": judged(sel, rows)}, ensure_ascii=False, indent=1) + "\n")
        if a.write:
            if git(ws, "status", "--porcelain", "--", "syr/records", check=False):
                raise Refused("the records have changes not committed: migrate a clean copy")
            rec = Path(ws) / "syr" / "records"
            for f in FILES:
                if R2[f] != R[f]:
                    (rec / f"{f}.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n"
                                                            for x in R2[f]), encoding="utf-8")
            print(f"written: {sum(1 for f in FILES if R2[f] != R[f])} record files in {rec} (not committed)")
    except Refused as e:
        print(f"refused: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
