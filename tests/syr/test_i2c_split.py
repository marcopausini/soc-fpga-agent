"""`syr split` (specification §3.2.3), its prompts and the fixture of part I2c.

Test cases: TC-118 (SYRA.R117, R118), TC-119 (SYRA.R177, R120), TC-120 (SYRA.R222, R122; without the answer `Q0y`,
which is `syr answers`), TC-110 (the split part of SYRA.R31, R195). Also: the made-up state after the import passes
the schemas of the data forms; the prompts hold a version and the split codebook is a part of the codebook; the
SHA-256 of each prompt in the usage log is the one of the commit trailer (SYRA.R58, R165); a reply in the form of the
pilot's recorded tree reply (`id` on each node, `kept_in_parent`) is written, each node keyed by its path."""
import json
import re

import yaml

from conftest import make_project
from i2c_project import FIX, TREES, fake, imported, issues, nodes, row, split_all, tree_reply
from syr import packet as P
from syr.common import PKG, sha256_file
from syr.adapter import parse_reply
from syr.forms import schema, schema_errors
from syr.gitops import prompt_hashes
from syr.review import subject_flag

CALLS = []


def recording(call):
    CALLS.append(call.name)
    return tree_reply(call)


def set_yaml(path, fn, project=None):
    """Change a YAML file of the `--out` folder; read from the project where the folder does not hold it."""
    src = path if path.exists() or project is None else project.path("syr/" + str(path).split("/syr/", 1)[1])
    d = yaml.safe_load(src.read_text(encoding="utf-8"))
    fn(d)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(yaml.safe_dump(d, sort_keys=False, allow_unicode=True), encoding="utf-8")


def test_fixture_of_the_import_passes_the_schemas():
    base = FIX / "project" / "syr"
    for rel, name in [("stated/passages.yaml", "passages"), ("stated/reserved.yaml", "reserved"),
                      ("graph/parameters.yaml", "parameters"), ("graph/issues.yaml", "issues-graph"),
                      *((f"graph/{a}.yaml", "graph") for a in ("control", "io", "power", "none"))]:
        assert schema_errors(yaml.safe_load((base / rel).read_text(encoding="utf-8")), name) == [], rel


def test_prompts_versioned_and_split_codebook_a_part_of_the_codebook():
    d = PKG / "prompts"
    for p in sorted(d.iterdir()):
        assert re.match(r"<!-- syr prompt: .+, version \d+ -->", p.read_text(encoding="utf-8")), p.name
    full = (d / "codebook.md").read_text(encoding="utf-8")
    part = (d / "codebook-split.md").read_text(encoding="utf-8")
    for sec in re.split(r"\n(?=## )", part)[1:]:
        assert sec.strip() in full


def test_reply_schemas_hold_the_shape_only():
    """A field the writer table does not give passes the reply schema: the check `call.*`, not SYRA.R15, reports it."""
    y = "```yaml\nproposals:\n- passage: A\n  exact: x\n  text: y\n  status: approved\n```\n"
    assert parse_reply(y, schema("reply-propose"))[1] == "ok"
    y = "```yaml\nrows:\n- id: A\n  text: changed\n```\n"
    assert parse_reply(y, schema("reply-reconcile"))[1] == "ok"
    y = ("```yaml\nfindings:\n- mark: wrong\n  quotes: [{ref: A, exact: x}]\n  question: q\n  options: [{key: a, text: t}]\n"
         "  recommendation: a\n```\n")
    assert parse_reply(y, schema("reply-reconcile"))[1].startswith("failed: reply schema")


