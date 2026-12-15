"""Requests of proposals (ADA.R46 to ADA.R48, ADA.R112, ADA.R122; P-8) and the interface agreed with the `syr` agent
(`readings/syr-interface-agreement.md` of WI-033: P1 the request file, P5 its G1 section, D-11 its schema).

  write(level, mg, m)      the `requests` stage: the requests that the calls of steps 2 to 5 wrote (kept in the run
                           folder, `requests-raised.yaml`), each with the unit of its cited passage (the section that
                           holds it); the lookup of ADA.R112; one request file per unit with the requests left open
                           (`architecture/<thread>/requests/<unit>.yaml`: `unit`, `requests` with `id`, `passages`,
                           `need`, `waiting`), validated before it is written (need non-empty, passages non-empty, ids
                           unique); one open-request issue of subtype gap per unit on the items waiting.
  proposals(level, mg, m)  the `proposals` stage: in evaluation mode with `stand_in` configured, one match call per unit
                           with a request (ADA.R48); the proposals that answer a request allocated as `draft` items
                           held by its open request (ADA.R47).

The lookup (ADA.R112): a request closes only where it names a candidate (`row`) that is a live stated row (a stated
requirement of the input form, not rejected or superseded) or an approved proposal; the row is cited in the summary. A
cited passage found in the passage index confirms the unit and closes nothing.
"""
from archdef.assembly import IssueNumbers
from archdef.common import Refused, dump_yaml, load_yaml

DEAD = ("rejected", "superseded")


def unit_of(m, passages):
    for p in passages or []:
        rec = m.passage_by.get(p)
        if rec is not None:
            return str(rec.get("unit") or rec.get("section"))
    return None


def lookup(m, r):
    """-> (closed by, reason) or (None, reason)."""
    row = r.get("row")
    if row:
        it = m.by.get(row)
        if it is not None and it.get("_syr") and it.get("basis") == "stated" and it.get("status") not in DEAD:
            return row, f"live stated row {row}"
        if it is not None and it.get("basis") == "proposed" and it.get("status") == "approved":
            return row, f"approved proposal {row}"
    return None, "no live stated row or approved proposal covers it"


def validate(doc):
    errs, ids = [], set()
    for r in doc.get("requests") or []:
        if not str(r.get("need") or "").strip():
            errs.append(f"{r.get('id')}: no need")
        if not r.get("passages"):
            errs.append(f"{r.get('id')}: no passages")
        if r.get("id") in ids:
            errs.append(f"{r.get('id')}: identifier not unique")
        ids.add(r.get("id"))
    return errs


def write(level, mg, m):
    cfg, store = level.cfg, level.store
    rp = level.run_folder.dir / "requests-raised.yaml"
    raised = ((load_yaml(rp) or {}).get("requests") or []) if rp.is_file() else []
    by_unit, closed = {}, []
    for n, r in enumerate(raised):
        u = unit_of(m, r.get("passages"))
        if u is None:
            raise Refused(f"request {n + 1} of {r.get('raised_by')}: no cited passage in the passage index")
        by, why = lookup(m, r)
        if by:
            closed.append({"unit": u, "need": r.get("need"), "closed_by": by, "reason": why})
            continue
        rid = mg.ident("requests", f"{u}/{n}")
        by_unit.setdefault(u, []).append({"id": rid, "passages": list(r["passages"]), "need": r.get("need"),
                                          "waiting": sorted(set(r.get("waiting") or []))})
    nums = IssueNumbers(store.project, cfg, branch_texts=[] if not level.project_run else None)
    th = cfg.thread
    written = []
    for u in sorted(by_unit):
        doc = {"unit": u, "requests": by_unit[u]}
        errs = validate(doc)
        if errs:
            raise Refused(f"request file of unit {u} refused (D-11): " + "; ".join(errs))
        written.append(store.write(f"architecture/{th}/requests/{u}.yaml", dump_yaml(doc)))
        waiting = sorted({w for r in by_unit[u] for w in r["waiting"]})
        if waiting:
            q = f"Open request of proposals for unit {u}: " + "; ".join(r["need"] for r in by_unit[u])
            iss = nums.raise_issue(store, q, "archdef run system (requests)")
            mg.levels["system"]["items"].append({"id": mg.ident("requests", f"issue/{u}"), "kind": "issue",
                                                 "subtype": "gap", "iss": iss, "text": q, "concerns": waiting,
                                                 "request": True})
    mg.write()
    (level.run_folder.dir / "requests-closed.yaml").write_text(dump_yaml({"closed": closed}), encoding="utf-8")
    return {"open": {u: len(v) for u, v in by_unit.items()}, "closed": closed, "written": [str(p) for p in written]}


def proposals(level, mg, m):
    """ADA.R47, ADA.R48."""
    cfg, th = level.cfg, level.cfg.thread
    d = level.paths.eff(f"architecture/{th}/requests")
    files = sorted(p for p in (level.store.root / f"architecture/{th}/requests").glob("*.yaml")) if \
        (level.store.root / f"architecture/{th}/requests").is_dir() else []
    if not files or not (cfg.get("stand_in") and cfg.evaluation):
        return {"match calls": 0}
    from archdef.levels import Call, task_text, forms_text
    from archdef.common import PKG
    sys = PKG / "prompts/system.md"
    stand = level.store.project / next(iter(cfg["stand_in"].values()))
    task, kinds = task_text("match")
    calls = []
    for f in files:
        req = f.read_text(encoding="utf-8")
        calls.append(Call(name=f"system-match-{f.stem}", kind="match", level="system", stage="proposals", system=sys,
                          render=lambda _w, req=req: (task + "\n" + forms_text(kinds),
                                                      [("request.yaml", req), ("proposals.yaml", stand.read_text())])))
    replies = level.iss.issue_all(calls)
    allocated = 0
    for c, f in zip(calls, files):
        doc = load_yaml(f)
        rep = {r.get("id"): r for r in (replies.get(c.name) or {}).get("requests") or []}
        for r in doc["requests"]:
            got = rep.get(r["id"]) or {}
            if got.get("proposals"):
                r["proposals"] = list(got["proposals"])
                for a in got.get("allocations") or []:
                    mg.merge(c.name, {"allocations": [a]}, "proposals")
                    allocated += 1
        level.store.write(f"architecture/{th}/requests/{f.stem}.yaml", dump_yaml(doc))
    mg.write()
    return {"match calls": len(calls), "allocated": allocated}
