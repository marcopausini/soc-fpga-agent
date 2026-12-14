"""`syr areas-compare --reference <file>` (specification SYRA.R161; evaluation §5, SYRE.R20, SYRE.R25, SYRE.R22): the
measures of every run of `syr/areas/compare/` against a functional-area file, with the spread of each measure between
the runs. The command writes no project file: the comparison is printed and written to `comparison.md` and
`comparison.yaml` of the run folder `areas-compare` under the call-records folder.

Pairing (SYRE.R25, SYRA-33): an area of a run and an area of the reference are paired when they share a basis
identifier and a section (a section the run maps to the one and the reference to the other), never through
identifiers or names; one to one when neither has another partner; a split when a reference area has several
partners; a merge when a run area has several; unmatched when an area has none. The main partner of an area is its
partner with which it shares the most sections, the first in the other file's order on a tie, the tie listed.

Measures, per run:
- (a) `areas.*` on the run's proposal, its `issues.md` read as an issues file (SYRA.R162): failures and held findings;
- (b) the pairs: one to one, split, merge, unmatched, each listed;
- (c) the share of sections whose run area pairs with the reference area of the section (both `none` agree), over the
  sections of the source; reported apart: every stub section and every table section, and the sections with `none` in
  one map and an area in the other; each disagreement listed;
- (d) the live stated requirements whose area by the run's map differs from their area by the reference map, the run
  area compared through its main partner, counted per chapter (the chapter of the row's first cited section); and,
  over the runs, the sections where the runs disagree (the run areas of a section, each read through its main
  partner, not all equal) with the live rows citing them;
- (e) tokens per call and per run, from the usage log of the run folder `areas/<k>`.

The area of a row by a map is SYRA.R211's rule (`importer.row_area`). The live stated requirements are read from the
source's requirement table, as the import reads them (SYRA.R109, SYRA.R110: every row not withdrawn): the same rows and
cells as the graph files hold, and present in a new project before the import (a reading of evaluation §5, measure
(d), "on the graph files of this revision").

Spread (SYRE.R22): per numeric measure, the largest difference between two runs; the difference of a run from the
reference (failures of `areas.*` on the reference; one to one the reference's area count, split, merge and unmatched
0; share 1; rows 0) exceeds the spread when it is larger.
"""
import json
from collections import Counter
from pathlib import Path

from syr import checks as C
from syr.areas import AREA_CHECKS, COMPARE, NONE, Source
from syr.callrun import load_registry
from syr.checks.command import _rel
from syr.common import OK, Refused, dump_yaml, load_yaml_dups, write
from syr.importer import cites, row_area, withdrawn
from syr.issues import IssueBook

NUMERIC = ("a_failures", "b_one_to_one", "b_split", "b_merge", "b_unmatched", "c_share", "d_rows", "e_tokens")


def read_map(store, rel):
    """(areas [{id, basis}], sections {number: {area, note}}) of a functional-area file of the project tree or on disk."""
    text = None
    if not Path(rel).is_absolute() and store.exists(rel):
        text = store.read_text(rel)
    elif Path(rel).is_file():
        text = Path(rel).read_text(encoding="utf-8")
    if text is None:
        raise Refused(f"syr areas-compare: {rel} not found")
    data, _ = load_yaml_dups(text)
    data = data if isinstance(data, dict) else {}
    areas = [{"id": str(a.get("id")), "name": str(a.get("name", "")), "basis": [str(b) for b in a.get("basis") or []]}
             for a in data.get("areas") or [] if isinstance(a, dict)]
    secs = {str(s): (e if isinstance(e, dict) else {"area": str(e)}) for s, e in (data.get("sections") or {}).items()}
    return areas, {s: {"area": str(e.get("area")), **({"note": e["note"]} if e.get("note") else {})} for s, e in secs.items()}


