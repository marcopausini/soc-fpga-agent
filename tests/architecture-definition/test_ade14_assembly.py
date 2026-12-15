"""ADE14 (ADA.R4, ADA.R5, ADA.R7, ADA.R50 to ADA.R54, ADA.R105, ADA.R110; and ADA.R126): schemas with each field of AD §7,
the assembly functions on the fixture, a file-write trace, identifiers drawn against a namespace fixture with one
identifier taken on another configured run branch."""
import copy
import subprocess

import pytest

from archdef import assembly as A
from archdef import ids as I
from archdef.cli import config, generate_all
from archdef.common import Refused, load_yaml, sha256_bytes
from archdef.forms import schema_errors, validator
from archdef.model import split_by_level
from archdef.store import Store
from archdef.tree import Tree
from conftest import FIX

# ---------------------------------------------------------------------------------------------- ADA.R50 schemas

EXTRA_GRAPH = {"thread": "widget", "level": "pl", "status": "draft", "items": [
    {"id": "PLRAAX", "kind": "requirement", "type": "functional", "basis": "derived", "text": "A requirement.",
     "area": "tone", "apply": "at start", "note": "A note.", "allocated-to": ["TONEPL"],
     "tbx": {"value": "TBD", "issue": "ISS-30"}},
    {"id": "DECPAX", "kind": "decision", "subtype": "design", "text": "A decision.", "supersedes": ["DECPAY"],
     "evidence": ["passage:PSGAAB"]},
    {"id": "DECPAY", "kind": "decision", "subtype": "design", "text": "An older decision.", "superseded_by": ["DECPAX"],
     "status": "superseded"},
    {"id": "ISSPAX", "kind": "issue", "subtype": "gap", "iss": "ISS-30", "text": "Which value?", "concerns": ["PLRAAX"],
     "request": "RQSAAA", "unit": "3", "answer": {"option": "a", "text": "The first.", "file": "answers/g1.md", "row": 4}},
]}
EXTRA_TREE = {"thread": "widget", "items": [
    {"id": "CLKSRC", "kind": "element", "name": "Clock source", "level": "pl", "origin": "given", "parent": "PLFABR",
     "clock": {"name": "clk_x", "frequency": "PRMBUS"}, "constraint": "One per card.", "note": "A note.",
     "sources": [{"doc": "made-up.md", "quote": "one clock source"}]}]}


def test_every_field_of_the_fixture_accepted(fx, tmp_path):
    """The fixture holds the fields of AD §7 the levels write; every file passes its schema."""
    from archdef.checks import rules as R
    assert R.check_schema(fx.inputs(tmp_path)) == []


@pytest.mark.parametrize("name,doc", [("graph", EXTRA_GRAPH), ("tree-additions", EXTRA_TREE)])
def test_fields_the_fixture_does_not_use_accepted(name, doc):
    assert schema_errors(doc, name) == []


def _unknown(doc, path):
    d = copy.deepcopy(doc)
    tgt = d
    for k in path:
        tgt = tgt[k]
    tgt["colour"] = "blue"
    return d


@pytest.mark.parametrize("name,file,path", [
    ("graph", "syr/graph/widget-pl.yaml", ["items", 0]),
    ("graph", "syr/graph/widget-pl.yaml", []),
    ("graph", "syr/graph/widget-ps.yaml", ["items", 4, "steps", 0]),
    ("tree-additions", "syr/graph/widget-tree.yaml", ["items", 1, "functions", 0]),
    ("tree-additions", "syr/graph/widget-tree.yaml", ["items", 5]),
    ("tree-additions", "syr/graph/widget-tree.yaml", ["fields", "PSPLIF", "hsi"]),
    ("product-tree", "syr/product-tree.yaml", ["items", 0]),
    ("input", "architecture/widget/inputs/requirements.yaml", ["areas", 0, "rows", 0]),
    ("doubts", "architecture/widget/gate/g1-doubts.yaml", ["doubts", 0]),
    ("design-statements", "architecture/widget/ledgers/design-statements.yaml", ["rows", 0]),
    ("pieces", "architecture/widget/placement/pieces.yaml", ["pieces", 0]),
    ("applied", "architecture/widget/ledgers/applied-g1.yaml", []),
])
def test_unknown_field_refused(name, file, path):
    doc = load_yaml(FIX / file)
    assert schema_errors(doc, name) == []
    errs = schema_errors(_unknown(doc, path), name)
    assert errs and all(v == "additionalProperties" for _, v, _ in errs), errs


