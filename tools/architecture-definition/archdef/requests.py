"""Requests of proposals (ADA.R46 to ADA.R48, ADA.R112, ADA.R122; P-8) and the interface agreed with the `syr` agent
(`readings/syr-interface-agreement.md` of WI-033: P1 the request file, P5 its G1 section, D-11 its schema).

  write(level, mg, m)      the `requests` stage: the requests that the calls of steps 2 to 5 wrote (kept in the run
                           folder, `requests-raised.yaml`), each with the unit of its cited passage (the section that
                           holds it; a request whose passages are none of the index recorded as refused in
                           `requests-closed.yaml` and raised as an issue of subtype gap, CA-9); the lookup of ADA.R112; one request file per unit with the requests left open
                           (`<unit>.yaml` in the layout's `requests` folder: `unit`, `requests` with `id`, `passages`,
                           `need`, `waiting`), validated before it is written (need non-empty, passages non-empty, ids
                           unique); one open-request issue of subtype gap per request on the items waiting, naming the unit and the request `id`
                           (ADA.R46 as revised at 08e6f21, D-13).
  proposals(level, mg, m)  the `proposals` stage: in evaluation mode with `stand_in` configured, one match call per unit
                           with a request (ADA.R48); the proposals that answer a request allocated as `draft` items
                           held by its open request (ADA.R47). From syr's questions file, a carried draft of the unit
                           named for a request (`earlier: true`, D-15) is one of its proposals, listed also under the
                           request's `earlier` in the request file, which the explorer's G1 page marks.

The lookup (ADA.R112): a request closes only where it names a candidate (`row`) that is a live stated row (a stated
requirement of the input form, not rejected or superseded) or an approved proposal; the row is cited in the summary. A
cited passage found in the passage index confirms the unit and closes nothing.
"""
from archdef.assembly import IssueNumbers
from archdef.common import Refused, dump_yaml, load_yaml
from archdef.layout import Layout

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
    by_unit, closed, unindexed = {}, [], []
    for n, r in enumerate(raised):
        u = unit_of(m, r.get("passages"))
        if u is None:                       # CA-9, finding 8 a: recorded and raised as a gap, the level goes on
            closed.append({"unit": None, "need": r.get("need"), "closed_by": None,
                           "reason": "refused: no cited passage in the passage index", "raised_by": r.get("raised_by"),
                           "passages": list(r.get("passages") or [])})
            unindexed.append(r)
            continue
        by, why = lookup(m, r)
        if by:
            closed.append({"unit": u, "need": r.get("need"), "closed_by": by, "reason": why})
            continue
        rid = mg.ident("requests", f"{u}/{n}")
        by_unit.setdefault(u, []).append({"id": rid, "passages": list(r["passages"]), "need": r.get("need"),
                                          "waiting": sorted(set(r.get("waiting") or []))})
    nums = IssueNumbers(store.project, cfg, branch_texts=[] if not level.project_run else None, out=store.out)
    written = []
    for u in sorted(by_unit):
        doc = {"unit": u, "requests": by_unit[u]}
        errs = validate(doc)
        if errs:
            raise Refused(f"request file of unit {u} refused (D-11): " + "; ".join(errs))
        written.append(store.write(Layout(level.cfg).requests(u), dump_yaml(doc)))
        for r in by_unit[u]:                    # ADA.R46 (08e6f21): one open-request issue per request
            if not r["waiting"] and not r.get("proposals"):
                continue
            q = f"Open request {r['id']} of proposals for unit {u}: {r['need']}"
            iss = nums.raise_issue(store, q, "archdef run system (requests)")
            mg.levels["system"]["items"].append({"id": mg.ident("requests", f"issue/{r['id']}"), "kind": "issue",
                                                 "subtype": "gap", "iss": iss, "text": q,
                                                 "concerns": r["waiting"] or [], "request": r["id"], "unit": u})
    for n, r in enumerate(unindexed):
        q = (f"A request of proposals of {r.get('raised_by')} cites no passage of the passage index "
             f"({', '.join(map(str, r.get('passages') or [])) or 'none'}), so no analysis unit can take it: {r.get('need')}")
        iss = nums.raise_issue(store, q, "archdef run system (requests)")
        it = {"id": mg.ident("requests", f"unindexed/{n}/{str(r.get('need'))[:40]}"), "kind": "issue",
              "subtype": "gap", "iss": iss, "text": q}
        waiting = sorted(set(w for w in r.get("waiting") or [] if isinstance(w, str) and w in m.by))
        if waiting:
            it["concerns"] = waiting
        mg.levels["system"]["items"].append(it)
    mg.write()
    (level.run_folder.dir / "requests-closed.yaml").write_text(dump_yaml({"closed": closed}), encoding="utf-8")
    return {"open": {u: len(v) for u, v in by_unit.items()}, "closed": closed, "written": [str(p) for p in written]}


