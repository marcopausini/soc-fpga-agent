"""PLM checks of the rtl-engineer skill: readiness (§4), stub, µarch (§5.2), testbench (§6), freeze list."""
from pathlib import Path

import yaml

from rtle_support import proj  # noqa: F401  (fixture)
from rtle_support import edit_yaml, result, run

M = "qgain"


def test_readiness_passes(proj):
    rc, out = run("plm.py", proj, M, "readiness")
    assert rc == 0, out
    r = result(proj, "readiness")
    assert r["checks"] == {"specification": "pass", "reference_model": "pass", "agreement": "pass", "control_rows": "pass"}
    assert (proj / "pl" / M / "readiness.md").is_file()
    assert "plm-1" in (proj / "pl" / M / "checks" / "check-log.md").read_text()


def test_readiness_requirement_without_testpoint(proj):
    tp = proj / "arch/modules/qgain/testplan.yaml"
    edit_yaml(tp, lambda d: d["testpoints"].pop(1))
    rc, out = run("plm.py", proj, M, "readiness")
    assert rc == 2
    assert any("QG-R2 verified by test has no testpoint" in f for f in result(proj, "readiness")["failures"])


def test_readiness_held_field_stops_unless_provisional(proj):
    sp = proj / "arch/modules/qgain/spec.yaml"
    edit_yaml(sp, lambda d: d["budgets"][0].update(value="ISS-7"))
    rc, _ = run("plm.py", proj, M, "readiness")
    assert rc == 2
    assert any("budget LATENCY held by ISS-7: stops PLM" in f for f in result(proj, "readiness")["failures"])
    edit_yaml(proj / "pl/config.yaml", lambda d: d["modules"][M].update(
        provisional={"LATENCY": {"value": 4, "issue": "ISS-7", "basis": "ruling of the project authority, test"}}))
    rc, out = run("plm.py", proj, M, "readiness")
    assert rc == 0, out
    assert result(proj, "readiness")["provisional"][0]["value"] == 4


def test_readiness_agreement_width(proj):
    f = proj / "model/facts.py"
    f.write_text(f.read_text().replace('"width": 32}, {"port": "m_axis_tdata"', '"width": 36}, {"port": "m_axis_tdata"'))
    rc, _ = run("plm.py", proj, M, "readiness")
    assert rc == 2
    fails = result(proj, "readiness")["failures"]
    assert any("stream s_axis_tdata: model width 36, specification 32" in x for x in fails)
    assert any("changed files" in x for x in fails)  # the model differs from its pinned revision


def test_readiness_cycle_bound_neither_number_nor_issue(proj):
    edit_yaml(proj / "pl/qgain/controls.yaml", lambda d: d["rows"][0].update(cycle_bound="soon"))
    rc, _ = run("plm.py", proj, M, "readiness")
    assert rc == 2
    assert any("cycle bound 'soon'" in x for x in result(proj, "readiness")["failures"])


def test_stub_ports(proj):
    rc, out = run("plm.py", proj, M, "stub")
    assert rc == 0, out
    s = (proj / "pl/qgain/stub/qgain.sv").read_text()
    for frag in ("module qgain #(", "parameter int W = 16", "input  logic [SSR*W-1:0] s_axis_tdata",
                 "output logic [SSR*W-1:0] m_axis_tdata", "input  logic [4-1:0] s_axi_awaddr", "output logic s_axi_awready",
                 "assign m_axis_tdata = '0;", "input  logic rst"):
        assert frag in s, frag


def prepare_uarch(proj):
    assert run("plm.py", proj, M, "readiness")[0] == 0
    assert run("plm.py", proj, M, "stub")[0] == 0
    assert run("plm.py", proj, M, "doc")[0] == 0


def test_uarch_passes_and_gate_page(proj):
    prepare_uarch(proj)
    rc, out = run("plm.py", proj, M, "uarch")
    assert rc == 0, out
    md = (proj / "pl/qgain/uarch/UARCH.md").read_text()
    assert "| S2 | s2_p | 6 |" in md and "s(W+18,30)" in md
    gate = (proj / "pl/qgain/uarch/gate.md").read_text()
    assert "`declared_freedom`: a write in the reset cycle is lost" in gate
    assert (proj / "pl/qgain/uarch/qgain-blocks.puml").read_text().startswith("@startuml")


def test_uarch_arithmetic_against_model(proj):
    prepare_uarch(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["nodes"][2].update(frac=14))
    rc, _ = run("plm.py", proj, M, "uarch")
    assert rc == 2
    fails = result(proj, "uarch")["failures"]
    assert any("node N-out" in f and "model stage output" in f for f in fails)


def test_uarch_bit_lost_without_saturation(proj):
    prepare_uarch(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["nodes"][2].update(saturation="none"))
    rc, _ = run("plm.py", proj, M, "uarch")
    assert any("integer bits" in f for f in result(proj, "uarch")["failures"])


