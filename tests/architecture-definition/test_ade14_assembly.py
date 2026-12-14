"""ADE14 (ADA.R4, ADA.R5, ADA.R7, ADA.R50 to ADA.R54, ADA.R105, ADA.R110, ADA.R126): schema tests with each field of AD 7,
assembly on the fixture, the file-write trace and the identifiers against a namespace fixture."""
import copy
import json
import subprocess
from pathlib import Path

import jsonschema
import pytest
import yaml

from archdef import assembly as AS
from archdef import ids as IDS
from archdef import modelio as M
from archdef.checks import graph as G
from archdef.common import DEFAULT_PROTECTED, Refused, Writer, project_allowed
from archdef.generators import spec as GS
from conftest import CLEAN, Fx, failing_rules


def validator(name):
    return jsonschema.Draft202012Validator(G.load_schema(name))


def test_the_fixture_is_valid_against_both_schemas(fx):
    for k in ("system", "pl", "ps"):
        assert not list(validator("graph").iter_errors(fx.d[k]))
    assert not list(validator("product-tree").iter_errors(fx.d["tree"]))


FIELDS = {  # every field of AD 7 on an item of the kind that carries it
    "requirement": {"basis": "derived", "allocated-to": ["TONEPL"], "held": ["DECDRF"], "derives-from": ["SYSREQ"], "uses": ["PRMSTP"],
                    "ears": {"pattern": "event", "condition": "When a step is written"}, "cycle_bound": "PRMLAT", "title": "a title", "rev": 3, "used-rev": {"SYSREQ": 1}},
    "decision": {"governs": ["TONEPL"], "realizes": ["PLREQA"], "rationale": "r", "supersedes": [], "project_wide": False},
    "parameter": {"range": {"minimum": 1, "maximum": 8, "unit": "bits"}, "derives-from": ["SYSREQ"], "clock": {"name": "clk_a"}},
    "issue": {"check": "allocation", "cause": "check", "concerns": ["PLREQA"], "iss": "ISS-5", "subtype": "gap", "level": None},
    "scenario": {"steps": [{"call": "tone.enable", "instance": "GAINDL"}], "instances": [{"name": "A", "elements": ["gain/gain_dl"]}]},
}


@pytest.mark.parametrize("kind", sorted(FIELDS))
def test_each_field_of_ad7_is_accepted_and_an_unknown_field_refused(fx, kind):
    base = {"requirement": {"id": "NEWAAA", "kind": "requirement", "type": "functional", "text": "x"},
            "decision": {"id": "NEWAAA", "kind": "decision", "subtype": "design", "text": "x"},
            "parameter": {"id": "NEWAAA", "kind": "parameter", "text": "x", "value": {"v": "1"}},
            "issue": {"id": "NEWAAA", "kind": "issue", "text": "x", "iss": "ISS-4", "concerns": ["PLREQA"]},
            "scenario": {"id": "NEWAAA", "kind": "scenario", "text": "x", "steps": [{"call": "tone.enable"}]}}[kind]
    for f, v in FIELDS[kind].items():
        if f == "level":
            continue
        doc = {"thread": "w", "level": "pl", "status": "draft", "items": [dict(base, **{f: v})]}
        assert not list(validator("graph").iter_errors(doc)), f
    doc = {"thread": "w", "level": "pl", "status": "draft", "items": [dict(base, bogus=1)]}
    assert list(validator("graph").iter_errors(doc))


def test_tree_fields_of_ad7_are_accepted_and_unknown_refused(fx):
    t = fx.d["tree"]
    assert not list(validator("product-tree").iter_errors(t))   # hsi class, signals, oracle, functions, instance-of, base-address
    for node, field in (("GAINDL", "instance-of"), ("TONEPL", "oracle"), ("CFGSVC", "functions"), ("TONEPL", "methods"),
                        ("HSITNE", "hsi"), ("STRINA", "signals"), ("TONEPL", "modes"), ("TONEPL", "clocks")):
        assert field in fx.node(node)
    fx.node("TONEPL")["bogus"] = 1
    assert list(validator("product-tree").iter_errors(t))


def test_held_is_written_from_the_draft_decisions_reached(fx):
    items = fx.d["pl"]["items"] + fx.d["ps"]["items"] + fx.d["system"]["items"]
    for i in items:
        i.pop("held", None)
    items.append({"id": "PLREQX", "kind": "requirement", "derives-from": ["PLREQB"]})
    out = {i["id"]: i for i in AS.set_held(items)}
    assert out["PLREQB"]["held"] == ["DECDRF"] and out["PLREQX"]["held"] == ["DECDRF"]
    assert "held" not in out["PLREQA"] and "held" not in out["DECNEW"]
    assert [i for i in AS.set_held(items)] == AS.set_held(items)   # deterministic (ADA.R6)