def request_files(level):
    """The request files of the thread, read under `--out` where written there."""
    lay = Layout(level.cfg)
    names = set()
    for b in ([level.store.out] if level.store.out else []) + [level.store.project]:
        d = b / lay.requests()
        if d.is_dir():
            names |= {p.name for p in d.glob("*.yaml")}
    return [level.paths.eff(f"{lay.requests()}/{n}") for n in sorted(names)]


def match_calls(level):
    """ADA.R48: in evaluation mode with `stand_in` configured, one match call per request file; none otherwise (also
    rendered by `--dry-run`, CA-9 finding 15)."""
    cfg = level.cfg
    if not (cfg.get("stand_in") and cfg.evaluation):
        return []
    from archdef.common import PKG
    from archdef.calls import reply_schema
    from archdef.levels import Call, forms_text, task_text
    stand = level.store.project / (cfg["stand_in"].get("proposals") or next(iter(cfg["stand_in"].values())))
    task, kinds = task_text("match")
    calls = []
    for f in request_files(level):
        req = f.read_text(encoding="utf-8")
        calls.append(Call(reply_schema=reply_schema("match"), name=f"system-match-{f.stem}", kind="match",
                          level="system", stage="proposals", system=PKG / "prompts/system.md",
                          render=lambda _w, req=req: (task + "\n" + forms_text(kinds),
                                                      [("request.yaml", req), ("proposals.yaml", stand.read_text())])))
    return calls


def proposals(level, mg, m):
    """ADA.R47, ADA.R48: the proposals that answer a request allocated as `draft` items held by its open request.

    In evaluation mode with `stand_in` configured, one match call per unit with a request answers it from the stand-in
    proposals or leaves it open. Otherwise the answers are those the `syr` agent recorded for the unit (its
    `review/proposals-<unit>.yaml`, P5 of the interface agreement), read where the configuration names `syr.review`;
    in a project run without them the stage does nothing (ADA.R45)."""
    cfg = level.cfg
    files = request_files(level)
    if not files:
        return {"match calls": 0}
    answers = {}                                               # unit -> {request id: {proposals, allocations}}
    calls = []
    if cfg.get("stand_in") and cfg.evaluation:
        calls = match_calls(level)
        replies = level.iss.issue_all(calls)
        for c, f in zip(calls, files):
            answers[f.stem] = {r.get("id"): r for r in (replies.get(c.name) or {}).get("requests") or []}
    elif (cfg.get("syr") or {}).get("review"):
        from archdef import inputs as IN                   # the questions file read through the adapter (ADA.R12)
        for f in files:
            q, _, _ = IN.syr_review(cfg, f.stem)
            if q is None:
                continue
            # syr's form: `requests: [{id, need, passages, answer}]`; `questions` with `items`, `requests` and, for a
            # draft of the unit that the propose call carried, `earlier: true` (D-15 (3), (4))
            answers[f.stem] = {r.get("id"): {**r, **((r.get("answer") or {}) if isinstance(r.get("answer"), dict)
                                                    else {})}
                               for r in q.get("requests") or []}
            for x in q.get("questions") or []:
                for rid in x.get("requests") or []:
                    if rid in answers[f.stem]:
                        a = answers[f.stem][rid]
                        if x.get("earlier"):     # a carried draft named for this request (D-15 (3), (6))
                            a["proposals"] = list(a.get("proposals") or []) + [
                                i for i in x.get("items") or [] if i not in (a.get("proposals") or [])]
                            a.setdefault("earlier", [])
                            a["earlier"] += [i for i in x.get("items") or [] if i not in a["earlier"]]
    allocated, held, carried = 0, {}, {}
    for f in files:
        doc = load_yaml(f)
        for r in doc["requests"]:
            got = (answers.get(f.stem) or {}).get(r["id"]) or {}
            if not got.get("proposals"):
                continue
            r["proposals"] = sorted(set(got["proposals"]))
            if got.get("earlier"):               # ADA.R47 (D-15 (6)): held by this request's issue, as a draft of
                r["earlier"] = sorted(set(got["earlier"]))  # this thread, whatever another thread allocated
                carried.setdefault(f.stem, set()).update(r["earlier"])
            for a in got.get("allocations") or []:
                if a.get("id") in r["proposals"]:
                    mg.merge(f"system-match-{f.stem}", {"allocations": [a]}, "proposals")
                    allocated += 1
            held.setdefault(f.stem, set()).update(r["proposals"])
        level.store.write(Layout(level.cfg).requests(f.stem), dump_yaml(doc))
    for f in files:                                            # ADA.R47: held by the issue of their request
        for r in (load_yaml(level.paths.eff(Layout(level.cfg).requests(f.stem))) or {}).get("requests") or []:
            for it in mg.levels["system"]["items"]:
                if it.get("request") == r["id"] and r.get("proposals"):
                    it["concerns"] = sorted(set(it.get("concerns") or []) | set(r["proposals"]))
    mg.write()
    return {"match calls": len(calls), "allocated": allocated,
            "proposals held": {u: sorted(v) for u, v in held.items()},
            "carried drafts held": {u: sorted(v) for u, v in carried.items()}}
