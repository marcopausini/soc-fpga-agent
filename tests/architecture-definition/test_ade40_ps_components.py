"""ADE40 (PS part, ADA.R107, ADA.R108): the PS components of the fixture by class, the flow layer and the register
access layer that are none, a function that calls a flow refused. The system part of ADE40 (the interaction allocated
to its interface, the interface classes, `hsi-coverage`) is in `test_ade13_requests.py` and `test_ade1_seeded_faults.py`."""
import copy

from archdef.checks import run as CR


def test_components_are_the_elements_of_class_service_or_given(fx, tmp_path):
    t = fx.model().tree
    comps = {e["id"]: e["class"] for e in t.elements() if t.is_ps_component(e)}
    assert comps == {"STORPS": "service", "LIBRPS": "given"}
    for flow_or_ral in ("FLOWPS", "RALPSS", "PSSOFT"):                     # ADA.R67, ADA.R108
        assert not t.is_ps_component(t.by[flow_or_ral])
    assert t.by["LIBRPS"]["origin"] == "given" and t.by["LIBRPS"]["functions"][0]["api"]
    assert CR.failing_rules(fx.run(tmp_path)) == []


def test_functions_under_the_flow_layer_or_a_driver_tier_element_are_refused(fx, tmp_path):
    fx.item("FLOWPS")["functions"] = copy.deepcopy(fx.item("STORPS")["functions"][:1])
    res = fx.run(tmp_path)
    assert CR.failing_rules(res) == ["tree-form"], CR.report(res)


def test_a_function_that_calls_a_flow_is_refused(fx, tmp_path):
    """ADA.R108: a function calls no flow; what starts a flow is the `trigger` of its scenario. The function form has
    no field that states a call (the schema of `function` allows none), so the statement is refused."""
    fx.item("STORPS")["functions"][0]["calls"] = "FLWTON"
    res = fx.run(tmp_path)
    assert CR.failing_rules(res) == ["schema"], CR.report(res)


def test_a_step_cannot_call_a_flow_through_a_function_of_a_component(fx, tmp_path):
    """The call of a flow is a step of a scenario of functions, naming the flow by its item (`call: FLWTON`); a step
    naming `<component>.<function>` for a function not declared is refused (`step-call`)."""
    fx.item("FLWTON")["steps"][0]["call"] = "storage.start_tone"
    res = fx.run(tmp_path)
    assert CR.failing_rules(res) == ["step-call"], CR.report(res)
