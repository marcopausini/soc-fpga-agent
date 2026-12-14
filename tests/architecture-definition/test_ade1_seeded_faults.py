"""ADE1 (ADA.R55, ADA.R56): the clean fixture passes every rule; each seeded fault of evaluation 3.2 fails on its own rule
only. Also ADA.R60 (what an open issue holds) and ADA.R61 (the report)."""
import pytest

from conftest import failing_rules


def spec_row_for(fx, item_id, section, row):
    """Add a row to the spec.yaml and its trace as the generator would (to seed a fault of a rule that reads the spec)."""
    from archdef.generators.spec import mid
    g = mid("SYSREQ")
    fx.d["trace"]["ids"][g] = "SYSREQ"
    row = dict(row, id=mid(item_id), **{"derives-from": [g]})
    fx.d["spec"].setdefault(section, []).append(row)
    fx.d["trace"]["ids"][row["id"]] = item_id
    fx.d["trace"]["fields"][f"/{section}/{len(fx.d['spec'][section]) - 1}"] = [item_id]


def f_other_format(fx): fx.item("PLREQA")["level"] = "pl"
def f_vocab_type(fx): fx.item("PLREQA")["type"] = "functionall"
def f_vocab_basis(fx): fx.item("PLREQA")["basis"] = "bogus"
def f_link_kind(fx): fx.item("DECPWD")["uses"] = ["OPSTNE"]
def f_direction(fx): fx.item("DECDRF")["held"] = ["PLREQA"]
def f_dangling(fx): fx.item("PLREQA")["derives-from"] = ["SYSREQ", "ZZZZZZ"]
def f_quote(fx): fx.item("PRMSTP")["source"][0]["exact"] = "A sentence the passage does not hold."
def f_tree_ref(fx): fx.item("SYSREQ")["element"] = "ZZZZZZ"


def f_cycle(fx):
    fx.item("SYSRQA")["derives-from"] = ["SYSRQB"]
    fx.item("SYSRQB")["derives-from"] = ["SYSRQA"]


def f_alloc_none(fx): fx.item("PLREQA").pop("allocated-to")


def f_alloc_answered(fx):
    fx.item("PLREQA").pop("allocated-to")
    fx.add("pl", {"id": "ISSANS", "kind": "issue", "subtype": "gap", "iss": "ISS-99", "text": "Which element holds it?",
                  "concerns": ["PLREQA"], "check": "allocation", "answer": {"text": "The tone generator."}})


def f_alloc_two(fx): fx.item("PLREQA")["allocated-to"] = ["TONEPL", "GAINPL"]
def f_ends(fx): fx.node("CLKIFA")["ends"] = ["CLKDEV"]
def f_hsi_none(fx): fx.node("HSITNE")["hsi"].pop("class")
def f_hsi_timing(fx): fx.node("HSITNE")["hsi"].pop("timing")
def f_hsi_system(fx): fx.node("HSISYS")["hsi"] = {"class": "full", "blocks": ["TONE_CFG"], "apply": "immediate"}
def f_hsi_ref(fx): fx.node("HSIVND")["hsi"].pop("ext-ref")
def f_hsi_reason(fx): fx.node("HSISYS")["hsi"].pop("reason")
def f_tf_names(fx): fx.node("GAINUL")["name"] = fx.node("GAINDL")["name"]; fx.node("GAINUL")["role"] = "x"


def f_tf_functions(fx): fx.node("TDRVPS")["functions"] = [{"name": "f", "purpose": "x", "derives-from": ["PSREQA"]}]
def f_tf_instance_of(fx): fx.node("GAINDL")["instance-of"] = "TDRVPS"
def f_tf_end_type(fx):
    fx.d["tree"]["items"].append({"id": "EXTRAA", "kind": "interface", "name": "Spare link", "level": "pl", "ends": ["GAINPL", "HOSTXT"]})


