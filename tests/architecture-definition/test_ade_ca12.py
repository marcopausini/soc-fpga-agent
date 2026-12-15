"""CA-12 of WI-033: the defects of the L2 PL and PS levels and of the G2 gate that the specification settles as harness
defects.

- ADA.R52: the assembly writes an issue in the graph file of its level. At the PL and PS levels the assembly wrote its
  own level file only, so an issue it moved to the other level was lost from its file, and an issue of the other
  level's file moved to its own level was written twice.
- AD §5 "Outcome at a level": the level a reuse candidate belongs to gives it one outcome; the outcome another level
  gives a mixed piece neither replaces it in the ledger of placed outcomes nor resolves the piece for the level.
- ADA.R78: the gate summary records the words to read and the major doubts against the explorer's load bound: the
  words as EXP §4.3 counts them, the major doubts against the bound of the doubts answered one by one (EXP.R17), each
  major doubt against 250 words; before, the summed words of the major doubts were held against 250.
- ADA.R70: the merges of the consolidation call are followed by the checks; before, the gate kept the check file of
  the level runs.

Made-up fixtures only.
"""
import json
import re

import pytest
import yaml

from archdef import calls as K, config as CF, levels as LV
from archdef.common import load_yaml
from archdef.store import Store
from test_ade11_12_pl_ps import ready, run
from test_ade5_6_7_12_levels import fresh  # noqa: F401  (fixture)

GRAPH = "syr/graph/widget-{}.yaml"


def tree_module(project, out, key):
    for p in (out / "syr/graph/widget-tree.yaml", project / "syr/product-tree.yaml"):
        for e in (load_yaml(p) or {}).get("items") or [] if p.is_file() else []:
            if e.get("key") == key and e.get("kind") == "element":
                return e["id"]
    raise AssertionError(key)


def ids_in(out, lv):
    return [i["id"] for i in load_yaml(out / GRAPH.format(lv))["items"]]


# ---------------------------------------------------------------------------------------------- ADA.R52

def test_an_issue_of_the_ps_file_moved_to_the_pl_level_is_kept_once(fresh, tmp_path):
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    assert run("ps", fresh, out) == 0
    gain = tree_module(fresh, out, "gain")
    p = out / GRAPH.format("ps")
    doc = load_yaml(p)
    doc["items"].append({"id": "ISSZZZ", "kind": "issue", "subtype": "gap", "iss": "ISS-900",
                         "text": "A made-up issue of the PS level on a PL module.", "concerns": [gain]})
    p.write_text(yaml.safe_dump(doc, sort_keys=False))
    assert run("pl", fresh, out) == 0
    where = [lv for lv in ("pl", "ps") for i in ids_in(out, lv) if i == "ISSZZZ"]
    assert where == ["pl"]                                   # in the file of its level, once


def test_an_issue_the_ps_level_moves_to_the_pl_level_is_not_lost(fresh, tmp_path):
    """The PS level's assembly gives an issue of its file that concerns a PL module the level `pl`: written in the PL
    file, not dropped from both."""
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    assert run("pl", fresh, out) == 0
    gain = tree_module(fresh, out, "gain")
    cfg = CF.Config(fresh, CF.load(fresh), out)
    store = Store(fresh, cfg, out)
    rf = K.RunFolder(tmp_path / "calls", "widget", "run-ps", 7)
    mg = LV.Merger(cfg, store, rf, "ps", False)
    mg.levels["ps"]["items"].append({"id": "ISSZZY", "kind": "issue", "subtype": "gap", "iss": "ISS-901",
                                     "text": "A made-up hold of the PS level on a PL module.", "concerns": [gain]})
    mg.write()
    lv = LV.Level(cfg, store, K.Issuer(rf, cfg, K.Backends.from_option("cli"), "run-ps", "test"), "ps")
    lv.assemble(LV.Merger(cfg, store, rf, "ps", False))
    where = [x for x in ("pl", "ps") for i in ids_in(out, x) if i == "ISSZZY"]
    assert where == ["pl"]


def test_an_issue_of_the_ps_level_on_a_system_element_stays_in_its_file(fresh, tmp_path):
    """A hold that the assembly levels `system` (it concerns the thread's PL element) is kept in the PS file, not
    dropped; the system file and the snapshot unchanged (ADA.R43). Where it belongs is the lead's question (CA-12)."""
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    assert run("ps", fresh, out) == 0                       # the PS file holds other items
    sys_before = (out / GRAPH.format("system")).read_bytes()
    cfg = CF.Config(fresh, CF.load(fresh), out)
    store = Store(fresh, cfg, out)
    rf = K.RunFolder(tmp_path / "calls", "widget", "run-ps", 7)
    mg = LV.Merger(cfg, store, rf, "ps", False)
    mg.levels["ps"]["items"].append({"id": "ISSZZX", "kind": "issue", "subtype": "gap", "iss": "ISS-902",
                                     "text": "A made-up hold of the PS level on the PL.",
                                     "concerns": [cfg["thread"]["pl"]]})
    mg.levels["ps"]["items"].append({"id": "REQZZW", "kind": "requirement", "type": "functional", "basis": "derived",
                                     "text": "The processing system shall do a made-up thing.",
                                     "allocated-to": ["PSPROC"]})   # an item of the PS level: the PS file is written
    mg.write()
    lv = LV.Level(cfg, store, K.Issuer(rf, cfg, K.Backends.from_option("cli"), "run-ps", "test"), "ps")
    lv.assemble(LV.Merger(cfg, store, rf, "ps", False))
    assert "ISSZZX" in ids_in(out, "ps") and "REQZZW" in ids_in(out, "ps")
    assert (out / GRAPH.format("system")).read_bytes() == sys_before


