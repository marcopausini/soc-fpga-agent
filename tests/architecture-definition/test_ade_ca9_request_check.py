"""CA-9 of WI-033 (corrective action under AEP.R11): the findings of the static request check of the driver before the
real PL and PS calls (`readings/request-check.md` of WI-033, §3), one test or more per finding, each failing on the
driver before CA-9 (6bd58f9); and the test that every section and field the driver reads from a reply of a kind is
shown in a form the kind's prompt names."""
import re

import jsonschema
import pytest
import yaml

from archdef import calls as K
from archdef.calls import merge_replies, reply_schema
from archdef.cli import main
from archdef.common import PKG, load_yaml
from archdef.forms import schema, schema_errors
from archdef.levels import Merger, forms_text, normalise, task_text
from test_ade5_6_7_12_levels import fresh, run_system  # noqa: F401  (fixture)
from test_ade5_12_stage_inputs import empty_by_default, fake_of, of_stage, requests  # noqa: F401  (fixture)
from test_ade11_12_pl_ps import g1_applied
from test_ade12_placed_pieces import placed, replies_of, write_map  # noqa: F401  (fixture)
from test_ade13_requests import with_stand_in
from test_ade5_12_stage_inputs import R

RULINGS = {"level": "pl", "rulings": [{"gate": "G1", "row": 3, "question": "Is the tone stopped on a lost link?",
                                       "text": "Yes, until the host asks again.", "items": []}]}


def forms_of(kind):
    return forms_text(task_text(kind)[1])


def run_levels(project, pieces, tmp_path, sys_replies=None):
    """The system level (the placed fixture; `sys_replies` replace recorded replies by call name), the G1 answers
    applied by the stand-in with a ruling for the PL and PS levels, the PL and PS levels; on the fake backend."""
    out = tmp_path / "out"
    rep = replies_of(pieces)
    rep.update(sys_replies or {})
    rc = run_system(project, out, f"fake:{fake_of(write_map(tmp_path, rep), tmp_path, 'system')}")
    assert rc == 0
    g1_applied(project, out)
    for lv in ("pl", "ps"):
        d = out / "architecture/widget/rulings"
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{lv}.yaml").write_text(yaml.safe_dump({**RULINGS, "level": lv}))
        fk = fake_of(R / lv / "map.yaml", tmp_path, lv)
        assert main(["run", lv, "--project", str(project), "--out", str(out), "--backend", f"fake:{fk}"]) == 0
    calls = tmp_path / "calls"
    return {lv: requests(calls, f"widget-run-{lv}-1") for lv in ("system", "pl", "ps")}


@pytest.fixture
def ran(placed, tmp_path):
    return run_levels(*placed, tmp_path), placed, tmp_path


def system_items(out):
    return {i["id"]: i for i in load_yaml(out / "syr/graph/widget-system.yaml")["items"]}


def bare_merger(levels, pieces=None, level="system"):
    """A Merger over level documents in memory (no run folder, no files)."""
    mg = Merger.__new__(Merger)
    mg.level, mg.keymap, mg.passage_by, mg.version = level, {}, {}, None
    mg.levels = {lv: {"items": list(levels.get(lv) or [])} for lv in ("system", "pl", "ps")}
    mg.tree, mg.delta = {"items": [], "fields": {}}, {"items": [], "fields": {}}
    mg.outcomes, mg.statements = {"outcomes": []}, {"rows": []}
    mg.raised, mg.requests, mg.refused, mg.defer = {"raised": []}, [], [], False
    mg._pieces = pieces or {}

    class D:
        n = 0

        def draw(self):
            D.n += 1
            return f"NEWAA{'ABCDEFGHJK'[D.n]}"
    mg.drawer = D()
    return mg


# ---- finding 1: scen calls get the requirements; every step has `item`
def test_1_scen_calls_carry_the_stated_rows_their_leaves_and_the_system_decisions(ran):
    reqs, (project, pieces), tmp = ran
    calls = of_stage(reqs["system"], "system", "scen")
    assert calls
    stated = {"REQAAA", "REQAAB", "REQAAC", "REQAAD", "REQAAE", "REQAAF"}
    decs = {i for i, it in system_items(tmp / "out").items() if it.get("kind") == "decision"}
    for name, r in calls.items():
        ids = {i["id"] for i in r["items.yaml"]["items"]}
        assert stated <= ids, f"{name}: stated rows missing"
        assert decs and decs - {i for i, it in system_items(tmp / "out").items() if it.get("status") in
                                ("superseded", "rejected")} <= ids, f"{name}: system decisions missing"
    flat = " ".join(forms_of("scen").split())
    assert "At level system every step has `element` (its participant) and `item`" in flat