class Pairing:
    """The pairs of SYRE.R25 between the areas of a run and those of the reference."""

    def __init__(self, run_areas, run_map, ref_areas, ref_map):
        def members(areas, smap):
            return {a["id"]: {s for s, e in smap.items() if e["area"] == a["id"]} for a in areas}

        self.run_ids, self.ref_ids = [a["id"] for a in run_areas], [a["id"] for a in ref_areas]
        rs, fs = members(run_areas, run_map), members(ref_areas, ref_map)
        rb = {a["id"]: set(a["basis"]) for a in run_areas}
        fb = {a["id"]: set(a["basis"]) for a in ref_areas}
        self.shared = {}
        for r in self.run_ids:
            for f in self.ref_ids:
                if rb[r] & fb[f] and rs[r] & fs[f]:
                    self.shared[(r, f)] = len(rs[r] & fs[f])
        self.of_run = {r: [f for f in self.ref_ids if (r, f) in self.shared] for r in self.run_ids}
        self.of_ref = {f: [r for r in self.run_ids if (r, f) in self.shared] for f in self.ref_ids}
        self.ties = []
        self.main_of_run = {r: self._main(r, ps, lambda p: (r, p)) for r, ps in self.of_run.items()}
        self.main_of_ref = {f: self._main(f, ps, lambda p: (p, f)) for f, ps in self.of_ref.items()}

    def _main(self, a, partners, key):
        if not partners:
            return None
        best = max(self.shared[key(p)] for p in partners)
        top = [p for p in partners if self.shared[key(p)] == best]
        if len(top) > 1:
            self.ties.append(f"area {a}: main partner tie between {', '.join(top)} ({best} sections each); {top[0]} taken")
        return top[0]

    def classes(self):
        one = [(r, f) for (r, f) in self.shared if len(self.of_run[r]) == 1 and len(self.of_ref[f]) == 1]
        split = {f: rs for f, rs in self.of_ref.items() if len(rs) > 1}
        merge = {r: fs for r, fs in self.of_run.items() if len(fs) > 1}
        unmatched_run = [r for r, fs in self.of_run.items() if not fs]
        unmatched_ref = [f for f, rs in self.of_ref.items() if not rs]
        return one, split, merge, unmatched_run, unmatched_ref

    def through(self, area):
        """A run area read through its main partner: the reference area, `none`, or `unmatched <id>`."""
        if area in (NONE, None):
            return NONE
        m = self.main_of_run.get(area)
        return m if m is not None else f"unmatched {area}"


def runs_of(store):
    """The runs of `syr/areas/compare/`: [k] with a proposal, in numeric order where numeric."""
    ks = {p.split("/")[3] for p in store.glob(f"{COMPARE}/*/proposal.yaml")}
    return sorted(ks, key=lambda k: (0, int(k), "") if k.isdigit() else (1, 0, k))


def area_checks(store, proposal, issues_rel=None):
    load_registry()
    book = IssueBook(store, extra=[issues_rel] if issues_rel and store.exists(issues_rel) else [])
    cctx = C.Context(store, book, areas_file=proposal)
    _, fs = C.run(None, cctx, names=list(AREA_CHECKS))
    return fs


