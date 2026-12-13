"""Border builds and their comparison (specification §3.6, SYRA.R48 to SYRA.R52, SYRA.R61, SYRA.R66, SYRA.R72;
evaluation §5, SYRE.R3 to SYRE.R5, SYRE.R9).

A build writes `syr/border/compare/<form>-<k>/` only: the approved product-tree file, the guide lists and the
project's issues file are read, never written (strategy C4: the merge of a build is not in scope).

Border reply items name a new item by `key` (or by an `id` the build does not hold); the script maps each key to an
identifier (SYRA.R4), kept in `run.json`. An element of the first reply written with `parts: true` is an element
with parts: the second call, for zoom 2, is issued when the first reply gives one. A corrective reply replaces the
items it names by identifier; `drop: true` removes one.

Provenance: the merge of the WI-016 trial tool `merge_border.py` (coverage by numbered entry, exclusions, questions),
with keys mapped to identifiers and the files of the build.
"""
import json
import re
from pathlib import Path

from syr import checks as C
from syr import ids as I
from syr import mdcopy as M
from syr import packet as PK
from syr import pdftext
from syr.adapter import Adapter, Call, logged_sum
from syr.common import PKG, Refused, Stop, collapse, dump_json, dump_yaml, load_yaml, norm_match, write
from syr.issues import IssueBook, cell
from syr.runstate import Run, stop_report

PROMPTS = PKG / "prompts"
TREE_FIELDS = ["id", "kind", "name", "soi", "origin", "parent", "owner", "ends", "constraint", "sources", "note"]
BUILD = re.compile(r"^(pdf|markdown)-(\d+)$")


def compare_dir(ws):
    return ws.write(Path("syr", "border", "compare"))


def all_logs(ws):
    roots = [ws.root / "syr" / "border" / "compare"]
    return sorted(p for r in roots for p in r.glob("*/calls/usage.jsonl"))


def selected_pages(sel):
    pages = list(sel.get("pages") or [])
    for s in sel.get("sections") or []:
        pages += s["pages"]
    return sorted(set(pages))


def derived_folder(ws, cfg, key):
    b = cfg["border"]
    return M.folder_of(ws.project / b["derived"]["folder"], b["documents"][key]["file"])


def check_pins(ws, cfg):
    """SYRA.R49: every derived copy of the selection matches its pinned `markdown_sha256`."""
    b = cfg["border"]
    der = b.get("derived")
    if not der:
        raise Refused("config: field `border.derived`: missing; the Markdown form needs it")
    fails = []
    for key in b["selection"]:
        if b["documents"][key]["form"] != "pdf":
            continue
        folder = derived_folder(ws, cfg, key)
        pin = der["markdown_sha256"].get(key)
        if not M.md_path(folder).is_file():
            fails.append(f"{key}: derived copy {M.md_path(folder)} not found")
        elif pin is None:
            fails.append(f"{key}: no markdown_sha256 pinned")
        elif M.markdown_sha256(folder) != pin:
            fails.append(f"{key}: markdown_sha256 of the derived copy differs from its pin (SYRA.R49)")
    if fails:
        raise Refused("border --form markdown refused before any call: " + "; ".join(fails), fails)