def test_basis_and_kind_vocabularies():
    v = validator("graph")
    bad = copy.deepcopy(EXTRA_GRAPH)
    bad["items"][0]["basis"] = "taken-up"
    assert not v.is_valid(bad)


# ---------------------------------------------------------------------------------------------- ADA.R51 held

def test_held_written_from_the_draft_decisions_reached(fx):
    for i in ("PLRAAB", "PLRAAE", "PRMEGN", "PRMCYC", "PLRAAH"):
        fx.item(i).pop("held")
    m = fx.model()
    changed = A.write_held(m)
    assert changed == {"PLRAAB": ["DECPAA"], "PLRAAE": ["DECAAB"], "PRMEGN": ["DECAAB"], "PRMCYC": ["DECPAA"],
                       "PLRAAH": ["DECPAA"]}
    assert m.by["PRMEGN"]["held"] == ["DECAAB"], "reached through PLRAAE, not cited directly"


def test_held_removed_when_the_decision_is_approved(fx):
    fx.item("DECPAA")["status"] = "approved"
    m = fx.model()
    A.write_held(m)
    assert "held" not in m.by["PLRAAB"] and "held" not in m.by["PLRAAH"]


def test_answered_issue_is_closed_and_holds_nothing(fx):
    m = fx.model()
    assert A.is_open(m.by["ISSPAB"])
    assert not A.is_open(m.by["RULAAA"]), "a finding of SYR with its answer"
    fx.item("ISSPAB")["answer"] = {"text": "Only when the host asks again.", "file": "answers/g1.md"}
    m = fx.model()
    assert "ISSPAB" not in {i["id"] for i in m.open_issues()}


# ---------------------------------------------------------------------------------------------- ADA.R52 issue level

@pytest.mark.parametrize("concerns,level", [
    (["PLRAAG", "PSRAAC"], "pl"),      # pl and ps: pl
    (["REQAAA", "PLRAAG"], "system"),  # system and pl: system
    (["STORPS"], "ps"),                # a product-tree element at level ps
    (["PSPLIF"], "system"),            # an approved interface with no level
])
def test_issue_takes_the_highest_level_and_its_file(fx, concerns, level):
    fx.add("ps", {"id": "ISSSAZ", "kind": "issue", "subtype": "gap", "iss": "ISS-25", "text": "Which?",
                  "concerns": concerns, "raised_by": "check method"})
    m = fx.model()
    assert A.issue_level(m, m.by["ISSSAZ"]) == level
    A.place_issues(m)
    files = split_by_level(m.own(), "widget")
    assert "ISSSAZ" in {i["id"] for i in files[level]["items"]}


# ---------------------------------------------------------------------------------------------- ADA.R53 leaves

def test_stated_requirement_and_inner_node_allocated_from_their_leaves(fx):
    alloc = fx.graphs["system"]["allocated"]
    fx.graphs["system"]["allocated"] = [a for a in alloc if a["id"] not in ("REQAAA", "CHDAAE")]
    got = {a["id"]: a["allocated-to"] for a in A.allocate_from_leaves(fx.model())}
    assert got.get("REQAAA") == ["PLFABR"]
    assert got.get("CHDAAE") == ["PSPROC"]


def test_leaves_with_different_targets_leave_the_node_unallocated(fx):
    alloc = fx.graphs["system"]["allocated"]
    fx.graphs["system"]["allocated"] = [a for a in alloc if a["id"] != "CHDAAE"]
    next(a for a in fx.graphs["system"]["allocated"] if a["id"] == "CHDAAH")["allocated-to"] = ["PLFABR"]
    assert "CHDAAE" not in {a["id"] for a in A.allocate_from_leaves(fx.model())}


# ---------------------------------------------------------------------------------------------- ADA.R105