def tokens(calls_dir, k):
    p = Path(calls_dir) / "areas" / str(k) / "calls" / "usage.jsonl"
    calls = []
    if p.is_file():
        for line in p.read_text(encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                calls.append({"name": e.get("name"), "attempt": e.get("attempt"), "tokens": int(e.get("summed") or 0)})
    return calls, sum(c["tokens"] for c in calls)


def compare_run(store, cfg, src, live, k, ref_areas, ref_map):
    prop = f"{COMPARE}/{k}/proposal.yaml"
    areas, smap = read_map(store, prop)
    pr = Pairing(areas, smap, ref_areas, ref_map)
    out = {}
    fs = area_checks(store, prop, f"{COMPARE}/{k}/issues.md")
    out["a"] = {"failures": sum(1 for f in fs if f.failure), "held": sum(1 for f in fs if f.held_by),
                "findings": [f.line() for f in fs if not f.info]}
    one, split, merge, ur, uf = pr.classes()
    out["b"] = {"one_to_one": [f"{r} - {f}" for r, f in one],
                "split": [f"reference {f} split into {', '.join(rs)}" for f, rs in split.items()],
                "merge": [f"run area {r} merges {', '.join(fs_)}" for r, fs_ in merge.items()],
                "unmatched": [f"run area {r}" for r in ur] + [f"reference area {f}" for f in uf],
                "main_partner_ties": list(pr.ties)}
    agree, disagree, apart = [], [], []
    for s in src.sections:
        r, f = (smap.get(s) or {}).get("area"), (ref_map.get(s) or {}).get("area")
        line = f"section {s}: run {r or 'unmapped'}, reference {f or 'unmapped'}"
        if s in src.stubs:
            apart.append(f"{line} (stub)")
        elif src.table_section(s):
            apart.append(f"{line} (table section)")
        elif (r == NONE) != (f == NONE) and None not in (r, f):
            apart.append(f"{line} (none in one map)")
        elif r == NONE and f == NONE:
            agree.append(s)
        elif r is not None and f is not None and (r, f) in pr.shared:
            agree.append(s)
        else:
            disagree.append(line)
    n = len(agree) + len(disagree)
    out["c"] = {"share": round(len(agree) / n, 4) if n else 1.0, "agree": len(agree), "compared": n,
                "disagreements": disagree, "apart": apart}
    rows, per = [], Counter()
    for sid, cell in live:
        ar, _, mapped_r, _, _ = row_area(sid, cell, cfg, smap)
        af, _, mapped_f, _, _ = row_area(sid, cell, cfg, ref_map)
        if pr.through(ar) != af:
            first = (mapped_f or mapped_r or [None])[0]
            ch = first.split(".")[0] if first else NONE
            per[ch] += 1
            rows.append(f"{sid}: run {ar} (through its main partner: {pr.through(ar)}), reference {af}, chapter {ch}")
    out["d"] = {"rows": len(rows), "per_chapter": dict(sorted(per.items())), "listed": rows}
    calls, total = tokens(cfg.calls_dir, k)
    out["e"] = {"calls": calls, "run": total}
    out["numeric"] = {"a_failures": out["a"]["failures"], "b_one_to_one": len(one), "b_split": len(split),
                      "b_merge": len(merge), "b_unmatched": len(ur) + len(uf), "c_share": out["c"]["share"],
                      "d_rows": out["d"]["rows"], "e_tokens": total}
    out["_through"] = {s: pr.through((smap.get(s) or {}).get("area")) for s in src.sections}
    return out


def run_areas_compare(ctx):
    """The handler of `syr areas-compare --reference <file>`."""
    store, cfg = ctx.store, ctx.cfg
    ref_rel = _rel(store, ctx.args.reference)
    ref_areas, ref_map = read_map(store, ref_rel)
    ks = runs_of(store)
    if not ks:
        raise Refused(f"syr areas-compare: no run of iteration 0 in {COMPARE}/")
    src = Source(store, cfg)
    live = [(r["id"], r["cells"].get("source_cell") or r["cite"]) for r in src.tables.get("requirement") or []
            if not withdrawn(cfg, r)]
    res = {k: compare_run(store, cfg, src, live, k, ref_areas, ref_map) for k in ks}
    ref_fail = sum(1 for f in area_checks(store, ref_rel) if f.failure)
    refval = {"a_failures": ref_fail, "b_one_to_one": len(ref_areas), "b_split": 0, "b_merge": 0, "b_unmatched": 0,
              "c_share": 1.0, "d_rows": 0}
    spread = {}
    for m in NUMERIC:
        vals = [res[k]["numeric"][m] for k in ks]
        spread[m] = round(max(vals) - min(vals), 4)
    exceeds = {}
    for k in ks:
        exceeds[k] = [m for m in NUMERIC if m in refval and round(abs(res[k]["numeric"][m] - refval[m]), 4) > spread[m]]
    split_secs = [s for s in src.sections if len({res[k]["_through"][s] for k in ks}) > 1]
    citing = []
    for sid, cell in live:
        cited = [src.section_of(n) for n in cites(cell, cfg)]
        hit = [s for s in cited if s in split_secs]
        if hit:
            citing.append(f"{sid}: cites {', '.join(hit)}")
    for k in ks:
        res[k].pop("_through")
    report = {"reference": ref_rel, "runs": res, "spread": spread, "reference_values": refval, "exceeds_spread": exceeds,
              "runs_disagree": {"sections": split_secs, "rows_citing": citing}}
    run = ctx.run("areas-compare")
    write(run.dir / "comparison.yaml", dump_yaml(report))
    md = render(report, ks)
    write(run.dir / "comparison.md", md)
    print(md, end="")
    run.summary.add("Comparison", f"{len(ks)} runs against {ref_rel}: {run.dir / 'comparison.md'}")
    return OK


def render(rep, ks):
    L = [f"# Comparison of the runs of iteration 0 with {rep['reference']}", ""]
    L += ["| Measure | " + " | ".join(f"run {k}" for k in ks) + " | spread | reference |",
          "|---|" + "---|" * (len(ks) + 2)]
    for m in NUMERIC:
        L.append(f"| {m} | " + " | ".join(str(rep["runs"][k]["numeric"][m]) for k in ks)
                 + f" | {rep['spread'][m]} | {rep['reference_values'].get(m, '—')} |")
    L.append("")
    for k in ks:
        r = rep["runs"][k]
        L += [f"## Run {k}", ""]
        if rep["exceeds_spread"][k]:
            L.append(f"- Differences from the reference larger than the spread: {', '.join(rep['exceeds_spread'][k])}")
        L += [f"- (a) {x}" for x in r["a"]["findings"]] or ["- (a) no finding"]
        for key in ("one_to_one", "split", "merge", "unmatched", "main_partner_ties"):
            L += [f"- (b) {key.replace('_', ' ')}: {x}" for x in r["b"][key]]
        L.append(f"- (c) share {r['c']['share']} ({r['c']['agree']} of {r['c']['compared']} sections)")
        L += [f"- (c) disagreement: {x}" for x in r["c"]["disagreements"]]
        L += [f"- (c) apart: {x}" for x in r["c"]["apart"]]
        L.append(f"- (d) {r['d']['rows']} rows, per chapter: "
                 + (", ".join(f"{c}: {n}" for c, n in r["d"]["per_chapter"].items()) or "none"))
        L += [f"- (d) {x}" for x in r["d"]["listed"]]
        L.append(f"- (e) {r['e']['run']} tokens: " + (", ".join(f"{c['name']} {c['tokens']}" for c in r["e"]["calls"]) or "no call"))
        L.append("")
    L += ["## Sections where the runs disagree", ""]
    L += [f"- {s}" for s in rep["runs_disagree"]["sections"]] or ["- none"]
    L += ["", "Live rows citing them:", ""]
    L += [f"- {x}" for x in rep["runs_disagree"]["rows_citing"]] or ["- none"]
    return "\n".join(L) + "\n"