# ---- finding 3: design
def test_3a_design_names_the_context_form():
    assert "context" in task_text("design")[1]


def test_3b_the_statement_form_has_ruling_and_the_design_call_gets_the_answered_issues_of_its_unit(ran):
    assert "{ruling: <the issue's id>" in forms_of("design")
    reqs, _, _ = ran
    u3 = reqs["system"]["system-design-u3"]
    assert u3["unit.yaml"]["rulings"] == ["RULAAA"]
    assert "RULAAA" in {i["id"] for i in u3["items.yaml"]["items"]}
    assert "RULAAA" not in {i["id"] for i in reqs["system"]["system-design-u4"]["items.yaml"]["items"]}


def test_3c_a_decision_subtype_written_as_the_kind_is_normalised():
    assert normalise({"key": "d1", "kind": "design", "text": "x"}) == {"key": "d1", "kind": "decision",
                                                                       "subtype": "design", "text": "x"}
    assert normalise({"kind": "Architecture", "subtype": "design"})["kind"] == "decision"
    assert normalise({"kind": "requirement"})["kind"] == "requirement"


def test_3d_the_design_calls_get_the_decisions_of_level_system(ran):
    reqs, (project, pieces), tmp = ran
    placed_decs = {i for p in pieces.values() if p["outcome"] == "placed" and p.get("level") == "system"
                   for i in p["items"] if (system_items(tmp / "out").get(i) or {}).get("kind") == "decision"}
    assert placed_decs
    for name, r in of_stage(reqs["system"], "system", "design").items():
        assert placed_decs <= {i["id"] for i in r["items.yaml"]["items"]}, name


# ---- finding 4: `replaces` in the graph schema; a merged parameter written in a field the schema has
def test_4_replaces_is_a_field_of_an_item_and_a_link_the_checks_know():
    item = {"id": "CTXAAA", "kind": "context", "subtype": "operational-scenario", "text": "x", "replaces": ["CTXAAB"]}
    assert not schema_errors({"thread": "t", "level": "system", "status": "draft", "items": [item]}, "graph")
    from archdef.checks.rules import LINKS
    assert "replaces" in LINKS


def test_4_a_merged_parameter_is_replaced_never_given_superseded_dash_by():
    src = (PKG / "gate.py").read_text(encoding="utf-8")
    assert '"superseded-by"' not in src and "mg.replace_item(it, kept)" in src
    keep = {"id": "PARAAA", "kind": "parameter", "text": "Width"}
    gone = {"id": "PARAAB", "kind": "parameter", "text": "Width again"}
    user = {"id": "REQAAX", "kind": "requirement", "text": "t", "uses": ["PARAAB"]}
    mg = bare_merger({"system": [keep, gone, user]})
    mg.replace_item(gone, keep)
    assert keep["replaces"] == ["PARAAB"] and gone["status"] == "superseded"
    assert not schema_errors({"thread": "t", "level": "system", "status": "draft", "items": [keep, gone]}, "graph")


# ---- finding 5: changing an existing item
@pytest.mark.parametrize("kind", ["amend", "corrective", "compare", "oldec", "pldec", "psdec", "takeup"])
def test_5a_the_change_form_is_named_where_a_call_changes_existing_items(kind):
    assert "change" in task_text(kind)[1]
    assert "with its `id` and no `key`" in " ".join(forms_of(kind).split())


def test_5b_an_item_with_both_id_and_key_changes_the_existing_item():
    old = {"id": "REQAAX", "kind": "requirement", "text": "Old."}
    mg = bare_merger({"system": [old]})
    mg.merge("system-x", {"items": [{"id": "REQAAX", "key": "r1", "text": "New."}]}, "x")
    assert old["text"] == "New." and len(mg.levels["system"]["items"]) == 1


def test_5c_amend_applies_the_tree_fields_of_its_reply():
    src = (PKG / "answers.py").read_text(encoding="utf-8")
    assert 'tree.get("fields")' in src.split("def amend", 1)[1].split("def approve", 1)[0]


