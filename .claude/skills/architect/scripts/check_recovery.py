# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check a recovery list of architecture definition (spec process.md §3, §6 4b, §7).

Top level: `candidates`. An element list (arch/recovery/<module>.yaml) also has `element` and
`thread`; its candidates may cite the element requirements of the Requirements table of
arch/modules/<element>/spec.md. Ids are unique over every file of arch/recovery/.
Anchors: `<path>#<text>` under reference/existing-architecture, or `<file>@<tag>#<id>`
(resolves when `git -C <project> show <tag>:<file>` succeeds and contains the id).

Usage:
  uv run check_recovery.py <project> <recovery.yaml>   # exit 0 OK, 2 failures, 1 error
  uv run check_recovery.py --selftest                   # each rule fails on a seeded bad input
"""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

KINDS = {
    "operational-scenario": {"name", "actor", "goal", "trigger", "outcome"},
    "decision": {"question", "options", "choice", "rationale"},
    "element": {"name", "parent", "origin", "function"},
    "interface": {"ends", "items"},
    "clock-reset": {"name", "source", "consumers"},
    "driver-method": {"module", "name", "purpose", "parameters", "precondition", "completion"},
    "flow": {"name", "trigger", "steps"},
    "device-fact": {"item", "fact"},  # for: <part type>; item: the list of the device model it enters
}
OUTCOMES = {"taken", "excluded", "contradicted"}


def need(kind: str, content: dict) -> set[str]:
    """Fields a content needs; a vendor-driver method cites its vendor instead of parameters, precondition, completion."""
    if kind == "driver-method" and "vendor" in content:
        return {"module", "name", "purpose", "vendor"}
    return KINDS[kind]
FORS = {"eli", "level-1"}
LEVELS = {"system", "pl", "ps"}
OLD = "reference/existing-architecture"


def requirement_ids(project: Path) -> set[str]:
    ids: set[str] = set()
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        ids |= set(re.findall(r"^\s*-?\s*id:\s*['\"]?([A-Z0-9]{6})['\"]?\s*$", f.read_text(), re.M))
    return ids


def has_bool(v) -> bool:
    if isinstance(v, bool):
        return True
    if isinstance(v, dict):
        return any(has_bool(x) for x in v.values())
    if isinstance(v, list):
        return any(has_bool(x) for x in v)
    return False


def file_status(text: str) -> str:
    m = re.search(r"^status:\s*([a-z_]+)", "\n".join(text.splitlines()[:20]), re.M)
    return m.group(1) if m else ""


def check(project: Path, recovery: Path) -> list[str]:
    fails: list[str] = []
    data = yaml.safe_load(recovery.read_text())
    if not isinstance(data, dict) or "candidates" not in data:
        return ["schema: top level needs 'candidates'"]
    reqs = requirement_ids(project)
    element = data.get("element")
    if element:  # element list (spec §6, 4b): element requirements count too
        if not data.get("thread"):
            fails.append("schema: an element list needs 'thread'")
        spec = project / f"arch/modules/{element}/spec.md"  # keys of its Requirements table
        if spec.exists():
            sec = spec.read_text().split("## Requirements", 1)[-1].split("\n## ", 1)[0]
            reqs |= set(re.findall(r"^\|\s*([A-Z]+-R\d+)\s*\|", sec, re.M))
    issues_text = (project / "syr/issues.md").read_text() if (project / "syr/issues.md").exists() else ""
    others: dict[str, str] = {}  # id -> other file of arch/recovery/ that holds it
    for f in sorted((project / "arch/recovery").glob("*.yaml")):
        if f.resolve() == recovery.resolve():
            continue
        d = yaml.safe_load(f.read_text()) or {}
        for c in (d.get("candidates") or []) if isinstance(d, dict) else []:
            if isinstance(c, dict) and c.get("id"):
                others.setdefault(c["id"], f.name)
    seen: set[str] = set()
    cache: dict[str, str] = {}
    for c in data["candidates"] or []:
        cid = c.get("id", "?")
        if cid in seen:
            fails.append(f"{cid}: duplicate id")
        if cid in others:
            fails.append(f"{cid}: duplicate id, also in arch/recovery/{others[cid]}")
        seen.add(cid)
        kind = c.get("kind")
        if kind not in KINDS:
            fails.append(f"{cid}: kind '{kind}' not in {sorted(KINDS)}")
        elif not isinstance(c.get("content"), dict) or need(kind, c["content"]) - set(c["content"]):
            missing = need(kind, c["content"]) - set(c["content"]) if isinstance(c.get("content"), dict) else KINDS[kind]
            fails.append(f"{cid}: content of a {kind} lacks {sorted(missing)}")
        fo = c.get("for")
        if kind == "device-fact":
            if not (isinstance(fo, str) and fo and (project / f"arch/model/parts/{fo}.yaml").is_file()):
                fails.append(f"{cid}: for '{fo}' of a device fact not a part type of arch/model/parts/")
            if c.get("level") != "system":
                fails.append(f"{cid}: a device fact is of level system (spec §3 rule 5)")
        elif fo not in FORS and not (isinstance(fo, str) and fo and (project / f"arch/threads/{fo}.yaml").is_file()):
            fails.append(f"{cid}: for '{fo}' not eli, level-1 or a thread of arch/threads/")
        if kind == "decision" and isinstance(c.get("content"), dict):
            n = len(c["content"].get("options") or [])
            if n < 2:
                fails.append(f"{cid}: decision with fewer than 2 options")
        if isinstance(c.get("content"), dict) and has_bool(c["content"]):
            fails.append(f"{cid}: content holds a boolean (unquoted yes/no?)")
        if c.get("level") not in LEVELS:
            fails.append(f"{cid}: level '{c.get('level')}' not in {sorted(LEVELS)}")
        out = c.get("outcome")
        if out not in OUTCOMES:
            fails.append(f"{cid}: outcome '{out}' not in {sorted(OUTCOMES)}")
        if out == "taken":
            rs = c.get("requirements") or []
            iss = c.get("issue") or ""
            if kind == "operational-scenario" and not rs:  # a gap scenario names its issue
                if not re.fullmatch(r"ISS-\d+", iss) or not re.search(rf"\b{iss}\b", issues_text):
                    fails.append(f"{cid}: taken without the requirements or an issue of syr/issues.md that need it")
            elif not rs:
                fails.append(f"{cid}: taken without the requirements that need it")
            for r in rs:
                if r not in reqs:
                    fails.append(f"{cid}: requirement {r} not in syr/graph")
        if out == "excluded" and not c.get("reason"):
            fails.append(f"{cid}: excluded without a reason")
        if out == "contradicted":
            iss = c.get("issue") or ""
            if not re.fullmatch(r"ISS-\d+", iss) or not re.search(rf"\b{iss}\b", issues_text):
                fails.append(f"{cid}: contradicted without an issue of syr/issues.md ({iss or 'none'})")
        anchors = c.get("anchors") or []
        if not anchors:
            fails.append(f"{cid}: no anchor")
        for a in anchors:
            m = re.fullmatch(r"([^#@]+)@([^#]+)#(.+)", a)
            if m:  # <file>@<tag>#<id>
                file, tag, ident = m.groups()
                r = subprocess.run(["git", "-C", str(project), "show", f"{tag}:{file}"],
                                   capture_output=True, text=True, errors="replace")
                if r.returncode != 0:
                    fails.append(f"{cid}: anchor not found at tag: {file}@{tag}")
                elif ident not in r.stdout:
                    fails.append(f"{cid}: anchor id not found in {file}@{tag}: '{ident}'")
                continue
            path, _, frag = a.partition("#")
            f = project / OLD / path
            if not f.is_file():
                fails.append(f"{cid}: anchor file not found: {path}")
                continue
            text = cache.setdefault(path, f.read_text(errors="replace"))
            if frag and frag not in text:
                fails.append(f"{cid}: anchor text not found in {path}: '{frag}'")
            st = file_status(text)
            if st in {"withdrawn", "deprecated"} and out != "excluded":
                fails.append(f"{cid}: candidate from a {st} file: {path}")
    return fails


def selftest() -> int:
    import copy

    def git(p: Path, *args: str) -> None:
        subprocess.run(["git", "-C", str(p), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       check=True, capture_output=True)

    with tempfile.TemporaryDirectory() as d:
        p = Path(d)
        (p / "syr/graph").mkdir(parents=True)
        (p / "syr/graph/a.yaml").write_text("rows:\n- id: AAAAAA\n  subrequirements:\n  - id: BBBBBB\n")
        (p / "syr/issues.md").write_text("| ISS-1 | x |\n")
        (p / OLD / "adr").mkdir(parents=True)
        (p / OLD / "adr/ok.md").write_text("---\nstatus: accepted\n---\n# OK\nINV-01 text\n")
        (p / OLD / "adr/old.md").write_text("---\nstatus: withdrawn\n---\n# Old\n")
        (p / "arch/threads").mkdir(parents=True)
        (p / "arch/threads/thr_a.yaml").write_text("name: thr_a\n")
        (p / "arch/model/parts").mkdir(parents=True)
        (p / "arch/model/parts/wid.yaml").write_text("part_type: wid\n")
        (p / "arch/modules/mod").mkdir(parents=True)
        (p / "arch/modules/mod/spec.md").write_text("## Requirements\n\n| Key | Statement | Kind | Verification | Basis |\n|---|---|---|---|---|\n| M-R1 | x | allocated | test | AAAAAA |\n\n## Verification\n")
        (p / "arch/recovery").mkdir(parents=True)
        (p / "arch/recovery/other.yaml").write_text(yaml.safe_dump({"candidates": [{"id": "RC-900"}]}))
        (p / "old.md").write_text("# Old\nSD-01 text\n")
        git(p, "init", "-q")
        git(p, "add", "old.md")
        git(p, "commit", "-q", "-m", "x")
        git(p, "tag", "v1")
        good = {"element": "mod", "thread": "thr_a",
                "candidates": [
                    {"id": "RC-001", "kind": "decision", "for": "thr_a", "level": "system",
                     "content": {"question": "q", "options": ["a", "b"], "choice": "a", "rationale": "r"},
                     "anchors": ["adr/ok.md#INV-01", "old.md@v1#SD-01"], "outcome": "taken",
                     "requirements": ["BBBBBB", "M-R1"]},
                    {"id": "RC-002", "kind": "operational-scenario", "for": "eli", "level": "system",
                     "content": {"name": "n", "actor": "ext_a", "goal": "g", "trigger": "t", "outcome": "o"},
                     "anchors": ["adr/ok.md#INV-01"], "outcome": "taken", "issue": "ISS-1"},
                    {"id": "RC-003", "kind": "device-fact", "for": "wid", "level": "system", "content": {"item": "ports", "fact": "ref in 10 to 100 MHz"},
                     "anchors": ["adr/ok.md#INV-01"], "outcome": "contradicted", "issue": "ISS-1"}]}
        seeds = {
            "duplicate id, also in": lambda c: c[0].update(id="RC-900"),
            "duplicate id": lambda c: c.append(dict(c[0])),
            "kind": lambda c: c[0].update(kind="widget"),
            "lacks": lambda c: c[0]["content"].pop("rationale"),
            "content of a operational-scenario lacks": lambda c: c[1]["content"].pop("goal"),
            "fewer than 2 options": lambda c: c[0]["content"].update(options=["a"]),
            "for 'all'": lambda c: c[0].update({"for": "all"}),
            "for 'None'": lambda c: c[0].pop("for"),
            "level": lambda c: c[0].pop("level"),
            "boolean": lambda c: c[0]["content"].update(options=["a", True]),
            "outcome": lambda c: c[0].update(outcome="maybe"),
            "taken without the requirements that": lambda c: c[0].pop("requirements"),
            "taken without the requirements or an issue": lambda c: c[1].pop("issue"),
            "not in syr/graph": lambda c: c[0].update(requirements=["ZZZZZZ"]),
            "excluded without": lambda c: c[0].update(outcome="excluded"),
            "contradicted without": lambda c: c[0].update(outcome="contradicted", issue="ISS-9"),
            "no anchor": lambda c: c[0].update(anchors=[]),
            "anchor file not found": lambda c: c[0].update(anchors=["adr/none.md#x"]),
            "anchor text not found": lambda c: c[0].update(anchors=["adr/ok.md#INV-99"]),
            "withdrawn file": lambda c: c[0].update(anchors=["adr/old.md#Old"]),
            "anchor not found at tag": lambda c: c[0].update(anchors=["old.md@v9#SD-01"]),
            "anchor id not found in": lambda c: c[0].update(anchors=["old.md@v1#SD-99"]),
            "requirement M-R9 not in": lambda c: c[0].update(requirements=["M-R9"]),
            "of a device fact not a part type": lambda c: c[2].update({"for": "level-1"}),
            "a device fact is of level system": lambda c: c[2].update(level="pl"),
            "content of a device-fact lacks": lambda c: c[2]["content"].pop("fact"),
        }
        f = p / "arch/recovery/mod.yaml"
        f.write_text(yaml.safe_dump(good, allow_unicode=True))
        bad = check(p, f)
        if bad:
            print("selftest: good input fails:", bad)
            return 1
        ok = True
        top = {
            "schema: top level": lambda g: g.pop("candidates"),
            "schema: an element list needs 'thread'": lambda g: g.pop("thread"),
        }
        for name, seed in top.items():
            g = copy.deepcopy(good)
            seed(g)
            f.write_text(yaml.safe_dump(g, allow_unicode=True))
            hit = any(name in r for r in check(p, f))
            print(f"{'OK  ' if hit else 'MISS'} {name}")
            ok &= hit
        for name, seed in seeds.items():
            g = copy.deepcopy(good)
            seed(g["candidates"])
            f.write_text(yaml.safe_dump(g, allow_unicode=True))
            res = check(p, f)
            hit = any(name in r for r in res)
            print(f"{'OK  ' if hit else 'MISS'} {name}")
            ok &= hit
        return 0 if ok else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 3:
        print(__doc__)
        return 1
    project, recovery = Path(argv[1]), Path(argv[2])
    if not recovery.is_absolute():
        recovery = project / recovery
    fails = check(project, recovery)
    data = yaml.safe_load(recovery.read_text())
    if not isinstance(data, dict):
        data = {}
    counts: dict[tuple[str, str], int] = {}
    for c in data.get("candidates") or []:
        k = (c.get("kind", "?"), c.get("outcome", "?"))
        counts[k] = counts.get(k, 0) + 1
    for (k, o), n in sorted(counts.items()):
        print(f"count {k:14} {o:12} {n}")
    for x in fails:
        print("FAIL", x)
    print("OK" if not fails else f"{len(fails)} failure(s)")
    return 0 if not fails else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