# ---------------------------------------------------------------------------------------------- AD §5

def test_outcomes_of_one_piece_at_two_levels_are_both_kept(fresh, tmp_path):
    ready(fresh, tmp_path)
    out = tmp_path / "out"
    cfg = CF.Config(fresh, CF.load(fresh), out)
    store = Store(fresh, cfg, out)
    rf = K.RunFolder(tmp_path / "calls", "widget", "run-x", 7)
    for lvl, stage, item in (("ps", "takeup", "ITMPSA"), ("pl", "pldec", "ITMPLA"), ("pl", "derive", "ITMPLB")):
        mg = LV.Merger(cfg, store, rf, lvl, False)
        mg._pieces = {"p-mixed": {"id": "p-mixed", "items": ["ITMPSA", "ITMPLA", "ITMPLB"]}}  # a mixed piece (CA-16)
        mg.merge(f"{lvl}-{stage}-all", {"outcomes": [{"piece": "p-mixed", "outcome": "taken-up", "item": item}]}, stage)
        mg.write()
    rows = [o for o in load_yaml(out / "architecture/widget/ledgers/placed-outcomes.yaml")["outcomes"]
            if o["piece"] == "p-mixed"]
    assert sorted((o["level"], o["item"]) for o in rows) == [("pl", "ITMPLB"), ("ps", "ITMPSA")]
    iss = K.Issuer(rf, cfg, K.Backends.from_option("cli"), "run-x", "test")
    assert "p-mixed" in LV.Level(cfg, store, iss, "pl").resolved()
    mg = LV.Merger(cfg, store, rf, "ps", False)               # the PS row of a stage other than takeup removed
    mg.outcomes["outcomes"] = [o for o in mg.outcomes["outcomes"] if o.get("level") != "ps"]
    mg.write()
    assert "p-mixed" not in LV.Level(cfg, store, iss, "ps").resolved()   # the PL outcome resolves nothing at PS


# ---------------------------------------------------------------------------------------------- ADA.R78, EXP §4.3

import test_ade18_gate as T18                                     # noqa: E402
from test_ade18_gate import gated                                 # noqa: E402,F401  (fixture)

REPORT = {"doubts": 20, "entries": 19, "full_form": 11, "consent_list": 8, "major": 13, "words_to_read": 7000,
          "words_bound": 50, "major_doubt_words": {"max": 300, "bound": 250, "above": ["4"]},
          "load": {"major": 13, "full_form_bound": 12, "above_bound": True}}


@pytest.fixture
def explorer_report(monkeypatch):
    """A fake explorer that writes a generation report in the explorer's form (JSON, `page.gate_report`)."""
    monkeypatch.setattr(T18, "EXPLORER", T18.EXPLORER.replace(
        'write_text("ok: true\\n")', f"write_text({json.dumps(json.dumps(REPORT))})"))


def summary(gated):
    return (gated["tmp"] / "calls/widget-gate-1/summary.md").read_text()


def test_the_gate_summary_states_the_explorer_counts_against_the_bound(explorer_report, gated):
    """ADA.R78 records the words to read and the major doubts "against the load bound of the explorer": the words as
    EXP §4.3 counts them (the explorer's report), the major doubts against the bound of the doubts answered one by
    one (EXP.R17), each major doubt against 250 words (EXP §4.3 "One major doubt")."""
    assert gated["rc"] == 0
    s = summary(gated)
    assert "Words to read: 7000 (bound 50)" in s           # the gate fixture sets the bound 50
    assert "WARNING load bound: 7000 words to read, bound 50" in s
    assert "WARNING load bound: 13 major doubts, above the bound of 12 doubts answered one by one" in s
    assert "WARNING load bound: major doubts above 250 words: 4 (longest 300)" in s
    assert "19 entries on the page (a cluster one entry); 11 doubts answered one by one, 8 on the consent list" in s
    assert "words of the major doubts" not in s


def test_without_a_report_each_major_doubt_is_held_against_250_words(gated):
    """Without the explorer's report the driver counts the doubts itself, each major doubt against its bound, the
    major doubts against the bound of the doubts answered one by one; never their summed words against 250."""
    s = summary(gated)
    assert "words of the major doubts" not in s
    assert re.search(r"Longest major doubt: \d+ words \(bound 250\)", s)


# ---------------------------------------------------------------------------------------------- ADA.R70

def test_the_gate_runs_the_checks_again_after_its_merges(gated):
    """ADA.R70: "the merges are followed by a new assembly, the checks and the generation". The check file after the
    gate is the one the checks give on the merged model, and the summary says so."""
    from archdef import correct
    from archdef.checks import run as CR
    from archdef.cli import check_inputs
    assert gated["rc"] == 0
    project, out = gated["project"], gated["out"]
    cfg = CF.Config(project, CF.load(project), out)
    inp = check_inputs(project, cfg, out)
    want = correct.failures(None, CR.run(inp), inp.model)
    assert load_yaml(out / "architecture/widget/check/failures.yaml") == want
    assert "- Checks after the merges:" in summary(gated)