# ---- finding 6: doubts only in the form `doubt`
def test_6_the_doubt_form_where_the_driver_reads_doubts_and_the_system_prompt_says_so():
    flat = " ".join((PKG / "prompts/system.md").read_text().split())
    assert "write a doubt in the form `doubt`" in flat
    for kind in ("design", "alloc", "scen", "derive", "struct", "drivers", "components", "plan", "flows", "takeup",
                 "hsi", "elements", "loopdec", "corrective"):
        assert "doubt" in task_text(kind)[1], kind


# ---- finding 7: the parts of a split call
def test_7_split_parts_keep_their_keys_apart_and_dicts_merge_at_every_depth():
    a = {"items": [{"key": "r1", "text": "a"}], "tree": {"items": [{"ref": "e1", "key": "gain"}], "fields": {"X": {}}},
         "compare": {"fixed": ["/a"], "raised": {"/x": "key:r1"}}, "merges": {"issues": [{"keep": "A"}]}}
    b = {"items": [{"key": "r1", "text": "b", "derives-from": ["key:r1"]}, {"key": "r2"}],
         "tree": {"items": [{"ref": "e2", "key": "gain"}], "fields": {"Y": {"b": 2}}},
         "compare": {"fixed": ["/b"], "raised": {"/y": "key:r1"}}, "merges": {"issues": [{"keep": "B"}]}}
    m = merge_replies([a, b], ["p1", "p2"])
    assert [i["key"] for i in m["items"]] == ["r1", "p2.r1", "r2"]
    assert m["items"][1]["derives-from"] == ["key:p2.r1"]
    assert m["tree"]["items"][1]["key"] == "gain" and set(m["tree"]["fields"]) == {"X", "Y"}
    assert m["compare"] == {"fixed": ["/a", "/b"], "raised": {"/x": "key:r1", "/y": "key:p2.r1"}}
    assert m["merges"]["issues"] == [{"keep": "A"}, {"keep": "B"}]
    assert merge_replies([{"items": [{"key": "r1"}]}, {"items": [{"key": "r2"}]}])["items"] == [{"key": "r1"},
                                                                                              {"key": "r2"}]


# ---- finding 8: requests
def test_8a_a_request_citing_no_indexed_passage_is_recorded_and_raised_and_the_level_goes_on(placed, tmp_path):
    project, pieces = placed
    with_stand_in(project)
    bad = {"requests": [{"passages": ["ZZZZZZ"], "need": "A made-up need outside the index."}]}
    out = tmp_path / "out"
    rep = {**replies_of(pieces), "system-elements-all": bad}
    assert run_system(project, out, f"fake:{fake_of(write_map(tmp_path, rep), tmp_path, 'system')}") == 0
    closed = load_yaml(tmp_path / "calls/widget-run-system-1/requests-closed.yaml")["closed"]
    assert any(c["reason"].startswith("refused: no cited passage") for c in closed)
    assert any("cites no passage of the passage index" in i.get("text", "") for i in system_items(out).values())


def test_8b_the_request_form_names_the_row_the_lookup_reads():
    assert "row: <id>" in forms_text(["request"])


# ---- finding 9: the rulings of G1 for a lower level reach its calls
def test_9_every_call_of_the_pl_and_ps_levels_carries_the_rulings_of_its_level(ran):
    reqs, _, _ = ran
    for lv in ("pl", "ps"):
        assert reqs[lv]
        for name, r in reqs[lv].items():
            if "-corrective-" in name:
                continue
            assert (r.get("rulings.yaml") or {}).get("rulings") == RULINGS["rulings"], name
    assert all("rulings.yaml" not in r for r in reqs["system"].values())


# ---- finding 10: the tree field forms and the register lists
def test_10_the_tree_form_lists_every_field_of_the_product_tree_schema():
    text = forms_text(["tree"])
    for k in schema("product-tree")["$defs"]["fields"]["properties"]:
        assert f"- `{k}`:" in text, k
    assert "error_bound*" in text and "reset_class" in text and "signals: [{name*" in text


