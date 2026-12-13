"""Test cases TC-25 to TC-28, TC-37 to TC-48 and TC-70 (evaluation §3): a chapter run (§3.2) on fake replies."""
import datetime
import json
import re

import yaml
from conftest import U, deep, good_items, good_placement, good_replies, good_triage, sha

from syr.adapter import Backends
from syr.common import dump_yaml

PATTERN = re.compile(r"^[A-Z2-9]{6}$")


def files(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def by_key(reply, key):
    return next(i for i in reply["items"] if i["key"] == key)


def place(pj, edit):
    p = good_placement(pj)
    edit(p)
    return p


def test_tc_25_full_run_twice_byte_identical(pj, tmp_path):
    before = {f: sha(pj.path(f)) for f in ("sources/spec.html", "syr/border/product-tree.yaml", "syr/areas/areas.yaml", "syr/issues.md",
                                           "reference/earlier-issues.md", "syr/config.yaml")}
    project_files = set(files(pj.root))
    outs = [tmp_path / "one", tmp_path / "two"]
    for o in outs:
        assert pj.run_chapter(good_replies(pj), out=o) == 0
    assert {f: sha(pj.path(f)) for f in before} == before and set(files(pj.root)) == project_files  # the project unchanged (SYRA.R2)
    a, b = (pj.rundir(out=o) for o in outs)
    for rel in ["packet.json", "packet.md", "views.md", "review.md", "questions.yaml"] + [f"inputs/{f.name}" for f in sorted((a / "inputs").iterdir())]:
        assert (a / rel).read_bytes() == (b / rel).read_bytes(), rel
    assert (outs[0] / "syr/graph/2.yaml").read_bytes() == (outs[1] / "syr/graph/2.yaml").read_bytes()
    assert len(list((a / "inputs").iterdir())) >= 6


def forty(pj):
    p = good_placement(pj)
    for k in range(34):
        p["items"].append({"key": f"x{k + 10}", "from": ["c5"], "kind": "context", "subtype": "other", "area": "ports", "text": f"Context {k}."})
    return p


def new_ids(pj, out):
    km = yaml.safe_load((pj.rundir(out=out) / "keymap.yaml").read_text())
    return {k: v for k, v in km.items()}


def test_tc_26_identifiers(pj, tmp_path):
    rep = lambda: good_replies(pj, placement=[{"yaml": forty(pj), "usage": U}])  # noqa: E731
    assert pj.run_chapter(rep(), out=tmp_path / "probe") == 0
    probe = new_ids(pj, tmp_path / "probe")
    # an earlier graph holding the first identifiers the generator draws; the tree holds others
    taken = sorted(probe.values())[:10]
    pj.write_yaml("syr/graph/1.yaml", {"chapter": "1", "items": [{"id": i, "kind": "context"} for i in taken]})
    tree_ids = {i["id"] for i in pj.tree["items"]}
    out = tmp_path / "a"
    assert pj.run_chapter(rep(), out=out) == 0
    ids = new_ids(pj, out)
    assert len(ids) == 40 + 1 and len(set(ids.values())) == len(ids)
    assert all(PATTERN.match(v) for v in ids.values())
    assert not set(ids.values()) & (set(taken) | tree_ids)
    graph_ids = [i["id"] for i in pj.graph(out=out)["items"]]
    assert len(graph_ids) == len(set(graph_ids)) == len(ids)
    # a rerun keeps each key's identifier through keymap.yaml, whatever the seed
    rj = pj.rundir(out=out) / "run.json"
    d = json.loads(rj.read_text())
    d["seed"] = 12345
    rj.write_text(json.dumps(d))
    assert pj.run_chapter(rep(), "--from", "placement", out=out) == 0
    assert new_ids(pj, out) == ids
    # a new run of the same inputs with the same seed draws the same identifiers
    assert pj.run_chapter(rep(), out=tmp_path / "b") == 0
    assert new_ids(pj, tmp_path / "b") == ids


def test_tc_27_configuration_refused(pj, tmp_path, capsys):
    good = deep(pj.config)
    cases = [(lambda c: c["source"].update(sha256="0" * 64), "source.sha256"),
             (lambda c: c.update(areas="syr/areas/missing.yaml"), "areas"),
             (lambda c: c.pop("effort"), "effort")]
    for k, (edit, field) in enumerate(cases):
        pj.config = deep(good)
        edit(pj.config)
        pj.save_config()
        capsys.readouterr()
        out = tmp_path / f"o{k}"
        assert pj.run_chapter(good_replies(pj), out=out) == 1
        err = capsys.readouterr().err
        assert f"field `{field}`" in err, err
        assert not (out / "syr" / "graph" / "2" / "calls").exists()  # before any call
        assert pj.syr("config", "--check") == 1


def test_tc_28_migrate_status(pj):
    g = {"chapter": "2", "items": [{"id": "RAAAA2", "kind": "requirement", "text": "A candidate requirement: status: candidate is kept here.",
                                    "status": "candidate", "level": "system", "note": "candidate"},
                                   {"id": "RAAAA3", "kind": "context", "text": "candidate", "status": "candidate", "level": "system"}]}
    text = dump_yaml(g)
    pj.write("syr/graph/2.yaml", text)
    assert pj.syr("migrate-status", "syr/graph/2.yaml") == 0
    new = pj.read("syr/graph/2.yaml")
    a, b = text.split("\n"), new.split("\n")
    assert len(a) == len(b)
    changed = [(x, y) for x, y in zip(a, b) if x != y]
    assert len(changed) == 2 and all(x.strip() == "status: candidate" and y.strip() == "status: draft" for x, y in changed)
    assert new.count("candidate") == text.count("candidate") - 2


def earlier_set(pj):
    pj.write("reference/earlier-set.md", "# Earlier set\n\n| Old ID | Text | Author |\n|---|---|---|\n"
             "| E-1 | The router shall have two ports. | row 1 |\n| E-2 | The router shall log errors. | row 2 |\n")
    rev = pj.git_init()
    pj.config["earlier_sets"] = {"2": {"path": "reference/earlier-set.md", "revision": rev,
                                       "columns": {"id": "Old ID", "text": "Text", "author_row": "Author"}}}
    pj.save_config()


def comparison_fn(call):
    items = yaml.safe_load(next(f for f in call.inputs if f.name == "graph-items.yaml").read_text())
    r = next(i["id"] for i in items if i["kind"] == "requirement")
    return {"pairs": [{"old": "E-1", "new": [r], "difference": "partial", "note": "Agent: two against one."},
                      {"old": "E-2", "new": [], "difference": "missing"}], "new_only": []}


def requests(rd):
    log = [json.loads(x) for x in (rd / "calls" / "usage.jsonl").read_text().splitlines()]
    return [(e["name"], re.findall(r'<input name="([^"]+)">', (rd / "calls" / f"{e['name']}.request.md").read_text())) for e in log]


def test_tc_37_stage_order_and_inputs(pj, tmp_path):
    earlier_set(pj)
    t = good_triage(pj)
    bad = deep(t)
    del bad["triage"][str(pj.n("2 Ports"))]
    rep = good_replies(pj, triage=[{"yaml": bad, "usage": U}], triage_fix=[{"yaml": {"triage": {str(pj.n("2 Ports")): "information"}}, "usage": U}],
                       comparison=[{"fn": comparison_fn, "usage": U}])
    out = tmp_path / "o"
    assert pj.run_chapter(rep, out=out) == 0
    rd = pj.rundir(out=out)
    assert requests(rd) == [
        ("triage", ["passages.yaml", "earlier-issues.yaml", "rulings.yaml"]),
        ("triage-fix", ["passages.yaml", "earlier-issues.yaml", "rulings.yaml", "triage-fix.yaml"]),
        ("items", ["passages-content.yaml", "rows.yaml", "earlier-issues.yaml", "triage.yaml", "rulings.yaml"]),
        ("placement", ["candidates.yaml", "passages.yaml", "rows.yaml", "earlier-issues.yaml", "areas.yaml", "product-tree.yaml", "rulings.yaml"]),
        ("comparison", ["earlier-set.yaml", "graph-items.yaml"])]
    es = yaml.safe_load((rd / "inputs" / "earlier-set.yaml").read_text())
    assert es == [{"id": "E-1", "text": "The router shall have two ports.", "author_row": "row 1"},
                  {"id": "E-2", "text": "The router shall log errors.", "author_row": "row 2"}]
    review = (rd / "review.md").read_text()
    assert "earlier requirement `E-2` (missing)" in review and "earlier requirement `E-1` (partial)" in review


def test_tc_38_corrective_call_of_items(pj, tmp_path):
    good = good_items(pj)
    bad = deep(good)
    by_key(bad, "c5")["source"][0]["exact"] = "The buffer holds 65 frames."  # one bad quote
    bad["items"] = [i for i in bad["items"] if i["key"] != "c4"]  # one passage uncovered
    fix = {"items": [by_key(good, "c5"), by_key(good, "c4")]}
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj, items=[{"yaml": bad, "usage": U}], items_fix=[{"yaml": fix, "usage": U}]), out=out) == 0
    rd = pj.rundir(out=out)
    assert [e["name"] for e in pj.usage(out=out)] == ["triage", "items", "items-fix", "placement"]
    fx = yaml.safe_load((rd / "inputs" / "items-fix.yaml").read_text())
    msgs = [f["message"] for f in fx["failures"]]
    assert any(f.get("key") == "c5" and "not in passage" in f["message"] for f in fx["failures"])
    assert any(f.get("passage") == pj.n("The port buffer") and "neither cited nor under no_item" in f["message"] for f in fx["failures"])
    assert len(msgs) == 2 and "call.candidates" in fx["rules"] and fx["rules"]["call.candidates"].startswith("Every key once")
    assert [i["key"] for i in fx["items"]] == ["c5"]
    assert "items-fix.yaml" in (rd / "calls" / "items-fix.request.md").read_text()
    merged = yaml.safe_load((rd / "calls" / "items.result.yaml").read_text())
    for i in good["items"]:
        for a in i["source"]:
            a["passage"] = str(a["passage"])
    assert by_key(merged, "c5") == by_key(good, "c5") and by_key(merged, "c4") == by_key(good, "c4")
    for k in ("c1", "c2", "c3", "c6"):
        assert by_key(merged, k) == by_key(good, k)


