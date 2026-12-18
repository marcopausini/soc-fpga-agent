# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Migrate a thread released before level 1 (spec process.md §8, second paragraph).

Reads the released files at the tag (`git -C <project> show <tag>:<path>`): arch/model/<thread>.yaml,
arch/scenarios/<thread>.yaml, arch/recovery/<thread>.yaml, arch/recovery/<thread>.<module>.yaml.

Usage:
  uv run migrate_thread.py <project> <thread> <tag>           # recovery lists, model items as candidates, thread file with its mapping
  uv run migrate_thread.py <project> <thread> <tag> --flows   # after the mapping is filled: mapped flows into arch/model/system.yaml
  uv run migrate_thread.py --selftest
Exit 0 OK, 1 error or refusal (nothing written).
"""
import copy
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel

ITEMS = [("elements", "element"), ("interfaces", "interface"), ("clocks", "clock-reset"),
         ("resets", "clock-reset"), ("decisions", "decision"), ("methods", "driver-method")]
FOR = {"skeleton": "level-1", "thread": None}  # thread: the thread's name


class Refuse(Exception):
    pass


def show(project: Path, tag: str, path: str) -> str | None:
    r = subprocess.run(["git", "-C", str(project), "show", f"{tag}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def at_tag(project: Path, tag: str, path: str, required: bool = False) -> dict | None:
    t = show(project, tag, path)
    if t is None:
        if required:
            raise Refuse(f"{path} not found at {tag}")
        return None
    return yaml.safe_load(t) or {}


def dump(p: Path, d) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(yaml.safe_dump(d, sort_keys=False, default_flow_style=False, allow_unicode=True))


def rc_numbers(files) -> list[int]:
    out = []
    for f in files:
        for c in (yaml.safe_load(f.read_text()) or {}).get("candidates") or []:
            out.append(int(str(c["id"]).split("-")[1]))
    return out


def elist(project: Path, tag: str, thread: str) -> list[str]:
    r = subprocess.run(["git", "-C", str(project), "ls-tree", "--name-only", tag, "arch/recovery/"], capture_output=True, text=True)
    pre = f"arch/recovery/{thread}."
    return sorted(x for x in r.stdout.split() if x.startswith(pre) and x.endswith(".yaml") and x != f"arch/recovery/{thread}.yaml")


def moved(c: dict, thread: str) -> dict:
    c = copy.deepcopy(c)
    sc = c.pop("scope", None)
    if sc not in FOR:
        raise Refuse(f"candidate {c.get('id')}: scope '{sc}' is neither skeleton nor thread")
    c["for"] = FOR[sc] or thread
    return c


def phase1(project: Path, thread: str, tag: str) -> list[str]:
    msgs: list[str] = []
    model = at_tag(project, tag, f"arch/model/{thread}.yaml", required=True)
    scen = at_tag(project, tag, f"arch/scenarios/{thread}.yaml") or {}
    rec = at_tag(project, tag, f"arch/recovery/{thread}.yaml") or {}
    tf = project / f"arch/threads/{thread}.yaml"
    if tf.exists():
        raise Refuse(f"{tf.relative_to(project)} exists")
    rdir = project / "arch/recovery"
    old_rec = [rdir / f"{thread}.yaml"] + [project / x for x in elist(project, tag, thread)]
    sys_f = rdir / "system.yaml"
    system = (yaml.safe_load(sys_f.read_text()) or {}) if sys_f.exists() else {}
    cands = list(system.get("candidates") or [])
    ids = {c["id"] for c in cands}
    # 1. the thread's own list
    for c in rec.get("candidates") or []:
        c = moved(c, thread)
        if c["id"] in ids:
            raise Refuse(f"{c['id']} already in arch/recovery/system.yaml")
        ids.add(c["id"])
        cands.append(c)
    # 2. the element lists
    outs: dict[Path, dict] = {}
    for path in elist(project, tag, thread):
        module = path[len(f"arch/recovery/{thread}."):-len(".yaml")]
        dst = rdir / f"{module}.yaml"
        if dst.exists() and dst not in old_rec:
            raise Refuse(f"{dst.relative_to(project)} exists")
        old = at_tag(project, tag, path, required=True)
        outs[dst] = {"element": module, "thread": thread, "candidates": [{**moved({**c, "scope": "thread"}, thread)} for c in old.get("candidates") or []]}
    # 3. the model items
    n = max(rc_numbers([f for f in rdir.glob("*.yaml") if f not in old_rec]) + [int(c["id"].split("-")[1]) for c in cands]
            + [int(c["id"].split("-")[1]) for o in outs.values() for c in o["candidates"]] + [0])
    alloc = model.get("allocations") or []
    counts: dict[str, int] = {}
    for key, kind in ITEMS:
        for it in model.get(key) or []:
            content = {k: v for k, v in it.items() if k != "basis"}
            if kind == "clock-reset":
                content.setdefault("name", it["id"])
            if kind == "driver-method":  # the recovery form of a method: module and name
                content.setdefault("module", it.get("element"))
                content.setdefault("name", it["id"].split(".", 1)[-1])
            if kind in ("element", "interface"):
                content["allocated"] = [a["requirement"] for a in alloc if it["id"] in (a.get("to") or [])]
            n += 1
            cands.append({"id": f"RC-{n:03d}", "kind": kind, "for": "level-1", "level": "system", "content": content,
                          "anchors": [f"arch/model/{thread}.yaml@{tag}#{it['id']}"]})
            counts[kind] = counts.get(kind, 0) + 1
    # 4. the thread file
    thr = {"thread": thread, "scope": (rec.get("thread") or {}).get("scope", ""), "scenarios": [],
           "mapping": [{"was": s["id"], "to": None} for s in scen.get("scenarios") or []]}
    # write
    system["candidates"] = cands
    dump(sys_f, system)
    for dst, o in outs.items():
        dump(dst, o)
    dump(tf, thr)
    for f in [project / f"arch/model/{thread}.yaml", project / f"arch/scenarios/{thread}.yaml"] + old_rec:
        if f.exists() and f not in outs:
            f.unlink()
    msgs.append(f"candidates moved: {len(rec.get('candidates') or [])} from {thread}.yaml, {sum(len(o['candidates']) for o in outs.values())} in {len(outs)} element list(s)")
    msgs.append("model items as candidates: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    msgs.append(f"mapping entries: {len(thr['mapping'])}")
    return msgs


def phase2(project: Path, thread: str, tag: str) -> list[str]:
    tf = project / f"arch/threads/{thread}.yaml"
    if not tf.exists():
        raise Refuse(f"{tf.relative_to(project)} missing: run without --flows first")
    th = yaml.safe_load(tf.read_text()) or {}
    mapping = th.get("mapping") or []
    open_ = [e.get("was") for e in mapping if not e.get("to") and not e.get("reason")]
    if open_:
        raise Refuse(f"mapping entries with neither to nor reason: {open_}")
    old = {s["id"]: s for s in (at_tag(project, tag, f"arch/scenarios/{thread}.yaml", required=True)).get("scenarios") or []}
    for e in mapping:
        if e.get("to") and e.get("was") not in old:
            raise Refuse(f"{e.get('was')}: not a scenario of arch/scenarios/{thread}.yaml at {tag}")
    mf = project / "arch/model/system.yaml"
    m = (yaml.safe_load(mf.read_text()) or {}) if mf.exists() else {}
    flows, subs = list(m.get("flows") or []), list(m.get("subfunctions") or [])
    have = {f.get("scenario") for f in flows}
    ops = [e["to"] for e in mapping if str(e.get("to", "")).startswith("OPS-")]
    clash = sorted({t for t in ops if t in have or ops.count(t) > 1})
    if clash:
        raise Refuse(f"flow already exists for {clash}")
    to = {e["was"]: e["to"] for e in mapping if e.get("to")}
    msgs: list[str] = []

    def rewrite(body: dict) -> None:
        for st in archmodel.iter_steps(body.get("steps")):
            if "invoke" in st:
                st["invoke"] = to.get(st["invoke"], st["invoke"])
        if body.get("invokes"):
            body["invokes"] = [to.get(x, x) for x in body["invokes"]]
        for x in [st["invoke"] for st in archmodel.iter_steps(body.get("steps")) if "invoke" in st] + list(body.get("invokes") or []):
            if x in old and x not in to:
                msgs.append(f"{x}: invoked, mapped to nothing (reason only)")

    sub_ids = {w.get("id") for w in subs}
    n_f = n_s = 0
    for e in mapping:
        if not e.get("to"):
            continue
        o = copy.deepcopy(old[e["was"]])
        if e["to"].startswith("OPS-"):
            f = {"scenario": e["to"], "anchors": list(o.get("anchors") or []) + [f"arch/scenarios/{thread}.yaml@{tag}#{e['was']}"]}
            for k in ("lifelines", "on_call_failure", "steps"):
                if k in o:
                    f[k] = o[k]
            rewrite(f)
            flows.append(f)
            n_f += 1
        elif e["to"] in sub_ids:
            msgs.append(f"{e['to']}: already in the model; {e['was']} not appended")
        else:
            w = {"id": e["to"], **{k: v for k, v in o.items() if k != "id"}}
            rewrite(w)
            subs.append(w)
            sub_ids.add(e["to"])
            n_s += 1
    th["scenarios"] = list(dict.fromkeys(ops))
    m["flows"], m["subfunctions"] = flows, subs
    dump(mf, m)
    dump(tf, th)
    msgs.append(f"flows appended: {n_f}; subfunctions appended: {n_s}; thread scenarios: {th['scenarios']}")
    return msgs


def selftest() -> int:
    ok = True

    def expect(name: str, hit: bool, more="") -> None:
        nonlocal ok
        print(f"{'OK  ' if hit else 'MISS'} {name}" + ("" if hit else f"  {more}"))
        ok &= bool(hit)

    def refused(fn, *a) -> str | None:
        try:
            fn(*a)
        except Refuse as e:
            return str(e)
        return None

    def put(p: Path, name: str, d) -> None:
        dump(p / name, d)

    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        git = ["git", "-C", td, "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
        subprocess.run(git + ["init", "-q"], check=True)
        put(p, "arch/model/t.yaml", {
            "elements": [{"id": "e1", "name": "E1", "parent": "PLPLPL", "kind": "pl-module", "origin": "developed", "function": "f", "basis": ["AAAAAA"]},
                         {"id": "e2", "name": "E2", "parent": "PSPSPS", "kind": "ps-component", "origin": "developed", "function": "f", "basis": ["AAAAAA"]}],
            "interfaces": [{"id": "i1", "ends": ["e2", "e1"], "items": ["control"], "methods": ["e1.m1"], "basis": ["BBBBBB"]}],
            "clocks": [{"id": "c1", "source": "e2", "consumers": ["e1"], "basis": ["AAAAAA"]}],
            "resets": [{"id": "r1", "source": "e2", "consumers": ["e1"], "basis": ["AAAAAA"]}],
            "decisions": [{"id": "SD-001", "question": "q", "options": ["a", "b"], "choice": "a", "rationale": "r", "anchors": ["x"], "status": "draft"}],
            "methods": [{"id": "e1.m1", "element": "e1", "purpose": "p", "basis": ["AAAAAA"]}],
            "allocations": [{"requirement": "AAAAAA", "to": ["e1"]}, {"requirement": "BBBBBB", "to": ["i1"]}, {"requirement": "CCCCCC", "issue": "ISS-1"}]})
        step = lambda **k: {"traces": ["AAAAAA"], **k}
        put(p, "arch/scenarios/t.yaml", {"scenarios": [
            {"id": "OS-1", "name": "n1", "anchors": ["old#a"], "lifelines": ["e2", "e1"], "on_call_failure": "X_ACCESS; stop",
             "steps": [step(**{"from": "e2", "invoke": "OS-3"})]},
            {"id": "OS-2", "name": "n2", "lifelines": ["e2"], "steps": [step(**{"from": "e2", "invoke": "OS-3"})]},
            {"id": "OS-3", "name": "shared", "trigger": "t", "outcome": "o", "lifelines": ["e2", "e1"], "steps": [step(**{"from": "e2", "to": "e1", "call": "e1.m1"})]},
            {"id": "OS-4", "name": "unmapped", "lifelines": ["e2"], "steps": []},
            {"id": "OS-5", "name": "shared too", "lifelines": ["e2"], "steps": []}]})
        put(p, "arch/recovery/t.yaml", {"thread": {"name": "t", "scope": "the scope", "requirements": ["AAAAAA"]}, "candidates": [
            {"id": "RC-001", "kind": "decision", "scope": "skeleton", "level": "system", "outcome": "taken", "content": {"question": "q"}},
            {"id": "RC-002", "kind": "driver-method", "scope": "thread", "level": "pl", "outcome": "excluded", "content": {"name": "m"}}]})
        put(p, "arch/recovery/t.e1.yaml", {"thread": {"name": "t", "scope": "the scope", "element": "e1"}, "candidates": [
            {"id": "RC-003", "kind": "decision", "level": "pl", "outcome": "taken", "content": {"question": "q2"}}]})
        put(p, "arch/recovery/system.yaml", {"candidates": [{"id": "RC-010", "kind": "operational-scenario", "for": "eli", "level": "system", "content": {"name": "n"}}]})
        subprocess.run(git + ["add", "-A"], check=True)
        subprocess.run(git + ["commit", "-q", "-m", "released"], check=True)
        subprocess.run(git + ["tag", "v1"], check=True)

        msgs = phase1(p, "t", "v1")
        sysy = yaml.safe_load((p / "arch/recovery/system.yaml").read_text())["candidates"]
        by = {c["id"]: c for c in sysy}
        kinds = {}
        for c in sysy:
            if c["id"] > "RC-010":
                kinds[c["kind"]] = kinds.get(c["kind"], 0) + 1
        expect("1 candidates of the thread list kept with ids, scope becomes for", by["RC-001"]["for"] == "level-1" and by["RC-002"]["for"] == "t" and "scope" not in by["RC-001"] and by["RC-010"]["for"] == "eli")
        e1 = yaml.safe_load((p / "arch/recovery/e1.yaml").read_text())
        expect("2 element list: element, thread, for on candidates", e1["element"] == "e1" and e1["thread"] == "t" and e1["candidates"][0]["for"] == "t" and e1["candidates"][0]["id"] == "RC-003" and "scope" not in e1["candidates"][0])
        expect("3 one candidate per model item, next free ids", [c["id"] for c in sysy if c["id"] > "RC-010"] == [f"RC-{i:03d}" for i in range(11, 18)], [c["id"] for c in sysy])
        expect("3 counts per kind", kinds == {"element": 2, "interface": 1, "clock-reset": 2, "decision": 1, "driver-method": 1}, kinds)
        el = by["RC-011"]
        expect("3 element candidate: level-1, system, content without basis with allocated, anchor at tag, no outcome",
               el["for"] == "level-1" and el["level"] == "system" and "basis" not in el["content"] and el["content"]["allocated"] == ["AAAAAA"]
               and el["anchors"] == ["arch/model/t.yaml@v1#e1"] and "outcome" not in el, el)
        expect("3 interface allocated; method keeps element", by["RC-013"]["content"]["allocated"] == ["BBBBBB"] and by["RC-017"]["content"]["element"] == "e1")
        th = yaml.safe_load((p / "arch/threads/t.yaml").read_text())
        expect("4 thread file: scope, no scenarios, mapping per old scenario", th["scope"] == "the scope" and th["scenarios"] == [] and [e["was"] for e in th["mapping"]] == [f"OS-{i}" for i in range(1, 6)] and all(e["to"] is None for e in th["mapping"]))
        expect("5 old files deleted from the working tree", not any((p / x).exists() for x in ("arch/model/t.yaml", "arch/scenarios/t.yaml", "arch/recovery/t.yaml", "arch/recovery/t.e1.yaml")))
        expect("5 counts printed", any("element 2" in m for m in msgs), msgs)
        expect("refusal: thread file exists", refused(phase1, p, "t", "v1") is not None)

        r = refused(phase2, p, "t", "v1")
        expect("refusal --flows: an entry with neither to nor reason", r is not None and "neither" in r and not (p / "arch/model/system.yaml").exists(), r)
        th["mapping"] = [{"was": "OS-1", "to": "OPS-01"}, {"was": "OS-2", "to": "OPS-02"}, {"was": "OS-3", "to": "WSF-01"},
                         {"was": "OS-4", "to": None, "reason": "outside the catalogue"}, {"was": "OS-5", "to": "WSF-01"}]
        put(p, "arch/threads/t.yaml", th)
        msgs = phase2(p, "t", "v1")
        m = yaml.safe_load((p / "arch/model/system.yaml").read_text())
        f = {x["scenario"]: x for x in m["flows"]}
        expect("flows: OPS targets with old anchors plus the tag anchor", sorted(f) == ["OPS-01", "OPS-02"] and f["OPS-01"]["anchors"] == ["old#a", "arch/scenarios/t.yaml@v1#OS-1"] and f["OPS-02"]["anchors"] == ["arch/scenarios/t.yaml@v1#OS-2"], f)
        expect("flows: invoke rewritten through the mapping", f["OPS-01"]["steps"][0]["invoke"] == "WSF-01" and f["OPS-01"]["on_call_failure"] == "X_ACCESS; stop")
        expect("subfunction appended once under its id", [w["id"] for w in m["subfunctions"]] == ["WSF-01"] and m["subfunctions"][0]["name"] == "shared")
        expect("second flow on the same WSF reported", any("OS-5 not appended" in x for x in msgs), msgs)
        th = yaml.safe_load((p / "arch/threads/t.yaml").read_text())
        expect("thread scenarios set to the OPS targets", th["scenarios"] == ["OPS-01", "OPS-02"])
        before = (p / "arch/model/system.yaml").read_text()
        r = refused(phase2, p, "t", "v1")
        expect("refusal --flows: target flow exists, nothing written", r is not None and "already exists" in r and (p / "arch/model/system.yaml").read_text() == before, r)
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) not in (4, 5) or (len(argv) == 5 and argv[4] != "--flows"):
        print(__doc__)
        return 1
    try:
        msgs = (phase2 if len(argv) == 5 else phase1)(Path(argv[1]), argv[2], argv[3])
    except Refuse as e:
        print(f"refused: {e}")
        return 1
    for m in msgs:
        print(m)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