def test_interaction_of_ps_and_pl_allocated_to_their_interface(fx):
    t = fx.model().tree
    assert A.allocate_system(t, ["PSPROC", "PLFABR"], interaction=True) == ["PSPLIF"]
    assert A.allocate_system(t, ["PSPROC", "PLFABR"], interaction=False) == ["PSPROC", "PLFABR"]
    with pytest.raises(Refused):
        A.allocate_system(t, ["PLFABR", "CLKDEV"], interaction=True)


def test_fixture_allocations_follow_the_rule(fx):
    m = fx.model()
    assert m.by["REQAAC"]["allocated-to"] == ["PSPLIF"], "the interaction of the PL and the PS"
    assert m.by["REQAAE"]["allocated-to"] == ["PSPROC", "PLFABR"], "several elements, each by a link"


# ---------------------------------------------------------------------------------------------- ADA.R110 basis

def test_basis_set_by_script(fx):
    fx.item("PLRAAF")["basis"] = "derived"
    fx.item("PLRAAG")["basis"] = "placed"
    m = fx.model()
    assert A.set_basis(m) == {"PLRAAF": "placed", "PLRAAG": "derived"}
    fx.item("PLRAAF")["derives-from"] = ["REQAAB"]
    m = fx.model()
    assert A.set_basis(m) == {"PLRAAG": "derived"} and m.by["PLRAAF"]["basis"] == "derived"
    assert m.by["PLRAAF"]["source"][0]["role"] == "placed", "the anchor is kept"


def test_candidate_derived_only_at_its_own_level_stays_placed(fx):
    fx.item("PLRAAF")["derives-from"] = ["DECPAA"]
    m = fx.model()
    A.set_basis(m)
    assert m.by["PLRAAF"]["basis"] == "placed"


# ---------------------------------------------------------------------------------------------- git helpers

def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def as_repo(project):
    git(project, "init", "-q", "-b", "main")
    git(project, "config", "user.email", "fixture@example.invalid")
    git(project, "config", "user.name", "fixture")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "fixture")
    return project


def on_branch(project, branch, rel, text):
    git(project, "checkout", "-q", "-b", branch)
    p = project / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", f"on {branch}")
    git(project, "checkout", "-q", "main")


# ---------------------------------------------------------------------------------------------- ADA.R54 numbering

def test_issue_number_after_every_issues_file_and_run_branch(project):
    as_repo(project)
    on_branch(project, "run-syr", "syr/issues.md", (project / "syr/issues.md").read_text() + "| ISS-31 | Q? | split | "
              "project authority | open | |\n")
    cfg = config(project)
    nums = A.IssueNumbers(project, cfg)
    assert max(nums.used) == 31 and any("run-syr:" in w for w in nums.used[31])
    store = Store(project, cfg)
    iss = nums.raise_issue(store, "Does the drain state end on a timeout?", "check modes")
    assert iss == "ISS-32"
    rows = (project / "architecture/widget/issues.md").read_text().splitlines()
    assert rows[-1] == "| ISS-32 | Does the drain state end on a timeout? | check modes | project authority | open |  |"
    assert store.trace[0][0] == "architecture/widget/issues.md"


def test_issue_number_without_branches_reads_the_files(project):
    cfg = config(project)
    cfg["namespace"]["open_runs"] = []
    assert A.IssueNumbers(project, cfg).next_free() == "ISS-25"


def test_unreadable_open_run_branch_refused(project):
    as_repo(project)
    with pytest.raises(Refused):
        A.IssueNumbers(project, config(project))


# ---------------------------------------------------------------------------------------------- ADA.R7 identifiers

def test_identifiers_avoid_the_namespace_and_are_seeded(project):
    cfg = config(project)
    taken = I.namespace(project, cfg, project_run=False)
    for x in ("RSVAAA", "KEYAAA", "OTHAAA", "PLRAAA", "CARDSY", "GAINLL", "PSGAAA"):
        assert x in taken, x
    a, b = I.Drawer(7, taken).take(50), I.Drawer(7, taken).take(50)
    assert a == b and not set(a) & set(taken) and len(set(a)) == 50
    assert all(I.WORD.fullmatch(x) for x in a)
    assert I.Drawer(8, taken).take(5) != a[:5]