def test_tc_118_split_sets(project, tmp_path):
    imported(project)
    out = tmp_path / "out"
    b = fake({"split-1": [tree_reply]})
    assert project.syr("split", "--rows", "DUT-IF-02", "DUT-IF-01", out=out, backends=b) == 0
    CALLS.clear()
    b = fake({f"split-{k}": [recording] for k in (2, 3, 4)})
    assert project.syr("split", "--all", out=out, backends=b) == 0
    assert CALLS == ["split-2", "split-3", "split-4"]  # three calls, in source order, sets numbered on
    req = (project.calls / "split" / "3" / "calls" / "split-3.request.md").read_text(encoding="utf-8")
    assert req.startswith((PKG / "prompts" / "split.md").read_text(encoding="utf-8").rstrip())
    assert '<input name="codebook-split.md">' in req and '<input name="rows.md">' in req
    rows = req.split('<input name="rows.md">')[1]
    assert re.findall(r"^## (\S+)", rows, re.M) == ["DUT-PWR-05", "DUT-IF-06"]
    assert "Requirement: The DUT shall draw at most TBD mA from the supply." in rows
    assert "Value: 1 ms" in rows and "Apply mechanism: Power-up" in rows and "Source: §2.1a" in rows
    labels = {line.split(":")[0] for line in rows.splitlines() if ": " in line}
    assert labels == {"Requirement", "Value", "Apply mechanism", "Source"}  # nothing else of the row
    # a named row whose tree is approved is refused
    set_yaml(out / "syr/graph/io.yaml", lambda d: d["rows"][0].update(status="approved"))
    assert project.syr("split", "--rows", "DUT-IF-01", "DUT-IF-03", out=out, backends=fake({})) == 1


def test_tc_119_tree_written_and_readings(project, tmp_path):
    reply_keys = {"rows": [
        {"row": "DUT-IF-01", "tree": [
            {"key": "a", "when": "When the host link is enabled", "text": "the DUT shall answer", "children": [
                {"key": "b", "text": "each host request",
                 "reworded": "When the host link is enabled, the DUT shall answer each host request.", "reason": "r",
                 "children": [{"key": "c", "text": "within 10 µs"}]}]}],
         "no_obligation": []},
        {"row": "DUT-IF-02", "tree": TREES["DUT-IF-02"], "no_obligation": [{"exact": "and", "why": "Joins two obligations"}]}]}

    def strip_keys(nodes_):
        for n in nodes_:
            n.pop("key", None)
            strip_keys(n.get("children") or [])

    reply_paths = json.loads(json.dumps(reply_keys))
    for r in reply_paths["rows"]:
        strip_keys(r["tree"])
    results = []
    for i, rep in enumerate((reply_keys, reply_paths)):
        p = make_project(tmp_path / f"p{i}")
        imported(p)
        out = tmp_path / f"out{i}"
        assert p.syr("split", "--rows", "DUT-IF-01", "DUT-IF-02", out=out, backends=fake({"split-1": [rep]})) == 0
        st = p.store(out)
        r1, r2 = row(st, "DUT-IF-01"), row(st, "DUT-IF-02")
        km = yaml.safe_load((p.calls / "split" / "1" / "keymap.yaml").read_text(encoding="utf-8"))
        results.append((r1, r2, km))
    for r1, r2, km in results:
        n1, n2, n3 = nodes(r1)
        assert all(re.fullmatch(r"[A-Z2-9]{6}", n["id"]) for n in (n1, n2, n3))
        assert [n1["source"][0]["exact"], n1["source"][1]["exact"]] == ["When the host link is enabled", "the DUT shall answer"]
        assert all(a["role"] == "requirement-table-row" and a["section"] == "3.2" for n in (n1, n2, n3) for a in n["source"])
        assert n2["reworded"] and n2["reason"] == "r" and n3["text"] == "within 10 µs"
        assert r2["no_obligation"] == [{"exact": "and", "why": "Joins two obligations"}]
        assert r1["text"] == "When the host link is enabled, the DUT shall answer each host request within 10 µs."  # unchanged
        paths = {n["id"]: p for n, p in P.tree_paths(r1["tree"])}
        n1, n2, n3 = n1["id"], n2["id"], n3["id"]
        assert P.reading(paths[n1]) == "When the host link is enabled the DUT shall answer"
        assert P.reading(paths[n2]) == "When the host link is enabled, the DUT shall answer each host request."
        assert P.reading(paths[n3]) == "When the host link is enabled, the DUT shall answer each host request. within 10 µs"
    assert set(results[0][2]) >= {"DUT-IF-01/a", "DUT-IF-01/b", "DUT-IF-01/c"}
    assert set(results[1][2]) >= {"DUT-IF-01/1", "DUT-IF-01/1.1", "DUT-IF-01/1.1.1"}  # keyless: keyed by path
    strip = lambda ns: [{k: v for k, v in n.items() if k not in ("id",)} | {"children": strip(n.get("children") or [])} for n in ns]  # noqa: E731
    assert strip(results[0][0]["tree"]) == strip(results[1][0]["tree"])  # the same tree, identifiers aside


