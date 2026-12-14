"""Configuration and start of a command (specification §2.3, SYRA.R6, SYRA.R73, SYRA.R100, SYRA.R102), the graph
file list (SYRA-17 b), and the data-form schemas of §2.4 on the seeds of the schema test cases.

Test cases: TC-27 (configuration part and the store's refusal of an unlisted graph file), TC-138, TC-139 (the
configuration's part), and the schema part of TC-13, TC-91, TC-100 (their checks are built with the checks)."""
import copy

import pytest

from syr import config as CF
from syr.common import Refused
from syr.forms import schema_errors
from syr.store import Store


def nothing_written(project):
    """No run folder, no lock, no change of the project."""
    return list(project.calls.iterdir()) == [] and project.git("status", "--porcelain") == ""


def test_fixture_configuration_passes(project, capsys):
    assert project.syr("config", "--check") == 0
    assert "OK config" in capsys.readouterr().out
    assert nothing_written(project)


@pytest.mark.parametrize("command", [("config", "--check"), ("split", "--all"), ("import",)])
def test_tc_27_configuration_refused(project, capsys, command):
    """TC-27: a wrong source SHA-256, a missing path, no `effort`: exit 1 before any call, the field named."""
    cases = [
        (lambda c: c["source"].update(sha256="0" * 64), "source.sha256"),
        (lambda c: c.update(tree="syr/tree/missing.yaml"), "tree"),
        (lambda c: c.pop("effort"), "effort"),
    ]
    good = project.config
    for edit, field in cases:
        c = copy.deepcopy(good)
        edit(c)
        project.set_config(c)
        assert project.syr(*command) == 1
        err = capsys.readouterr().err
        assert f"field `{field}`" in err, err
        assert list(project.calls.iterdir()) == []  # before any call or write
    project.set_config(good)


def test_tc_27_unlisted_graph_file(project):
    """TC-27: a YAML file of another schema in `syr/graph/` that the `graph` list does not name is read by no listed
    access, and a write to a graph file the list does not name stops the command before any write (SYRA-17 b)."""
    project.write_yaml("syr/graph/other.yaml", {"model": "another process", "nodes": [{"id": "OTHER2"}]})
    s = project.store()
    assert "syr/graph/other.yaml" not in s.graph_files()
    with pytest.raises(Refused):
        s.read_graph("syr/graph/other.yaml")
    # a run stages a write to a listed file, then one to an area file the list does not name: nothing is written
    s.write_yaml("syr/graph/io.yaml", {"header": {}})
    with pytest.raises(Refused) as e:
        s.write_yaml("syr/graph/telemetry.yaml", {"header": {}})
    assert "syr/graph/telemetry.yaml" in str(e.value)
    s.discard()
    assert not project.path("syr/graph/io.yaml").exists() and not project.path("syr/graph/telemetry.yaml").exists()


def test_tc_27_graph_list_form(project, capsys):
    """The `graph` list: files of `syr/graph/` only, each once (SYRA-17 b)."""
    def bad(c):
        c["graph"]["areas"]["io"] = "syr/stated/io.yaml"
        c["graph"]["parameters"] = c["graph"]["issues"]
    project.edit_config(bad)
    assert project.syr("config", "--check") == 1
    err = capsys.readouterr().err
    assert "field `graph.areas.io`" in err and "named twice" in err


def test_tc_138_calls_inside_project(project, capsys):
    """TC-138 (SYRA.R100, AC-14): `calls` inside the project's Git work tree: exit 1 before any write, for
    `syr import` and for `syr config --check`."""
    project.path("syr/calls").mkdir()
    project.edit_config(lambda c: c.update(calls="syr/calls"))
    project.commit_all("calls inside")
    for cmd in (("import",), ("config", "--check")):
        assert project.syr(*cmd) == 1
        err = capsys.readouterr().err
        assert "SYRA.R100" in err and "not built" not in err
        assert list(project.path("syr/calls").iterdir()) == []
        assert project.git("status", "--porcelain") == ""


def test_tc_138_calls_inside_out_folder(project, tmp_path, capsys):
    """AC-14 with SYRA.R97: no call record under `--out` either."""
    out = tmp_path / "out"
    (out / "syr").mkdir(parents=True)
    (out / "calls").mkdir()
    c = project.config
    c["calls"] = str(out / "calls")
    (out / "syr" / "config.yaml").write_text(__import__("syr.common", fromlist=["dump_yaml"]).dump_yaml(c))
    assert project.syr("config", "--check", out=out) == 1
    assert "the --out folder" in capsys.readouterr().err


def test_tc_139_areas_missing(project, capsys):
    """TC-139 (SYRA.R102), the configuration's part: with the `areas` path missing, `syr config --check` reports it
    as information and exits 0; `syr reconcile` exits 1 naming the field; `syr areas` and `syr answers
    functional-area-gate` pass the configuration (a dry run of `syr areas`, no call; the gate refused only for the
    missing proposal)."""
    project.edit_config(lambda c: c.update(areas="syr/areas/new-areas.yaml"))
    assert project.syr("config", "--check") == 0
    out = capsys.readouterr().out
    assert "INFO field `areas`" in out and "SYRA.R102" in out
    assert project.syr("reconcile", "--all") == 1
    assert "field `areas`" in capsys.readouterr().err
    project.commit_all("areas path")
    assert project.syr("areas", "--build", "1", "--dry-run") == 0
    assert "field `areas`" not in capsys.readouterr().err
    assert project.syr("answers", "functional-area-gate", "--build", "1") == 1
    err = capsys.readouterr().err
    assert "run `syr areas --build 1` first" in err and "field `areas`" not in err


