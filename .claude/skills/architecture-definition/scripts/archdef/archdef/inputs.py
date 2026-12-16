"""The input adapter (specification §2.5, ADA.R12 to ADA.R15): the output of `SYR` read into the input form of the
system level, `requirements.yaml` in the layout's `inputs` folder (schema `input`), with `manifest.yaml`, the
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
  reader `pilot` (the pilot output of WI-025 in the form it was written, evaluation mode only, ADA.R13; configuration
  `syr.files`): `tree`, `stated`, `passages`, `units`, `answers`, and optional `review` (the review page) and `areas`
  (the section map of the functional areas). Its nodes, proposals and findings carry no six-character identifier and
  no anchor: the reader draws the identifiers (ADA.R7; the map in `inputs/manifest.yaml`, taken again by a later
  run), writes the anchors from the passage index, spells the values to the vocabulary (ADA.R30) and drops the
  fields outside the input form, each counted in the manifest's `summary` and in the command's summary line
  (`PilotReader`).

Each anchor of the input form is a quote anchor with the passage identifier, written by script from the passage index:
the passage of the anchor's section whose text holds its exact text (ADA.R29).

Gating (ADA.R15): in a project run, an item of a unit of the thread that is not `approved` (proposals that answer a
request of this capability apart) stops the adapter with exit 1 before any call, listing the items. In evaluation
mode the items keep their status. A row or statement part rejected at its items gate was gated and is not an input of
the thread: in both modes it is left out of the form, with what lies under it, and listed with its row in the
manifest (`left out`) and the command's output (CA-17).

Provenance: `trial/syr_input.py` (one reader per form, one writer; `PilotAdapter`: the anchors computed in the row's
cell, the subtype by mark, the parameter names joined, the review page's recommendations and withheld items),
rewritten: the input form of the package (no `reconciled` entries), the reader `syr-agent` added (ADA.R13), the
identifiers drawn (CA-3 of WI-033).
"""
import copy
import hashlib
import re
from pathlib import Path

from archdef.common import Refused, dump_yaml, load_yaml
from archdef.forms import schema_errors
from archdef.layout import Layout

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


class Ids:
    """The identifiers of the pilot's nodes, proposals and findings that lack a six-character one (ADA.R7): drawn by the
    seeded generator, unused in the namespace of ADA.R7 and in the files read; the map from the pilot's identifier
    (a node's path `<sid>/<path>`, `<unit>/<P n>`, `<unit>/<F n>`) kept in `inputs/manifest.yaml` and taken again by a
    later run, so that a run gives each item the identifier of the run before (ADA.R6)."""

    def __init__(self, cfg, store, taken=()):
        from archdef import ids as I
        rel = Layout(cfg).manifest()
        prior = load_yaml(store.read(rel) or "", text=True) or {} if store is not None else {}
        self.kept_map = dict(prior.get("map") or {})
        ns = set(I.namespace(store.project, cfg, project_run=False)) if store is not None else set()
        self.drawer = I.Drawer(int(cfg.get("seed") or 0) + sum(map(ord, "inputs")),
                               (ns | set(taken)) - set(self.kept_map.values()))
        self.drawer.taken |= set(self.kept_map.values())
        self.map, self.drawn, self.kept = {}, 0, 0

    def get(self, key):
        if key in self.map:
            return self.map[key]
        if key in self.kept_map:
            self.map[key] = self.kept_map[key]
            self.kept += 1
        else:
            self.map[key] = self.drawer.draw()
            self.drawn += 1
        return self.map[key]


ID6 = re.compile(r"^[A-Z2-9]{6}$")
CONTEXT = 24  # characters of prefix and suffix of a computed anchor, extended until the anchor is unique
# Subtype of an issue by the mark of its finding (WI-031 agent specification, section 2.4; the trial's table).
SUBTYPE_BY_MARK = {"contradiction": "contradiction", "condition-added": "contradiction", "value-added": "contradiction",
                   "packed": "gap", "ambiguous": "gap", "tbx": "gap", "stub": "gap", "check": "gap",
                   "assumption": "assumption"}