class BorderBuild:
    def __init__(self, ws, cfg, form, k, backends):
        if form not in ("pdf", "markdown"):
            raise Refused(f"--form {form}: pdf or markdown")
        self.ws, self.cfg, self.form, self.k = ws, cfg, form, int(k)
        self.b = cfg["border"]
        if form == "markdown":
            check_pins(ws, cfg)
        self.dir = compare_dir(ws) / f"{form}-{self.k}"
        self.dir.mkdir(parents=True, exist_ok=True)
        self.run = Run(self.dir, f"border --form {form} --build {self.k}", cfg)
        self.run.data.setdefault("keymap", {})
        self.adapter = Adapter(self.dir, cfg, f"syr border --form {form} --build {self.k}", self.run.run_id, backends,
                               cfg.bounds_run["border"], sum_logs=lambda: all_logs(ws), state=self.run.data["calls"], save=self.run.save)
        self.outcome = []

    def p(self, rel):
        return self.dir / rel

    # ---------------------------------------------------------- inputs (SYRA.R48, SYRA.R66, SYRA.R72)
    def write_inputs(self):
        cfg, ws, b = self.cfg, self.ws, self.b
        docs = [{"key": key, **d} for key, d in b["documents"].items()]
        write(self.p("inputs/documents.yaml"), dump_yaml(docs))
        lists = load_yaml(ws.read(cfg["lists"])) or {}
        self.entries = [{"entry": n + 1, **{k: e[k] for k in ("list", "name", "page")}} for n, e in enumerate(lists.get("entries") or [])]
        write(self.p("inputs/guide-entries.yaml"), dump_yaml(self.entries))
        passages = PK.source_passages(cfg, ws)
        ch = [{k: p[k] for k in ("n", "section", "tag", "text")} for p in passages
              if any(p["section"] == c or p["section"].startswith(c + ".") for c in b["chapters"])]
        write(self.p("inputs/main-passages.yaml"), dump_yaml(ch))
        book = IssueBook(cfg, ws)
        closed = [{"id": r["id"], "question": r["question"], "answer": r["answer"]} for _, r in book.all_rows() if r["status"] == "closed"]
        seen, uniq = set(), []
        for c in closed:
            if c["id"] not in seen:
                seen.add(c["id"])
                uniq.append(c)
        write(self.p("inputs/issues-closed.yaml"), dump_yaml(uniq))
        self.doc_inputs = {1: [], 2: []}
        for key, sel in b["selection"].items():
            d = b["documents"][key]
            pages = selected_pages(sel)
            if self.form == "pdf" or d["form"] != "pdf":
                path = ws.project / d["file"]
                text = "\n".join(f"=== page {n}\n{pdftext.page_text(path, n)}" for n in pages)
                outline = "\n".join(f"{lv}\t{pg}\t{t}" for lv, pg, t in pdftext.outline(path))
            else:
                folder = derived_folder(ws, cfg, key)
                text = "\n\n".join(f"<!-- b:{x['id']} p:{x['first']}{'-' + str(x['last']) if x['last'] != x['first'] else ''} -->\n{x['text']}"
                                   for x in M.blocks(folder) if M.on_pages(x, pages))
                outline = "\n".join(f"{lv}\t{pg}\t{t}" for lv, pg, t in M.headings(folder))
            write(self.p(f"inputs/{key}-text.md"), text + "\n")
            write(self.p(f"inputs/{key}-outline.txt"), outline + "\n")
            self.doc_inputs[int(sel["call"])] += [self.p(f"inputs/{key}-text.md"), self.p(f"inputs/{key}-outline.txt")]

    # ---------------------------------------------------------- merge
    def map_id(self, ref, tree_ids):
        if ref in tree_ids:
            return ref
        km = self.run.data["keymap"]
        if ref not in km:
            I.assign(km, [ref], I.Drawer(self.run.seed, I.used_ids(self.cfg, self.ws) - set(km.values()), salt=f"border:{ref}"))
            self.run.save()
        return km[ref]

    def merge(self, reply, call):
        """The reply into the build's product-tree file, guide lists and questions; item content as the call wrote it."""
        tree, lists = self.tree, self.lists
        ids = {i["id"] for i in tree["items"]}
        mapped = {}
        for it in reply.get("items") or []:
            ref = str(it.get("id") or it.get("key"))
            mapped[ref] = self.map_id(ref, ids)
        ref = lambda r: mapped.get(str(r)) or (str(r) if str(r) in ids else self.run.data["keymap"].get(str(r), str(r)))  # noqa: E731
        pos = {i["id"]: n for n, i in enumerate(tree["items"])}
        for it in reply.get("items") or []:
            iid = mapped[str(it.get("id") or it.get("key"))]
            if it.get("drop"):
                tree["items"] = [i for i in tree["items"] if i["id"] != iid]
                for e in lists["entries"]:
                    if e.get("covered_by"):
                        e["covered_by"] = [c for c in e["covered_by"] if c != iid]
                pos = {i["id"]: n for n, i in enumerate(tree["items"])}
                continue
            new = {"id": iid}
            for f in TREE_FIELDS[1:]:
                if f in it:
                    new[f] = it[f]
            if "parent" in new:
                new["parent"] = ref(new["parent"])
            if isinstance(new.get("ends"), list):
                new["ends"] = [ref(e) for e in new["ends"]]
            if iid in pos:
                tree["items"][pos[iid]] = new
            else:
                pos[iid] = len(tree["items"])
                tree["items"].append(new)
        for c in reply.get("coverage") or []:
            n = c.get("entry")
            if not isinstance(n, int) or not 1 <= n <= len(lists["entries"]):
                self.outcome.append(f"{call}: coverage entry {n!r} is not a numbered entry")
                continue
            e = lists["entries"][n - 1]
            key = (e["list"], e["name"])
            tree["exclusions"] = [x for x in tree["exclusions"] if (x["list"], x["name"]) != key]
            if c.get("covered_by"):
                old = e.get("covered_by") or []
                e["covered_by"] = old + [ref(i) for i in c["covered_by"] if ref(i) not in old]
            elif c.get("exclude"):
                e.pop("covered_by", None)
                tree["exclusions"].append({"list": e["list"], "name": e["name"], "reason": c["exclude"]})
        self.questions += [f"- ({call}) {q}" for q in reply.get("questions") or []]
        self.save_files()

    def save_files(self):
        t = dict(self.tree)
        if not t.get("exclusions"):
            t.pop("exclusions", None)
        write(self.p("product-tree.yaml"), dump_yaml(t))
        write(self.p("guide-lists.yaml"), dump_yaml(self.lists))
        write(self.p("questions.md"), "# Border questions\n\nQuestions the calls of this build raised, and the checks still failing.\n\n" +
              "\n".join(self.questions) + ("\n" if self.questions else ""))

    def tree_ctx(self):
        return {"root": self.ws.project, "lists": self.lists["entries"], "guide": self.b["guide"], "book": IssueBook(self.cfg, self.ws)}

    def check(self):
        return C.failures(C.tree_checks(self.tree, self.tree_ctx()))

    # ---------------------------------------------------------- the build (SYRA.R50)
    def call(self, name, task, inputs, bound="border"):
        return Call(name, "border", bound, PROMPTS / "system-border.md", PROMPTS / task, inputs, "reply-border")

    def run_build(self):
        self.write_inputs()
        lists = load_yaml(self.ws.read(self.cfg["lists"])) or {}
        self.tree = {"documents": {k: dict(d) for k, d in self.b["documents"].items()}, "items": [], "exclusions": []}
        self.lists = {"entries": [dict(e) for e in lists.get("entries") or []], "block_diagrams": list(lists.get("block_diagrams") or [])}
        for e in self.lists["entries"]:
            e.pop("covered_by", None)
        self.questions = []
        common = [self.p("inputs/documents.yaml"), self.p("inputs/guide-entries.yaml")]
        r1 = self.adapter.issue(self.call("border-1", "border-1.md", common + [self.p("inputs/main-passages.yaml"), self.p("inputs/issues-closed.yaml")] + self.doc_inputs[1]))
        self.merge(r1, "border-1")
        fails = self.check()
        if any(it.get("kind") == "element" and it.get("parts") for it in r1.get("items") or []):
            outline = [{k: i[k] for k in ("id", "kind", "name", "soi", "origin", "parent", "owner", "ends") if k in i} for i in self.tree["items"]]
            write(self.p("inputs/tree-for-border-2.yaml"), dump_yaml(outline))
            r2 = self.adapter.issue(self.call("border-2", "border-2.md", common + [self.p("inputs/tree-for-border-2.yaml")] + self.doc_inputs[2]))
            self.merge(r2, "border-2")
            fails = self.check()
        if fails:
            write(self.p("inputs/border-fix.yaml"), dump_yaml({
                "failures": [{"check": f.check, **({"item": f.item} if f.item else {}), "message": f.detail} for f in fails],
                "rules": {c: C.RULES[c] for c in sorted({f.check for f in fails})}}))
            write(self.p("inputs/tree.yaml"), dump_yaml(self.tree))
            fix = self.adapter.issue(self.call("border-fix", "border-corrective.md",
                                               common + [self.p("inputs/tree.yaml"), self.p("inputs/border-fix.yaml")], bound="corrective"))
            self.merge(fix, "border-fix")
            fails = self.check()
        self.issue_rows(fails)
        write(self.p("views/border.md"), border_views(self.tree, self.lists))
        self.summary()
        return 0

    def issue_rows(self, fails):
        """A check still failing: a row of the build's issues.md, numbered over the issues files and that build."""
        book = IssueBook(self.cfg, self.ws)
        path = self.p("issues.md")
        lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else [
            "# Issues of the border build", "", "| ID | Question or finding | Raised by | Owner | Status | Answer |", "|---|---|---|---|---|---|"]
        mine = [ln.split("|")[1].strip() for ln in lines[4:] if ln.startswith("|")]
        nums = [book.value(x) for x in mine] + [book.next_free() - 1]
        for f in fails:
            n = max(x for x in nums if x is not None) + 1
            nums.append(n)
            num = book.format(n)
            q = f"{f.check} still fails after the corrective call: {f.detail}"
            lines.append(f"| {num} | {cell(q)} | syr border --form {self.form} --build {self.k}, check {f.check} | {cell(self.cfg['issues']['owner'])} | open | |")
            self.questions.append(f"- ({num}) {q}")
        write(path, "\n".join(lines) + "\n")
        self.save_files()
        if fails:
            self.outcome.append(f"{len(fails)} checks still failing after the corrective call, as issues of the build")

    def summary(self, stopped=None):
        log = self.adapter.log
        calls = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.is_file() else []
        L = [f"# Summary of border build {self.form}-{self.k}", ""]
        if stopped:
            L += [f"Stopped: {stopped}; see `stop.md`.", ""]
        L += ["| Call | Backend | Outcome | Summed tokens |", "|---|---|---|---|"] + [f"| {c.get('name')} | {c.get('backend')} | {c.get('outcome')} | {c.get('summed')} |" for c in calls]
        L += ["", f"Border sum over every build: {logged_sum(all_logs(self.ws))} of the bound {self.cfg.bounds_run['border']}.", ""]
        if getattr(self, "tree", None):
            L += [f"Product tree: {len(self.tree['items'])} items, {len(self.tree.get('exclusions') or [])} exclusions.", ""]
        L += [f"- {o}" for o in self.outcome]
        write(self.p("summary.md"), "\n".join(L) + "\n")

    def stop(self, e):
        stop_report(self.dir, str(e), e.evidence, {"border sum (every build)": logged_sum(all_logs(self.ws)),
                                                  "border bound (bounds.run.border)": self.cfg.bounds_run["border"]},
                    f"uv run --project {PKG.parent} syr border --form {self.form} --build {self.k} --project {self.ws.project}" + (f" --out {self.ws.out}" if self.ws.out else ""))
        self.summary(stopped=str(e))