def test_config_read_under_out_first(project, tmp_path):
    """SYRA.R218: the configuration of the tree is read from `--out` where it exists there."""
    out = tmp_path / "out"
    c = project.config
    c["seed"] = 99
    (out / "syr").mkdir(parents=True)
    (out / "syr" / "config.yaml").write_text(__import__("syr.common", fromlist=["dump_yaml"]).dump_yaml(c))
    s = Store(project.root, out)
    assert CF.load(s, "config")["seed"] == 99


def test_config_patterns_compile(project, capsys):
    """SYRA.R6: a pattern that does not compile, or lacks its group 1, names its field."""
    def bad(c):
        c["cite_patterns"] = ["§(\\d+"]
        c["issues"]["number_pattern"] = "^ISS-\\d+$"
    project.edit_config(bad)
    assert project.syr("config", "--check") == 1
    err = capsys.readouterr().err
    assert "field `cite_patterns.0`" in err and "field `issues.number_pattern`" in err


# ---------------------------------------------------------------- schemas of §2.4 on the seeds of their test cases

def good_graph():
    anchor = [{"section": "2.1", "exact": "answer", "role": "requirement-table-row"}]
    return {"header": {"source": {"version": "2", "sha256": "a" * 64}, "level": "system", "status": "draft",
                       "area": {"id": "io", "name": "Interfaces"}},
            "rows": [{"id": "ROWAAA", "sid": "DUT-IF-01", "text": "t", "source": anchor, "type": "interface",
                      "element": "IFHOST",
                      "tree": [{"id": "NODEAA", "text": "t", "reworded": "r", "reason": "why", "children": [
                          {"id": "NODEAB", "when": "When x"}],
                          "reworded_children": [{"id": "RWDAAA", "text": "r", "source": anchor, "issue": "ISS-1"}]}]}],
            "proposals": [{"id": "PRPAAA", "text": "p", "source": anchor, "unit": "2.1"}]}


def errors(data, name):
    return [w for w, _ in schema_errors(data, name)]


def test_schema_graph_good():
    assert errors(good_graph(), "graph") == []


def test_tc_91_schema_seeds():
    """The schema part of TC-91 (SYRA.R103, SYRA.R191): each seed fails the graph-file schema."""
    seeds = []

    def seed(fn, name="graph"):
        g = good_graph() if name == "graph" else None
        seeds.append((fn(g) if g is not None else fn(), name))

    def no_id(g):
        g["proposals"][0].pop("id"); return g
    def no_sid(g):
        g["rows"][0].pop("sid"); return g
    def child_empty(g):
        g["rows"][0]["tree"][0]["children"][0].pop("when"); return g
    def reworded_no_reason(g):
        g["rows"][0]["tree"][0].pop("reason"); return g
    def rc_no_issue(g):
        g["rows"][0]["tree"][0]["reworded_children"][0].pop("issue"); return g
    def prop_no_unit(g):
        g["proposals"][0].pop("unit"); return g
    def element_on_functional(g):
        g["rows"][0]["type"] = "functional"; return g
    def version_on_item(g):
        g["rows"][0]["version"] = "2"; return g
    for f in (no_id, no_sid, child_empty, reworded_no_reason, rc_no_issue, prop_no_unit, element_on_functional, version_on_item):
        seed(f)
    hdr = {"source": {"version": "2", "sha256": "a" * 64}, "level": "system", "status": "draft"}
    a = [{"section": "3.1", "exact": "P_VMIN", "role": "parameters-index-row"}]
    seeds.append(({"header": hdr, "parameters": [{"id": "PARAAA", "name": "P_VMIN", "source": a}]}, "parameters"))  # no value
    seeds.append(({"header": hdr, "parameters": [{"id": "PARAAA", "name": "P", "value": "1", "source": a, "type": "functional"}]},
                  "parameters"))  # type on a parameter
    seeds.append(({"header": hdr, "issues": [{"id": "ISSAAA", "iss": "ISS-1", "subtype": "gap", "concerns": []}]},
                  "issues-graph"))  # no mark
    for data, name in seeds:
        assert errors(data, name), (name, data)
    ok = {"header": hdr, "issues": [{"id": "ISSAAA", "iss": "ISS-1", "subtype": "gap", "mark": "stub", "concerns": []}]}
    assert errors(ok, "issues-graph") == []


def test_tc_100_schema_seeds():
    """The schema part of TC-100: a passage record without `section` fails the passage-index schema (an identifier
    twice is the check's, `passages.schema`)."""
    rec = {"id": "PASAAA", "n": 1, "section": "1", "block": "p", "text": "t", "anchor": {"prefix": "", "exact": "t"}}
    d = {"source": {"version": "2", "sha256": "a" * 64}, "passages": [rec]}
    assert errors(d, "passages") == []
    bad = copy.deepcopy(d)
    bad["passages"][0].pop("section")
    assert errors(bad, "passages") == ["passages.0.section"]


def test_tc_13_schema_seeds(project):
    """The schema part of TC-13 (SYRA.R74): an element without `origin` fails the product-tree schema; the fixture's
    tree passes it."""
    t = project.yaml("syr/tree/product-tree.yaml")
    assert errors(t, "product-tree") == []
    t["items"][4].pop("origin")
    assert errors(t, "product-tree")


def test_fixture_inputs_pass_their_schemas(project):
    for rel, name in (("syr/areas/areas.yaml", "areas"), ("syr/tree/guide-lists.yaml", "guide-lists"),
                      ("syr/pilot/rulings.yaml", "rulings")):
        assert errors(project.yaml(rel), name) == [], rel