def test_pilot_form_of_the_tree_reply(project, tmp_path):
    """The pilot's recorded tree reply names each node by `id` and the parts without obligation `kept_in_parent`."""
    imported(project)
    out = tmp_path / "out"
    rep = {"rows": [{"row": "DUT-IF-02", "tree": [
        {"id": "DUT-IF-02/1", "text": "The DUT shall provide two serial ports"},
        {"id": "DUT-IF-02/2", "text": "shall hold their settings after reset", "reworded": "The DUT shall hold …", "reason": "r"}],
        "kept_in_parent": [{"exact": "and", "why": "joins"}]}]}
    assert project.syr("split", "--rows", "DUT-IF-02", out=out, backends=fake({"split-1": [rep]})) == 0
    r = row(project.store(out), "DUT-IF-02")
    assert [n["text"] for n in r["tree"]] == ["The DUT shall provide two serial ports", "shall hold their settings after reset"]
    assert r["no_obligation"] == [{"exact": "and", "why": "joins"}]
    km = yaml.safe_load((project.calls / "split" / "1" / "keymap.yaml").read_text(encoding="utf-8"))
    assert set(km) == {"DUT-IF-02/1", "DUT-IF-02/2"}


def test_tc_120_split_again(project, tmp_path):
    imported(project)
    out = tmp_path / "out"
    split_all(project, out)
    st = project.store(out)
    old1 = nodes(row(st, "DUT-IF-01"))  # [top, child "within 10 µs"]
    old2 = nodes(row(st, "DUT-IF-02"))  # [two top nodes]
    rw = {"id": "RWCHD2", "text": "The DUT shall hold the baud rate after reset.",
          "source": [{"section": "3.2", "exact": "shall hold their settings after reset", "role": "requirement-table-row"}],
          "issue": "ISS-14", "status": "approved"}

    def reject(d):  # DUT-IF-02: an approved row whose tree is rejected, an approved reworded child under its node 2
        r = next(x for x in d["rows"] if x["sid"] == "DUT-IF-02")
        r["status"] = "approved"
        for n in r["tree"]:
            n["status"] = "rejected"
        r["tree"][1]["reworded_children"] = [rw]
    set_yaml(out / "syr/graph/io.yaml", reject)
    set_yaml(out / "syr/graph/issues.yaml", lambda d: d["issues"].append(
        {"id": "ISSIT2", "iss": "ISS-7", "subtype": "gap", "mark": "packed", "concerns": [old2[0]["id"]]}), project)
    (out / "syr/rulings.yaml").write_text(yaml.safe_dump({"rulings": [
        {"id": "R9", "gate": "items-2.1", "question": "Q2", "items": [old2[0]["id"]], "answer": "Keep.", "date": "2026-01-02",
         "applied": "recorded"}]}), encoding="utf-8")
    rulings_before = (out / "syr/rulings.yaml").read_text(encoding="utf-8")
    new = {"rows": [
        {"row": "DUT-IF-01", "tree": [{"key": "1", "when": "When the host link is enabled", "text": "the DUT shall answer",
                                       "children": [{"key": "1.1", "text": "each host request"},
                                                    {"key": "1.2", "text": "within 10 µs"}]}]},
        {"row": "DUT-IF-02", "tree": [{"key": "1", "text": "The DUT shall provide two serial ports"},
                                      {"key": "2", "text": "shall hold their settings after reset"}]}]}
    seen = []

    def reply(call):
        seen.append(call.name)
        return new
    b = fake({})
    b.map = _AnyName(reply)
    assert project.syr("split", "--rows", "DUT-IF-01", "DUT-IF-02", out=out, backends=b) == 0
    assert seen == ["split-5"]  # the rows split again: a new set, its own folder split/5
    st = project.store(out)
    r1, r2 = row(st, "DUT-IF-01"), row(st, "DUT-IF-02")
    n1 = nodes(r1)
    assert n1[2]["id"] == old1[1]["id"] and n1[2]["text"] == "within 10 µs"  # the matching child keeps its identifier
    assert "status" not in n1[2]
    assert {n1[0]["id"], n1[1]["id"]}.isdisjoint({n["id"] for n in old1})
    assert [n["id"] for n in r1["old_tree"]] == [old1[0]["id"]]  # the unmatched old node kept under its row
    assert n1[0]["replaces"] == [old1[0]["id"]]  # the first-level node replaces the topmost unmatched old node
    n2 = nodes(r2)
    assert all(n["status"] == "draft" for n in r2["tree"])  # the row is approved: the new tree's status written
    assert {n["id"] for n in n2}.isdisjoint({n["id"] for n in old2})  # equal to a rejected child: a new identifier
    assert [n.get("status") for n in r2["old_tree"]] == ["rejected", "rejected"]
    assert "replaces" not in r2["tree"][0]  # a rejected tree is not superseded
    assert r2["reworded_children"] == [rw] and "reworded_children" not in r2["old_tree"][1]
    it = next(i for i in issues(st) if i["iss"] == "ISS-7")
    assert it["concerns"] == [r2["id"]]
    assert (out / "syr/rulings.yaml").read_text(encoding="utf-8") == rulings_before
    # the old nodes are in no request
    from i2c_project import fields_for
    rows = fields_for(st, "2.1")
    assert project.syr("reconcile", "2.1", out=out, backends=fake({"reconcile-2.1": [{"rows": rows}]})) == 0
    req = (project.calls / "reconcile" / "2.1" / "calls" / "reconcile-2.1.request.md").read_text(encoding="utf-8")
    assert old1[0]["id"] not in req and all(n["id"] not in req for n in old2) and n1[0]["id"] in req
    # graph.dangling and graph.id, where built (I2b)
    from syr.callrun import load_registry
    from syr import checks as C
    load_registry()
    names = [n for n in ("graph.dangling", "graph.id") if n in C.registered()]
    if names:
        _, fs = C.run(None, C.Context(st, None), names=names)
        assert not [f for f in fs if f.failure]