def f_tf_methods_inst(fx):
    fx.node("GAINDL")["methods"] = [{"name": "m", "purpose": "x", "precondition": "x", "completion": "x", "idempotency": "x",
                                    "derives-from": ["PSREQB"]}]


def f_tf_set(fx): fx.item("OPSTNE")["instances"][0]["elements"] = ["tone/gain_dl"]
def f_instances(fx): fx.item("OPSTNE")["instances"][0]["elements"] = ["nosuch"]
def f_deriv_req(fx): fx.item("PSREQA").pop("derives-from")
def f_deriv_param(fx): fx.add("pl", {"id": "PRMNEW", "kind": "parameter", "text": "A new value", "value": {"v": "3"}})
def f_dec_opts(fx): fx.item("DECDRF")["options"] = fx.item("DECDRF")["options"][:1]
def f_pw_opts(fx): fx.item("DECNEW")["options"] = fx.item("DECNEW")["options"][:2]
def f_dec_cons(fx): fx.item("DECDRF")["consequences"] = []
def f_one_choice(fx): [o.update(chosen=True) for o in fx.item("DECDRF")["options"]]
def f_pointer(fx): fx.item("DECDRF")["choice"] = "Home: main document, section 7.2"
def f_supersession(fx): fx.item("DECOLD").pop("superseded_by")
def f_draft_cite(fx): fx.item("PLREQB").pop("held")
def f_dec_crit(fx): fx.item("DECDRF").pop("criteria")
def f_dec_evid(fx): fx.item("DECDRF")["options"][0].pop("evidence")
def f_evidence(fx): fx.item("DECDRF")["options"][0]["evidence"] = "passage:ZZZZZZ"
def step(fx, flow, sid): return next(s for s in fx.item(flow)["steps"] if s.get("id") == sid)
def f_call_method(fx): step(fx, "FLWSTA", "en")["call"] = "tone.start"
def f_call_function(fx): step(fx, "FLWSTA", "cfg")["call"] = "cfg_store.nothing"
def f_call_sys(fx): fx.item("FLWSYS")["steps"][1]["item"] = "PRMSTP"
def f_register(fx): step(fx, "FLWSTA", "set")["call"] = "regs/tone_cfg.yaml#TONE_CFG.STEP"
def f_wait(fx): step(fx, "FLWSTA", "wait_stable").pop("deadline")
def f_method(fx): fx.node("TONEPL")["methods"][0]["derives-from"] = []
def f_method_fn(fx): fx.node("CFGSVC")["functions"][0].pop("derives-from")


def f_cov(fx): fx.node("HSITNE")["hsi"].pop("exclusions")
def f_regref(fx): fx.node("TONEPL")["methods"][0]["registers"].append("regs/tone_cfg.yaml#TONE_CFG.NOPE.X")


def f_spec_schema(fx):
    fx.d["spec"].pop("testplan")
    fx.d["trace"]["fields"].pop("/testplan")


def f_spec_trace(fx): fx.d["trace"]["fields"].pop("/parameters/0")
def f_clock(fx): fx.node("TONEPL")["clocks"][0]["domain"] = "ZZZZZZ"
def f_crossing(fx): fx.node("DATAIF").pop("crossing")
def f_modes(fx): fx.node("TONEPL")["modes"][0]["transitions"][0]["to"] = "HALT"
def f_budget(fx): fx.item("PRMLTB")["budget"]["allocations"][0]["value"] = 800
def f_fact_param(fx): fx.item("PLREQA")["text"] = "The tone step shall be 1024."
def f_fact_reg(fx): fx.item("PLREQD")["text"] = "While the gain stage is bypassed, the GAIN register of 32-bit width is not written."
def f_sel(fx): fx.d["pieces"]["pieces"][9].pop("outcome")
def f_ledger_none(fx): fx.d["ledger"]["rows"] = [r for r in fx.d["ledger"]["rows"] if r.get("passage") != "P01"]
def f_ledger_two(fx): fx.d["ledger"]["rows"].append({"passage": "P02", "outcome": "no-design-content"})
def f_approval(fx): fx.d["applied"]["approval"]["set"].remove("DECNEW")