def run_border(ws, cfg, form, k, backends):
    bb = BorderBuild(ws, cfg, form, k, backends)
    try:
        return bb.run_build()
    except Stop as e:
        bb.stop(e)
        raise


def border_views(tree, lists):
    """Views at zoom 0 to 2, black box before white box, the exclusions first with the guide's block-diagram pages."""
    items = tree["items"]
    by = {i["id"]: i for i in items}
    soi = next((i for i in items if i.get("kind") == "element" and i.get("soi")), None)
    nm = lambda i: f"`{i}` {by[i]['name']}" if i in by else f"`{i}`"  # noqa: E731
    L = ["# Border views", "", "Generated by `syr`; never edited.", "", "## Exclusions", ""]
    L += [f"- {x['list']}: {x['name']}: {x['reason']}" for x in tree.get("exclusions") or []] or ["- none"]
    L += ["", "Block diagrams of the guide: " + (", ".join(f"page {d['page']} ({d['title']})" for d in lists.get("block_diagrams") or []) or "none"), ""]
    if not soi:
        return "\n".join(L + ["No system of interest.", ""])
    ext = [i for i in items if i.get("kind") == "external"]
    z1 = [i for i in items if i.get("kind") == "element" and i.get("parent") == soi["id"]]
    z2 = [i for i in items if i.get("kind") == "element" and i.get("parent") in {x["id"] for x in z1}]
    ifs = [i for i in items if i.get("kind") == "interface"]
    inside = {soi["id"]} | {i["id"] for i in z1 + z2}
    L += ["## Zoom 0: the system as a black box", "", f"System of interest: {nm(soi['id'])}", "", "External systems:", ""]
    L += [f"- {nm(i['id'])}" for i in ext] or ["- none"]
    L += ["", "Interfaces at the boundary:", ""]
    L += [f"- {nm(i['id'])}: {nm(i['ends'][0])} - {nm(i['ends'][1])}" for i in ifs
          if len(i.get("ends") or []) == 2 and any(e in inside for e in i["ends"]) and any(e not in inside for e in i["ends"])] or ["- none"]
    L += ["", "## Zoom 1: the elements of the system", ""]
    L += [f"- {nm(i['id'])} ({i.get('origin')}{', owner ' + i['owner'] if i.get('owner') else ''})" for i in z1] or ["- none"]
    L += ["", "Interfaces between elements:", ""]
    L += [f"- {nm(i['id'])}: {nm(i['ends'][0])} - {nm(i['ends'][1])}" for i in ifs
          if len(i.get("ends") or []) == 2 and all(e in inside for e in i["ends"])] or ["- none"]
    L += ["", "## Zoom 2: the inside of the elements", ""]
    for p in z1:
        kids = [i for i in z2 if i.get("parent") == p["id"]]
        if kids:
            L += [f"### {p['name']}", ""] + [f"- {nm(i['id'])} ({i.get('origin')})" for i in kids] + [""]
    if not z2:
        L += ["- none"]
    return "\n".join(L).rstrip() + "\n"