# The options of a proposal question of the pilot's review page (trial `PilotAdapter.PROPOSAL_STATUS`).
PROPOSAL_STATUS = {"a": "approved", "b": "rejected", "c": "rejected"}


def cell_anchor(text, exact, hint=0):
    """Text-quote selector of `exact` in `text` (the occurrence at or after `hint`, else the first): prefix and suffix
    of CONTEXT characters, extended until prefix+exact+suffix occurs once. -> (anchor or None, position)."""
    if not exact or exact not in text:
        return None, -1
    occ = [m.start() for m in re.finditer(re.escape(exact), text)]
    pos = next((o for o in occ if o >= hint), occ[0])
    end, k = pos + len(exact), CONTEXT
    while True:
        pre, suf = text[max(0, pos - k):pos], text[end:end + k]
        if text.count(pre + exact + suf) == 1 or (pos - k <= 0 and end + k >= len(text)):
            break
        k += CONTEXT
    a = {"exact": exact}
    if pre:
        a["prefix"] = pre
    if suf:
        a["suffix"] = suf
    return a, pos


def page_questions(text):
    """The pilot's review page: {(unit, question): letter recommended} of its findings and of its proposals (by their
    text), and the items withheld from it by a failed check, {"<unit>/<F n or P n>"} (trial `PilotAdapter._page`)."""
    fnd, prp = {}, {}
    for b in re.findall(r"^:::question\n(.*?)^:::\s*$", text, flags=re.S | re.M):
        head = b.strip("\n").split("\n")[0]
        rec = re.search(r"^Recommended: ([a-z])\.", b, flags=re.M)
        rec = rec.group(1) if rec else None
        m = re.match(r"^F\d+ · §([\w.]+) · [\w-]+ · .*?: (.*)$", head)
        if m:
            fnd[(m.group(1), ws(m.group(2)))] = rec
            continue
        m = re.match(r'^P\d+ · §([\w.]+) · [^:]+: [^"]*"(.*)"\s*$', head)
        if m:
            prp[(m.group(1), ws(m.group(2)))] = rec
    withheld = set()
    for sec, items in re.findall(r"^- Not shown: §([\w.]+): .*?items withheld: (.*)$", text, flags=re.M):
        for part in items.split("; "):
            m = re.match(r"([FP]\d+)\b", part.strip())
            if m:
                withheld.add(f"{sec}/{m.group(1)}")
    return fnd, prp, withheld


