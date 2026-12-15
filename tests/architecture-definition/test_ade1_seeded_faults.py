"""ADE1 (ADA.R55, ADA.R56): the seeded faults of evaluation §3.2, each on its own copy of the clean fixture, fail on
their own rule only; the clean fixture passes every rule. The information cases are seeded once each: printed, not
failed (ADA.R61).

"Trial n" is fault n of the trial's `seed_faults.py`, carried to this fixture; "new" a fault the trial did not seed.
"""
import copy

import pytest

from archdef.checks import products as P, run as CR
from archdef.common import item_hash


def drop(d, k):
    d.pop(k)


def _answered_holds_nothing(f):                      # trial 27
    f.item("PLRAAG").pop("allocated-to")
    f.add("pl", {"id": "ISSPAZ", "kind": "issue", "subtype": "gap", "iss": "ISS-25",
                 "text": "Which element holds the drain state?", "concerns": ["PLRAAG"], "check": ["allocation"],
                 "answer": {"text": "The tone generator.", "file": "answers/g1.md", "row": 3}, "raised_by": "check allocation"})


def _other_format(f):                                # trial 23: the WI-029 one-file form, level and element per item
    f.item("PLRAAG").update(level="pl", element="TONEPL")


def _cycle(f):
    f.item("PLRAAG")["derives-from"].append("PLRAAB")
    f.item("PLRAAB")["derives-from"].append("PLRAAG")


def _two_chosen(f):                                  # trial 7
    f.item("DECPAA")["options"][1]["chosen"] = True


def _one_option(f):                                  # trial 4
    d = f.item("DECPAA")
    d["options"] = d["options"][:1]


def _project_wide_two(f):                            # trial 5
    d = f.item("DECSAA")
    d["options"] = d["options"][:2]


def _one_sided_supersession(f):                      # trial 9, on this fixture: a supersedes with no superseded_by
    f.item("DECPAA")["supersedes"] = ["DECAAC"]


def _type_end(f):
    f.adds["items"].append({"id": "TYPXBR", "kind": "interface", "name": "Gain type to interconnect", "level": "pl",
                            "ends": ["GAINPL", "XBARPL"], "domains": ["PRMSMP", "PRMSMP"]})


def _methods_on_instance(f):
    f.item("GAINLL")["methods"] = copy.deepcopy(f.item("GAINPL")["methods"][:1])


def _functions_not_ps(f):
    f.item("TONEPL")["functions"] = copy.deepcopy(f.item("STORPS")["functions"][:1])


def _over_budget(f):                                 # trial 20
    f.item("PRMLTB")["budget"]["allocations"][0]["value"] = 900


def _render(f, key, rid, ref):
    """Adds to the spec.yaml of a module a requirement rendering item `rid`, traced (so that only the marks fail)."""
    s, t = f.spec(key), f.trace(key)
    r = copy.deepcopy(next(x for x in s["requirements"] if x.get("text")))
    r["id"], r["text"] = ref, f"Rendered {rid}."
    r.pop("uses", None)
    s["requirements"].append(r)
    t["ids"][ref] = rid
    t["fields"][f"/requirements/{len(s['requirements']) - 1}"] = [rid]


def _no_range(f):
    s, t = f.spec("gain"), f.trace("gain")
    mid = next(k for k, v in t["ids"].items() if v == "PRMSWD")
    next(p for p in s["parameters"] if p["id"] == mid).pop("range")


def _empty_view(f):
    f.views["budgets.md"] = ("<!-- generated: archdef generate -->\n# Budgets\n\n## Exceptions\n\nNone.\n\n## Content\n\n"
                             "No content: no budget is held in any field.\n")


def _doubt(f, n):
    f.doubts["gate"] = "g2"     # the doubts file of a gate not yet answered (AD §8 "Doubt form", CA-14 of WI-033)
    return next(d for d in f.doubts["doubts"] if d["number"] == n)


def _approved_no_answer(f):
    f.item("PLRAAG")["status"] = "approved"


def _register_width(f):
    f.hand["notes.md"] = "The register STATUS of the tone generator is 32-bit wide.\n"