# -------------------------------------------------------------- comparison (SYRA.R52, evaluation §5)
def builds(ws):
    root = ws.root / "syr" / "border" / "compare"
    if not root.is_dir():
        return []
    return sorted((m.group(1), int(m.group(2)), d) for d in root.iterdir() if d.is_dir() and (m := BUILD.match(d.name)))


def pdf_citations(tree):
    docs = tree.get("documents") or {}
    return [(i, s) for i in tree.get("items") or [] for s in i.get("sources") or []
            if (docs.get(s.get("doc")) or {}).get("form") == "pdf" and s.get("page")]


def measures(ws, cfg, d):
    tree = load_yaml(d / "product-tree.yaml") or {"items": []}
    lists = load_yaml(d / "guide-lists.yaml") or {"entries": []}
    docs = tree.get("documents") or {}
    cites = pdf_citations(tree)
    found = [s for _, s in cites if pdftext.on_page(ws.project / docs[s["doc"]]["file"], s["page"], s["quote"])]
    ids = {i["id"] for i in tree.get("items") or []}
    excl = {(x["list"], x["name"]): x["reason"] for x in tree.get("exclusions") or [] if str(x.get("reason", "")).strip()}
    entries = lists.get("entries") or []
    ok = [e for e in entries if [c for c in e.get("covered_by") or [] if c in ids] or (e["list"], e["name"]) in excl]
    table = []
    der = (cfg.get("border") or {}).get("derived")
    for i, s in cites:
        if not der:
            break
        folder = M.folder_of(ws.project / der["folder"], docs[s["doc"]]["file"])
        if not M.md_path(folder).is_file():
            continue
        q = collapse(s["quote"])
        if any(b["table"] and M.on_pages(b, [s["page"]]) and q in collapse(b["text"]) for b in M.blocks(folder)):
            table.append({"item": i["id"], "doc": s["doc"], "page": s["page"], "quote": q})
    log = d / "calls" / "usage.jsonl"
    calls = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.is_file() else []
    per_call = {}
    for c in calls:
        per_call[c["name"]] = per_call.get(c["name"], 0) + int(c["summed"])
    return {"a": len(found) / len(cites) if cites else 0.0, "a_found": len(found), "a_citations": len(cites),
            "c": len(ok) / len(entries) if entries else 0.0, "c_entries": len(entries), "exclusions": [list(k) + [v] for k, v in excl.items()],
            "d": len(table), "d_citations": table, "e_calls": per_call, "e": sum(per_call.values())}