def test_identifier_taken_on_another_run_branch_refused(project):
    as_repo(project)
    cfg = config(project)
    on_branch(project, "run-syr", "syr/stated/reserved.yaml", "reserved: []\n")  # the branch exists
    taken = I.namespace(project, cfg)
    first = I.Drawer(7, taken).draw()
    git(project, "checkout", "-q", "run-syr")
    (project / "syr/stated/reserved.yaml").write_text(f"reserved:\n- {{id: {first}, file: syr/graph/x.yaml}}\n")
    git(project, "commit", "-q", "-am", "taken on the run branch")
    git(project, "checkout", "-q", "main")
    taken2 = I.namespace(project, cfg)
    assert first in taken2 and taken2[first] == ["run-syr:syr/stated/reserved.yaml"]
    assert first not in I.Drawer(7, taken2).take(200)


# ---------------------------------------------------------------------------------------------- ADA.R4, ADA.R5 writes

@pytest.mark.parametrize("rel,why", [
    ("syr/product-tree.yaml", "ADA.R5"), ("syr/issues.md", "ADA.R5"), ("syr/graph/other-system.yaml", "ADA.R5"),
    ("syr/stated/reserved.yaml", "ADA.R5"), ("existing/arch/main.md", "ADA.R5"), ("sources/spec.pdf", "ADA.R5"),
    ("architecture/config.yaml", "ADA.R4"), ("architecture/other/views/budgets.md", "ADA.R4"),
    ("tools/x.py", "ADA.R4"), ("../outside.md", "inside the project"), ("spec/unknown/spec.yaml", "ADA.R4"),
])
def test_write_outside_the_tree_refused(project, rel, why):
    store = Store(project, config(project))
    with pytest.raises(Refused, match=why.replace(".", r"\.")):
        store.write(rel, "x")
    assert store.trace == []


def _digests(root):
    return {str(p.relative_to(root)): sha256_bytes(p.read_bytes()) for p in sorted(root.rglob("*")) if p.is_file()}


def test_write_trace_of_generate_only_in_the_tree(project, tmp_path):
    cfg = config(project)
    before = _digests(project)
    store = generate_all(project, cfg, out=tmp_path / "out")
    assert store.trace, "the generators wrote"
    patterns = Store(project, cfg).patterns
    for rel, _ in store.trace:
        assert any(p.match(rel) for p in patterns), rel
        assert not rel.startswith(("syr/", "existing/", "sources/")), rel
    assert _digests(project) == before, "under --out nothing is written in the project"


def test_generate_in_the_project_touches_no_syr_file(project):
    cfg = config(project)
    protected = {k: v for k, v in _digests(project).items()
                 if k.startswith(("syr/", "existing/", "regs/", "plm/")) or k == "architecture/config.yaml"}
    store = generate_all(project, cfg)
    after = _digests(project)
    assert {k: after[k] for k in protected} == protected
    assert {r for r, _ in store.trace} >= {"spec/gain/spec.yaml", "spec/tone/spec.yaml"}


# ---------------------------------------------------------------------------------------------- ADA.R126 instances

def test_type_and_instance_elements_written_from_the_configuration(fx, tmp_path):
    cfg = load_yaml(FIX / "architecture/config.yaml")
    adds = copy.deepcopy(fx.adds)
    adds["items"] = [i for i in adds["items"] if i["id"] not in ("GAINLL", "GAINRR")]
    tree = Tree(fx.tree, [adds])
    out, new = A.write_instances(cfg, tree, adds, I.Drawer(7, set(tree.by)))
    t = Tree(fx.tree, [out])
    insts = sorted(t.instances_of("GAINPL"), key=lambda e: e["key"])
    assert [(e["key"], e["role"], e["instance-of"]) for e in insts] == [
        ("gain_l", "left channel", "GAINPL"), ("gain_r", "right channel", "GAINPL")]
    assert [e["id"] for e in insts] == sorted(new, key=lambda x: [e["id"] for e in insts].index(x))
    again, new2 = A.write_instances(cfg, t, out, I.Drawer(7, set(t.by)))
    assert new2 == [], "an instance already there is not written again"
    assert schema_errors(out, "tree-additions") == []
    assert all(e.get("owner") == "PLA" for e in insts), "AD §7 Instances: at level pl, owner PLA"
    # its output passes tree-form, the clean fixture with the instance elements written by the script
    from archdef.checks import rules as R
    fx.adds = out
    fails = R.check_tree_form(fx.inputs(tmp_path))
    assert [f for f in fails if any(n in str(f) for n in new)] == [], "no tree-form failure on an element written"