def f_marks_range(fx):
    next(p for p in fx.d["spec"]["parameters"] if p.get("range")).pop("range")


def f_marks_placed(fx):
    spec_row_for(fx, "PLREQP", "requirements", {"kind": "requirement", "type": "functional", "class": "function", "text": "A rule long enough for the made-up schema of the module.",
                                                "verification": "test"})


def f_marks_held(fx):
    fx.add("pl", {"id": "PLREQH", "kind": "requirement", "type": "functional", "basis": "derived", "text": "A rule that rests on a decision only.",
                  "allocated-to": ["TONEPL"], "derives-from": ["DECDRF"], "held": ["DECDRF"]})
    fx.add("pl", {"id": "ISSHLD", "kind": "issue", "subtype": "gap", "iss": "ISS-98", "text": "An open point.", "concerns": ["PLREQH"]})
    spec_row_for(fx, "PLREQH", "requirements", {"kind": "requirement", "type": "functional", "class": "function", "text": "A rule long enough for the made-up schema of the module.",
                                                "verification": "test"})


def f_marks_width(fx):
    fx.add("system", {"id": "PRMWD2", "kind": "parameter", "text": "Other width", "value": {"v": "24"}, "unit": "bits",
                      "source": fx.item("PRMWID")["source"]})
    fx.node("STROUT")["signals"]["GAINDL"][0]["width"] = "PRMWD2"


def f_doubt_rec(fx): fx.d["doubts"]["doubts"][0].pop("recommendation")
def f_doubt_cut(fx): fx.d["doubts"]["doubts"][1]["options"][0]["text"] = "Option a of choice 2 that stops at the…"
def f_doubt_item(fx): fx.d["doubts"]["doubts"][2]["changes"] = ["ZZZZZZ"]
def f_doubt_edit(fx): fx.d["doubts"]["doubts"][3]["options"][1].pop("edit")


def f_empty_view(fx):
    (fx.root / "architecture/widget/views/budgets.md").write_text("# Budgets\n\n## Exceptions\n\nNone.\n\n## Content\n\nNo content: no budget figure is held.\n", encoding="utf-8")


FAULTS = [
    ("schema", f_other_format), ("vocabulary", f_vocab_type), ("vocabulary", f_vocab_basis), ("link-kind", f_link_kind),
    ("direction", f_direction), ("dangling", f_dangling), ("cycle", f_cycle), ("quote", f_quote), ("tree-ref", f_tree_ref),
    ("allocation", f_alloc_none), ("allocation", f_alloc_answered), ("allocation", f_alloc_two), ("interface-ends", f_ends),
    ("hsi", f_hsi_none), ("hsi", f_hsi_timing), ("hsi", f_hsi_system), ("hsi", f_hsi_ref), ("hsi", f_hsi_reason),
    ("tree-form", f_tf_names), ("tree-form", f_tf_functions), ("tree-form", f_tf_instance_of), ("tree-form", f_tf_end_type),
    ("tree-form", f_tf_methods_inst), ("tree-form", f_tf_set), ("instances", f_instances), ("derivation", f_deriv_req), ("derivation", f_deriv_param),
    ("decision-options", f_dec_opts), ("project-wide-options", f_pw_opts), ("decision-consequences", f_dec_cons),
    ("one-choice", f_one_choice), ("pointer-choice", f_pointer), ("supersession", f_supersession), ("draft-cite", f_draft_cite),
    ("decision-fields", f_dec_crit), ("decision-fields", f_dec_evid), ("evidence", f_evidence),
    ("step-call", f_call_method), ("step-call", f_call_function), ("step-call", f_call_sys), ("step-register", f_register),
    ("wait", f_wait), ("method", f_method), ("method", f_method_fn), ("hsi-coverage", f_cov), ("regref", f_regref),
    ("spec-schema", f_spec_schema), ("spec-trace", f_spec_trace), ("clock-ref", f_clock), ("crossing", f_crossing),
    ("modes", f_modes), ("budget", f_budget), ("empty-view", f_empty_view), ("fact-twice", f_fact_param),
    ("fact-twice", f_fact_reg), ("spec-marks", f_marks_range), ("spec-marks", f_marks_placed), ("spec-marks", f_marks_held),
    ("spec-marks", f_marks_width), ("selection-coverage", f_sel), ("doubt-form", f_doubt_rec), ("doubt-form", f_doubt_cut),
    ("doubt-form", f_doubt_item), ("doubt-form", f_doubt_edit), ("ledger-coverage", f_ledger_none),
    ("ledger-coverage", f_ledger_two), ("approval-record", f_approval),
]