def match_items(t1, t2):
    def key(i):
        pages = {s.get("page") for s in i.get("sources") or [] if s.get("page")}
        return i.get("kind"), norm_match(i.get("name", "")), pages
    a = [i for i in t1.get("items") or [] if i.get("kind") in ("element", "interface")]
    b = [i for i in t2.get("items") or [] if i.get("kind") in ("element", "interface")]
    used, matched = set(), []
    for x in a:
        kx = key(x)
        for y in b:
            ky = key(y)
            if y["id"] not in used and kx[0] == ky[0] and kx[1] == ky[1] and kx[2] & ky[2]:
                used.add(y["id"])
                matched.append((x["id"], y["id"]))
                break
    ma = {m[0] for m in matched}
    return {"matched": len(matched), "unmatched_first": [f"{i['kind']} {i['name']}" for i in a if i["id"] not in ma],
            "unmatched_second": [f"{i['kind']} {i['name']}" for i in b if i["id"] not in used]}


def recommend(m):
    """SYRE.R3, SYRE.R4 on the measures per build: {(form, k): measures}."""
    def vals(form, x):
        return [v[x] for (f, _), v in sorted(m.items()) if f == form]

    def mean(v):
        return sum(v) / len(v) if v else 0.0

    def spread(v):
        return max(v) - min(v) if v else 0.0
    out, reasons = {}, []
    for x in ("a", "c", "e"):
        md, pdf = vals("markdown", x), vals("pdf", x)
        out[x] = {"markdown": mean(md), "pdf": mean(pdf), "spread": max(spread(md), spread(pdf))}
    a, c, e = out["a"], out["c"], out["e"]
    ok = True
    if a["markdown"] < a["pdf"]:
        ok = False
        reasons.append(f"(a) Markdown {a['markdown']:.3f} below PDF {a['pdf']:.3f}")
    if c["markdown"] < c["pdf"]:
        ok = False
        reasons.append(f"(c) Markdown {c['markdown']:.3f} below PDF {c['pdf']:.3f}")
    if e["markdown"] > 1.2 * e["pdf"]:
        ok = False
        reasons.append(f"(e) Markdown {e['markdown']:.0f} tokens over 1.2 times the PDF form's {e['pdf']:.0f}")
    for x, favour in (("a", 1), ("c", 1), ("e", -1)):
        diff = out[x]["markdown"] - out[x]["pdf"]
        if abs(diff) > out[x]["spread"] and diff * favour < 0:
            ok = False
            reasons.append(f"({x}) the difference between forms, {diff:+.3f}, exceeds the spread between builds, {out[x]['spread']:.3f}, in the Markdown form's disfavour")
    return ("markdown" if ok else "pdf"), out, reasons