def guarded_placement(pj):
    def edit(p):
        by_key(p, "r1")["type"] = "interface"  # an interface requirement without element: graph.schema fails
        by_key(p, "q6")["concerns"] = ["x5"]
    return place(pj, edit)


def test_tc_39_corrective_never_changes_kind_or_type(pj, tmp_path, capsys):
    p = guarded_placement(pj)
    fix = {"items": [{**by_key(p, "r1"), "type": "functional"},
                     {**by_key(p, "d4"), "kind": "requirement", "type": "functional", "subtype": None}]}
    fix["items"][1].pop("subtype")
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj, placement=[{"yaml": p, "usage": U}], placement_fix=[{"yaml": fix, "usage": U}]), out=out) == 0
    g = pj.graph(out=out)
    km = yaml.safe_load((pj.rundir(out=out) / "keymap.yaml").read_text())
    r1, d4 = (next(i for i in g["items"] if i["id"] == km[k]) for k in ("r1", "d4"))
    assert r1["kind"] == "requirement" and r1["type"] == "interface" and d4["kind"] == "decision" and d4["subtype"] == "allocation"
    for t in (r1, d4):
        iss = [i for i in g["items"] if i["kind"] == "issue" and t["id"] in (i.get("concerns") or []) and "SYRA.R22" in i["text"]]
        assert len(iss) == 1 and iss[0]["source"][0] == t["source"][0]
    capsys.readouterr()
    assert pj.syr("check", "graph", "2", out=out) == 0
    held = [x for x in capsys.readouterr().out.splitlines() if x.startswith("HELD graph.schema")]
    assert len(held) == 1 and r1["id"] in held[0]


