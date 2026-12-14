"""Project file access (specification §2.2, SYRA.R97, SYRA.R218, SYRA-17 b).

Test cases: TC-136, the store's part (what is written, copied and removed under `--out`; the full fake run of the
case is run once the commands are built), and the store's part of TC-144 (a file neither the tree of §2.2 nor §3.9
names is never written)."""
import hashlib

import pytest

from syr.common import Refused
from syr.store import REMOVED, Store, glob_match


def snapshot(root):
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and ".git" not in p.relative_to(root).parts}


def test_tc_136_out_copies_and_removals(project, tmp_path):
    """TC-136 (SYRA.R97, SYRA.R218): under `--out`, only files under the folder change; each file of the tree that the
    project holds is copied there before the first write to it, the project's entries kept; a file only the project
    holds is not removed, but named in the folder's `syr/removed.yaml` and in the summary, and read as absent; no
    commit."""
    for rel, text in (("syr/rulings.yaml", "rulings:\n- {id: R1, gate: g, question: Q1, items: [], answer: a, date: d, applied: recorded}\n"),
                      ("syr/stated/reserved.yaml", "reserved:\n- {id: KEEPA2, file: f, date: d}\n"),
                      ("syr/graph/issues.yaml", "issues:\n- {id: KEEPB3}\n")):
        project.write(rel, text)
    project.commit_all("files only the project holds")
    head, before = project.head(), snapshot(project.root)
    out = tmp_path / "out"
    s = project.store(out=out)
    for rel, key in (("syr/rulings.yaml", "rulings"), ("syr/stated/reserved.yaml", "reserved"), ("syr/graph/issues.yaml", "issues")):
        d = s.read_yaml(rel)
        d[key].append({"id": "NEWAA2"})
        s.write_yaml(rel, d)
    s.write_text("syr/issues.md", s.read_text("syr/issues.md") + "| ISS-14 | new | test | project authority | open | |\n")
    s.remove("syr/pilot/split-tree/split-tree.yaml")
    assert s.exists("syr/stated/reserved.yaml") and not s.exists("syr/pilot/split-tree/split-tree.yaml")  # staged reads
    written = s.flush()
    assert set(written) == {"syr/rulings.yaml", "syr/stated/reserved.yaml", "syr/graph/issues.yaml", "syr/issues.md",
                            "syr/pilot/split-tree/split-tree.yaml"}
    assert snapshot(project.root) == before and project.head() == head
    for rel, kept in (("syr/rulings.yaml", "R1"), ("syr/stated/reserved.yaml", "KEEPA2"), ("syr/graph/issues.yaml", "KEEPB3"),
                      ("syr/issues.md", "ISS-12")):
        text = (out / rel).read_text()
        assert kept in text and ("NEWAA2" in text or "ISS-14" in text), rel
    assert (out / REMOVED).read_text() == "removed:\n- syr/pilot/split-tree/split-tree.yaml\n"
    assert s.removals == [("syr/pilot/split-tree/split-tree.yaml",
                           "only the project holds it: not removed, named in syr/removed.yaml under --out")]
    later = Store(project.root, out)
    later.cfg = s.cfg
    assert not later.exists("syr/pilot/split-tree/split-tree.yaml")  # read as absent by the later commands
    assert later.read_yaml("syr/pilot/split-tree/split-tree.yaml") is None
    assert later.exists("syr/stated/graph.yaml")


def test_tc_136_removal_of_a_file_under_out(project, tmp_path):
    """SYRA.R218: a file the folder holds is removed under the folder; the project's own file, if any, is hidden."""
    out = tmp_path / "out"
    (out / "syr" / "stated").mkdir(parents=True)
    (out / "syr/stated/graph.yaml").write_bytes(project.path("syr/stated/graph.yaml").read_bytes())  # a copy in the folder
    s = project.store(out=out)
    s.remove("syr/stated/graph.yaml")
    s.flush()
    assert not (out / "syr/stated/graph.yaml").exists() and project.path("syr/stated/graph.yaml").exists()
    assert not s.exists("syr/stated/graph.yaml")


def test_tc_136_project_run_writes_in_the_project(project):
    s = project.store()
    s.write_text("syr/views.md", "# Views\n")
    s.remove("syr/stated/graph.yaml")
    assert s.flush() == ["syr/views.md", "syr/stated/graph.yaml"]
    assert project.read("syr/views.md") == "# Views\n" and not project.path("syr/stated/graph.yaml").exists()
    assert s.take_touched() == ["syr/views.md", "syr/stated/graph.yaml"] and s.take_touched() == []


@pytest.mark.parametrize("rel", ["sources/spec.html", "syr/tree/product-tree.yaml", "syr/areas/areas.yaml", "syr/config.yaml",
                                 "syr/answers/items-2.1.md", "syr/graph/architecture.yaml", "syr/graph/3.yaml", "notes.txt",
                                 "syr/review/sub/page.md", "syr/areas/compare/1/other.yaml", "../outside.md"])
def test_tc_136_refused_writes(project, rel):
    """SYRA.R97, SYRA-17 b, SYRA.R174: a write to a source, the approved product-tree file, the functional-area file,
    the configuration, an answers file, a graph file the list does not name, or any file outside the tree of §2.2:
    refused, nothing written."""
    s = project.store()
    with pytest.raises(Refused):
        s.write_text(rel, "x\n")
    assert s.pending() == []


def test_tc_136_allowed_writes(project):
    s = project.store()
    for rel in ("syr/rulings.yaml", "syr/stated/passages.yaml", "syr/stated/reserved.yaml", "syr/views.md", "syr/issues.md",
                "syr/review/items-2.1.md", "syr/review/items-2.1.yaml", "syr/areas/compare/2/proposal.yaml",
                "syr/areas/compare/2/gate.md", *s.graph_files()):
        s.write_text(rel, "x\n")
    with pytest.raises(Refused):
        s.write_text("syr/areas/areas.yaml", "x\n")
    s.allow_areas()  # SYRA.R220
    s.write_text("syr/areas/areas.yaml", "x\n")
    with pytest.raises(Refused):
        s.remove("syr/issues.md")  # removals: only the files §3.9 names
    s.remove("syr/graph/3.yaml")  # earlier.graphs (SYRA.R173)
    s.discard()


def test_glob_match():
    assert glob_match("syr/graph/architecture.yaml", "syr/graph/*.yaml")
    assert not glob_match("syr/graph/sub/a.yaml", "syr/graph/*.yaml")
    assert glob_match("syr/a.yaml", "syr/**/*.yaml") and glob_match("syr/x/y/a.yaml", "syr/**/*.yaml")