def test_10_hsi_struct_and_drivers_get_the_register_lists_by_reference(ran):
    reqs, _, _ = ran
    for lv, st in (("system", "hsi"), ("pl", "struct"), ("ps", "drivers")):
        calls = of_stage(reqs[lv], lv, st)
        assert calls, st
        got = {n: (r.get("registers.yaml") or {}).get("register_lists") or [] for n, r in calls.items()}
        assert any(got.values()), st                  # an interface with a module at an end; every module
        if st != "hsi":                               # every module with a register list: the fixture also has a
            for n, r in calls.items():                # module of the same key, placed, without one
                tree = {e["id"]: e for e in r["product-tree.yaml"]["items"]}
                want = tree[r["unit.yaml"]["element"]].get("register_list")
                lists = [x["register_list"] for x in got[n]]      # with those of the modules it interfaces
                assert (want in lists) if want else r["unit.yaml"]["element"] not in [x["element"] for x in got[n]], n
        for regs in got.values():
            assert all(x["registers"] and all("#" in y for y in x["registers"]) for x in regs), st


# ---- finding 11: the budget form
def test_11_the_budget_form_matches_the_schema():
    text = forms_text(["parameter"])
    assert "allocations [{element, value}]" in text and "share}" not in text
    budget = {"quantity": "latency", "unit": "ns", "allocations": [{"element": "TONEPL", "value": 10}]}
    item = {"id": "PARAAA", "kind": "parameter", "text": "Latency budget", "budget": budget}
    assert not schema_errors({"thread": "t", "level": "pl", "status": "draft", "items": [item]}, "graph")


# ---- finding 12: consolidate verdicts for the stale doubts only
def test_12_consolidate_asks_verdicts_for_the_stale_doubts_the_driver_applies():
    flat = " ".join((PKG / "prompts/consolidate.md").read_text().split())
    assert "each doubt of `stale.yaml`" in flat and "each doubt sent to you" not in flat
    assert "`verdicts` only for the doubts of `stale.yaml`" in " ".join(forms_text(["consolidation"]).split())


# ---- finding 13: no request form at `flows` (the PS level reads no request)
def test_13_flows_shows_no_request_form():
    assert "request" not in task_text("flows")[1]


# ---- finding 14: takeup `held` and `merged`
def test_14_merged_supersedes_the_placed_item_and_moves_its_links():
    placed_it = {"id": "PLCAAA", "kind": "requirement", "text": "p", "level": "pl",
                 "source": [{"role": "placed", "ref": "x"}]}
    into = {"id": "REQAAN", "kind": "requirement", "text": "n", "level": "pl"}
    user = {"id": "ISSAAA", "kind": "issue", "text": "q", "concerns": ["PLCAAA"]}
    mg = bare_merger({"pl": [placed_it, into, user]}, {"P01": {"id": "P01", "items": ["PLCAAA"]}}, "pl")
    mg.merge("pl-takeup-all", {"outcomes": [{"piece": "P01", "outcome": "merged", "item": "REQAAN"}]}, "takeup")
    assert placed_it["status"] == "superseded" and into["replaces"] == ["PLCAAA"]
    assert user["concerns"] == ["REQAAN"] and into["source"] == [{"role": "placed", "ref": "x"}]


def test_14_held_pieces_are_held_by_an_issue_of_the_level_per_element_and_cause(placed, tmp_path):
    project, pieces = placed
    sysplaced = [p for p in pieces.values() if p["outcome"] == "placed" and p.get("level") == "system"]
    out = tmp_path / "out"
    rep = {**replies_of(pieces), "system-takeup-all": {"outcomes": [
        {"piece": p["id"], "outcome": "held", "cause": "outside-thread"} for p in sysplaced]}}
    assert run_system(project, out, f"fake:{fake_of(write_map(tmp_path, rep), tmp_path, 'system')}") == 0
    its = system_items(out)
    holds = [i for i in its.values() if i.get("kind") == "issue" and "held at level system: outside-thread" in i["text"]]
    assert holds
    held = {x for h in holds for x in h["concerns"]}
    assert {i for p in sysplaced for i in p["items"] if i in its and its[i].get("status") not in
            ("superseded", "rejected")} <= held


# ---- finding 15: compare can fix the model; --dry-run renders compare and match
def test_15_compare_calls_carry_the_module_items_and_its_full_fields(ran):
    reqs, _, _ = ran
    calls = of_stage(reqs["pl"], "pl", "compare")
    assert calls
    for name, r in calls.items():
        assert r["items.yaml"]["items"], name
        tree = {e["id"]: e for e in r["product-tree.yaml"]["items"]}
        el = r["losses.yaml"]["element"]
        assert "register_list" in tree[el] or "clocks" in tree[el], name
    flat = " ".join((PKG / "prompts/compare.md").read_text().split())
    assert "from fields only, never from the wording" in flat and "`oracle`" in flat