def run_compare(ws, cfg):
    bs = builds(ws)
    if not bs:
        raise Refused("border-compare: no border build in syr/border/compare/")
    m = {(f, k): measures(ws, cfg, d) for f, k, d in bs}
    trees = {(f, k): load_yaml(d / "product-tree.yaml") or {} for f, k, d in bs}
    pairs = []
    keys = sorted(m)
    for x in range(len(keys)):
        for y in range(x + 1, len(keys)):
            pairs.append({"builds": [f"{keys[x][0]}-{keys[x][1]}", f"{keys[y][0]}-{keys[y][1]}"], **match_items(trees[keys[x]], trees[keys[y]])})
    rec, means, reasons = recommend(m)
    der = (cfg.get("border") or {}).get("derived") or {}
    basis = {"revision": der.get("revision"), "markdown_sha256": der.get("markdown_sha256") or {}}
    data = {"builds": {f"{f}-{k}": v for (f, k), v in sorted(m.items())}, "b_pairs": pairs, "means": means,
            "recommendation": rec, "reasons": reasons, "derived": basis}
    root = compare_dir(ws)
    write(root / "comparison.json", dump_json(data))
    L = ["# Comparison of the border builds", "", "| Build | (a) found on page | (c) entries covered or excluded | (d) table-cell citations | (e) tokens |", "|---|---|---|---|---|"]
    for b, v in data["builds"].items():
        L.append(f"| {b} | {v['a']:.3f} ({v['a_found']}/{v['a_citations']}) | {v['c']:.3f} ({v['c_entries']} entries) | {v['d']} | {v['e']} |")
    L += ["", "(b) Elements and interfaces matched across builds:", ""]
    L += [f"- {p['builds'][0]} and {p['builds'][1]}: {p['matched']} matched; unmatched {p['unmatched_first'] or 'none'} / {p['unmatched_second'] or 'none'}" for p in pairs]
    L += ["", "Tokens per call:", ""] + [f"- {b}: " + ", ".join(f"{n} {t}" for n, t in v["e_calls"].items()) for b, v in data["builds"].items()]
    L += ["", "Exclusions:", ""] + [f"- {b}: {len(v['exclusions'])}" for b, v in data["builds"].items()]
    L += ["", f"## Recommendation: the {'Markdown' if rec == 'markdown' else 'PDF'} form", ""]
    L += [f"- {r}" for r in reasons] or ["- every condition of SYRE.R3 holds for the Markdown form"]
    L += ["", f"Derived copies: Git revision {basis['revision']}; markdown_sha256 " +
          (", ".join(f"{k} {v}" for k, v in sorted(basis["markdown_sha256"].items())) or "none") + ".", ""]
    write(root / "comparison.md", "\n".join(L))
    print("\n".join(L))
    return 0