class PilotReader(Reader):
    """The pilot output of WI-025 as it is (specification §2.5, ADA.R12 to ADA.R15), read into the input form:

      tree      `areas` with `rows` (`id`, `sid`, `text`, `value`, `apply`, `source_cell`, `anchor`, `not_obligations`,
                `tree`); a node `id` is its path `<sid>/<path>`, with `text`, `when`, `reworded`, `reason`, `children`
                and no anchor
      stated    `source` and `items`: requirements by `sid` with their quote anchor (`basis` stated, or
                `sentence-child` with `derives-from`), parameters (`name`, `value`, `units`, ...)
      passages  the passage index (`id`, `n`, `section`, `block`, `text`, `anchor`)
      units     `<unit>/reconcile.yaml`: `findings` (`id` `F<n>` of the unit, `kind`, `rows` by sid or node path,
                `quotes` by sid or passage, `question`, `options`, `recommendation`, `reason`, `reworded`) and `rows`
                (`row`, `type`, `verification`, `uses` by parameter name, `element`, `anchors`); `<unit>/propose.yaml`:
                `proposals` (`id` `P<n>` of the unit, `passage`, `exact`, `text`, `type`, `verification`, `uses`,
                `element`, `reason`) and `covered`
      answers   the answers file of the pilot's review: its rule, every question takes its recommendation
      review    optional: the review page; a finding or proposal withheld from it is not answered, and a proposal
                takes the status of its recommended option. Without it a proposal stays `draft`.

    What the reader does to the form (ADA.R7, ADA.R29, ADA.R30), counted in `summary`:
      - an identifier drawn for every node, proposal and finding (the map in the manifest);
      - the quote anchor of each node, finding quote and proposal written by script: a node's text and `when` in its
        row's cell, a quote in its passage or in the cell of its stated row (then in the other cells), the anchor's
        passage the record of the passage index that holds it;
      - a finding's `rows` read as `concerns` (a row by its identifier, a node by its drawn identifier), its mark as
        the subtype; a type spelt to the vocabulary (ADA.R30), a parameter named in `uses` read as its identifier;
      - every other field dropped, by name; a value that does not fit reported."""
    name = "pilot"

    def __init__(self, cfg, root, ids=None):
        super().__init__(cfg, root)
        self.ids = ids or Ids(cfg, None)
        self.dropped, self.normalised, self.reported = {}, {}, []
        self.anchors = 0

    def drop(self, what, keys, rec=None):
        """Count the fields dropped, those with a value only where the record is given."""
        for k in keys:
            if rec is not None and rec.get(k) in (None, "", [], {}):
                continue
            self.dropped[f"{what}.{k}"] = self.dropped.get(f"{what}.{k}", 0) + 1

    def norm(self, what):
        self.normalised[what] = self.normalised.get(what, 0) + 1

    def summary(self):
        return {"identifiers drawn": self.ids.drawn, "identifiers kept from the manifest": self.ids.kept,
                "anchors written": self.anchors, "fields dropped": dict(sorted(self.dropped.items())),
                "values normalised": dict(sorted(self.normalised.items())), "reported": list(self.reported)}

    # -- vocabulary (ADA.R30)
    def vtype(self, v, who):
        from archdef.forms import vocab
        if v in (None, ""):
            return None
        t = norm_type(v)
        if t != v:
            self.norm(f"type {v!r} -> {t!r}")
        if t not in vocab("vocab-type"):
            self.reported.append(f"{who}: type {v!r} not in the vocabulary, dropped")
            return None
        return t

    def vverif(self, v, who):
        from archdef.forms import vocab
        if v in (None, ""):
            return None
        t = str(v).strip().lower()
        if t != v:
            self.norm(f"verification {v!r} -> {t!r}")
        if t not in vocab("vocab-verification"):
            self.reported.append(f"{who}: verification {v!r} not in the vocabulary, dropped")
            return None
        return t

    def vuses(self, names, who):
        """Parameter names (or identifiers) -> identifiers; a name the pilot's reply cut at its comma joined again
        where the joined name is a parameter's (the trial's `_uses`)."""
        out, names = [], list(names or [])
        while names:
            n = names.pop(0)
            if isinstance(n, str) and n not in self.param_by_name and names and f"{n}, {names[0]}" in self.param_by_name:
                n = f"{n}, {names.pop(0)}"
                self.norm("uses: a parameter name cut at its comma joined")
            if isinstance(n, str) and ID6.match(n) and n in self.param_ids:
                pid = n
            elif n in self.param_by_name:
                pid = self.param_by_name[n]
                self.norm("uses: parameter name -> identifier")
            else:
                self.reported.append(f"{who}: uses {n!r}, no parameter of that name or identifier, dropped")
                continue
            if pid not in out:
                out.append(pid)
        return out

    ROLE_SPELLING = {"parameter-index-row": "parameters-index-row", "requirements-table-row": "requirement-table-row",
                     "open-issues-row": "open-issue-row"}

    def vrole(self, anchors, who):
        """The role of each anchor spelt to the vocabulary (ADA.R30); an unknown role reported."""
        from archdef.forms import vocab
        for a in anchors:
            r = a.get("role")
            if r in vocab("vocab-role"):
                continue
            if self.ROLE_SPELLING.get(r) in vocab("vocab-role"):
                a["role"] = self.ROLE_SPELLING[r]
                self.norm(f"role {r!r} -> {a['role']!r}")
            else:
                self.reported.append(f"{who}: anchor role {r!r} not in the vocabulary")
        return anchors

    def velement(self, v, who):
        if v in (None, ""):
            return None
        if isinstance(v, str) and ID6.match(v):
            return v
        self.reported.append(f"{who}: element {v!r} not in identifier form, dropped")
        return None

    # -- anchors (ADA.R29)
    def passage_of(self, a):
        """The passage record that holds a stated anchor (section, prefix + exact + suffix)."""
        needle = ws((a.get("prefix") or "") + (a.get("exact") or "") + (a.get("suffix") or ""))
        sec = str(a.get("section") or "")
        return next((p for p in self.passages if str(p.get("section")) == sec and needle in ws(p.get("text"))), None)

    def in_passage(self, pid, exact, role):
        p = self.pas_by.get(pid)
        if p is None:
            return None
        a, _ = cell_anchor(p.get("text") or "", exact)
        if a is None:
            return None
        self.anchors += 1
        return {"passage": pid, "section": str(p["section"]), **a, "role": role}

    def in_cell(self, st, exact, hint=0):
        """An anchor of `exact` in the cells of a stated item (its text first): -> (anchor, position in the text)."""
        if st is None:
            return None, -1
        src = (st.get("source") or [{}])[0]
        p = self.passage_of(src)
        for cell in ("text", "value", "apply", "source_cell"):
            a, pos = cell_anchor(str(st.get(cell) or ""), exact, hint if cell == "text" else 0)
            if a is not None:
                self.anchors += 1
                out = {"section": str(src.get("section") or ""), **a, "role": src.get("role") or "requirement-table-row"}
                self.vrole([out], f"anchor in {st.get('sid') or st.get('id')}")
                if p is not None:
                    out = {"passage": p["id"], **out}
                return out, (pos if cell == "text" else hint)
        return None, -1

    def read(self):
        (trel,), (srel,), (prel,) = self.files("tree"), self.files("stated"), self.files("passages")
        tree, stated, pidx = self.load(trel), self.load(srel), self.load(prel)
        units_dir = self.files("units")[0]
        ans = self.files("answers")
        rule = None
        if ans:
            if "recommendation" not in self.text(ans[0]):
                raise Refused(f"input adapter (pilot): the answers file {ans[0]} states no rule of the answers")
            rule = ans[0]
        page_f, page_p, withheld = None, None, set()
        if self.files("review"):
            page_f, page_p, withheld = page_questions(self.text(self.files("review")[0]))
        taken = set()
        for rel in self.read_files:
            taken |= {w for w in re.findall(r"(?<![A-Za-z0-9])[A-Z2-9]{6}(?![A-Za-z0-9])",
                                             (self.root / rel).read_text(encoding="utf-8"))}
        units = [str(u) for u in (self.cfg.get("thread") or {}).get("units") or []]
        recon, prop = {}, {}
        for u in units:
            for name, into in (("reconcile", recon), ("propose", prop)):
                rp = f"{units_dir}/{u}/{name}.yaml"
                if (self.root / rp).is_file():
                    into[u] = self.load(rp)
                    taken |= set(re.findall(r"(?<![A-Za-z0-9])[A-Z2-9]{6}(?![A-Za-z0-9])",
                                            (self.root / rp).read_text(encoding="utf-8")))
        self.ids.drawer.taken |= taken
        version = (stated.get("source") or {}).get("version")
        self.passages = list(pidx.get("passages") or [])
        self.pas_by = {p["id"]: p for p in self.passages}
        items = stated.get("items") or []
        by_sid = {it["sid"]: it for it in items if it.get("kind") == "requirement" and it.get("sid")}
        params = [it for it in items if it.get("kind") == "parameter"]
        self.param_by_name = {p["name"]: p["id"] for p in params if p.get("name")}
        self.param_ids = {p["id"] for p in params}
        for it in items:
            if it.get("kind") == "requirement" and it.get("basis") not in (None, "stated"):
                self.drop("stated item", [f"basis {it['basis']} (read only to anchor a quote)"])

        # the reconciled fields of each row, from the reconcile replies of the units
        rec_of = {}
        for u in units:
            for r in (recon.get(u) or {}).get("rows") or []:
                rec_of.setdefault(r.get("row"), []).append((u, r))
                self.drop("reconcile row", [k for k in r if k not in ("row", "type", "verification", "uses", "element")], r)

        node_of = {}                                  # path identifier -> drawn identifier
        areas = []
        for a in tree.get("areas") or []:
            self.drop("tree area", [k for k in a if k not in ("area", "name", "rows", "units")], a)
            rows = []
            for r in a.get("rows") or []:
                st = by_sid.get(r["sid"])
                self.drop("row", [k for k in r if k not in ("id", "sid", "text", "value", "apply", "tree", "status")], r)
                row = {"id": r["id"], "sid": r["sid"], "text": r["text"]}
                if st is not None and st.get("id") != r["id"]:
                    self.reported.append(f"row {r['sid']}: identifier {r['id']} in the tree file, {st.get('id')} in "
                                         "the stated graph; the tree file's kept")
                for k in ("value", "apply"):
                    if r.get(k):
                        row[k] = r[k]
                for u, x in rec_of.get(r["sid"], []):
                    who = f"row {r['sid']} (reconcile of unit {u})"
                    for k, v in (("type", self.vtype(x.get("type"), who)),
                                 ("verification", self.vverif(x.get("verification"), who)),
                                 ("uses", self.vuses(x.get("uses"), who)),
                                 ("element", self.velement(x.get("element"), who))):
                        if v not in (None, []) and k not in row:
                            row[k] = v
                        elif k == "uses" and v and set(v) - set(row[k]):
                            row[k] = row[k] + [x for x in v if x not in row[k]]
                            self.norm("uses of a row: those of its units' reconcile replies joined")
                        elif v not in (None, []) and row[k] != v:
                            self.reported.append(f"{who}: {k} {v!r} differs from that of another unit, {row[k]!r} kept")
                row["status"] = "draft" if r.get("status") in (None, "candidate") else r["status"]
                src = copy.deepcopy((st or {}).get("source") or [])
                if not src and r.get("anchor"):
                    src = [dict(r["anchor"], exact=r["text"], role="requirement-table-row")]
                row["source"] = self.vrole(src, f"row {r['sid']}")
                p = self.passage_of(src[0]) if src else None
                if p is not None:
                    src[0]["passage"] = p["id"]
                cell = st if st is not None else {"text": r["text"], "source": src}
                if r.get("tree"):
                    row["tree"] = [self.node(n, r, cell, node_of, 0) for n in r["tree"]]
                rows.append(row)
            areas.append({"area": a["area"], "name": a.get("name"), "rows": rows, "proposals": []})
        area_of_unit = {str(u): a["area"] for a in tree.get("areas") or [] for u in a.get("units") or []}
        if self.files("areas"):                                   # the section map of SYR's functional areas
            secs = self.load(self.files("areas")[0]).get("sections") or {}
            area_of_unit.update({str(k): (v or {}).get("area") for k, v in secs.items() if (v or {}).get("area")})
        area_of_sid = {r["sid"]: a["area"] for a in tree.get("areas") or [] for r in a.get("rows") or []}
        for u in units:                     # else the area of the first row of the thread that the unit reconciles
            if u not in area_of_unit:
                hit = next((area_of_sid[r.get("row")] for r in (recon.get(u) or {}).get("rows") or []
                            if r.get("row") in area_of_sid), None)
                hit = hit or next((area_of_sid[x] for f in (recon.get(u) or {}).get("findings") or []
                                   for x in f.get("rows") or [] if x in area_of_sid), None)
                if hit:
                    area_of_unit[u] = hit
                    self.norm("area of a unit's proposals: that of the rows the unit reconciles")

        def concern(ref, who):
            if ref in node_of:
                return node_of[ref]
            st = by_sid.get(ref)
            if st is not None and ID6.match(str(st.get("id"))):
                return st["id"]
            if isinstance(ref, str) and ID6.match(ref):
                return ref
            self.reported.append(f"{who}: concerns {ref!r}, no row, node or item of that name, dropped")
            return None

        issues = []
        for u in units:
            for f in (recon.get(u) or {}).get("findings") or []:
                key = f"{u}/{f['id']}"
                who = f"finding {key}"
                fid = f["id"] if ID6.match(str(f["id"])) else self.ids.get(key)
                self.drop("finding", [k for k in f if k not in ("id", "rows", "kind", "quotes", "question", "options",
                                                                "recommendation", "iss", "subtype", "reworded")], f)
                sub = f.get("subtype") or SUBTYPE_BY_MARK.get(f.get("kind"))
                if sub is None:
                    sub = "gap"
                    self.reported.append(f"{who}: mark {f.get('kind')!r} not known, subtype taken as gap")
                elif not f.get("subtype"):
                    self.norm(f"subtype from the mark {f.get('kind')!r}")
                conc = []
                for ref in f.get("rows") or []:
                    c = concern(ref, who)
                    if c and c not in conc:
                        conc.append(c)
                src = []
                for q in f.get("quotes") or []:
                    ref, ex = q.get("ref"), q.get("exact")
                    anc = self.in_passage(ref, ex, "text") if ref in self.pas_by else self.in_cell(by_sid.get(ref), ex)[0]
                    if anc is None:
                        self.reported.append(f"{who}: quote of {ref} not found in its passage or row, dropped")
                    else:
                        src.append(anc)
                it = {"id": fid, "iss": f.get("iss"), "unit": u, "subtype": sub, "concerns": conc,
                      "question": f.get("question"), "source": src}
                rec = f.get("recommendation")
                if page_f is not None:
                    if key in withheld:
                        rec = None
                        self.reported.append(f"{who}: withheld from the review page, not answered")
                    elif (u, ws(f.get("question"))) in page_f:
                        rec = page_f[(u, ws(f.get("question")))] or rec
                    else:
                        rec = None
                        self.reported.append(f"{who}: neither on the review page nor withheld, not answered")
                text = next((o.get("text") for o in f.get("options") or [] if o.get("key") == rec), None)
                if rule and text:
                    it["answer"] = {"option": rec, "text": text,
                                    "taken": "recommendation, by the rule of the answers file", "file": rule}
                    if f.get("iss"):
                        it["answer"]["row"] = f["iss"]
                    if f.get("reworded") and rec == f.get("recommendation"):
                        it["note"] = "wording of the row by the recommendation taken: " + str(f["reworded"]).strip()
                        self.norm("reworded of a finding whose recommendation is taken: kept as its note")
                issues.append(it)
            for p in (prop.get(u) or {}).get("proposals") or []:
                key = f"{u}/{p['id']}"
                who = f"proposal {key}"
                self.drop("proposal", [k for k in p if k not in ("id", "passage", "exact", "text", "type",
                                                                 "verification", "uses", "status", "source")], p)
                pr = {"id": p["id"] if ID6.match(str(p["id"])) else self.ids.get(key), "text": p.get("text")}
                for k, v in (("type", self.vtype(p.get("type"), who)),
                             ("verification", self.vverif(p.get("verification"), who)),
                             ("uses", self.vuses(p.get("uses"), who))):
                    if v not in (None, []):
                        pr[k] = v
                pr["unit"] = u
                status = p.get("status")
                if status is None:
                    status = "draft"
                    if page_p is not None:
                        if key in withheld:
                            self.reported.append(f"{who}: withheld from the review page, draft")
                        elif (u, ws(p.get("text"))) in page_p:
                            letter = page_p[(u, ws(p.get("text")))]
                            status = PROPOSAL_STATUS.get(letter, "draft")
                            if letter not in PROPOSAL_STATUS:
                                self.reported.append(f"{who}: option {letter!r} recommended, draft")
                        else:
                            self.reported.append(f"{who}: neither on the review page nor withheld, draft")
                pr["status"] = status
                if p.get("source"):
                    pr["source"] = copy.deepcopy(p["source"])
                else:
                    anc = self.in_passage(p.get("passage"), p.get("exact"), "text")
                    if anc is None:
                        self.reported.append(f"{who}: quote not found in passage {p.get('passage')}")
                    pr["source"] = [anc] if anc else []
                tgt = next((x for x in areas if x["area"] == area_of_unit.get(u)), None)
                if tgt is None:
                    tgt = {"area": f"unit-{u}", "name": f"Proposals of unit {u}", "rows": [], "proposals": []}
                    self.reported.append(f"{who}: no functional area known for unit {u}, area unit-{u}")
                    areas.append(tgt)
                tgt["proposals"].append(pr)
            n_cov = len((prop.get(u) or {}).get("covered") or [])
            if n_cov:
                self.dropped["propose.covered"] = self.dropped.get("propose.covered", 0) + n_cov
        for it in issues:
            if not it.get("iss"):
                it.pop("iss")
        out_params = []
        for it in params:
            self.drop("parameter", [k for k in it if k not in ("id", "kind", "name", "value", "units", "source")], it)
            out_params.append({"id": it["id"], "name": it.get("name"), "value": it.get("value"),
                               "unit": it.get("units"),
                               "source": self.vrole(copy.deepcopy(it.get("source") or []), f"parameter {it['id']}")})
        return {"source": {"version": version, "hash": (stated.get("source") or {}).get("sha256")}, "areas": areas,
                "issues": issues, "parameters": out_params, "passages": copy.deepcopy(self.passages)}

    def node(self, n, row, cell, node_of, hint):
        """A node of a row's tree: its identifier drawn, its `text` and `when` anchored in the row's cell."""
        nid = n["id"] if ID6.match(str(n["id"])) else self.ids.get(n["id"])
        node_of[n["id"]] = nid
        self.drop("node", [k for k in n if k not in ("id", "when", "text", "reworded", "reason", "status", "children",
                                                     "element")], n)
        out = {"id": nid}
        for k in ("when", "text", "reworded", "reason", "status", "element"):
            if n.get(k) not in (None, ""):
                out[k] = n[k]
        src, pos = [], hint
        for fld in ("text", "when"):
            if not n.get(fld):
                continue
            if len(n[fld]) < 3:
                self.reported.append(f"node {n['id']}: {fld} {n[fld]!r} shorter than an anchor's exact, not anchored")
                continue
            a, p = self.in_cell(cell, n[fld], hint)
            if a is None:
                self.reported.append(f"node {n['id']}: {fld} not a verbatim part of its row's cells, not anchored")
                continue
            if fld == "text":
                pos = p
            src.append(a)
        out["source"] = src
        if n.get("children"):
            out["children"] = [self.node(c, row, cell, node_of, max(pos, 0)) for c in n["children"]]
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