def test_an_answered_issue_holds_nothing_until_an_answers_file_holds_the_answer():
    issues = [{"id": "ISSAAA", "kind": "issue", "iss": "ISS-7", "concerns": ["PLREQA"]}]
    assert AS.is_open(issues[0])
    answered = AS.apply_answers(issues, {"ISS-7": "Keep it."})
    assert not AS.is_open(answered[0]) and answered[0]["answer"]["text"] == "Keep it."


def test_an_issue_takes_the_highest_level_of_its_items_and_numbers_follow_every_issues_file(fx):
    fx.save()
    items = M.load_model([fx.root / f for f in ("syr/graph/widget-system.yaml", "syr/graph/widget-pl.yaml", "syr/graph/widget-ps.yaml")])["items"]
    pl_only = {"id": "ISSNEW", "kind": "issue", "concerns": ["PLREQA", "PLREQB"]}
    both = {"id": "ISSBTH", "kind": "issue", "concerns": ["PLREQA", "SYSREQ"]}
    out = {i["id"]: i for i in AS.set_issue_levels(items + [pl_only, both], fx.d["tree"], {"ISSNEW", "ISSBTH"})}
    assert out["ISSNEW"]["level"] == "pl" and out["ISSBTH"]["level"] == "system"
    assert AS.next_issue_number(["| ISS-3 | a |", "iss: ISS-11", "ISS-7 on a run branch"]) == 12
    assert AS.issues_list_row(12, "Q?", "archdef check").startswith("| ISS-12 | Q? | archdef check |")


def test_inner_nodes_are_allocated_from_leaves_that_share_their_targets(fx):
    items = copy.deepcopy(fx.d["system"]["items"])
    for i in items:
        if i["id"] == "SYSREQ":
            i.pop("allocated-to")
    out = {i["id"]: i for i in AS.allocate_nodes(items)}
    assert out["SYSREQ"]["allocated-to"] == ["PLGATE"]
    for i in items:
        if i["id"] == "SYSRQB":
            i["allocated-to"] = ["PSSOFT"]
    out = {i["id"]: i for i in AS.allocate_nodes(items)}
    assert "allocated-to" not in out["SYSREQ"]   # allocated through its leaves (rule allocation)


def test_interaction_goes_to_the_interface_and_other_requirements_to_each_element(fx):
    assert AS.allocate_requirement({}, ["PSSOFT", "PLGATE"], fx.d["tree"], interaction=True) == ["HSISYS"]
    assert AS.allocate_requirement({}, ["PSSOFT", "PLGATE"], fx.d["tree"]) == ["PLGATE", "PSSOFT"]
    assert fx.item("SYSREI")["allocated-to"] == ["HSISYS"] and fx.item("SYSREM")["allocated-to"] == ["PLGATE", "PSSOFT"]


def test_basis_is_set_by_script_placed_until_a_derives_from_to_an_upstream_item(fx):
    fx.save()
    items = M.load_model([fx.root / f for f in ("syr/graph/widget-system.yaml", "syr/graph/widget-pl.yaml")])["items"]
    placed = {"id": "PLPLAC", "kind": "requirement", "level": "pl", "source": [{"ref": "x.md#1", "rev": "a", "role": "placed"}]}
    out = {i["id"]: i for i in AS.set_basis(items + [placed])}
    assert out["PLPLAC"]["basis"] == "placed"
    placed2 = dict(placed, id="PLPLAD", **{"derives-from": ["SYSREQ"]})
    new = {"id": "PLNEWW", "kind": "requirement", "level": "pl"}
    out = {i["id"]: i for i in AS.set_basis(items + [placed2, new] )}
    assert out["PLPLAD"]["basis"] == "derived" and out["PLPLAD"]["source"] and out["PLNEWW"]["basis"] == "derived"
    assert out["SYSREQ"]["basis"] == "stated"


def test_the_instance_elements_of_the_thread_are_written_with_names_roles_and_instance_of_links(tmp_path):
    cfg = yaml.safe_load((CLEAN / "config.yaml").read_text())
    ids = IDS.Ids(tmp_path / "keymap.yaml", 7, set())
    add = AS.instance_elements(cfg["thread"]["modules"], ids, "PLGATE")
    types = {i["key"]: i for i in add if not i.get("instance-of")}
    insts = [i for i in add if i.get("instance-of")]
    assert set(types) == {"gain", "tone"} and len(insts) == 2
    assert all(i["instance-of"] == types["gain"]["id"] and i["role"] in ("downlink", "uplink") for i in insts)
    assert add == AS.instance_elements(cfg["thread"]["modules"], IDS.Ids(tmp_path / "k2.yaml", 7, set()), "PLGATE")