FAULTS = [
    # SYR checks, extended
    ("schema", "item in the form of the other file format (trial 23)", _other_format),
    ("schema", "a field of AD §7 with a value outside its vocabulary", lambda f: f.item("PLRAAG").update(basis="taken")),
    ("vocabulary", "a type spelled outside the vocabulary", lambda f: f.item("PLRAAG").update(type="functionnal")),
    ("link-kind", "a decision assumption that is no assumption (trial 22)",
     lambda f: f.item("DECAAA").update(assumptions=["ISSPAB"])),
    ("direction", "a link in the wrong direction", lambda f: f.item("DECPAA").update(**{"derives-from": ["PLRAAA"]})),
    ("dangling", "a link to no item", lambda f: f.item("PLRAAG")["derives-from"].append("ZZZZZZ")),
    ("cycle", "a derives-from cycle", _cycle),
    ("quote", "a quote anchor whose exact text is not in its passage",
     lambda f: f.item("OPSAAA")["source"][0].update(exact="The host stops a test tone")),
    ("tree-ref", "an element reference to no element (trial 1)", lambda f: f.item("REQAAA").update(element="ZZZZZZ")),
    # AD §8, first table
    ("allocation", "a requirement with no allocated-to (trial 2)", lambda f: f.item("PLRAAG").pop("allocated-to")),
    ("allocation", "one held only by an answered issue (trial 27)", _answered_holds_nothing),
    ("allocation", "a PL requirement with two targets, neither an interface end",
     lambda f: f.item("PLRAAG").update(**{"allocated-to": ["TONEPL", "GAINPL"]})),
    ("interface-ends", "an interface with one end (trial 3)", lambda f: f.item("HSIXBR").update(ends=["PSSOFT"])),
    ("hsi", "a PS-PL interface with no HSI class (trial 12)", lambda f: f.item("HSIXBR").pop("hsi")),
    ("hsi", "class full without timing (trial 24)", lambda f: f.item("HSITNE")["hsi"].pop("timing")),
    ("hsi", "class full without timing at level system", lambda f: f.fields("PSPLIF")["hsi"].pop("timing")),
    ("hsi", "class reference without the ext-ref", lambda f: f.item("HSIXBR")["hsi"].pop("ext-ref")),
    ("hsi", "class none without its reason", lambda f: f.item("HSIMST")["hsi"].pop("reason")),
    ("tree-form", "two instance elements of one type with one name (trial 28, changed)",
     lambda f: f.item("GAINRR").update(name=f.item("GAINLL")["name"])),
    ("tree-form", "functions under an element that is no PS component", _functions_not_ps),
    ("tree-form", "an instance-of link to an element that is no PL module",
     lambda f: f.item("GAINRR").update(**{"instance-of": "XBARPL"})),
    ("tree-form", "an interface end at a type element that has instance elements", _type_end),
    ("tree-form", "methods under an instance element", _methods_on_instance),
    ("tree-form", "an instance set naming an element not instance-of its module (trial 21, changed)",
     lambda f: f.item("OPSAAA")["instances"][0].update(elements={"gain": "TONEPL"})),
    ("derivation", "a PS requirement without derives-from (trial 11)", lambda f: f.item("PSRAAC").pop("derives-from")),
    ("derivation", "a parameter with neither anchor nor derives-from", lambda f: f.item("PRMLAT").pop("derives-from")),
    ("decision-options", "a decision with one option (trial 4)", _one_option),
    ("project-wide-options", "a project-wide decision with two options (trial 5)", _project_wide_two),
    ("decision-consequences", "a decision with empty consequences (trial 6)",
     lambda f: f.item("DECPAA").update(consequences=[])),
    ("one-choice", "two choices in one decision (trial 7)", _two_chosen),
    ("pointer-choice", "a pointer in the choice (trial 8)",
     lambda f: f.item("DECPAA").update(choice="Home: main document, section 7.2")),
    ("supersession", "a one-sided supersession (trial 9)", _one_sided_supersession),
    ("draft-cite", "an item citing a draft decision, not marked held (trial 10)", lambda f: f.item("PLRAAB").pop("held")),
    ("decision-fields", "a decision without criteria", lambda f: f.item("DECPAA").pop("criteria")),
    ("decision-fields", "an option without its evidence anchor", lambda f: f.item("DECPAA")["options"][1].pop("evidence")),
    ("evidence", "an option's evidence naming no passage record (trial 26)",
     lambda f: f.item("DECAAA")["options"][0].update(evidence="passage:ZZZZZZ")),
    ("step-call", "a flow step calling a method not declared under its module (trial 14)",
     lambda f: f.step("FLWTON", "en").update(call="tone.start")),
    ("step-call", "a system step naming an item that is no requirement, decision or open request (trial 25)",
     lambda f: f.item("FLWSYS")["steps"][2].update(item="CTXAAA")),
    ("step-call", "a step calling a function not declared under its PS component",
     lambda f: f.step("FLWGAN", "load").update(call="storage.erase")),
    ("step-register", "a flow step naming a register access (trial 15)",
     lambda f: f.step("FLWTON", "set").update(args={"step": "TONE_CFG.STEP"})),
    ("wait", "a wait without deadline (trial 16)", lambda f: f.step("FLWTON", "wait_stable").pop("deadline")),
    ("method", "a driver method traced to no item", lambda f: f.item("TONEPL")["methods"][0].pop("derives-from")),
    ("method", "a function of a developed PS component traced to none",
     lambda f: f.item("STORPS")["functions"][0].pop("derives-from")),
    ("hsi-coverage", "a register of a full HSI no method reads or writes and no exclusion names",
     lambda f: f.item("HSITNE")["hsi"].pop("exclusions")),
    ("regref", "a register reference not in the register list",
     lambda f: f.item("TONEPL")["methods"][0].update(registers=["regs/tone_cfg.yaml#TONE_CFG.STEP.NONE"])),
    ("spec-schema", "a spec.yaml without a field the schema requires", lambda f: f.spec("gain")["identity"].pop("version")),
    ("spec-trace", "a field without trace (trial 13)", lambda f: f.trace("gain")["fields"].pop("/requirements/0")),
    ("clock-ref", "a reference to an unknown clock (trial 17)",
     lambda f: f.item("TONEPL")["clocks"][0].update(domain="ZZZZZZ")),
    ("crossing", "an interface between two clock domains with no crossing (trial 18)",
     lambda f: f.fields("DATAIF").pop("crossing")),
    ("modes", "a transition to an undeclared mode (trial 19)",
     lambda f: f.item("TONEPL")["modes"][0]["transitions"][0].update(to="HALT")),
    ("budget", "allocations over the limit (trial 20)", _over_budget),
    # AD §8, second table
    ("empty-view", "a view with no content for the thread", _empty_view),
    ("fact-stated-twice", "a requirement's text restating the value of the parameter it uses",
     lambda f: f.item("PLRAAE").update(text="The gain stage shall saturate a scaled sample at 16 bit.")),
    ("fact-stated-twice", "a register width restated", _register_width),
    ("specification-marks", "a spec.yaml without the range of a parameter that has one", _no_range),
    ("specification-marks", "a spec.yaml rendering a requirement of basis placed",
     lambda f: _render(f, "gain", "PLRAAF", "m0000aa")),
    ("specification-marks", "a spec.yaml rendering a requirement held by an open issue, reaching no system item",
     lambda f: _render(f, "tone", "PLRAAH", "m0000ab")),
    ("selection-coverage", "a piece of the selection with no outcome", lambda f: f.pieces["pieces"][0].pop("outcome")),
    ("doubt-form", "a doubt without a recommendation", lambda f: _doubt(f, 3).pop("recommendation")),
    ("doubt-form", "an option cut with an ellipsis", lambda f: _doubt(f, 3)["options"][1].update(text="Change the item as…")),
    ("doubt-form", "a doubt naming an item absent at the last assembly", lambda f: _doubt(f, 3)["changes"].append("ZZZZZZ")),
    ("doubt-form", "an option without its prepared edit", lambda f: _doubt(f, 3)["edits"].pop()),
    ("ledger-coverage", "a passage record with no outcome", lambda f: f.statements["rows"].pop(0)),
    ("ledger-coverage", "a passage record with two outcomes",
     lambda f: f.statements["rows"].append(copy.deepcopy(f.statements["rows"][0]))),
    ("approval-record", "an item approved with no answer in an answers file", _approved_no_answer),
]