class _AnyName(dict):
    """A fake map that answers every call name with one function."""

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def get(self, name, default=None):
        return {"replies": [{"fn": self.fn, "usage": {"input_tokens": 10, "output_tokens": 10}}] * 3}


def test_tc_120_doubt_of_a_reworded_subject():
    assert subject_flag("Management shall enforce the mode.", ["The DUT"])
    assert subject_flag("The DUT shall hold the settings.", ["The DUT"]) is None
    assert subject_flag("When the link is enabled, the DUT shall answer each request.", ["The DUT"]) is None
    assert subject_flag("While the supply is low, the host controller shall hold the link idle.", ["The DUT"])


def test_tc_110_split_dry_run(project, tmp_path, capsys):
    imported(project)
    out = tmp_path / "out"
    capsys.readouterr()
    assert project.syr("split", "--all", "--dry-run", out=out, backends=fake({})) == 0
    largest = 0
    total = 0
    for k in (1, 2, 3, 4):
        d = project.calls / "split" / str(k) / "dry-run"
        assert (d / f"split-{k}.request.md").is_file()
        sizes = json.loads((d / "sizes.json").read_text(encoding="utf-8"))[f"split-{k}"]
        assert sizes["request_chars"] > 0 and sizes["inputs_chars"]["rows.md"] > 0
        assert sizes["output_tokens"] == {"value": 4000, "estimate": "dry_run.output.split of the configuration (SYRA.R195)"}
        assert not (project.calls / "split" / str(k) / "calls" / "usage.jsonl").exists()
        total += sizes["request_chars"] + sizes["system_chars"]
        largest = max(largest, sizes["request_chars"] + sizes["system_chars"])
    printed = capsys.readouterr().out
    assert (f"dry run: 4 split requests, {total} characters (the system prompt counted once per call); outputs "
            "estimated at 16000 tokens") in printed
    assert f"the largest request {largest} characters" in printed  # with the output estimate, the size of SYRA-39
    assert not (out / "syr").exists() or not list((out / "syr").rglob("*.yaml"))  # nothing written


