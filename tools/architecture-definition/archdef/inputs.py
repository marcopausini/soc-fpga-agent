"""The input adapter (specification §2.5, ADA.R12 to ADA.R15): the output of `SYR` read into the input form of the
system level, `architecture/<thread>/inputs/requirements.yaml` (schema `input`), with `inputs/manifest.yaml`, the
SHA-256 of each `SYR` file read (ADA.R11). No other part of the capability reads a file of `SYR`.

One reader per form gives the neutral records (the input form itself, before the thread is selected); one writer
selects the thread and writes the form:

  reader `syr-agent` (the files of the `syr` agent, SYRA §2.2, §2.4; configuration `syr.files`):
    graphs       the area graph files: `header` (source, level, status, area), `rows` (with `tree` of children,
                 `children` nested, `reworded`, `reason`), `proposals` (with `unit`, `status`)
    issues       the issues graph: `issues` (`iss`, `subtype`, `concerns`, `source`, `unit`, `status`)
    issues_list  the issues list of `SYR` (`| Number | Question | Raised by | Owner | Status | Answer |`): the question
                 and the answer of each issue, verbatim
    parameters   the parameters graph: `parameters`
    passages     the passage index: `passages` (`id`, `n`, `section`, `text`, `anchor`)
  reader `pilot` (the pilot output of WI-025, evaluation mode only, ADA.R13; configuration `syr.files`):
    tree         the tree file of the pilot rows: `areas` with `rows` (`id`, `sid`, `text`, `tree` of nodes,
                 `status`), each node `id` `<sid>/<path>` with `text`, `when`, `reworded`, `reason`, `children`
    stated       the stated graph of the import: `source` and `items` (requirements by `sid`, with their anchor and
                 `type`, `verification`, `uses`; parameters)
    passages     the passage index
    units        a folder with `<unit>/reconcile.yaml` (`findings`: `id`, `kind`, `rows`, `question`, `options`,
                 `recommendation`, `iss`, `quotes`) and `<unit>/propose.yaml` (`proposals`: `id`, `passage`, `exact`,
                 `text`, `type`, `verification`, `status`)
    answers      the answers file of the pilot's review: the rule "recommendation" with its quoted line; every
                 finding takes its recommendation by that rule (the trial's reading, kept)

Each anchor of the input form is a quote anchor with the passage identifier, written by script from the passage index:
the passage of the anchor's section whose text holds its exact text (ADA.R29).

Gating (ADA.R15): in a project run, an item of a unit of the thread that is not `approved` (proposals that answer a
request of this capability apart) stops the adapter with exit 1 before any call, listing the items. In evaluation
mode the items keep their status.

Provenance: `trial/syr_input.py` (one reader per form, one writer; `PilotAdapter`), rewritten: the input form of the
package (no `reconciled` entries), the reader `syr-agent` added (ADA.R13), the review page of the pilot not parsed
(the recommendation is the reconcile reply's).
"""
import copy
import hashlib
import re
from pathlib import Path

from archdef.common import Refused, dump_yaml, load_yaml
from archdef.forms import schema_errors