def test_tc_40_failures_left_become_issues(pj, tmp_path, capsys):
    t = good_triage(pj)
    bad_t = deep(t)
    del bad_t["triage"][str(pj.n("2 Ports"))]
    p = guarded_placement(pj)
    p["items"] = [i for i in p["items"] if i["key"] != "x5"]  # the passage of c5 left uncovered
    by_key(p, "q6")["concerns"] = ["r2"]
    rep = good_replies(pj, triage=[{"yaml": bad_t, "usage": U}], triage_fix=[{"yaml": {"triage": {}}, "usage": U}],
                       items_fix=[{"yaml": {"items": [], "no_item": [{"passage": pj.n("2 Ports"), "reason": "Agent: a heading."}]}, "usage": U}],
                       placement=[{"yaml": p, "usage": U}], placement_fix=[{"yaml": {"items": []}, "usage": U}])
    out = tmp_path / "o"
    assert pj.run_chapter(rep, out=out) == 0
    names = [e["name"] for e in pj.usage(out=out)]
    assert names == ["triage", "triage-fix", "items", "items-fix", "placement", "placement-fix"]  # the next stages run
    rd = pj.rundir(out=out)
    assert (rd / "views.md").is_file() and (rd / "review.md").is_file()
    issues = (out / "syr" / "issues.md").read_text()
    assert f"call.triage still fails after the corrective call on passage {pj.n('2 Ports')} of chapter 2" in issues
    assert f"graph.coverage still fails after the corrective call on passage {pj.n('The buffer holds')} of chapter 2" in issues
    g = pj.graph(out=out)
    km = yaml.safe_load((rd / "keymap.yaml").read_text())
    r1 = next(i for i in g["items"] if i["id"] == km["r1"])
    left = [i for i in g["items"] if i["kind"] == "issue" and i.get("concerns") == [r1["id"]] and i["text"].startswith("graph.schema still fails")]
    assert len(left) == 1 and left[0]["source"][0] == r1["source"][0]
    capsys.readouterr()
    assert pj.syr("check", "graph", "2", out=out) == 0
    o = capsys.readouterr().out
    assert re.search(r"HELD graph.coverage: passage %d of chapter 2 .*\(ISS-\d+\)" % pj.n("The buffer holds"), o), o
    # a comparison failure left after its corrective call: a row of the issues file only
    earlier_set(pj)
    bad_c = {"pairs": [{"old": "E-1", "new": [], "difference": "missing"}, {"old": "E-1", "new": [], "difference": "missing"}], "new_only": []}
    out = tmp_path / "c"
    assert pj.run_chapter(good_replies(pj, comparison=[{"yaml": bad_c, "usage": U}], comparison_fix=[{"yaml": {"pairs": []}, "usage": U}]), out=out) == 0
    issues = (out / "syr" / "issues.md").read_text()
    assert "call.comparison still fails after the corrective call: earlier requirement E-1 paired 2 times" in issues
    assert "call.comparison still fails after the corrective call: earlier requirement E-2 paired 0 times" in issues
    assert not [i for i in pj.graph(out=out)["items"] if "call.comparison" in i["text"]]