def test_clean_fixture_passes_every_rule(fx):
    rep = fx.check()
    assert failing_rules(rep) == []
    assert not any(v is None for v in rep.rules.values()), "every rule must have its input in the fixture"
    assert rep.held == 0


@pytest.mark.parametrize("rule,fault", FAULTS, ids=[f"{r}-{f.__name__}" for r, f in FAULTS])
def test_seeded_fault_fails_its_own_rule_only(fx, rule, fault):
    fault(fx)
    assert failing_rules(fx.check()) == [rule]


def test_every_rule_of_the_checker_has_a_seeded_fault(fx):
    seeded = {r for r, _ in FAULTS}
    rules = set(fx.check().rules)
    assert rules - seeded == set(), f"rules without a seeded fault: {sorted(rules - seeded)}"


def test_an_open_issue_that_states_the_check_holds_the_failure(fx):
    f_alloc_none(fx)
    fx.add("pl", {"id": "ISSHOL", "kind": "issue", "subtype": "gap", "iss": "ISS-90", "text": "The check allocation fails here.",
                  "concerns": ["PLREQA"], "check": "allocation", "cause": "check"})
    rep = fx.check()
    assert failing_rules(rep) == [] and rep.held == 1


def test_an_issue_for_another_cause_does_not_hold(fx):
    f_alloc_none(fx)
    fx.add("pl", {"id": "ISSOTH", "kind": "issue", "subtype": "gap", "iss": "ISS-91", "text": "Another question.", "concerns": ["PLREQA"]})
    assert failing_rules(fx.check()) == ["allocation"]


def test_failures_are_reported_by_rule_and_cause_and_placed_apart(fx):
    f_alloc_none(fx)
    f_deriv_req(fx)
    fx.add("pl", {"id": "ISSPLC", "kind": "issue", "subtype": "gap", "iss": "ISS-92", "text": "Held by placement.",
                  "concerns": ["PLREQA"], "check": "allocation", "cause": "placed-hold"})
    rep = fx.check()
    import yaml
    doc = yaml.safe_load(rep.failures_file())
    assert doc["allocation"]["placed-hold"][0]["issue"] == "ISS-92" and doc["allocation"]["unheld"] == []
    assert doc["derivation"]["unheld"]


def test_information_cases_are_printed_and_not_failed(fx):
    for n in (1, 2):
        fx.add("pl", {"id": f"ISSQ{n}AA"[:6].replace("1", "A").replace("2", "B"), "kind": "issue", "subtype": "gap", "iss": f"ISS-9{n}",
                      "text": "Which clock holds the bus?", "concerns": ["TONEPL"]})
    fx.item("PLREQB")["used-rev"] = {"DECDRF": 1}
    fx.item("DECDRF")["rev"] = 2
    rep = fx.check()
    assert failing_rules(rep) == []
    assert any("same-question: 1 question" in x for x in rep.info) and any("stale-links: 1" in x for x in rep.info)