def run_diff(ws, cfg, other):
    """SYRA.R61: each block of a selected page whose text differs between the pinned copy and `other`."""
    b = cfg.get("border")
    if not b or not b.get("derived"):
        raise Refused("config: field `border.derived`: missing")
    other = Path(other)
    out = []
    for key, sel in b["selection"].items():
        if b["documents"][key]["form"] != "pdf":
            continue
        pages = selected_pages(sel)
        pinned = derived_folder(ws, cfg, key)
        theirs = M.folder_of(other, b["documents"][key]["file"])
        mine = {x["id"]: x for x in M.blocks(pinned) if M.on_pages(x, pages)}
        new = {x["id"]: x for x in M.blocks(theirs) if M.on_pages(x, pages)} if M.md_path(theirs).is_file() else {}
        for bid in sorted(set(mine) | set(new)):
            x, y = mine.get(bid), new.get(bid)
            if not x or not y or x["text"] != y["text"] or (x["first"], x["last"]) != (y["first"], y["last"]):
                pg = (x or y)["first"]
                out.append(f"- {key} b:{bid} p:{pg}: " + ("only in the pinned copy" if not y else "only in the other copy" if not x else "text differs"))
    text = "# Border diff\n\nBlocks of the selected pages whose text differs between the pinned derived copy and `" + str(other) + "`.\n\n" + ("\n".join(out) or "- none") + "\n"
    write(compare_dir(ws) / "border-diff.md", text)
    print(text, end="")
    return 0