def build(rec, cfg, left=None):
    """The input form of the thread from the neutral records. A row or statement part rejected at its items gate of
    `SYR` is not an input of the thread (ADA.R15, AD §1 inputs "gated in `SYR`"; SYR §4.5 `rejected`, "Not kept"): it is
    left out, with what lies under it, and listed in `left` with its row (CA-17), so that nothing is dropped silently."""
    left = [] if left is None else left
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
            if r.get("status") == "rejected":
                left.extend(left_out(r, n, "rejected") for n in [r, *walk(r.get("tree"))])
                continue
            row = {k: copy.deepcopy(r[k]) for k in ROW_KEYS if r.get(k) not in (None, [], "")}
            if row.get("status") == "approved":
                row.pop("status")
            row["source"] = src
            if r.get("tree"):
                row["tree"] = [node_out(n, anchors, r, left) for n in r["tree"] if keep(n, r, left)]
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
    mine = {r["id"] for a in areas for r in a["rows"]} | {n["id"] for a in areas for r in a["rows"]
                                                          for n in walk(r.get("tree"))}
    for i in rec["issues"]:
        # ADA.R14: the issues of the thread's units, and those on its stated requirements and their statement parts,
        # which the whole-document run of `SYR` gives by area, with no unit (CA-16)
        if str(i.get("unit")) not in units and not set(i.get("concerns") or []) & mine:
            continue
        it = {k: copy.deepcopy(i[k]) for k in ("id", "iss", "unit", "subtype", "concerns", "question")
              if i.get(k) not in (None, [], "")}
        it["concerns"] = list(i.get("concerns") or [])       # required by the form, also when empty
        it["source"] = anchors(i.get("source"))
        cited |= {s.get("passage") for s in it["source"]}
        if i.get("answer"):
            it["answer"] = copy.deepcopy(i["answer"])
        if i.get("note"):
            it["note"] = i["note"]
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