ROW_KEYS = ("id", "sid", "text", "value", "apply", "type", "verification", "uses", "element", "status", "note")
NODE_KEYS = ("id", "when", "text", "reworded", "reason", "status", "element", "note")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def ws(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


class Reader:
    def __init__(self, cfg, root):
        self.cfg, self.root = cfg, Path(root)
        self.read_files = {}

    def files(self, key):
        v = ((self.cfg.get("syr") or {}).get("files") or {}).get(key)
        return [] if v is None else (v if isinstance(v, list) else [v])

    def load(self, rel):
        p = self.root / rel
        if not p.is_file():
            raise Refused(f"input adapter: {rel} not found")
        self.read_files[rel] = sha(p)
        return load_yaml(p) or {}

    def text(self, rel):
        p = self.root / rel
        if not p.is_file():
            raise Refused(f"input adapter: {rel} not found")
        self.read_files[rel] = sha(p)
        return p.read_text(encoding="utf-8")


def issues_list(text):
    """{ISS-n: (question, status, answer)} from an issues list of `SYR`."""
    out = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 6 and re.match(r"^ISS-\d+$", cells[0]):
            out[cells[0]] = (cells[1], cells[4], cells[5])
    return out


class SyrAgentReader(Reader):
    name = "syr-agent"

    def read(self):
        areas, version, digest = [], None, None
        for rel in self.files("graphs"):
            g = self.load(rel)
            h = g.get("header") or {}
            version = version or (h.get("source") or {}).get("version")
            digest = digest or (h.get("source") or {}).get("sha256")
            hstat = h.get("status")
            rows = []
            for r in g.get("rows") or []:
                row = {k: copy.deepcopy(r[k]) for k in ROW_KEYS if r.get(k) not in (None, [], "")}
                if "status" not in row and hstat:
                    row["status"] = hstat
                row["source"] = copy.deepcopy(r.get("source") or [])
                if r.get("tree"):
                    row["tree"] = [self.node(n, hstat) for n in r["tree"]]
                rows.append(row)
            props = []
            for p in g.get("proposals") or []:
                pr = {k: copy.deepcopy(p[k]) for k in ("id", "text", "type", "verification", "uses", "element", "unit",
                                                       "status") if p.get(k) not in (None, [], "")}
                pr["source"] = copy.deepcopy(p.get("source") or [])
                props.append(pr)
            areas.append({"area": (h.get("area") or {}).get("id"), "name": (h.get("area") or {}).get("name"),
                          "rows": rows, "proposals": props})
        listed = {}
        for rel in self.files("issues_list"):
            listed.update(issues_list(self.text(rel)))
        issues = []
        for rel in self.files("issues"):
            for i in self.load(rel).get("issues") or []:
                q, st, ans = listed.get(i.get("iss"), (None, None, None))
                it = {"id": i["id"], "iss": i.get("iss"), "unit": i.get("unit"), "subtype": i.get("subtype"),
                      "concerns": list(i.get("concerns") or []), "question": q,
                      "source": copy.deepcopy(i.get("source") or [])}
                if ans:
                    it["answer"] = {"text": ans, "file": self.files("issues_list")[0], "row": i.get("iss")}
                issues.append(it)
        params = []
        for rel in self.files("parameters"):
            for p in self.load(rel).get("parameters") or []:
                params.append({"id": p["id"], "name": p.get("name"), "value": p.get("value"), "unit": p.get("unit"),
                               "source": copy.deepcopy(p.get("source") or []), **({"status": p["status"]} if p.get("status") and p["status"] != "approved" else {})})
        passages = []
        for rel in self.files("passages"):
            passages += [copy.deepcopy(x) for x in self.load(rel).get("passages") or []]
        return {"source": {"version": version, "hash": digest}, "areas": areas, "issues": issues,
                "parameters": params, "passages": passages}

    def node(self, n, hstat):
        out = {k: copy.deepcopy(n[k]) for k in NODE_KEYS if n.get(k) not in (None, [], "")}
        out["source"] = copy.deepcopy(n.get("source") or [])
        kids = list(n.get("children") or []) + list(n.get("reworded_children") or [])
        if kids:
            out["children"] = [self.node(c, hstat) for c in kids]
        return out


class PilotReader(Reader):
    name = "pilot"

    def read(self):
        (trel,), (srel,), (prel,) = self.files("tree"), self.files("stated"), self.files("passages")
        tree, stated, pidx = self.load(trel), self.load(srel), self.load(prel)
        units_dir = self.files("units")[0]
        ans = self.files("answers")
        rule = None
        if ans:
            text = self.text(ans[0])
            if "recommendation" not in text:
                raise Refused(f"input adapter (pilot): the answers file {ans[0]} states no rule of the answers")
            rule = ans[0]
        version = (stated.get("source") or {}).get("version")
        by_sid = {it["sid"]: it for it in stated.get("items") or [] if it.get("kind") == "requirement" and it.get("sid")}
        areas = []
        for a in tree.get("areas") or []:
            rows = []
            for r in a.get("rows") or []:
                st = by_sid.get(r["sid"]) or {}
                row = {"id": r["id"], "sid": r["sid"], "text": r["text"]}
                for k in ("value", "apply"):
                    if r.get(k):
                        row[k] = r[k]
                for k in ("type", "verification", "uses", "element"):
                    v = st.get(k)
                    if k == "type" and isinstance(v, str):
                        v = v.replace(" ", "-")
                    if v not in (None, [], ""):
                        row[k] = copy.deepcopy(v)
                stat = "draft" if r.get("status") in (None, "candidate") else r["status"]
                row["status"] = stat
                row["source"] = copy.deepcopy(st.get("source") or [])
                if r.get("tree"):
                    row["tree"] = [self.node(n, r["sid"]) for n in r["tree"]]
                rows.append(row)
            areas.append({"area": a["area"], "name": a.get("name"), "rows": rows, "proposals": []})
        area_of_unit = {str(u): a for a in tree.get("areas") or [] for u in a.get("units") or []}
        issues = []
        units = [str(u) for u in (self.cfg.get("thread") or {}).get("units") or []]
        for u in units:
            rp = f"{units_dir}/{u}/reconcile.yaml"
            if (self.root / rp).is_file():
                for f in self.load(rp).get("findings") or []:
                    rec = f.get("recommendation")
                    text = next((o["text"] for o in f.get("options") or [] if o.get("key") == rec), None)
                    it = {"id": f["id"], "iss": f.get("iss"), "unit": u, "subtype": f.get("subtype") or "gap",
                          "concerns": list(f.get("rows") or []), "question": f.get("question"),
                          "source": copy.deepcopy(f.get("source") or [])}
                    if rule and text:
                        it["answer"] = {"text": text, "file": rule, "row": f.get("iss")}
                    issues.append(it)
            pp = f"{units_dir}/{u}/propose.yaml"
            if (self.root / pp).is_file():
                for p in self.load(pp).get("proposals") or []:
                    a = area_of_unit.get(u)
                    tgt = next((x for x in areas if a and x["area"] == a["area"]), areas[0] if areas else None)
                    pr = {k: copy.deepcopy(p[k]) for k in ("id", "text", "type", "verification", "uses", "element",
                                                           "status") if p.get(k) not in (None, [], "")}
                    pr["unit"] = u
                    pr["source"] = copy.deepcopy(p.get("source") or [])
                    tgt["proposals"].append(pr)
        params = []
        for it in stated.get("items") or []:
            if it.get("kind") == "parameter":
                params.append({"id": it["id"], "name": it.get("name"), "value": it.get("value"),
                               "unit": it.get("units"), "source": copy.deepcopy(it.get("source") or [])})
        return {"source": {"version": version, "hash": (stated.get("source") or {}).get("sha256")}, "areas": areas,
                "issues": issues, "parameters": params, "passages": copy.deepcopy(pidx.get("passages") or [])}

    def node(self, n, sid):
        out = {"id": n["id"]}
        for k in ("when", "text", "reworded", "reason", "status", "element"):
            if n.get(k) not in (None, ""):
                out[k] = n[k]
        out["source"] = copy.deepcopy(n.get("source") or [])
        if n.get("children"):
            out["children"] = [self.node(c, sid) for c in n["children"]]
        return out


READERS = {"syr-agent": SyrAgentReader, "pilot": PilotReader}


# ---------------------------------------------------------------------------------------------- the writer

def quote_anchor(a, passages, version):
    """An anchor of `SYR` (section, exact, role) -> a quote anchor of the input form with its passage identifier."""
    sec, exact = str(a.get("section") or ""), a.get("exact") or ""
    hit = None
    if a.get("passage"):
        hit = next((p for p in passages if p["id"] == a["passage"]), None)
    if hit is None:
        needle = ws((a.get("prefix") or "") + exact + (a.get("suffix") or ""))
        cands = [p for p in passages if str(p.get("section")) == sec and needle in ws(p.get("text"))]
        hit = cands[0] if cands else None
    out = {}
    if hit is not None:
        out["passage"] = hit["id"]
    out.update({"version": version, "section": sec, "exact": exact, "role": a.get("role")})
    return {k: v for k, v in out.items() if v not in (None, "")}


def walk(nodes):
    for n in nodes or []:
        yield n
        yield from walk(n.get("children"))


def build(rec, cfg):
    """The input form of the thread from the neutral records."""
    th = cfg["thread"]
    units = [str(u) for u in th.get("units") or []]
    wanted = set(th.get("requirements") or [])
    passages = rec["passages"]
    version = rec["source"]["version"]
    unit_of = {p["id"]: str(p.get("unit") or p.get("section")) for p in passages}

    def anchors(xs):
        return [quote_anchor(a, passages, version) for a in xs or []]

    areas, used, cited = [], set(), set()
    for a in rec["areas"]:
        rows = []
        for r in a["rows"]:
            src = anchors(r.get("source"))
            if wanted and r["id"] not in wanted:
                continue
            if not wanted and not any(unit_of.get(s.get("passage")) in units for s in src):
                continue
            row = {k: copy.deepcopy(r[k]) for k in ROW_KEYS if r.get(k) not in (None, [], "")}
            if row.get("status") == "approved":
                row.pop("status")
            row["source"] = src
            if r.get("tree"):
                row["tree"] = [node_out(n, anchors) for n in r["tree"]]
            used |= set(r.get("uses") or [])
            cited |= {s.get("passage") for s in src}
            for n in walk(row.get("tree")):
                cited |= {s.get("passage") for s in n.get("source") or []}
            rows.append(row)
        props = []
        for p in a.get("proposals") or []:
            if str(p.get("unit")) not in units:
                continue
            pr = {k: copy.deepcopy(p[k]) for k in ("id", "text", "type", "verification", "uses", "element", "unit",
                                                   "status") if p.get(k) not in (None, [], "")}
            pr["source"] = anchors(p.get("source"))
            used |= set(p.get("uses") or [])
            props.append(pr)
        if rows or props:
            out = {"area": a["area"], "name": a.get("name"), "rows": rows}
            if props:
                out["proposals"] = props
            areas.append(out)
    issues = []
    for i in rec["issues"]:
        if str(i.get("unit")) not in units:
            continue
        it = {k: copy.deepcopy(i[k]) for k in ("id", "iss", "unit", "subtype", "concerns", "question")
              if i.get(k) not in (None, [], "")}
        it["source"] = anchors(i.get("source"))
        cited |= {s.get("passage") for s in it["source"]}
        if i.get("answer"):
            it["answer"] = copy.deepcopy(i["answer"])
        issues.append(it)
    params = []
    for p in rec["parameters"]:
        src = anchors(p.get("source"))
        if p["id"] in used or any(unit_of.get(s.get("passage")) in units for s in src):
            pr = {"id": p["id"], "name": p.get("name"), "value": p.get("value"), "unit": p.get("unit"), "source": src}
            if p.get("status"):
                pr["status"] = p["status"]
            params.append(pr)
            cited |= {s.get("passage") for s in src}
    pas = [{k: p[k] for k in ("id", "n", "section") if k in p} | {"unit": unit_of[p["id"]], "text": p.get("text")}
           for p in passages if unit_of.get(p["id"]) in units or p["id"] in cited]
    return {"thread": th["name"], "level": "system", "status": "approved",
            "source": {"version": version, "hash": rec["source"]["hash"]}, "units": units, "areas": areas,
            "issues": issues, "parameters": params, "passages": pas}


def node_out(n, anchors):
    out = {k: copy.deepcopy(n[k]) for k in NODE_KEYS if n.get(k) not in (None, [], "")}
    if out.get("status") == "approved":
        out.pop("status")
    out["source"] = anchors(n.get("source"))
    if n.get("children"):
        out["children"] = [node_out(c, anchors) for c in n["children"]]
    return out


def not_approved(form, requests=()):
    """ADA.R15: the items of the thread's units not approved, other than a proposal that answers a request."""
    out = []
    for a in form["areas"]:
        for r in a["rows"]:
            if r.get("status", "approved") != "approved":
                out.append(f"{r['id']} (row {r.get('sid')}): {r['status']}")
            for n in walk(r.get("tree")):
                if n.get("status", "approved") != "approved":
                    out.append(f"{n['id']} (child of {r['id']}): {n['status']}")
        for p in a.get("proposals") or []:
            if p.get("status", "approved") != "approved" and p["id"] not in requests:
                out.append(f"{p['id']} (proposal): {p['status']}")
    for p in form["parameters"]:
        if p.get("status", "approved") != "approved":
            out.append(f"{p['id']} (parameter): {p['status']}")
    return out


def answering_proposals(root, cfg):
    """The proposals that answer a request of this capability: those that the request files list as answered."""
    out = set()
    d = Path(root) / f"architecture/{cfg['thread']['name']}/requests"
    for f in sorted(d.glob("*.yaml")) if d.is_dir() else []:
        for r in (load_yaml(f) or {}).get("requests") or []:
            out |= set(r.get("proposals") or [])
    return out


def run(cfg, store, project_run):
    """Read, build, gate and write the input form. -> (form, written paths)."""
    rd = cfg["syr"]["reader"]
    if rd == "pilot" and project_run:
        raise Refused("input adapter: the reader pilot is for evaluation mode only (ADA.R13)")
    reader = READERS[rd](cfg, cfg.project)
    rec = reader.read()
    form = build(rec, cfg)
    errs = schema_errors(form, "input")
    if errs:
        raise Refused("input adapter: the input form fails its schema: " +
                      "; ".join(f"{'/'.join(map(str, w))}: {m}" for w, _, m in errs[:10]))
    if project_run:
        bad = not_approved(form, answering_proposals(cfg.project, cfg))
        if bad:
            raise Refused("input adapter: items of the thread not approved at their items gate of SYR (ADA.R15):\n  "
                          + "\n  ".join(bad))
    th = cfg["thread"]["name"]
    a = store.write(f"architecture/{th}/inputs/requirements.yaml",
                    f"# Input form of the system level, written by `archdef inputs` (reader {rd}). Never edit.\n"
                    + dump_yaml(form))
    b = store.write(f"architecture/{th}/inputs/manifest.yaml",
                    dump_yaml({"reader": rd, "read": dict(sorted(reader.read_files.items()))}))
    return form, [a, b]


# ---------------------------------------------------------------------------------------------- the syr review files
# The questions file of a unit's proposals (`<syr.review>/proposals-<unit>.yaml`, written by `syr propose --request`,
# never changed after it) and syr's applied record (`proposals-<unit>.applied.yaml`: `g1_sha256`, `q0`,
# `questions_sha256`, written only by `syr answers proposals --file`), interface agreement P5, D-12, D-13. Read here
# only, as every file of SYR (ADA.R12).

def review_path(cfg, unit, applied=False):
    rv = (cfg.get("syr") or {}).get("review")
    if not rv:
        return None
    return f"{rv.rstrip('/')}/proposals-{unit}{'.applied' if applied else ''}.yaml"


def syr_review(cfg, unit):
    """-> (questions doc or None, SHA-256 of the questions file as written or None, applied record or None)."""
    import hashlib
    rel = review_path(cfg, unit)
    if rel is None:
        return None, None, None
    p = cfg.project / rel
    if not p.is_file():
        return None, None, None
    data = p.read_bytes()
    a = cfg.project / review_path(cfg, unit, applied=True)
    return (load_yaml(data.decode("utf-8"), text=True) or {}, hashlib.sha256(data).hexdigest(),
            (load_yaml(a) or {}) if a.is_file() else None)


def syr_issues(cfg):
    """The rows of the syr agent's issues list (`syr.files.issues_list`): [{number, text, status}]."""
    out = []
    rels = ((cfg.get("syr") or {}).get("files") or {}).get("issues_list") or []
    for rel in [rels] if isinstance(rels, str) else rels:
        p = cfg.project / rel
        if p.is_file():
            for ln in p.read_text(encoding="utf-8").splitlines():
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if len(cells) >= 2 and re.match(r"^ISS-\d+$", cells[0]):
                    out.append({"number": cells[0], "text": " ".join(cells[1:]),
                                "status": cells[4] if len(cells) > 4 else ""})
    return out