def test_tc_41_stub_issue(pj, tmp_path):
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj), out=out) == 0
    stub = [i for i in pj.graph(out=out)["items"] if i["kind"] == "issue" and i["text"].startswith("Section 2.2 is a stub")]
    assert len(stub) == 1 and stub[0]["source"] == [{"version": "1.0", "section": "2.2", "exact": "Stub: content pending.", "role": "text"}]


def test_tc_42_issue_numbers(pj, tmp_path):
    def edit(p):
        p["items"].append({"key": "q7", "from": ["c6"], "kind": "issue", "iss": "ISS-0", "text": "A second made-up issue.", "concerns": ["r2"]})
        p["items"].append({"key": "q8", "from": ["c6"], "kind": "issue", "iss": "ISS-5", "text": "Is the buffer size fixed?", "concerns": ["x5"]})
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj, placement=[{"yaml": place(pj, edit), "usage": U}]), out=out) == 0
    km = yaml.safe_load((pj.rundir(out=out) / "keymap.yaml").read_text())
    g = {i["id"]: i for i in pj.graph(out=out)["items"]}
    assert [g[km[k]]["iss"] for k in ("q6", "q7", "q8")] == ["ISS-13", "ISS-14", "ISS-5"]
    rows = [ln for ln in (out / "syr" / "issues.md").read_text().splitlines() if ln.startswith("| ISS-1")]
    r13 = next(r for r in rows if r.startswith("| ISS-13 |"))
    r14 = next(r for r in rows if r.startswith("| ISS-14 |"))
    assert r13 == "| ISS-13 | Is a third port needed? | syr chapter 2, call placement | architect | open |  |"
    assert r14.startswith("| ISS-14 | A second made-up issue. | syr chapter 2, call placement | architect | open |")
    assert "| ISS-5 |" not in (out / "syr" / "issues.md").read_text()
    pj.config["issues"]["number_format"] = "ISS-{n:03d}"
    pj.save_config()
    out2 = tmp_path / "o2"
    assert pj.run_chapter(good_replies(pj, placement=[{"yaml": place(pj, edit), "usage": U}]), out=out2) == 0
    km = yaml.safe_load((pj.rundir(out=out2) / "keymap.yaml").read_text())
    g = {i["id"]: i for i in pj.graph(out=out2)["items"]}
    assert [g[km[k]]["iss"] for k in ("q6", "q7", "q8")] == ["ISS-013", "ISS-014", "ISS-5"]


def test_tc_43_assembly(pj, tmp_path):
    def edit(p):
        by_key(p, "r1")["from"] = ["c1", "c2"]
        by_key(p, "r1")["status"] = "approved"
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj, placement=[{"yaml": place(pj, edit), "usage": U}]), out=out) == 0
    km = yaml.safe_load((pj.rundir(out=out) / "keymap.yaml").read_text())
    r1 = next(i for i in pj.graph(out=out)["items"] if i["id"] == km["r1"])
    assert [(a["version"], a["section"], a["role"]) for a in r1["source"]] == [("1.0", "2", "text"), ("1.0", "A", "requirement-table-row"),
                                                                               ("1.0", "2.1", "text"), ("1.0", "A", "requirement-table-row")]
    assert r1["status"] == "draft" and r1["level"] == "system" and r1["verification"] == {"method": "test"}  # carried from c2