def test_hold_failures_writes_one_issue_per_rule_and_prunes_it():
    n = iter(range(50, 60))
    items = AS.hold_failures([], {"allocation": ["PLREQA", "PLREQB"], "derivation": ["PSREQA"]}, lambda: next(n))
    held = {i["check"]: i for i in items}
    assert held["allocation"]["concerns"] == ["PLREQA", "PLREQB"] and held["allocation"]["subtype"] == "gap"
    items = AS.hold_failures(items, {"allocation": ["PLREQB"]}, lambda: next(n))
    assert [i["check"] for i in items] == ["allocation"] and items[0]["concerns"] == ["PLREQB"]


def test_writes_stay_in_the_tree_and_never_reach_protected_files(fx, tmp_path):
    from archdef.cli import main
    out = tmp_path / "out"
    graphs = [str(fx.root / f) for f in ("syr/graph/widget-system.yaml", "syr/graph/widget-pl.yaml", "syr/graph/widget-ps.yaml")]
    assert main(["generate", *graphs, "--tree", str(fx.root / "syr/graph/widget-tree.yaml"), "--regs", str(fx.root),
                 "--out", str(out), "--thread", "widget"]) == 0
    written = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    assert written and all(w.startswith(("architecture/widget/", "specs/")) for w in written)
    w = Writer(out, project_allowed("widget"), DEFAULT_PROTECTED)
    for bad in ("syr/stated/graph.yaml", "sources/doc.html", "existing/units/a.md", "syr/graph/other-system.yaml", "../x"):
        with pytest.raises(Refused):
            w.write(bad, "x")
    assert w.trace == []


def test_generated_files_are_byte_identical_for_the_same_inputs(fx, tmp_path):
    from archdef.cli import main
    runs = []
    for n in (1, 2):
        out = tmp_path / f"o{n}"
        main(["generate", *[str(fx.root / f) for f in ("syr/graph/widget-system.yaml", "syr/graph/widget-pl.yaml", "syr/graph/widget-ps.yaml")],
              "--tree", str(fx.root / "syr/graph/widget-tree.yaml"), "--regs", str(fx.root), "--out", str(out), "--thread", "widget"])
        runs.append({p.relative_to(out).as_posix(): p.read_bytes() for p in out.rglob("*") if p.is_file()})
    assert runs[0] == runs[1]


def git(repo, *a):
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@e", *a], check=True, capture_output=True)


def test_identifiers_are_drawn_unused_in_the_namespace_and_refused_on_another_run_branch(tmp_path):
    repo = tmp_path / "repo"
    (repo / "syr/graph").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    taken_here = IDS.Drawer(5, set())
    first = [taken_here.draw() for _ in range(3)]
    (repo / "syr/graph/a.yaml").write_text("items:\n" + "".join(f"- id: {i}\n" for i in first[:2]))
    (repo / "syr/graph").joinpath("reserved.yaml").write_text(f"reserved:\n- id: {first[2]}\n")
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "other-run")
    other = IDS.Drawer(5, set(first))
    on_other = other.draw()
    (repo / "syr/graph/b.yaml").write_text(f"items:\n- id: {on_other}\n")
    git(repo, "add", "-A"); git(repo, "commit", "-q", "-m", "other")
    git(repo, "checkout", "-q", "main")
    globs = ["syr/graph/*.yaml"]
    assert not (repo / "syr/graph/b.yaml").exists()
    used = IDS.used_ids(repo, globs, branches=["main", "other-run"])
    assert set(first) <= set(used) and on_other in used and any(w.startswith("other-run:") for w in used[on_other])
    assert IDS.refused_on_branches(repo, on_other, globs, ["other-run"]) == ["other-run"]
    ids = IDS.Ids(tmp_path / "keymap.yaml", 5, used)
    got = [ids.get(f"k{n}") for n in range(5)]
    assert not set(got) & set(used) and len(set(got)) == 5 and all(len(g) == 6 and set(g) <= set(IDS.ALPHABET) for g in got)
    again = IDS.Ids(tmp_path / "k2.yaml", 5, used)
    assert [again.get(f"k{n}") for n in range(5)] == got   # seeded: the same seed gives the same draw
