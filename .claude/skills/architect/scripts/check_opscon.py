# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check the operational concept of ELI (spec requirements-elicitation process.md §3).

Reads eli/opscon.yaml, syr/context/product-tree.yaml, syr/graph/, syr/issues.md,
arch/model/system.yaml and arch/recovery/system.yaml (the last two when they exist).

Usage:
  uv run check_opscon.py <project>   # exit 0 OK, 2 failures, 1 error
  uv run check_opscon.py --selftest  # each rule fails on a seeded bad input
"""
import copy
import re
import sys
import tempfile
from pathlib import Path

import yaml

import check_recovery
import req_texts

TOP = ["method", "actors", "use_contexts", "scenarios", "coverage"]
LEVELS = {"summary", "user-goal", "subfunction"}
SITUATIONS = ["bring-up", "configuration", "operation", "monitoring", "test", "fault-recovery"]
SUBKINDS = {"row", "sub", "reworded"}
FIELDS = {
    "actors": ["id"],
    "use_contexts": ["id", "situation", "actors", "modes"],
    "scenarios": ["id", "name", "level", "actor", "trigger", "outcome"],
}


def load(path: Path):
    return yaml.safe_load(path.read_text()) if path.exists() else None


def schema(d) -> list[str]:
    F: list[str] = []
    if not isinstance(d, dict):
        return ["schema: eli/opscon.yaml is not a mapping"]
    for k in TOP:
        if k not in d:
            F.append(f"schema: top key '{k}' missing")
    for k in d:
        if k not in TOP:
            F.append(f"schema: top key '{k}' not in {TOP}")
    if F:
        return F
    for sec, fields in FIELDS.items():
        if not isinstance(d[sec], list):
            F.append(f"schema: '{sec}' is not a list")
            continue
        for i, e in enumerate(d[sec]):
            if not isinstance(e, dict):
                F.append(f"schema: {sec}[{i}] is not a mapping")
                continue
            for f in fields:
                if f not in e:
                    F.append(f"schema: {e.get('id', f'{sec}[{i}]')} lacks '{f}'")
    cov = d["coverage"]
    if not isinstance(cov, dict) or not isinstance(cov.get("situations"), list) or not isinstance(cov.get("uncovered", []), list):
        F.append("schema: coverage needs a list 'situations' and a list 'uncovered'")
    else:
        for i, e in enumerate(cov["situations"] + (cov.get("uncovered") or [])):
            if not isinstance(e, dict):
                F.append(f"schema: coverage entry {i} is not a mapping")
    if F:
        return F
    for s in d["scenarios"]:
        steps = s.get("steps")
        if steps is None:
            continue
        if not isinstance(steps, list):
            F.append(f"schema: {s['id']} steps is not a list")
            continue
        for st in steps:
            if not isinstance(st, dict) or "by" not in st or "does" not in st:
                F.append(f"schema: {s['id']} a step lacks 'by' or 'does'")
            elif not isinstance(st.get("alt", []), list) or any(not isinstance(a, dict) or "when" not in a or "outcome" not in a for a in st.get("alt") or []):
                F.append(f"schema: {s['id']} an alt lacks 'when' or 'outcome'")
    return F


def check(project: Path) -> list[str]:
    path = project / "eli/opscon.yaml"
    if not path.exists():
        return ["schema: eli/opscon.yaml missing"]
    d = yaml.safe_load(path.read_text())
    F = schema(d)
    if F:
        return F
    tree = {x["id"]: x for x in (load(project / "syr/context/product-tree.yaml") or {}).get("items") or []}
    model = load(project / "arch/model/system.yaml") or {}
    model_els = {e["id"] for e in model.get("elements") or [] if isinstance(e, dict) and "id" in e}
    allr = req_texts.collect(project)
    issues = set(re.findall(r"\bISS-\d+\b", (project / "syr/issues.md").read_text())) if (project / "syr/issues.md").exists() else set()
    subs = {i for i, v in allr.items() if v[0] in SUBKINDS}

    # 2 identifiers unique
    for sec, pat in (("use_contexts", r"UC-\d+"), ("scenarios", r"OPS-\d+")):
        seen: set[str] = set()
        for e in d[sec]:
            i = str(e["id"])
            if not re.fullmatch(pat, i):
                F.append(f"{i}: identifier not of the form {pat}")
            if i in seen:
                F.append(f"{i}: duplicate id")
            seen.add(i)
    scs = {e["id"]: e for e in d["scenarios"]}
    actors = {a["id"] for a in d["actors"]}

    # 3 actors
    seen_a: set[str] = set()
    for a in d["actors"]:
        if a["id"] in seen_a:
            F.append(f"{a['id']}: duplicate actor id")
        seen_a.add(a["id"])
        if tree.get(a["id"], {}).get("kind") != "external":
            F.append(f"{a['id']}: actor is not an external item of the product tree")
        for g in a.get("summary_goals") or []:
            if g not in scs:
                F.append(f"{a['id']}: summary goal {g} not a catalogue scenario")
    for u in d["use_contexts"]:
        if u["situation"] not in SITUATIONS:
            F.append(f"{u['id']}: situation '{u['situation']}' not in {SITUATIONS}")
        for a in u.get("actors") or []:
            if a not in actors:
                F.append(f"{u['id']}: actor {a} not in actors")

    # 6 black box
    allowed = actors | {i for i, x in tree.items() if x.get("kind") in {"external", "interface", "element"}} | {"system"}

    def boundary(owner: str, name, what: str) -> None:
        if name not in allowed:
            hint = " (an element of arch/model/system.yaml: not black box)" if name in model_els else ""
            F.append(f"{owner}: black box: {what} {name} is not an actor, external or interface item, first-level element or system{hint}")

    def trace_of(sid: str, seen: set[str]) -> set[str]:
        s = scs.get(sid)
        if not s or sid in seen:
            return set()
        seen.add(sid)
        t = set(s.get("satisfies") or []) | ({s["issue"]} if s.get("issue") else set())
        for x in s.get("invokes") or []:
            t |= trace_of(x, seen)
        return t

    satisfied: set[str] = set()
    for s in d["scenarios"]:
        sid = s["id"]
        satisfied |= set(s.get("satisfies") or [])
        # 4
        if s["level"] not in LEVELS:
            F.append(f"{sid}: level '{s['level']}' not in {sorted(LEVELS)}")
        if s["actor"] not in actors:
            F.append(f"{sid}: actor {s['actor']} not an actor of 'actors'")
        for k in ("trigger", "outcome"):
            if not s.get(k):
                F.append(f"{sid}: {k} empty")
        # 5
        summary = s["level"] == "summary"
        if summary:
            if s.get("steps"):
                F.append(f"{sid}: summary scenario has steps")
            if s.get("satisfies"):
                F.append(f"{sid}: summary scenario has satisfies")
            if not s.get("invokes"):
                F.append(f"{sid}: summary scenario invokes no scenario")
        # 6
        boundary(sid, s["actor"], "actor")
        for st in s.get("steps") or []:
            boundary(sid, st["by"], "step by")
            for a in st.get("alt") or []:
                if "by" in a:
                    boundary(sid, a["by"], "alt by")
        # 7
        for x in s.get("invokes") or []:
            if x not in scs:
                F.append(f"{sid}: invokes {x}, not a catalogue scenario")
        # 8
        if summary:
            if not trace_of(sid, set()):
                F.append(f"{sid}: summary trace empty: the scenarios it invokes trace to nothing")
        else:
            sat = s.get("satisfies") or []
            if not sat and not s.get("issue"):
                F.append(f"{sid}: no trace: neither satisfies nor issue")
            for x in sat:
                if x not in allr:
                    F.append(f"{sid}: satisfies {x} not in syr/graph")
        if s.get("issue") and s["issue"] not in issues:
            F.append(f"{sid}: issue {s['issue']} not in syr/issues.md")

    # 9 situations
    cov = d["coverage"]
    count: dict[str, int] = {}
    for e in cov["situations"]:
        sit = e.get("situation")
        count[sit] = count.get(sit, 0) + 1
        if sit not in SITUATIONS:
            F.append(f"coverage: situation '{sit}' not in {SITUATIONS}")
        sc = e.get("scenarios") or []
        if not sc and not e.get("reason"):
            F.append(f"coverage: situation {sit} has neither scenarios nor a reason")
        for x in sc:
            if x not in scs:
                F.append(f"coverage: situation {sit} scenario {x} not a catalogue scenario")
    for sit in SITUATIONS:
        if count.get(sit, 0) != 1:
            F.append(f"coverage: situation {sit} listed {count.get(sit, 0)} times, once required")

    # 10 subrequirements
    unc = {}
    for e in cov.get("uncovered") or []:
        r = e.get("requirement")
        unc[r] = e
        if r not in allr:
            F.append(f"coverage: uncovered {r} not in syr/graph")
        elif r in satisfied:
            F.append(f"coverage: uncovered {r} is satisfied by a scenario")
        if not e.get("reason"):
            F.append(f"coverage: uncovered {r} without a reason")
    for r in sorted(subs - satisfied - set(unc)):
        F.append(f"coverage: subrequirement {r} neither satisfied nor uncovered")

    # 11 recovery
    rec = project / "arch/recovery/system.yaml"
    if rec.exists():
        data = yaml.safe_load(rec.read_text())
        ids = {c.get("id") for c in (data or {}).get("candidates") or [] if isinstance(c, dict) and c.get("for") == "eli"}
        for line in check_recovery.check(project, rec):
            head = line.split(":", 1)[0]
            if head in ids:
                F.append(f"recovery: {line}")
    return F


def selftest() -> int:
    with tempfile.TemporaryDirectory() as dd:
        p = Path(dd)
        for sub in ("syr/graph", "syr/context", "eli", "arch/model", "arch/recovery", "reference/existing-architecture"):
            (p / sub).mkdir(parents=True)
        (p / "syr/graph/a.yaml").write_text(yaml.safe_dump({"rows": [
            {"id": "AAAAAA", "sid": "S1", "text": "x", "subrequirements": [{"id": "BBBBBB", "text": "y"}]},
            {"id": "CCCCCC", "sid": "S2", "text": "z"}, {"id": "DDDDDD", "sid": "S3", "text": "w"}]}))
        (p / "syr/issues.md").write_text("| ISS-1 | x |\n")
        (p / "syr/context/product-tree.yaml").write_text(yaml.safe_dump({"items": [
            {"id": "ext_a", "kind": "external"}, {"id": "ext_b", "kind": "external"},
            {"id": "if_a", "kind": "interface"}, {"id": "el_a", "kind": "element"}]}))
        (p / "arch/model/system.yaml").write_text(yaml.safe_dump({"elements": [{"id": "mod_a"}]}))
        (p / "reference/existing-architecture/old.md").write_text("OLD-1 text\n")
        rc = {"candidates": [{
            "id": "RC-001", "kind": "operational-scenario", "for": "eli", "level": "system",
            "content": {"name": "n", "actor": "ext_a", "goal": "g", "trigger": "t", "outcome": "o"},
            "anchors": ["old.md#OLD-1"], "outcome": "taken", "requirements": ["AAAAAA"]}]}
        good = {
            "method": "m",
            "actors": [{"id": "ext_a", "summary_goals": ["OPS-01"]}],
            "use_contexts": [{"id": f"UC-0{i + 1}", "situation": s, "actors": ["ext_a"], "modes": ["m"]} for i, s in enumerate(SITUATIONS)],
            "scenarios": [
                {"id": "OPS-01", "name": "sum", "level": "summary", "actor": "ext_a",
                 "trigger": "t", "outcome": "o", "invokes": ["OPS-02", "OPS-03"]},
                {"id": "OPS-02", "name": "goal", "level": "user-goal", "actor": "ext_a",
                 "trigger": "t", "outcome": "o", "satisfies": ["AAAAAA", "BBBBBB"],
                 "steps": [{"by": "ext_a", "does": "d", "alt": [{"when": "w", "outcome": "o"}]},
                           {"by": "system", "does": "d"}, {"by": "if_a", "does": "d"}, {"by": "el_a", "does": "d"}]},
                {"id": "OPS-03", "name": "gap", "level": "subfunction", "actor": "ext_a",
                 "trigger": "t", "outcome": "o", "issue": "ISS-1"}],
            "coverage": {"situations": [{"situation": s, "scenarios": ["OPS-02"]} if s == "operation" else {"situation": s, "reason": "r"} for s in SITUATIONS],
                         "uncovered": [{"requirement": "CCCCCC", "group": "constraint", "reason": "r"}]}}
        # DDDDDD is a row: it must be covered or uncovered; put it in OPS-02
        good["scenarios"][1]["satisfies"].append("DDDDDD")
        sc = lambda g: g["scenarios"]
        seeds = {
            "schema: top key 'method' missing": lambda g: g.pop("method"),
            "schema: OPS-02 lacks 'trigger'": lambda g: sc(g)[1].pop("trigger"),
            "OPS-02: duplicate id": lambda g: sc(g).append(copy.deepcopy(sc(g)[1])),
            "actor is not an external item": lambda g: g["actors"].append({"id": "if_a"}),
            "level 'big'": lambda g: sc(g)[1].update(level="big"),
            "actor ext_b not an actor": lambda g: sc(g)[1].update(actor="ext_b"),
            "trigger empty": lambda g: sc(g)[1].update(trigger=""),
            "duplicate actor id": lambda g: g["actors"].append({"id": "ext_a"}),
            "summary scenario has steps": lambda g: sc(g)[0].update(steps=[{"by": "system", "does": "d"}]),
            "summary scenario has satisfies": lambda g: sc(g)[0].update(satisfies=["AAAAAA"]),
            "summary scenario invokes no scenario": lambda g: sc(g)[0].update(invokes=[]),
            "black box: step by mod_a": lambda g: sc(g)[1]["steps"].append({"by": "mod_a", "does": "d"}),
            "black box: alt by mod_a": lambda g: sc(g)[1]["steps"][0]["alt"][0].update(by="mod_a"),
            "invokes OPS-99": lambda g: sc(g)[0].update(invokes=["OPS-02", "OPS-99"]),
            "OPS-03: no trace": lambda g: sc(g)[2].pop("issue"),
            "satisfies ZZZZZZ not in syr/graph": lambda g: sc(g)[1]["satisfies"].append("ZZZZZZ"),
            "issue ISS-9 not in": lambda g: sc(g)[2].update(issue="ISS-9"),
            "OPS-01: summary trace empty": lambda g: sc(g)[0].update(invokes=["OPS-04"]) or sc(g).append(
                {"id": "OPS-04", "name": "n", "level": "summary", "actor": "ext_a", "trigger": "t", "outcome": "o", "invokes": ["OPS-04"]}),
            "situation bring-up listed 0 times": lambda g: g["coverage"]["situations"].pop(0),
            "situation test listed 2 times": lambda g: g["coverage"]["situations"].append({"situation": "test", "reason": "r"}),
            "situation monitoring has neither": lambda g: g["coverage"]["situations"][3].pop("reason"),
            "situation operation scenario OPS-99": lambda g: g["coverage"]["situations"][2].update(scenarios=["OPS-99"]),
            "subrequirement BBBBBB neither": lambda g: sc(g)[1].update(satisfies=["AAAAAA", "DDDDDD"]),
            "uncovered CCCCCC is satisfied": lambda g: sc(g)[1]["satisfies"].append("CCCCCC"),
            "uncovered ZZZZZZ not in syr/graph": lambda g: g["coverage"]["uncovered"].append({"requirement": "ZZZZZZ", "group": "structure", "reason": "r"}),
            "uncovered CCCCCC without a reason": lambda g: g["coverage"]["uncovered"][0].pop("reason"),
        }
        rseeds = {
            "recovery: RC-001: anchor file not found": lambda r: r["candidates"][0].update(anchors=["none.md#x"]),
            "recovery: RC-001: taken without the requirements or an issue": lambda r: r["candidates"][0].pop("requirements"),
        }
        f = p / "eli/opscon.yaml"
        rf = p / "arch/recovery/system.yaml"

        def run(g, r) -> list[str]:
            f.write_text(yaml.safe_dump(g, allow_unicode=True))
            rf.write_text(yaml.safe_dump(r, allow_unicode=True))
            return check(p)

        bad = run(good, rc)
        if bad:
            print("selftest: good input fails:", bad)
            return 1
        rf.unlink()
        f.write_text(yaml.safe_dump(good))
        if check(p):
            print("selftest: good input without a recovery file fails")
            return 1
        ok = True
        for name, seed in seeds.items():
            g = copy.deepcopy(good)
            seed(g)
            hit = any(name in x for x in run(g, rc))
            print(f"{'OK  ' if hit else 'MISS'} {name}")
            ok &= hit
        for name, seed in rseeds.items():
            r = copy.deepcopy(rc)
            seed(r)
            hit = any(name in x for x in run(good, r))
            print(f"{'OK  ' if hit else 'MISS'} {name}")
            ok &= hit
        # a failure of a candidate that is not for eli is not this sensor's
        r = copy.deepcopy(rc)
        r["candidates"].append({"id": "RC-002", "kind": "widget", "for": "level-1"})
        quiet = not any("RC-002" in x for x in run(good, r))
        print(f"{'OK  ' if quiet else 'MISS'} recovery: candidates not for eli left out")
        ok &= quiet
        return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 2:
        print(__doc__)
        return 1
    project = Path(argv[1])
    if not (project / "syr/graph").is_dir():
        print(f"error: {project} is not a project (no syr/graph)")
        return 1
    fails = check(project)
    for x in fails:
        print("FAIL", x)
    print("OK" if not fails else f"{len(fails)} failure(s)")
    return 0 if not fails else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