def test_split_folders_numbered_and_resumed(project, tmp_path):
    """Run folders `split/<k>` (§1 Terms); a set stopped by a failed call resumes in its own folder (SYRA.R29)."""
    imported(project)
    out = tmp_path / "out"
    assert project.syr("split", "--all", out=out, backends=fake({"split-1": [tree_reply]})) == 4  # set 2: no reply
    assert row(project.store(out), "DUT-IF-01")["tree"] and not row(project.store(out), "DUT-IF-03").get("tree")
    split_all(project, out)  # sets 2 to 4 formed again from the rows without a tree
    assert sorted(d.name for d in (project.calls / "split").iterdir()) == ["1", "2", "3", "4"]
    run2 = json.loads((project.calls / "split" / "2" / "run.json").read_text())
    assert run2["set"]["rows"] == ["DUT-IF-03", "DUT-DBG-04"] and run2["stages"]["split"]["outcome"] == "done"
    assert len((project.calls / "split" / "1" / "calls" / "usage.jsonl").read_text().splitlines()) == 1  # not again


def test_prompt_hashes_in_the_usage_log_are_those_of_the_trailer(project, tmp_path):
    imported(project)
    out = tmp_path / "out"
    split_all(project, out)
    e = json.loads((project.calls / "split" / "1" / "calls" / "usage.jsonl").read_text().splitlines()[0])
    ph = prompt_hashes()
    assert e["sha256"]["system"] == ph["system.md"] and e["sha256"]["task"] == ph["split.md"]
    assert e["sha256"]["inputs"]["codebook-split.md"] == ph["codebook-split.md"]
    assert sha256_file(PKG / "prompts" / "split.md") == ph["split.md"]


def test_failures_left_after_the_corrective_call_of_a_split(project, tmp_path):
    """SYRA.R105, SYRA.R216 on the split call: a row of the set missing and two keys twice in a row; the corrective
    reply changes nothing; each failure an issue item of mark `check` concerning its row, each its own identifier."""
    imported(project)
    out = tmp_path / "out"
    bad = {"rows": [{"row": "DUT-IF-01", "tree": [
        {"key": "a", "text": "the DUT shall answer"}, {"key": "a", "text": "each host request"},
        {"key": "b", "text": "within 10 µs"}, {"key": "b", "text": "When the host link is enabled"}]}]}
    seen = []

    def corr(call):
        seen.append(call.name)
        return bad

    b = fake({"split-1": [bad], "split-1-corrective": [corr]})
    assert project.syr("split", "--rows", "DUT-IF-01", "DUT-IF-02", out=out, backends=b) == 0
    assert seen == ["split-1-corrective"]
    st = project.store(out)
    chk = [i for i in issues(st) if i["mark"] == "check"]
    assert sorted(map(tuple, (i["concerns"] for i in chk))) == [("765HSU",), ("765HSU",), ("S829ZV",)]
    assert len({i["id"] for i in chk}) == 3 and len({i["iss"] for i in chk}) == 3
    assert len(nodes(row(st, "DUT-IF-01"))) == 4  # the failing items kept
