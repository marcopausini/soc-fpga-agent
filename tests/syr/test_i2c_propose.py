"""`syr propose` (specification §3.2.5) and the runs of part I2c's commands.

Test cases: TC-127 (the reasons kept in the unit record; the review page is `syr.review`, part I2d); TC-136, TC-137
(the split, reconcile and propose part: `--out`, the snapshot, the same seed); TC-140 (two split sets and two units in
a project run: one commit each, holding only its paths, with the trailer)."""
import json
import re

import yaml

from conftest import make_project
from i2c_project import fake, fields_for, imported, issues, request, row, split_all, tree_reply
from syr.gitops import prompt_hashes

PROPOSALS = [
    {"key": "p1", "passage": "H8S9J5", "exact": "The clock divider P_CLKDIV sets the link rate.",
     "text": "The DUT shall set the link rate from P_CLKDIV.", "type": "functional", "verification": "test",
     "uses": ["DRD9MQ"], "reason": "A configuration item's effect that no row states."},
    {"key": "p2", "passage": "RHJSXR", "exact": "The link is half duplex.",
     "text": "The DUT shall operate the host link half duplex.", "type": "interface", "verification": "test",
     "element": "IFHOST", "reason": "Text only."},
]


def run_unit(project, out, section, kind="reconcile", reply=None):
    st = project.store(out)
    rep = reply if reply is not None else {"rows": fields_for(st, section)}
    assert project.syr(kind, section, out=out, backends=fake({f"{kind}-{section}": [rep]})) == 0


def test_tc_127_propose(project, tmp_path):
    imported(project)
    out = tmp_path / "out"
    split_all(project, out)
    run_unit(project, out, "2.1")
    run_unit(project, out, "2.1", "propose", {"proposals": PROPOSALS})
    rq = request(project.calls, "reconcile/2.1", "reconcile-2.1")
    pq = request(project.calls, "propose/2.1", "propose-2.1")
    head = lambda q: q.split('<input name="codebook.md">')[0]  # noqa: E731
    assert rq.split('<input name="codebook.md">')[1] == pq.split('<input name="codebook.md">')[1]  # the same but the task
    assert head(rq) != head(pq) and "syr prompt: propose" in head(pq) and "syr prompt: reconcile" in head(rq)
    io = yaml.safe_load((out / "syr/graph/io.yaml").read_text(encoding="utf-8"))
    props = io["proposals"]
    assert [p["text"] for p in props] == [p["text"] for p in PROPOSALS]
    assert list(io)[-1] == "proposals"  # at the end of the area's file
    for p, q in zip(props, PROPOSALS):
        assert re.fullmatch(r"[A-Z2-9]{6}", p["id"]) and p["unit"] == "2.1"
        assert p["source"][0]["section"] == "2.1" and p["source"][0]["exact"] == q["exact"] and p["source"][0]["role"] == "text"
        assert p.get("status", io["header"]["status"]) == "draft"  # the header's status holds for it (SYRA-19)
    assert props[0]["uses"] == ["DRD9MQ"] and props[1]["element"] == "IFHOST"
    rec = yaml.safe_load((project.calls / "propose" / "2.1" / "unit.yaml").read_text(encoding="utf-8"))
    assert [(p["id"], p["reason"]) for p in rec["proposals"]] == [(p["id"], q["reason"]) for p, q in zip(props, PROPOSALS)]
    page = (out / "syr/review/proposals-2.1.md").read_text(encoding="utf-8")  # their reasons on the review page
    assert all(q["reason"] in page for q in PROPOSALS)


def _snapshot(root, skip=()):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*")
            if p.is_file() and ".git" not in p.relative_to(root).parts and not any(str(p).startswith(str(s)) for s in skip)}


def _full(project, out):
    split_all(project, out)
    for s in ("2.1", "2.2"):
        st = project.store(out)
        f = [{"key": "f1", "concerns": ["DUT-IF-02"], "mark": "assumption",
              "quotes": [{"ref": "KZXC2K", "exact": "two serial ports"}], "question": "Two?",
              "options": [{"key": "a", "text": "Yes.", "effect": "close"}], "recommendation": "a", "reason": "r"}]
        run_unit(project, out, s, reply={"findings": f, "rows": fields_for(st, s)})
    run_unit(project, out, "2.1", "propose", {"proposals": PROPOSALS})


