# /// script
# requires-python = ">=3.10"
# dependencies = ["pyyaml"]
# ///
"""Check the device model of one off-the-shelf part type (spec process.md §3, §7 "Device model"; AD-17, AD-18).

File: arch/model/parts/<part type>.yaml. Citations (`cite`, a string or a list), resolved in the project:
  <file>.pdf p.<page> (b:<id>)   sources/<file>.pdf, and the block marker in derived/<stem>/<stem>.md (pdf-sources)
  <file>.pdf p.<page>            a PDF without a derived copy, with a `quote` in the item
  <path>.html §<section>         the section text in sources/<path>.html
  <path>#<symbol>                the symbol in sources/<path> (vendor driver code; C++ qualified names allowed)
`uses`: requirement ids of syr/graph, OPS- ids of eli/opscon.yaml, WSF- ids of level 1, `clock-view`, ISS-n.
A value not stated: `tbd: ISS-n`; a method the vendor driver lacks: `gap: ISS-n`.

Usage:
  uv run check_device.py <project> <part type>   # exit 0 OK, 2 failures, 1 error; counts per item kind
  uv run check_device.py --selftest
"""
import copy
import html
import re
import sys
import tempfile
from pathlib import Path

import yaml

import archmodel

LISTS = ("blocks", "ports", "interfaces", "internals", "states", "monitors", "profile", "characteristics", "methods")
PORT_KINDS = {"clock-in", "clock-out", "sync-in", "sync-out", "data", "control"}
PDF = re.compile(r"(?P<file>[\w.\-/]+\.pdf) p\.(?P<page>\d+)(?: \(b:(?P<b>\w+)\))?")
HTML = re.compile(r"(?P<file>[\w.\-/]+\.html) §(?P<sec>.+)")
CODE = re.compile(r"(?P<path>[^#\s]+)#(?P<sym>[\w:~]+)")


def graph_ids(project: Path) -> set[str]:
    ids: set[str] = set()
    for f in sorted((project / "syr/graph").glob("*.yaml")):
        ids |= set(re.findall(r"^\s*-?\s*id:\s*['\"]?([A-Z0-9]{6})['\"]?\s*$", f.read_text(), re.M))
    return ids


