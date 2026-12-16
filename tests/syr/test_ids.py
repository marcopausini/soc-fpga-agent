"""Identifiers (SYRA.R183) and the seeding of `reserved.yaml` from Git history (SYRA.R206).

Test cases: TC-116 (the identifiers of a split reply of 40 keys, drawn as the split will draw them), TC-165 (the
seeding; `graph.id` on the result is the checks' part: here every reserved identifier is shown held by no file)."""
import re

from syr import ids as I
from syr.common import dump_yaml

PATTERN = re.compile(r"^[A-Z2-9]{6}$")


def first_draws(seed, n):
    d = I.Drawer(seed, set())
    return [d.draw() for _ in range(n)]


def test_tc_116_identifiers(project, tmp_path):
    """TC-116 (SYRA.R183): each new identifier matches the pattern, is unique, and is in none of the passage index, the
    graph files, `reserved.yaml`, the product-tree file, the `namespace` files and the files of the base branch; each
    key keeps its identifier on a rerun; the same identifiers with the same seed; under `--out` in a folder that is no
    Git work tree, the working files read and no failure for the base branch."""
    seed = 7
    nat = first_draws(seed, 4)  # what the generator would give first, with nothing used
    project.write_yaml("syr/stated/reserved.yaml", {"reserved": [{"id": nat[0], "file": "syr/graph/old.yaml", "date": "2026-01-01"}]})
    arch = project.yaml("syr/graph/architecture.yaml")
    arch["nodes"][0]["id"] = nat[1]
    project.write_yaml("syr/graph/architecture.yaml", arch)
    project.commit_all("reserved and namespace")
    project.git("checkout", "-q", "main")  # an identifier held only on the base branch
    project.write_yaml("syr/graph/io.yaml", {"header": {}, "rows": [{"id": nat[2]}]})
    project.commit_all("base only")
    project.git("checkout", "-q", "run")

    s = project.store()
    used = I.used_ids(s)
    tree_ids = {i["id"] for i in project.yaml("syr/tree/product-tree.yaml")["items"]}
    passage_ids = {p["id"] for p in project.yaml("syr/stated/passages.yaml")["passages"]}
    assert {nat[0], nat[1], nat[2]} <= set(used) and tree_ids <= set(used) and passage_ids <= set(used)
    assert "DRAFTE" in used  # every item of the product tree (SYRA.R204)
    assert any(w.startswith("main:") for w in used[nat[2]])

    keys = [f"split-1/{k}" for k in range(40)]
    run_a = project.calls / "split" / "1"
    got = I.new_ids(s, run_a, seed).assign(keys)
    vals = list(got.values())
    assert all(PATTERN.fullmatch(v) for v in vals) and len(set(vals)) == 40
    assert not set(vals) & set(used)
    assert vals[0] == nat[3]  # the first three draws were used: skipped

    project.write_yaml("syr/graph/io.yaml", {"header": {}, "rows": [{"id": v} for v in vals[:5]]})  # the run wrote some
    again = I.new_ids(project.store(), run_a, seed).assign(keys)
    assert again == got  # rerun: each key keeps its identifier (keymap.yaml)
    project.path("syr/graph/io.yaml").unlink()

    run_b = project.calls / "split" / "other"
    assert I.new_ids(project.store(), run_b, seed).assign(keys) == got  # same inputs, same seed

    out = tmp_path / "out"  # no Git work tree: the base branch is not read
    so = project.store(out=out)
    assert not so.reads_base
    used_out = I.used_ids(so)
    assert nat[2] not in used_out and nat[0] in used_out
    assert I.new_ids(so, tmp_path / "calls-out" / "split" / "1", seed).assign(keys[:3])


def test_tc_116_keymap_file(project):
    """The key map of a run folder (SYRA.R183): `keymap.yaml`, key -> identifier."""
    rd = project.calls / "split" / "1"
    ids = I.new_ids(project.store(), rd, 3)
    a = ids.get("split-1/a")
    assert I.load_keymap(rd / "keymap.yaml") == {"split-1/a": a}


def test_tc_165_reserve_history(project):
    """TC-165 (SYRA.R206): a graph file removed in an earlier commit and one held on another branch only: the removed
    file's identifiers reserved; none that a working file or a branch head holds; the second run adds none."""
    project.write_yaml("syr/graph/none.yaml", {"header": {}, "rows": [{"id": "GONEA2", "subrequirements": [{"id": "GONEB3"}]}]})
    project.commit_all("an earlier graph file")
    project.git("rm", "-q", "syr/graph/none.yaml")
    project.git("commit", "-q", "-m", "removed")
    project.git("checkout", "-q", "-b", "side")
    project.write_yaml("syr/graph/power.yaml", {"header": {}, "rows": [{"id": "SIDEA2"}]})
    project.commit_all("held on a branch only")
    project.git("checkout", "-q", "run")

    s = project.store()
    held = I.held_ids(s)  # what a working file or a branch head holds (what graph.id reads)
    assert not {"GONEA2", "GONEB3"} & held and "SIDEA2" in held
    added = I.reserve_history(s, "2026-12-14")
    s.flush()
    res = project.yaml("syr/stated/reserved.yaml")["reserved"]
    assert {r["id"] for r in res} == {"GONEA2", "GONEB3"} == set(added)
    assert all(r["file"] == "syr/graph/none.yaml" and r["date"] == "2026-12-14" for r in res)
    s2 = project.store()
    assert I.reserve_history(s2, "2026-12-15") == []
    s2.flush()
    assert project.yaml("syr/stated/reserved.yaml")["reserved"] == res


def test_reserve_of_removed_files(project):
    """`ids.reserve` (SYRA.R114, SYRA.R170, SYRA.R173): identifiers added once with their file and date."""
    s = project.store()
    assert I.reserve(s, [("AAAAA2", "syr/stated/graph.yaml"), ("AAAAA3", "syr/stated/graph.yaml")], "2026-12-14") == ["AAAAA2", "AAAAA3"]
    assert I.reserve(s, [("AAAAA2", "syr/stated/graph.yaml")], "2026-12-14") == []
    s.flush()
    assert dump_yaml(project.yaml("syr/stated/reserved.yaml")).count("AAAAA2") == 1