def test_tc_44_without_item(pj, tmp_path):
    def edit(p):
        p["items"] = [i for i in p["items"] if i["key"] != "x5"]
        p["dropped"] = [{"key": "c5", "reason": "Agent: no item."}]
        by_key(p, "r1")["source"] = [{"passage": pj.n("2 Ports"), "role": "text", "exact": "2 Ports"}]  # an information passage also cited
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj, placement=[{"yaml": place(pj, edit), "usage": U}]), out=out) == 0
    wo = [s["exact"] for s in pj.graph(out=out)["without_item"]]
    assert wo == ["2.1 Port speed", "The buffer holds 64 frames.", "The clock of the ports is given in §1.1.", "2.2 Debug",
                  "RQ-4 | The router shall report errors. | §2.9"]


def test_tc_45_area_of_the_section(pj, tmp_path):
    def edit(p):
        by_key(p, "r1")["area"] = "timing"
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj, placement=[{"yaml": place(pj, edit), "usage": U}]), out=out) == 0
    rd = pj.rundir(out=out)
    ps = yaml.safe_load((rd / "inputs" / "passages.yaml").read_text())
    assert next(p for p in ps if p["n"] == pj.n("The router shall provide two"))["area"] == "ports"
    km = yaml.safe_load((rd / "keymap.yaml").read_text())
    views = (rd / "views.md").read_text()
    sect = views.split("### Areas differing")[1].split("## By functional area")[0]
    assert f"`{km['r1']}`" in sect and "area `timing`, section area `ports`" in sect


def test_tc_46_resume(pj, tmp_path):
    out = tmp_path / "o"
    rd = pj.rundir(out=out)
    pj.config["bounds"]["run"]["chapter"] = 200
    pj.save_config()
    assert pj.run_chapter(good_replies(pj), out=out) == 3  # stopped at placement (SYRA.R13)
    assert [e["name"] for e in pj.usage(out=out)] == ["triage", "items"]
    pj.config["bounds"]["run"]["chapter"] = 10000
    pj.save_config()
    assert pj.run_chapter(good_replies(pj), out=out) == 0
    assert [e["name"] for e in pj.usage(out=out)] == ["triage", "items", "placement"]  # triage and items not called again
    pj.write("syr/areas/areas.yaml", pj.read("syr/areas/areas.yaml").replace("name: Frame ports", "name: Frame ports and links"))
    assert pj.run_chapter(good_replies(pj), out=out) == 0
    assert [e["name"] for e in pj.usage(out=out)] == ["triage", "items", "placement", "placement"]  # the call whose request changed
    run = json.loads((rd / "run.json").read_text())
    assert run["stages"]["inputs"]["inputs"]  # rerun from inputs
    assert pj.run_chapter(good_replies(pj), "--from", "items", out=out) == 0
    day = rd / datetime.date.today().isoformat()
    assert (day / "calls" / "items.yaml").is_file() and (day / "calls" / "placement.yaml").is_file() and (day / "views.md").is_file()
    assert (day / "2.yaml").is_file() and (rd / "keymap.yaml").is_file()
    assert [e["name"] for e in pj.usage(out=out)][-2:] == ["items", "placement"]


def test_tc_48_dry_run(pj, tmp_path):
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj), "--dry-run", out=out) == 0
    rd = pj.rundir(out=out)
    assert (rd / "dry-run" / "triage.request.md").read_text().count("<input name=") == 3
    sizes = json.loads((rd / "dry-run" / "sizes.json").read_text())["calls"]
    assert sizes["triage"]["passages.yaml"] == (rd / "inputs" / "passages.yaml").stat().st_size
    assert sizes["items"]["passages-content.yaml"] is None and sizes["placement"]["product-tree.yaml"] > 0
    assert not (rd / "calls" / "usage.jsonl").exists() and not pj.usage(out=out)


def test_tc_70_unclosed_element_refused(pj, tmp_path, capsys):
    rep = good_replies(pj)
    pj.set_source(pj.read("sources/spec.html").replace("<p>The router shall provide two frame ports.</p>", "<p>The router shall provide two frame ports."))
    capsys.readouterr()
    out = tmp_path / "o"
    assert pj.run_chapter(rep, out=out) == 1
    err = capsys.readouterr().err
    assert "SYRA.R62" in err and "<p> of line" in err
    assert not pj.usage(out=out)