def cite_fault(project: Path, c: str, item: dict, cache: dict) -> str | None:
    """None if the citation resolves, else the reason."""
    src = project / "sources"
    m = PDF.fullmatch(c)
    if m:
        if not (src / m["file"]).is_file():
            return f"{m['file']} not in sources/"
        stem = Path(m["file"]).name[:-4]
        md = project / f"derived/{stem}/{stem}.md"
        if not m["b"]:
            return None if not md.exists() and item.get("quote") else "a PDF with a derived copy is cited with its block (b:<id>); without one, with a quote"
        if not md.exists():
            return f"derived/{stem}/{stem}.md missing"
        text = cache.setdefault(md, md.read_text(errors="replace"))
        pg = int(m["page"])
        for a, b in re.findall(rf"<!-- b:{m['b']} p:(\d+)(?:-(\d+))? -->", text):
            if int(a) <= pg <= int(b or a):
                return None
        return f"block b:{m['b']} on page {pg} not in derived/{stem}/{stem}.md"
    m = HTML.fullmatch(c)
    if m:
        f = src / m["file"]
        if not f.is_file():
            return f"{m['file']} not in sources/"
        text = cache.setdefault(f, re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", f.read_text(errors="replace")))))
        return None if " ".join(m["sec"].split()) in text else f"section '{m['sec']}' not in sources/{m['file']}"
    m = CODE.fullmatch(c)
    if m:
        f = src / m["path"]
        if not f.is_file():
            return f"{m['path']} not in sources/"
        text = cache.setdefault(f, f.read_text(errors="replace"))
        return None if re.search(rf"(?<!\w){re.escape(m['sym'])}(?!\w)", text) else f"symbol {m['sym']} not in sources/{m['path']}"
    return "not a citation form of a pdf, html or code source"


def check(project: Path, pt: str) -> tuple[list[str], dict]:
    f = project / f"arch/model/parts/{pt}.yaml"
    d = yaml.safe_load(f.read_text()) if f.exists() else None
    if not isinstance(d, dict):
        return [f"schema: arch/model/parts/{pt}.yaml missing or not a mapping"], {}
    F: list[str] = []
    if d.get("part_type") != pt:
        F.append(f"schema: part_type '{d.get('part_type')}' is not {pt}")
    for k in sorted(set(d) - set(LISTS) - {"part_type"}):
        F.append(f"schema: key {k} not in {list(LISTS)}")
    reqs = graph_ids(project)
    iss_f = project / "syr/issues.md"
    issues = set(re.findall(r"\bISS-\d+\b", iss_f.read_text())) if iss_f.exists() else set()
    ops = {s.get("id") for s in archmodel.load_catalogue(project).get("scenarios") or []}
    wsf = {w.get("id") for w in archmodel.load_model(project).get("subfunctions") or []}
    ids = {k: {x.get("id") for x in d.get(k) or [] if isinstance(x, dict)} for k in LISTS}
    nodes = ids["ports"] | ids["internals"]
    cache: dict = {}

    def tbds(o, x) -> None:  # every `tbd` names an issue of the list
        if isinstance(x, dict):
            if "tbd" in x and x["tbd"] not in issues:
                F.append(f"{o}: tbd {x['tbd']} not an issue of syr/issues.md")
            for v in x.values():
                tbds(o, v)
        elif isinstance(x, list):
            for v in x:
                tbds(o, v)

    def rng(v) -> bool:
        return isinstance(v, dict) and ("tbd" in v or "set" in v or ("unit" in v and ("min" in v or "max" in v)))

    every: list[str] = []
    for k in LISTS:
        for x in d.get(k) or []:
            if not isinstance(x, dict) or not x.get("id"):
                F.append(f"schema: an item of {k} without id")
                continue
            o = f"{k} {x['id']}"
            every.append(x["id"])
            cites = x.get("cite")
            if not cites:
                F.append(f"{o}: no citation")
            for c in [cites] if isinstance(cites, str) else cites or []:
                why = cite_fault(project, str(c), x, cache)
                if why:
                    F.append(f"{o}: citation '{c}' does not resolve: {why}")
            if not x.get("uses"):
                F.append(f"{o}: traces to no requirement, flow, clock-view or issue (uses)")
            for u in x.get("uses") or []:
                u = str(u)
                ok = (u in reqs or u in ops or u in wsf or u in issues or u == "clock-view")
                if not ok:
                    F.append(f"{o}: use {u} not a requirement, scenario, subfunction, clock-view or issue")
            tbds(o, x)
            if k == "blocks" and not (project / f"arch/model/parts/{x.get('part_type')}.yaml").exists():
                F.append(f"{o}: part type {x.get('part_type')} has no device model")
            if k == "ports":
                if x.get("kind") not in PORT_KINDS:
                    F.append(f"{o}: kind '{x.get('kind')}' not in {sorted(PORT_KINDS)}")
                if x.get("kind") in ("clock-in", "clock-out", "sync-in", "sync-out") and not rng(x.get("range")):
                    F.append(f"{o}: clock or sync without its frequency or allowed range (range; a fixed one min = max)")
                if x.get("lock") is not None and x["lock"] not in ids["states"] | ids["monitors"]:
                    F.append(f"{o}: lock {x['lock']} not a state or monitoring point of {pt}")
            for n in (x.get("from") or []) + (x.get("inputs") or []) if k in ("ports", "internals") else []:
                if n not in nodes:
                    F.append(f"{o}: {n} not a port or internal of {pt}")
            if k == "interfaces" and x.get("to") not in ("ps", "pl"):
                F.append(f"{o}: to '{x.get('to')}' not ps or pl")
            if k == "states":
                if not x.get("entry"):
                    F.append(f"{o}: no entry condition")
                for t in x.get("transitions") or []:
                    if t.get("to") not in ids["states"]:
                        F.append(f"{o}: transition to {t.get('to')}, not a state of {pt}")
            if k == "profile" and not rng(x.get("range")):
                F.append(f"{o}: profile parameter without its allowed range")
            if k == "characteristics" and "tbd" not in x:
                per = x.get("per") or []
                if not per:
                    F.append(f"{o}: no value or range per configuration, nor a tbd")
                for c in per:
                    if not c.get("configuration") or ("value" not in c and "range" not in c):
                        F.append(f"{o}: a configuration without its name and value or range")
            if k == "methods":
                if "gap" in x:
                    if x["gap"] not in issues:
                        F.append(f"{o}: driver gap without an issue of syr/issues.md")
                else:
                    for fld in ("purpose", "parameters", "precondition", "completion", "idempotent", "errors", "vendor"):
                        if fld not in x:
                            F.append(f"{o}: no {fld} (or a driver gap)")
                    for prm in x.get("parameters") or []:
                        if not prm.get("name") or "range" not in prm:
                            F.append(f"{o}: parameter {prm.get('name')} without its range")
    for i in sorted({i for i in every if every.count(i) > 1}):
        F.append(f"{i}: id defined twice in {pt}")
    counts = {k: len(d.get(k) or []) for k in LISTS}
    counts["tbd"] = yaml.safe_dump(d).count("tbd: ISS-")
    counts["gap"] = sum(1 for x in d.get("methods") or [] if isinstance(x, dict) and "gap" in x)
    return F, counts


def selftest() -> int:
    with tempfile.TemporaryDirectory() as td:
        p = Path(td)
        docs = archmodel.fixture()
        archmodel.write_fixture(p, docs)
        (p / "sources/drv").mkdir(parents=True)
        (p / "sources/wid.pdf").write_bytes(b"%PDF")
        (p / "sources/old.pdf").write_bytes(b"%PDF")
        (p / "sources/doc").mkdir()
        (p / "sources/doc/note.html").write_text("<h2>Start&#160;up &amp; run</h2>")
        (p / "sources/drv/wid.c").write_text("int Wid_Init(void) { return 0; }\nint Wid::Stop(void) { return 0; }\n")
        (p / "derived/wid").mkdir(parents=True)
        (p / "derived/wid/wid.md").write_text("<!-- b:0001 p:3 -->\nPorts\n<!-- b:0002 p:4-5 -->\nStates\n")
        C = "wid.pdf p.3 (b:0001)"
        good = {
            "part_type": "wid",
            "blocks": [{"id": "core", "part_type": "xchip", "cite": C, "uses": ["AAAAAA"]}],
            "ports": [
                {"id": "ref_in", "kind": "clock-in", "range": {"min": 10, "max": 100, "unit": "MHz"}, "cite": C, "uses": ["clock-view"]},
                {"id": "out", "kind": "clock-out", "range": {"min": 1, "max": 2, "unit": "GHz"}, "from": ["pll"], "lock": "locked", "cite": C, "uses": ["AAAAAA"]},
                {"id": "sync", "kind": "sync-out", "range": {"min": 1, "max": 1, "unit": "Hz"}, "from": ["ref_in"], "cite": C, "uses": ["OPS-01"]}],
            "interfaces": [{"id": "spi", "to": "ps", "ports": [], "cite": "doc/note.html §Start up & run", "uses": ["WSF-01"]}],
            "internals": [{"id": "pll", "kind": "pll", "inputs": ["ref_in"], "cite": C, "uses": ["clock-view"]}],
            "states": [{"id": "reset", "entry": "power on", "transitions": [{"to": "locked", "when": "lock"}], "cite": "wid.pdf p.4 (b:0002)", "uses": ["AAAAAA"]},
                       {"id": "locked", "entry": "lock detect", "cite": "wid.pdf p.5 (b:0002)", "uses": ["AAAAAA"]}],
            "monitors": [{"id": "ld", "reads": "pin", "meaning": "locked", "cite": C, "uses": ["ISS-1"]}],
            "profile": [{"id": "div", "range": {"set": [1, 2, 4]}, "cite": "old.pdf p.9", "quote": "divider 1, 2 or 4", "uses": ["AAAAAA"]}],
            "characteristics": [{"id": "lat", "per": [{"configuration": "c1", "value": 3, "unit": "ns"}], "cite": C, "uses": ["AAAAAA"]},
                                {"id": "jit", "tbd": "ISS-1", "cite": C, "uses": ["AAAAAA"]}],
            "methods": [{"id": "init", "purpose": "start", "parameters": [{"name": "div", "range": {"set": [1, 2]}}], "precondition": "reset",
                         "completion": "returns 0", "idempotent": "no", "errors": ["nonzero"], "vendor": "Wid_Init", "cite": "drv/wid.c#Wid_Init", "uses": ["AAAAAA"]},
                        {"id": "trim", "purpose": "trim", "gap": "ISS-1", "cite": C, "uses": ["AAAAAA"]}],
        }
        f = p / "arch/model/parts/wid.yaml"

        def run(g):
            f.write_text(yaml.safe_dump(g, sort_keys=False))
            return check(p, "wid")[0]

        bad = run(good)
        if bad:
            print("selftest: good input fails:", bad)
            return 1
        X = lambda k, i: lambda g: g[k][i]
        seeds = {
            "is not wid": lambda g: g.update(part_type="other"),
            "key extra": lambda g: g.update(extra=[]),
            "without id": lambda g: g["ports"].append({"kind": "data"}),
            "id defined twice": lambda g: g["monitors"].append({**g["monitors"][0]}),
            "no citation": lambda g: g["ports"][0].pop("cite"),
            "not in sources/": lambda g: g["ports"][0].update(cite="none.pdf p.3 (b:0001)"),
            "block b:0001 on page 4": lambda g: g["ports"][0].update(cite="wid.pdf p.4 (b:0001)"),
            "with its block": lambda g: g["ports"][0].update(cite="wid.pdf p.3", quote="q"),
            "without one, with a quote": lambda g: g["profile"][0].pop("quote"),
            "symbol Wid_Stop": lambda g: g["methods"][0].update(cite="drv/wid.c#Wid_Stop"),
            "section 'Shut down' not in": lambda g: g["interfaces"][0].update(cite="doc/note.html §Shut down"),
            "sync without its frequency": lambda g: g["ports"][2].pop("range"),
            "no idempotent": lambda g: g["methods"][0].pop("idempotent"),
            "no parameters": lambda g: g["methods"][0].pop("parameters"),
            "not a citation form": lambda g: g["ports"][0].update(cite="the data sheet"),
            "traces to no requirement": lambda g: g["ports"][0].pop("uses"),
            "use ZZZZZZ": lambda g: g["ports"][0].update(uses=["ZZZZZZ"]),
            "tbd ISS-9": lambda g: g["characteristics"][1].update(tbd="ISS-9"),
            "has no device model": lambda g: g["blocks"][0].update(part_type="none"),
            "kind 'wire'": lambda g: g["ports"][2].update(kind="wire"),
            "clock or sync without its frequency": lambda g: g["ports"][0].pop("range"),
            "lock ghost": lambda g: g["ports"][1].update(lock="ghost"),
            "nope not a port or internal": lambda g: g["internals"][0].update(inputs=["nope"]),
            "to 'board'": lambda g: g["interfaces"][0].update(to="board"),
            "no entry condition": lambda g: g["states"][1].pop("entry"),
            "transition to off": lambda g: g["states"][0]["transitions"][0].update(to="off"),
            "without its allowed range": lambda g: g["profile"][0].pop("range"),
            "no value or range per configuration": lambda g: g["characteristics"][0].pop("per"),
            "a configuration without": lambda g: g["characteristics"][0]["per"][0].pop("value"),
            "driver gap without an issue": lambda g: g["methods"][1].update(gap="ISS-9"),
            "no errors (or a driver gap)": lambda g: g["methods"][0].pop("errors"),
            "parameter div without its range": lambda g: g["methods"][0]["parameters"][0].pop("range"),
        }
        ok = True
        for name, seed in seeds.items():
            g = copy.deepcopy(good)
            seed(g)
            res = run(g)
            hit = any(name in x for x in res)
            print(f"{'OK  ' if hit else 'MISS'} {name}" + ("" if hit else f"  {res}"))
            ok &= hit
        g = copy.deepcopy(good)
        g["methods"][0]["cite"] = "drv/wid.c#Stop"
        cq = run(g)
        print(f"{'OK  ' if not cq else 'MISS'} a C++ qualified symbol resolves" + ("" if not cq else f"  {cq}"))
        ok &= not cq
        run(good)
        c = check(p, "wid")[1]
        hit = (c["ports"], c["tbd"], c["gap"]) == (3, 1, 1)
        print(f"{'OK  ' if hit else 'MISS'} counts per item kind, tbd and gaps")
        return 0 if ok and hit else 1


def main(argv: list[str]) -> int:
    if argv[1:] == ["--selftest"]:
        return selftest()
    if len(argv) != 3:
        print(__doc__)
        return 1
    F, counts = check(Path(argv[1]), argv[2])
    for k, n in counts.items():
        print(f"count {k:16} {n}")
    for x in F:
        print("FAIL", x)
    print("OK" if not F else f"{len(F)} failure(s)")
    return 0 if not F else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