def test_15_dry_run_renders_the_match_and_compare_calls(placed, tmp_path):
    project, pieces = placed
    with_stand_in(project)
    out = tmp_path / "out"
    assert run_system(project, out, f"fake:{fake_of(write_map(tmp_path, replies_of(pieces)), tmp_path, 's')}") == 0
    empty = tmp_path / "empty.fake.yaml"
    empty.write_text("calls: {}\n")
    assert run_system(project, out, f"fake:{empty}", "--dry-run") == 0
    dry = tmp_path / "calls/widget-run-system-2/dry-run"
    assert sorted(dry.glob("system-match-*.request.md"))
    g1_applied(project, out)
    assert main(["run", "pl", "--project", str(project), "--out", str(out), "--dry-run"]) == 0
    assert (tmp_path / "calls/widget-run-pl-1/dry-run/pl-compare-gain.request.md").is_file()


# ---- finding 16: corrective calls with nothing to fix; calls that can be split
def test_16_a_rule_on_no_item_gets_no_corrective_call_and_is_held_at_once(placed, tmp_path, monkeypatch):
    from archdef.checks import products as P
    monkeypatch.setitem(P.PRODUCT_RULES, "empty-view", lambda inp: [(None, "a made-up failure of a generated file")])
    reqs = run_levels(*placed, tmp_path)
    names = set(reqs["pl"]) | set(reqs["ps"])
    assert not any(n.endswith("-corrective-empty-view") for n in names), sorted(names)
    holds = [i for lv in ("pl", "ps") for i in (load_yaml(tmp_path / f"out/syr/graph/widget-{lv}.yaml") or {}).get(
        "items") or [] if i.get("check") == ["empty-view"] and i["text"].startswith("The check ")]
    assert holds
    src = (PKG / "correct.py").read_text(encoding="utf-8")
    assert "work=items if len(items) > 1 else [None]" in src
    assert "batch(name, pas, None, build)" in (PKG / "levels.py").read_text(encoding="utf-8")


def test_16_a_cut_corrective_call_is_split_by_its_items(tmp_path):
    class Cfg:
        parallel = 1

        def reply_bound(self, k):
            return {}

        def model(self, k):
            return "m"

        def effort(self, k):
            return "low"

        def timeout(self, k):
            return 10

        def run_bound(self, c):
            return 0

        def total_bound(self):
            return 0, 0
    run = K.RunFolder(tmp_path, "t", "run-pl")
    seen = []

    def fn(call, k):
        seen.append(call.name)
        return {"stop_reason": "max_tokens", "text": "x"} if call.name == "c" else {"yaml": {"items": [
            {"key": "r1", "kind": "requirement", "text": call.name}]}}
    (tmp_path / "f.yaml").write_text("calls: {}\n")
    b = K.Backends.from_option(f"fake:{tmp_path / 'f.yaml'}")
    b.map = {"c": {"fn": fn}, "c.s1": {"fn": fn}, "c.s2": {"fn": fn}}
    iss = K.Issuer(run, Cfg(), b, "run-pl", "test")
    sys = tmp_path / "sys.md"
    sys.write_text("s")
    c = K.Call(name="c", kind="corrective", level="pl", stage="check", system=sys,
               render=lambda w: ("task", [("items.yaml", str(w))]), work=["AAAAAA", "BBBBBB"])
    rep = iss.issue_all([c])["c"]
    assert seen == ["c", "c.s1", "c.s2"] and [i["key"] for i in rep["items"]] == ["r1", "s2.r1"]


# ---- every section and field the driver reads from a reply of a kind is shown in a form the kind's prompt names
READS = {   # section -> the fields the driver reads from its entries (levels.Merger.merge, requests, gate, answers)
    "statements": ["passage", "ruling", "outcome", "item", "reason"],
    "requests": ["passages", "need", "waiting", "row"],
    "outcomes": ["piece", "outcome", "item", "cause", "reason"],
    "allocations": ["id", "allocated-to", "interaction"],
    "doubts": ["question", "items", "context", "options", "edits", "recommendation", "reason", "cause"],
    "tree": ["items", "fields", "ref", "key"],
    "clusters": ["id", "question", "doubts"],
    "verdicts": ["number", "verdict", "reason", "question", "options", "recommendation"],
    "against": ["number", "gate", "row", "text"],
    "merges": ["issues", "parameters", "keep", "merge"],
    "compare": ["fixed", "raised"],
}
SECTION_OF_FORM = {"statement": "statements", "request": "requests", "outcome": "outcomes", "placement": "outcomes",
                   "allocation": "allocations", "doubt": "doubts", "tree": "tree", "consolidation": None,
                   "comparison": "compare", "match": None}