def test_clean_fixture_passes_every_rule(fx, tmp_path):
    res = fx.run(tmp_path)
    assert CR.failing_rules(res) == []
    assert [r for r, fs in res["fail"].items() if fs is None] == [], "every rule runs on the fixture (none skipped)"


def test_every_rule_has_a_seeded_fault():
    assert {r for r, _, _ in FAULTS} == set(CR.RULES)


@pytest.mark.parametrize("rule,what,fault", FAULTS, ids=[f"{r}: {w}" for r, w, _ in FAULTS])
def test_seeded_fault_fails_its_rule_only(fx, tmp_path, rule, what, fault):
    fault(fx)
    res = fx.run(tmp_path)
    assert CR.failing_rules(res) == [rule], CR.report(res)


def test_information_cases_printed_not_failed(fx, tmp_path):
    # Same question, same quantity: two open issues on one item asking the same question
    q = fx.item("ISSPAB")
    fx.add("pl", {**copy.deepcopy(q), "id": "ISSPAY", "iss": "ISS-26"})
    # A link to an item that changed after it was used (AD §10): the hash recorded at use differs from the item now
    m = fx.model()
    fx.graphs["pl"]["used"] = {"DECPAA": item_hash({k: v for k, v in m.by["DECPAA"].items()
                                                    if not k.startswith("_")})}
    fx.item("DECPAA")["text"] = "A step change takes effect at the next frame."
    res = fx.run(tmp_path)
    assert CR.failing_rules(res) == []
    assert res["info"]["same-question"], CR.report(res)
    assert res["info"]["changed-after-use"], CR.report(res)
    rep = CR.report(res)
    assert "INFO same-question: " in rep and "INFO changed-after-use: 1" in rep