def left_out(r, n, why):
    """An item left out of the input form, with its row (CA-17)."""
    return {"id": n["id"], "row": r["id"], "sid": r.get("sid"), "status": n.get("status") or f"{why} (its row)"}


def keep(n, r, left):
    """False for a statement part rejected at its items gate of `SYR`, which is listed in `left` with what lies under
    it (CA-17)."""
    if n.get("status") != "rejected":
        return True
    left.extend(left_out(r, x, "rejected") if x is n else
                {**left_out(r, x, "rejected"), "status": x.get("status") or "under a rejected statement part"}
                for x in [n, *walk(n.get("children"))])
    return False


def node_out(n, anchors, r=None, left=None):
    out = {k: copy.deepcopy(n[k]) for k in NODE_KEYS if n.get(k) not in (None, [], "")}
    if out.get("status") == "approved":
        out.pop("status")
    out["source"] = anchors(n.get("source"))
    left = [] if left is None else left
    kids = [c for c in n.get("children") or [] if r is None or keep(c, r, left)]
    if kids:
        out["children"] = [node_out(c, anchors, r, left) for c in kids]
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
    d = Path(root) / Layout(cfg).requests()
    for f in sorted(d.glob("*.yaml")) if d.is_dir() else []:
        for r in (load_yaml(f) or {}).get("requests") or []:
            out |= set(r.get("proposals") or [])
    return out