def test_every_section_and_field_the_driver_reads_is_shown_in_a_form_the_kind_names():
    bad = []
    for p in sorted((PKG / "prompts").glob("*.md")):
        kind = p.stem
        if kind in ("forms", "system", "rules", "place"):
            continue                        # `place` is read by `place.py` in its own form (`placement`)
        _, kinds = task_text(kind)
        sections = set(reply_schema(kind)["properties"]) if reply_schema(kind) else set()
        for sec, fields in READS.items():
            if sec not in sections:
                continue
            if kind == "match" and sec in ("requests", "allocations"):
                continue                    # match reads its own answer form (`requests` by `id`), shown in full
            shown = [f for f, s in SECTION_OF_FORM.items() if (s == sec or (s is None and sec in
                     ("clusters", "verdicts", "against", "merges"))) and f in kinds]
            if not shown:
                continue                    # a section the kind's prompt does not offer is not read from it
            body = forms_text(shown)
            for f in fields:
                if not re.search(rf"(?<![\w-]){re.escape(f)}(?![\w-])", body):
                    bad.append(f"{kind}: {sec}.{f} not shown in {shown}")
    assert not bad, bad


# ---- ADA.R6: the requests of a stage are the same, byte for byte, however and how often they are rendered
def test_requests_rendered_deterministically_one_name_per_call_serial_and_parallel_alike(placed, tmp_path):
    """The lead's finding on 5bf447d: test_10 failed about 1 run in 3. The placed fixture has two PL modules of the key
    `tone` (the tree element of the system level and one the placement adds); `struct` built two calls named
    `pl-struct-tone`, whose request files and replies the issuer's worker threads overwrote in the order they ran."""
    from concurrent.futures import ThreadPoolExecutor
    from archdef import config as CF, levels as LV
    from archdef.store import Store
    project, pieces = placed
    out = tmp_path / "out"
    assert run_system(project, out, f"fake:{fake_of(write_map(tmp_path, replies_of(pieces)), tmp_path, 's')}") == 0
    g1_applied(project, out)
    cfg = CF.Config(project, CF.load(project), out)
    store = Store(project, cfg, out)
    (tmp_path / "f.yaml").write_text("calls: {}\n")
    seen = 0
    for lv in ("pl", "ps"):
        run = K.RunFolder(tmp_path / "rc", "widget", f"run-{lv}")
        iss = K.Issuer(run, cfg, K.Backends.from_option(f"fake:{tmp_path / 'f.yaml'}"), f"run-{lv}", "test", dry=True)
        level = LV.Level(cfg, store, iss, lv)
        for stage in [s for s in LV.STAGES[lv] if s not in LV.SCRIPT and s not in ("proposals", "compare")]:
            m = level.call_model()
            cs = level.calls(stage, m)
            names = [c.name for c in cs]
            assert len(names) == len(set(names)), f"{lv} {stage}: {sorted(names)}"
            serial = [iss.build(c)[2] for c in cs]
            again = [iss.build(c)[2] for c in level.calls(stage, level.call_model())]
            with ThreadPoolExecutor(max_workers=8) as ex:
                parallel = list(ex.map(lambda c: iss.build(c)[2], level.calls(stage, level.call_model())))
            assert serial == again == parallel, f"{lv} {stage}"
            seen += len(cs)
    assert seen


def test_the_issuer_refuses_two_calls_of_one_name(tmp_path):
    run = K.RunFolder(tmp_path, "t", "run-pl")
    (tmp_path / "f.yaml").write_text("calls: {}\n")
    iss = K.Issuer(run, None, K.Backends.from_option(f"fake:{tmp_path / 'f.yaml'}"), "run-pl", "test")
    iss.plan = lambda c: [c]
    c = K.Call(name="c", kind="x", level="pl", stage="s", system=tmp_path / "f.yaml", render=lambda w: ("t", []))
    with pytest.raises(ValueError, match="more than one call named c"):
        iss.issue_all([c, c])