def test_information_cases_of_ad7_seeded_once_each(fx, tmp_path):
    """The information cases of AD §7, each seeded once: printed, not failed (ADA.R61, evaluation §3.2)."""
    base = P.info_cases(fx.inputs(tmp_path))
    # an operational scenario with no scenario of functions deriving from it
    fx.add("system", {"id": "OPSZZZ", "kind": "context", "subtype": "operational-scenario",
                      "text": "The host reads the tone state.", "source": [{"role": "placed", "anchor": "arch/main.md#poll"}]})
    # a requirement conditioned on a state that no modes field names
    fx.add("pl", {"id": "PLRZZZ", "kind": "requirement", "type": "functional", "basis": "derived", "level": "pl",
                  "text": "While the gain stage is muted, it shall output zero.", "verification": {"method": "test"},
                  "ears": {"pattern": "state", "condition": "While the gain stage is muted"}, "title": "Muted output",
                  "allocated-to": ["GAINPL"], "derives-from": ["DECAAB"]})
    cases = P.info_cases(fx.inputs(tmp_path))
    assert base["requirement allocated to several elements"] and base["decision governing several elements"]
    assert base["interface requirement also allocated to a module"]
    assert "OPSZZZ" in cases["operational scenario without a scenario of functions"]
    assert "PLRZZZ" in cases["requirement conditioned on a state that no modes field names"]
    res = fx.run(tmp_path)
    rep = CR.report(res)
    for k in cases:
        assert f"INFO case: {k}" in rep, k


def test_hold_only_by_an_open_issue_stating_the_check(fx, tmp_path):
    """ADA.R60: the derivation failure of PLRAAF is held by ISS-22 (check: derivation); with the answer written on the
    issue (ADA.R51) the failure is no longer held; an open issue that states another check holds nothing."""
    res = fx.run(tmp_path)
    assert [by for _, by in res["held"]["derivation"]] == [["ISS-22"]]
    fx.item("ISSPAA")["check"] = ["allocation"]
    assert CR.failing_rules(fx.run(tmp_path)) == ["derivation"]
    fx.item("ISSPAA")["check"] = ["derivation"]
    fx.item("ISSPAA")["answer"] = {"text": "It derives from the restart requirement.", "file": "answers/g1.md"}
    assert CR.failing_rules(fx.run(tmp_path)) == ["derivation"]


def test_instance_set_as_a_list_fails_tree_form_without_a_crash(fx, tmp_path):
    """L2 shakedown pass 1: the opscen and scen replies wrote `elements` as a list of ids; the rule `tree-form`
    crashed (AttributeError) and the run exited 1 with no stop report. Now it is a failure of the rule."""
    fx.item("OPSAAA")["instances"][0]["elements"] = ["TONEPL"]
    res = fx.run(tmp_path)
    assert "tree-form" in CR.failing_rules(res)
    assert any("not a mapping" in m for m in res["fail"]["tree-form"])


def test_a_rule_that_raises_is_reported_as_its_failure(fx, tmp_path, monkeypatch):
    from archdef.checks import rules as R
    rule = next(iter(R.GRAPH_RULES))

    def boom(inp):
        raise KeyError("x")
    monkeypatch.setitem(R.GRAPH_RULES, rule, boom)
    res = fx.run(tmp_path)
    assert any("could not run" in m for m in res["fail"][rule])