def test_an_element_of_the_tree_with_an_instance_key_is_that_instance_element(fx, tmp_path):
    """CA-3 defect 2: the project's tree already holds an element with the key of an instance (without `instance-of`):
    the prepare stage takes it as the instance element, links it `instance-of` the type element (a field added by
    identifier: the approved file unchanged) and names it in its summary; no second element with the key."""
    cfg = load_yaml(FIX / "architecture/config.yaml")
    approved = copy.deepcopy(fx.tree)
    approved["items"].append({"id": "GAINLX", "kind": "element", "name": "Gain stage, left", "level": "pl",
                              "key": "gain_l", "origin": "developed", "owner": "PLA", "parent": "PLFABR"})
    adds = copy.deepcopy(fx.adds)
    adds["items"] = [i for i in adds["items"] if i["id"] not in ("GAINLL", "GAINRR")]
    tree = Tree(approved, [adds])
    adopted = []
    out, new = A.write_instances(cfg, tree, adds, I.Drawer(7, set(tree.by)), adopted)
    assert adopted == ["GAINLX"] and len(new) == 1
    assert out["fields"]["GAINLX"] == {"instance-of": "GAINPL", "role": "left channel"}
    assert schema_errors(out, "tree-additions") == []
    t = Tree(approved, [out])
    assert sorted((e["key"], e["id"] == "GAINLX") for e in t.instances_of("GAINPL")) == [
        ("gain_l", True), ("gain_r", False)]
    assert [i for i in t.items if i.get("key") == "gain_l"] == [t.by["GAINLX"]]
    from archdef.checks import rules as R
    fx.tree, fx.adds = approved, out
    fails = R.check_tree_form(fx.inputs(tmp_path))
    assert not [f for f in fails if "gain_l" in str(f) or "GAINLX" in str(f)], fails
    # the system level's prepare stage does it and reports it in its summary
    from types import SimpleNamespace
    import yaml
    from archdef import levels as L
    (tmp_path / "syr").mkdir(exist_ok=True)
    (tmp_path / cfg["tree"]).write_text(yaml.safe_dump(approved, sort_keys=False))
    lv = SimpleNamespace(level="system", cfg=cfg, store=SimpleNamespace(project=tmp_path))
    mg = SimpleNamespace(tree=copy.deepcopy(adds), drawer=I.Drawer(7, set(tree.by)))
    r = L.Level.prepare(lv, mg)
    assert r["elements of the tree used as instance elements"] == ["GAINLX"] and len(r["instance elements written"]) == 1
    assert mg.tree["fields"]["GAINLX"]["instance-of"] == "GAINPL"


def test_two_elements_with_one_key_refused_by_tree_form(fx, tmp_path):
    from archdef.checks import rules as R
    fx.adds = copy.deepcopy(fx.adds)
    fx.adds["items"].append({"id": "GAINLZ", "kind": "element", "name": "Gain stage, left again", "level": "pl",
                             "key": "gain_l", "origin": "developed", "owner": "PLA", "parent": "PLFABR"})
    fails = [m for _, m in R.check_tree_form(fx.inputs(tmp_path)) if "key gain_l" in m]
    assert fails and "GAINLL" in fails[0] and "GAINLZ" in fails[0], fails


def test_type_element_written_where_the_tree_lacks_it(fx):
    cfg = copy.deepcopy(load_yaml(FIX / "architecture/config.yaml"))
    cfg["thread"]["modules"].append({"key": "mixer", "name": "Mixer", "instances": [{"name": "mix_a", "role": "first"}]})
    tree = Tree(fx.tree, [fx.adds])
    out, new = A.write_instances(cfg, tree, fx.adds, I.Drawer(7, set(tree.by)))
    t = Tree(fx.tree, [out])
    typ = t.by_key["mixer"]
    assert typ["parent"] == "PLFABR" and t.is_pl_module(typ)
    assert [e["key"] for e in t.instances_of(typ["id"])] == ["mix_a"]
    assert len(new) == 2