def test_uarch_open_case_undecided(proj):
    prepare_uarch(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["open_cases"][1]["cases"].pop())
    rc, out = run("plm.py", proj, M, "open-cases")
    assert "reset" in out and "C-2" in out
    rc, _ = run("plm.py", proj, M, "uarch")
    assert rc == 2
    assert any("row C-2: case reset+gap+reg_write+saturation undecided" in f for f in result(proj, "uarch")["failures"])


def test_uarch_document_out_of_sync(proj):
    prepare_uarch(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["stages"][0].update(levels=5))
    rc, _ = run("plm.py", proj, M, "uarch")
    assert any("generated tables of UARCH.md differ" in f for f in result(proj, "uarch")["failures"])


def test_uarch_trace_and_unique(proj):
    prepare_uarch(proj)

    def f(d):
        d["elements"][1]["satisfies"] = ["QG-R9"]
        d["stages"][0]["id"] = "E-mul"
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", f)
    rc, _ = run("plm.py", proj, M, "uarch")
    fails = result(proj, "uarch")["failures"]
    assert any("satisfies QG-R9, not in spec.md" in x for x in fails)
    assert any("requirement QG-R4: no element or control decision" in x for x in fails)
    assert any("identifier E-mul" in x for x in fails)


def test_uarch_properties_rules(proj):
    prepare_uarch(proj)
    p = proj / "pl/qgain/uarch/qgain_props.sv"
    p.write_text(p.read_text().replace("c_C_2: cover", "c_X: cover").replace("!m_axis_tvalid);\n  c_C_1", "!dut.m_axis_tvalid);\n  c_C_1"))
    rc, _ = run("plm.py", proj, M, "uarch")
    fails = result(proj, "uarch")["failures"]
    assert any("no cover labelled c_C_2" in x for x in fails)
    assert any("hierarchical reference dut.m_axis_tvalid" in x for x in fails)


def test_uarch_budget(proj):
    prepare_uarch(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["resources"].update(dsp=3))
    run("plm.py", proj, M, "doc")
    rc, _ = run("plm.py", proj, M, "uarch")
    assert any("DSP 3 above the budget 2" in x for x in result(proj, "uarch")["failures"])


def test_uarch_properties_compile_broken_tool(proj):
    prepare_uarch(proj)
    rc, _ = run("plm.py", proj, M, "uarch", env={"FAKE_SLANG_FAIL": "1"})
    assert rc == 2
    assert any("do not compile against the stub" in x for x in result(proj, "uarch")["failures"])


def test_tb_check(proj):
    prepare_uarch(proj)
    rc, out = run("plm.py", proj, M, "tb")
    assert rc == 0, out
    rc, _ = run("plm.py", proj, M, "tb", env={"FAKE_VACUOUS": "1"})
    assert rc == 2
    assert any("test_gaps passes on the port-only stub" in x for x in result(proj, "tb")["failures"])


def test_tb_trace(proj):
    prepare_uarch(proj)
    (proj / "pl/qgain/tb/test_qgain.py").write_text("def test_gain(): pass\ndef test_gaps(): pass\n")
    rc, _ = run("plm.py", proj, M, "tb")
    assert any("test test_reset not found" in x for x in result(proj, "tb")["failures"])


def test_freeze(proj):
    f = "pl/qgain/uarch/uarch.yaml"
    rc, out = run("freeze.py", proj, M, "add", proj / f, "--by", "µarch gate, test")
    assert rc == 0, out
    assert run("freeze.py", proj, M, "check")[0] == 0
    p = proj / f
    p.write_text(p.read_text() + "# changed\n")
    rc, out = run("freeze.py", proj, M, "check")
    assert rc == 2 and "uarch.yaml: hash" in out
    rc, out = run("freeze.py", proj, M, "add", proj / f, "--by", "PLM 3, test")
    fl = yaml.safe_load((proj / "pl/qgain/freeze.yaml").read_text())
    assert "earlier hash" in fl["entries"][0]["note"]
    assert run("freeze.py", proj, M, "list")[1].strip() == f


def test_missing_config_is_broken(proj):
    (proj / "pl/config.yaml").unlink()
    rc, out = run("plm.py", proj, M, "readiness")
    assert rc == 1 and "broken tool" in out


def test_failure_held_by_issue(proj):
    tp = proj / "arch/modules/qgain/testplan.yaml"
    edit_yaml(tp, lambda d: d["testpoints"].pop(1))
    (proj / "pl/qgain/held.yaml").write_text(yaml.safe_dump({"held": [
        {"check": "readiness", "match": "QG-R2 verified by test has no testpoint", "issue": "ISS-11"}]}))
    rc, out = run("plm.py", proj, M, "readiness")
    assert rc == 0, out
    r = result(proj, "readiness")
    assert r["failures"] == [] and "[held by ISS-11]" in r["held_by_issue"][0]
    (proj / "pl/qgain/held.yaml").write_text(yaml.safe_dump({"held": [{"match": "x"}]}))
    assert run("plm.py", proj, M, "readiness")[0] == 1
