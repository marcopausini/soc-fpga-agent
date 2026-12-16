"""Checks of the product-tree file (specification §3.3) on the made-up project's tree, each test seeding its bad input;
and `syr check tree <file>`.

Test cases: TC-13, TC-14, TC-15, TC-16, TC-17, TC-18, TC-19, TC-168 (the `tree.*` part)."""
import pytest

from support_i2b import edit, fails, lines, run_checks
from syr.common import sha256_bytes

TREE = "syr/tree/product-tree.yaml"


def item(t, i):
    return next(x for x in t["items"] if x["id"] == i)


def tree_fails(project, names=None):
    f, _ = run_checks(project, "tree", names)
    return fails(f)


def guide_pdf(project, rel="sources/guide.pdf"):
    """A made-up guide of three pages: page 1 the block diagram, page 2 the components, one phrase broken by a hyphen
    at a line end, page 3 the fan. Added to the documents of the tree with its SHA-256."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    p = project.path(rel)
    c = canvas.Canvas(str(p), pagesize=A4, invariant=1)
    for lines_ in (["DUT block diagram"],
                   ["Components", "Control logic", "Power monitor", "The power moni-", "tor watches the supply."],
                   ["Fan"]):
        y = 780
        for ln in lines_:
            c.drawString(72, y, ln)
            y -= 20
        c.showPage()
    c.save()
    edit(project, TREE, lambda t: t["documents"].__setitem__(
        "guide", {"file": rel, "sha256": sha256_bytes(p.read_bytes()), "form": "pdf"}))


def test_fixture_tree_passes(project, capsys):
    """The made-up tree: every product-tree check OK, the draft element counted as information; exit 0."""
    capsys.readouterr()
    assert project.syr("check", "tree", TREE) == 0
    out = capsys.readouterr().out
    for c in ("tree.schema", "tree.id", "tree.soi", "tree.parent", "tree.ends", "tree.owner", "tree.document",
              "tree.source", "tree.lists"):
        assert f"OK {c}" in out or f"INFO {c}" in out, c
    assert "INFO tree.schema: 1 items of the product-tree file are not approved and not read (SYRA.R204)" in out
    assert "FAIL" not in out


def test_check_tree_on_a_file_on_disk(project, tmp_path, capsys):
    """`syr check tree <file>` on a file outside the project tree: its failures reported, exit 2."""
    t = project.yaml(TREE)
    item(t, "DEVCTL").pop("origin")
    other = tmp_path / "tree.yaml"
    from syr.common import dump_yaml
    other.write_text(dump_yaml(t), encoding="utf-8")
    capsys.readouterr()
    assert project.syr("check", "tree", other) == 2
    out = capsys.readouterr().out
    assert "FAIL tree.schema: items.4.origin (DEVCTL): 'origin' is a required property" in out


def test_tc_13_schema_and_id(project):
    """TC-13 (`tree.schema`, `tree.id`, SYRA.R74): an element without `origin`; an identifier twice."""
    edit(project, TREE, lambda t: (item(t, "DEVCTL").pop("origin"), t["items"].append(dict(item(t, "EXTPSU"), name="Second supply"))))
    got = tree_fails(project, ["tree.schema", "tree.id"])
    assert got == ["FAIL tree.schema: items.4.origin (DEVCTL): 'origin' is a required property",
                   "FAIL tree.id: EXTPSU used 2 times"]


@pytest.mark.parametrize("seed,expect", [
    ("none", "FAIL tree.soi: 0 elements are the system of interest, expected 1"),
    ("two", "FAIL tree.soi: 2 elements are the system of interest, expected 1"),
    ("soi-parent", "FAIL tree.soi: SYSDUT: the system of interest has a parent"),
    ("missing", "FAIL tree.parent: DEVCTL: parent NOSUCH missing"),
    ("cycle", "FAIL tree.parent: cycle of parents: DEVCTL -> DEVPWR -> DEVCTL"),
    ("unreached", "FAIL tree.parent: DEVLOS: no parent; the chain does not reach the system of interest"),
])
def test_tc_14_soi_and_parent(project, seed, expect):
    """TC-14 (`tree.soi`, `tree.parent`): no system of interest; two; one with a parent; a missing parent; a parent
    cycle; a chain not reaching the system of interest: each fails."""
    src = [{"doc": "spec", "quote": "This document specifies the DUT.", "section": "1.1"}]

    def seed_fn(t):
        if seed == "none":
            item(t, "SYSDUT").pop("soi")
        elif seed == "two":
            t["items"].append({"id": "SYSTWO", "kind": "element", "name": "Second", "soi": True, "origin": "off-the-shelf", "sources": src})
        elif seed == "soi-parent":
            item(t, "SYSDUT")["parent"] = "DEVCTL"
        elif seed == "missing":
            item(t, "DEVCTL")["parent"] = "NOSUCH"
        elif seed == "cycle":
            item(t, "DEVCTL")["parent"] = "DEVPWR"
            item(t, "DEVPWR")["parent"] = "DEVCTL"
        elif seed == "unreached":
            t["items"].append({"id": "DEVLOS", "kind": "element", "name": "Loose", "origin": "developed", "sources": src})
            t["items"].append({"id": "DEVLS2", "kind": "element", "name": "Under loose", "origin": "developed",
                               "parent": "DEVLOS", "sources": src})
    edit(project, TREE, seed_fn)
    got = tree_fails(project, ["tree.soi", "tree.parent"])
    assert expect in got, got
    if seed != "none":  # with no system of interest, the former one also has no parent
        assert len(got) == 1, got


FLOW = [{"kind": "data", "item": "test data"}]


def test_tc_15_ends(project):
    """TC-15 (`tree.ends`): an interface with a missing end; with equal ends; with two external ends."""
    src = [{"doc": "spec", "quote": "The DUT has a host link and two serial ports.", "section": "2"}]
    edit(project, TREE, lambda t: t["items"].extend([
        {"id": "IFONE2", "kind": "interface", "name": "One end", "ends": ["SYSDUT"], "flow_items": FLOW, "sources": src},
        {"id": "IFSAME", "kind": "interface", "name": "Same", "ends": ["SYSDUT", "SYSDUT"], "flow_items": FLOW, "sources": src},
        {"id": "IFEXTS", "kind": "interface", "name": "Outside", "ends": ["EXTHST", "EXTPSU"], "flow_items": FLOW, "sources": src}]))
    assert tree_fails(project, ["tree.ends"]) == [
        "FAIL tree.ends: IFONE2: an end missing (SYSDUT)", "FAIL tree.ends: IFSAME: both ends are SYSDUT",
        "FAIL tree.ends: IFEXTS: both ends are external"]


def test_tc_16_owner(project):
    """TC-16 (`tree.owner`): `owner: SYA` on a given element; `owner: SYR` on a developed element. The draft element's
    `owner: SYR` is not read (SYRA.R204)."""
    edit(project, TREE, lambda t: (item(t, "SYSDUT").__setitem__("owner", "SYA"), item(t, "DEVCTL").__setitem__("owner", "SYR")))
    assert tree_fails(project, ["tree.owner"]) == [
        "FAIL tree.owner: SYSDUT: an owner on an item that is not a developed element (interim, finding M4)",
        "FAIL tree.owner: DEVCTL: owner 'SYR' is not SYA (interim, finding M7)"]


def test_tc_17_document(project):
    """TC-17 (`tree.document`): a document whose SHA-256 differs by one character; a document missing."""
    def seed(t):
        s = t["documents"]["spec"]["sha256"]
        t["documents"]["spec"]["sha256"] = s[:-1] + ("0" if s[-1] != "0" else "1")
        t["documents"]["gone"] = {"file": "sources/gone.pdf", "sha256": "0" * 64, "form": "pdf"}
    edit(project, TREE, seed)
    assert tree_fails(project, ["tree.document"]) == [
        "FAIL tree.document: spec: SHA-256 of sources/spec.html differs", "FAIL tree.document: gone: sources/gone.pdf missing"]


def test_tc_17_issues_document_not_fingerprinted(project):
    """`tree.document`: a document of form `issues` grows by design; a changed SHA-256 is not a failure (ISS-347 of the
    first project); a missing one is."""
    def seed(t):
        t["documents"]["log"] = {"file": "syr/config.yaml", "sha256": "0" * 64, "form": "issues"}
        t["documents"]["lost"] = {"file": "syr/lost.md", "sha256": "0" * 64, "form": "issues"}
    edit(project, TREE, seed)
    assert tree_fails(project, ["tree.document"]) == ["FAIL tree.document: lost: syr/lost.md missing"]


def test_tc_18_source(project):
    """TC-18 (`tree.source`): an HTML quote outside its section; a PDF phrase on another page than cited; an unknown issue
    number; an issue quote not in its row: one failure each; the phrase broken by a hyphen at a line end passes, as do
    a closed issue whose answer holds the quote."""
    guide_pdf(project)

    def seed(t):
        t["documents"]["issues"] = {"file": "syr/issues.md", "sha256": sha256_bytes(project.path("syr/issues.md").read_bytes()),
                                    "form": "issues"}
        item(t, "EXTHST")["sources"][0]["section"] = "4"  # the quote is in section 2
        item(t, "DEVPWR")["sources"] += [
            {"doc": "guide", "quote": "The power monitor watches the supply.", "page": 2},  # hyphen at a line end
            {"doc": "guide", "quote": "Power monitor", "page": 3}]
        item(t, "EXTPSU")["sources"] += [{"doc": "issues", "quote": "No spare port.", "issue": "ISS-6"},
                                         {"doc": "issues", "quote": "x", "issue": "ISS-99"},
                                         {"doc": "issues", "quote": "A spare port.", "issue": "ISS-8"}]
    edit(project, TREE, seed)
    assert tree_fails(project, ["tree.source"]) == [
        "FAIL tree.source: EXTHST source spec: quote not in a passage of section 4",
        "FAIL tree.source: EXTPSU source issues: issue ISS-99 unknown",
        "FAIL tree.source: EXTPSU source issues: quote not in the answer of ISS-8",
        "FAIL tree.source: DEVPWR source guide: phrase not on page 3"]


def test_tc_19_lists(project):
    """TC-19 (`tree.lists`): an entry neither covered nor excluded; an entry whose name is not on its page: one failure
    each; with the guide, the entries on their pages pass."""
    guide_pdf(project)
    lists = project.yaml("syr/tree/guide-lists.yaml")
    lists["entries"] += [{"list": "components", "name": "Clock chip", "page": 2},
                         {"list": "components", "name": "Power monitor", "page": 1, "covered_by": ["DEVPWR"]}]
    project.write_yaml("syr/tree/guide-lists.yaml", lists)
    assert tree_fails(project, ["tree.lists"]) == [
        "FAIL tree.lists: components: 'Clock chip' not on page 2 of the guide",
        "FAIL tree.lists: components: 'Clock chip' neither covered by an item nor excluded with a reason",
        "FAIL tree.lists: components: 'Power monitor' not on page 1 of the guide"]


def test_tc_168_draft_element_not_read(project):
    """TC-168, the `tree.*` part (SYRA.R204): the draft element, seeded with faults of every check, is in no `tree.*`
    result other than `tree.id`; its count listed as information."""
    def seed(t):
        d = item(t, "DRAFTE")
        d.pop("origin")
        d.update({"parent": "NOSUCH", "soi": True, "owner": "SYR"})
        d["sources"] = [{"doc": "spec", "quote": "No such quote.", "section": "4"}]
        t["items"].append({"id": "DRAFTE", "kind": "interface", "name": "Draft twice", "ends": ["DRAFTE"], "status": "draft",
                           "sources": [{"doc": "nodoc", "quote": "x"}]})
    edit(project, TREE, seed)
    f, rep = run_checks(project, "tree")
    assert fails(f) == ["FAIL tree.id: DRAFTE used 2 times"]
    assert lines(f, "tree.schema", "INFO") == [
        "INFO tree.schema: 2 items of the product-tree file are not approved and not read (SYRA.R204)"]
    assert [ln for ln in rep.splitlines() if "DRAFTE" in ln] == ["FAIL tree.id: DRAFTE used 2 times"]


def test_level(project):
    """`tree.level` (process.md §3 rule 2): an element whose parent is a first-level element fails."""
    src = [{"doc": "spec", "quote": "The DUT has a host link and two serial ports.", "section": "2"}]
    edit(project, TREE, lambda t: t["items"].append(
        {"id": "DEEPEL", "kind": "element", "name": "Deep", "origin": "developed", "parent": "DEVCTL", "sources": src}))
    assert tree_fails(project, ["tree.level"]) == ["FAIL tree.level: DEEPEL: element below the first level (parent DEVCTL)"]


def test_delegation(project):
    """`tree.delegation`: delegated with no end the system of interest; delegated to an external system."""
    src = [{"doc": "spec", "quote": "The DUT has a host link and two serial ports.", "section": "2"}]
    edit(project, TREE, lambda t: t["items"].extend([
        {"id": "IFDEL1", "kind": "interface", "name": "Inner", "ends": ["DEVCTL", "EXTHST"], "flow_items": FLOW,
         "delegated_to": ["DEVPWR"], "sources": src},
        {"id": "IFDEL2", "kind": "interface", "name": "To outside", "ends": ["SYSDUT", "EXTPSU"], "flow_items": FLOW,
         "delegated_to": ["EXTHST"], "sources": src}]))
    assert tree_fails(project, ["tree.delegation"]) == [
        "FAIL tree.delegation: IFDEL1: delegated, but no end is the system of interest",
        "FAIL tree.delegation: IFDEL2: delegated to EXTHST, not an element of the first level"]


def test_flow_items_required(project):
    """`tree.schema`: an interface without flow items fails."""
    edit(project, TREE, lambda t: [i.pop("flow_items") for i in t["items"] if i["id"] == "IFHOST"])
    got = tree_fails(project, ["tree.schema"])
    assert any("IFHOST" in g and "flow_items" in g for g in got), got