def run(cfg, store, project_run):
    """Read, build, gate and write the input form. -> (form, written paths, the reader's summary)."""
    rd = cfg["syr"]["reader"]
    if rd == "pilot" and project_run:
        raise Refused("input adapter: the reader pilot is for evaluation mode only (ADA.R13)")
    if rd == "pilot":
        reader = PilotReader(cfg, cfg.project, Ids(cfg, store))
    else:
        reader = READERS[rd](cfg, cfg.project)
    rec = reader.read()
    left = []
    form = build(rec, cfg, left)
    errs = schema_errors(form, "input")
    if errs:
        raise Refused("input adapter: the input form fails its schema: " +
                      "; ".join(f"{'/'.join(map(str, w))}: {m}" for w, _, m in errs[:10]))
    if project_run:
        bad = not_approved(form, answering_proposals(cfg.project, cfg))
        if bad:
            raise Refused("input adapter: items of the thread not approved at their items gate of SYR (ADA.R15):\n  "
                          + "\n  ".join(bad))
    lay = Layout(cfg)
    a = store.write(lay.input_form(),
                    f"# Input form of the system level, written by `archdef inputs` (reader {rd}). Never edit.\n"
                    + dump_yaml(form))
    man = {"reader": rd, "read": dict(sorted(reader.read_files.items()))}
    if left:
        man["left out"] = left                     # rejected at their items gate of SYR: not inputs (CA-17)
    summary = reader.summary() if hasattr(reader, "summary") else {}
    if rd == "pilot":
        man["map"] = dict(sorted(reader.ids.map.items()))
        man["summary"] = {"identifiers": len(reader.ids.map),
                          **{k: v for k, v in summary.items() if not k.startswith("identifiers")}}
    b = store.write(lay.manifest(), dump_yaml(man))
    return form, [a, b], summary, left


def summary_line(summary):
    """The reader's counts in one line (the pilot reader: identifiers, anchors, fields dropped, values normalised,
    values reported)."""
    if not summary:
        return ""
    return (f"{summary['identifiers drawn']} identifiers drawn ({summary['identifiers kept from the manifest']} kept "
            f"from the manifest), {summary['anchors written']} anchors written, "
            f"{sum(summary['fields dropped'].values())} fields dropped, "
            f"{sum(summary['values normalised'].values())} values normalised, {len(summary['reported'])} reported")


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


TYPE_SYNONYMS = {"design constraint": "design-constraint", "designconstraint": "design-constraint",
                 "func": "functional", "function": "functional", "perf": "performance", "iface": "interface"}


def norm_type(t):
    """ADA.R30: the spelling of a type to the vocabulary, by script."""
    if not isinstance(t, str):
        return t
    s = re.sub(r"[\s_]+", " ", t.strip().lower())
    s = TYPE_SYNONYMS.get(s, s).replace(" ", "-")
    return s