def test_tc_136_137_runs_under_out(tmp_path):
    results = []
    for i in range(2):
        p = make_project(tmp_path / f"r{i}")
        imported(p)
        before = _snapshot(p.root)
        out = tmp_path / f"r{i}" / "out"
        _full(p, out)
        assert _snapshot(p.root) == before  # only files under --out and the call records changed
        assert p.git("status", "--porcelain").strip() == "" and "state after the import" in p.git("log", "-1", "--format=%s")
        assert not list(out.rglob("usage.jsonl")) and not list(p.root.rglob("usage.jsonl"))
        files = _snapshot(out)
        inputs = {str(x.relative_to(p.calls)): x.read_bytes() for x in p.calls.rglob("inputs/*")}
        results.append((files, inputs))
    (f0, i0), (f1, i1) = results
    assert f0.keys() == f1.keys() and all(f0[k] == f1[k] for k in f0)  # graph files byte-identical, same seed
    assert i0.keys() == i1.keys() and all(i0[k] == i1[k] for k in i0)  # call inputs byte-identical
    assert "syr/graph/issues.yaml" in f0 and "syr/issues.md" in f0  # copied under --out before the first write
    assert b"ISS-14" in f0["syr/issues.md"]  # the project's entries kept


def commits_since(project, n0):
    out = []
    for c in project.git("rev-list", "--reverse", f"HEAD~{int(project.git('rev-list', '--count', 'HEAD')) - n0}..HEAD").split():
        paths = sorted(project.git("show", "--name-only", "--format=", c).split())
        out.append((c, project.git("log", "-1", "--format=%B", c), paths))
    return out


def test_tc_140_commits_of_split_sets_and_units(project):
    imported(project)
    n0 = int(project.git("rev-list", "--count", "HEAD"))
    b = fake({"split-DUT-IF-01": [tree_reply], "split-DUT-IF-03": [tree_reply]})
    assert project.syr("split", "--rows", "DUT-IF-01", "DUT-IF-02", backends=b) == 0
    assert project.syr("split", "--rows", "DUT-IF-03", "DUT-IF-06", backends=b) == 0
    for s in ("2.1", "2.2"):
        assert project.syr("reconcile", s, backends=fake({f"reconcile-{s}": [{"rows": fields_for(project.store(), s)}]})) == 0
    cs = commits_since(project, n0)
    assert len(cs) == 4  # two split sets, two units
    ph = prompt_hashes()
    for (c, msg, paths), folder, model in zip(cs, ["split/DUT-IF-01", "split/DUT-IF-03", "reconcile/2.1", "reconcile/2.2"],
                                             ["split", "split", "reconcile", "reconcile"]):
        assert all(p.startswith("syr/") for p in paths)
        run = json.loads((project.calls / folder / "run.json").read_text())
        for line in (f"Syr-Run: {run['starts'][-1]['run_id']}", "Syr-Driver: ", f"Syr-Model: {model}=claude-opus-5-5",
                     f"Syr-Effort: {model}=high", f"Syr-Seed: {run['seed']}", "Syr-Tokens: ",
                     f"Syr-Run-Folder: {project.calls / folder}"):
            assert line in msg, (folder, line)
        assert f"Syr-Prompt: {model}.md {ph[model + '.md']}" in msg
    assert cs[0][2] == ["syr/graph/io.yaml"]  # the first set: DUT-IF-01, DUT-IF-02, both of io
    assert cs[1][2] == ["syr/graph/io.yaml"]  # DUT-IF-03, DUT-IF-06, both of io
    for k, s in ((2, "2.1"), (3, "2.2")):  # the fields of the units' rows, the gate's review page and the views
        assert cs[k][2] == ["syr/graph/io.yaml", f"syr/review/items-{s}.md", f"syr/review/items-{s}.yaml", "syr/views.md"]
    assert [m.splitlines()[0] for _, m, _ in cs] == ["syr split: split set DUT-IF-01", "syr split: split set DUT-IF-03",
                                                     "syr reconcile: reconcile unit 2.1", "syr reconcile: reconcile unit 2.2"]
    assert row(project.store(), "DUT-IF-06")["tree"]


def test_corrective_call_of_a_propose(project, tmp_path):
    """SYRA.R105 on the propose call: a passage outside the packet; the corrective reply merged by key."""
    imported(project)
    out = tmp_path / "out"
    split_all(project, out)
    run_unit(project, out, "2.1")
    bad = {"proposals": [{**PROPOSALS[0], "passage": "6MFZ3D", "exact": "The supply voltage shall stay above P_VMIN."},
                         PROPOSALS[1]]}
    seen = []

    def corr(call):
        seen.append(call.name)
        return {"proposals": [PROPOSALS[0]]}

    b = fake({"propose-2.1": [bad], "propose-2.1-corrective": [corr]})
    assert project.syr("propose", "2.1", out=out, backends=b) == 0
    assert seen == ["propose-2.1-corrective"]
    msg = (project.calls / "propose/2.1/calls/propose-2.1-corrective.request.md").read_text(encoding="utf-8")
    assert "passage 6MFZ3D is outside the packet" in msg
    props = yaml.safe_load((out / "syr/graph/io.yaml").read_text(encoding="utf-8"))["proposals"]
    assert [p["text"] for p in props] == [p["text"] for p in PROPOSALS]
    assert not [i for i in issues(project.store(out)) if i["mark"] == "check"]
