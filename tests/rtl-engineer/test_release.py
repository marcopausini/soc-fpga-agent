"""Release revision of the skill: the formal fallback reached without a wrapper (-no_wait, ELC005, a wait inside
JasperGold, multiclock), the D-15 front-end check of the properties in PLM 2, faulty variants through generate scopes,
every row run and caught at its row, instance paths stated in PLM 2 and checked in RTL 1, the guard probe right after
the marker, issues.kinds in the configuration template."""
import json
import subprocess
import sys

import yaml

from rtle_support import proj  # noqa: F401  (fixture)
from rtle_support import SCRIPTS, edit_yaml, result, run
from test_close import SUB, V, sby_env
from test_fixes_part2 import CFG, M, jasper_env, ready, script

UA = "pl/qgain/uarch/uarch.yaml"
LIC = "--licence-poll", "1", "--licence-wait", "2"


def jg_stand_in(proj, tmp_path, body):
    jasper_env(proj, tmp_path, lic_fails=0)
    jg = script(tmp_path / "jg2", f'echo "args: $*"\n{body}')
    edit_yaml(proj / CFG, lambda d: d["tools"].update(jasper=str(jg)))


# ---------------------------------------------------------------- formal fallback
def test_fallback_no_wait_and_elc005_reach_symbiyosys(proj, tmp_path):
    ready(proj)
    jg_stand_in(proj, tmp_path, 'case "$*" in *-no_wait*) echo "ERROR (ELC005): Failed to check out license feature"; exit 2;; esac\n'
                                'echo "INFO: Waiting for license"; sleep 30\n')
    sby_env(proj, tmp_path)
    rc, out = run("rtl.py", proj, M, "impl", *LIC)
    r = result(proj, "impl")
    assert rc == 0 and r["figures"]["formal_engine"] == "symbiyosys" and "ELC005" in r["figures"]["formal_no_licence"], out
    assert "-no_wait" in (proj / "pl/qgain/checks/impl/jg.log").read_text()


def test_fallback_wait_inside_jaspergold_is_no_licence(proj, tmp_path):
    ready(proj)
    jg_stand_in(proj, tmp_path, 'echo "INFO: Waiting for license"; sleep 30\n')
    sby_env(proj, tmp_path)
    rc, out = run("rtl.py", proj, M, "impl", "--timeout", "2", *LIC)
    r = result(proj, "impl")
    assert rc == 0 and r["figures"]["formal_engine"] == "symbiyosys", out


def test_fallback_timeout_without_licence_wait_stays_broken(proj, tmp_path):
    ready(proj)
    jg_stand_in(proj, tmp_path, 'echo "INFO: proving"; sleep 30\n')
    rc, out = run("rtl.py", proj, M, "impl", "--timeout", "2", *LIC)
    assert rc == 1 and "did not finish" in result(proj, "impl")["broken"], out


def test_fallback_multiclock_off_for_one_clock(proj, tmp_path):
    ready(proj)
    spec = next(proj.rglob("modules/qgain/spec.yaml"))
    edit_yaml(spec, lambda d: d.update(clocks=d["clocks"][:1]))
    jasper_env(proj, tmp_path, lic_fails=99)
    sby_env(proj, tmp_path)
    run("rtl.py", proj, M, "impl", *LIC)
    job = (proj / "pl/qgain/checks/impl/sby/formal.sby").read_text()
    assert "multiclock off" in job and "sim -clock clk -reset rst" in job


# ---------------------------------------------------------------- D-15 in PLM 2
def test_d15_properties_through_the_symbiyosys_front_end(proj, tmp_path):
    ready(proj)
    rc, out = run("plm.py", proj, M, "uarch")
    assert rc == 0 and "yosys" in out and "prep -top qgain" in out, out
    yosys = script(tmp_path / "tools" / "suite" / "bin" / "yosys", 'echo "ERROR: encountered unsupported SVA feature" >&2; exit 1\n')
    rc, out = run("plm.py", proj, M, "uarch")
    assert rc == 2 and "not read by the SymbiYosys front end (D-15" in out, out
    yosys.unlink()
    props = proj / "pl/qgain/uarch/qgain_props.sv"
    props.write_text(props.read_text().replace("v_q[2] || !m_axis_tvalid", "s_axis_tvalid |-> ##1 $past(m_axis_tvalid, 1, 1'b1, @(posedge clk))"))
    script(tmp_path / "tools" / "suite" / "bin" / "yosys", "exit 0\n")
    rc, out = run("plm.py", proj, M, "uarch")
    assert rc == 2 and all(w in out for w in ("no implication", "no sequence delay", "no clocking argument to $past")), out


# ---------------------------------------------------------------- variants
def test_variants_variant_path_through_generate_scopes(proj):
    ready(proj)
    edit_yaml(proj / UA, lambda d: d["controls"][0]["flags"][0].update(path="u_lane0.u_sat"))
    rc, out = run("rtl.py", proj, M, "variants", env=SUB)
    v = (proj / V.format("C_1")).read_text()
    assert rc == 0 and "force tb_top.dut.u_lane0.g_k[0].u_sat.s1_v = 0;" in v and "force tb_top.dut.u_lane0.g_k[1].u_sat.s1_v = 0;" in v, out
    edit_yaml(proj / UA, lambda d: d["controls"][0]["flags"][0].update(path="u_lane1.u_sat"))   # a repeated body
    rc, out = run("rtl.py", proj, M, "variants", env=SUB)
    assert rc == 0 and "u_lane1.g_k[1].u_sat.s1_v" in (proj / V.format("C_1")).read_text(), out


def test_variants_every_row_run_after_a_broken_one(proj):
    ready(proj)
    edit_yaml(proj / UA, lambda d: d["controls"][0]["flags"][0].update(path="u_lane0.u_nothere"))
    rc, out = run("rtl.py", proj, M, "variants", env=SUB)
    r = result(proj, "variants")
    assert rc == 1 and r["verdict"] == "broken", out
    assert {x["row"]: x["verdict"] for x in r["variants"]} == {"C-1": "broken", "C-2": "caught"}
    assert "u_lane0.u_nothere not in the RTL" in [x for x in r["variants"] if x["row"] == "C-1"][0]["reason"]


def test_variants_caught_only_at_its_row(proj, tmp_path):
    ready(proj)
    tp = next(proj.rglob("modules/qgain/testplan.yaml"))
    edit_yaml(tp, lambda d: [t.update(shows=["QG-R9"]) for t in d["testpoints"] if t["id"] == "QG-T2"])
    rc, out = run("rtl.py", proj, M, "variants")
    r = result(proj, "variants")
    assert rc == 2 and {x["row"]: x["verdict"] for x in r["variants"]}["C-1"] == "not caught", out
    assert any("C-1" in f and "not caught at its row" in f and "test_gaps" in f for f in r["failures"])
    sim = tmp_path / "tools" / "sim.py"
    sim.write_text(sim.read_text().replace('"assertion_failures": 0', '"assertion_failures": ["u_props.a_C_1"] if ex else 0'))
    rc, out = run("rtl.py", proj, M, "variants")
    assert rc == 0 and [x for x in result(proj, "variants")["variants"] if x["row"] == "C-1"][0]["at_row"] == ["u_props.a_C_1"], out


# ---------------------------------------------------------------- instance paths
def test_plm2_states_instance_paths(proj):
    ready(proj)
    edit_yaml(proj / UA, lambda d: d["modules"].append({"name": "qgain_lane", "implements": ["E-mul"], "top": False}))
    rc, out = run("plm.py", proj, M, "uarch")
    assert rc == 2 and "module qgain_lane: no instances" in out, out
    edit_yaml(proj / UA, lambda d: (d["modules"][-1].update(instances=["u_lane0"]), d["controls"][0]["flags"][0].update(path="u_lane9")))
    rc, out = run("plm.py", proj, M, "uarch")
    assert rc == 2 and "path u_lane9 is not an instance path" in out, out
    edit_yaml(proj / UA, lambda d: (d["modules"][-1].update(instances=["u_lane0.u_sat"]), d["controls"][0]["flags"][0].update(path="u_lane0.g_k[1].u_sat")))
    rc, out = run("plm.py", proj, M, "uarch")
    assert "is not an instance path" not in out and "no instances" not in out, out


def test_rtl1_checks_instance_paths(proj, tmp_path):
    from test_rtl import hierarchical
    hierarchical(proj, tmp_path)
    edit_yaml(proj / UA, lambda d: d["modules"][-2].update(instances=["u_lane0", "u_lane7"]))
    ready(proj)
    rc, out = run("rtl.py", proj, M, "check", "--only", "hierarchy", env=SUB)
    f = result(proj, "rtl-check")["failures"]
    assert rc == 2 and any("instance u_lane7 of qgain_lane: not in the RTL" in x for x in f), out
    assert any("instance u_lane1 of qgain_lane: not stated" in x for x in f)


def test_ast_instances_real_slang_form():
    """The generate scopes as slang 10 writes them: a loop entry by its genvar, a named block, a repeated body."""
    sys.path.insert(0, str(SCRIPTS))
    import rtl as R
    inst = lambda n, b, *m: {"kind": "Instance", "name": n, "body": b if " " in b else {"kind": "InstanceBody", "name": b, "definition": f"1 {b}", "members": list(m)}}  # noqa: E731
    entry = lambda k, *m: {"kind": "GenerateBlock", "name": "", "isUninstantiated": False, "members": [{"kind": "Parameter", "name": "k", "value": str(k)}, *m]}  # noqa: E731
    lane = inst("u_ch0", "lane", {"kind": "GenerateBlockArray", "name": "g_k", "members": [entry(2, inst("u_sat", "sat")), entry(3, inst("u_sat", "9 sat"))]},
                {"kind": "GenerateBlock", "name": "g_one", "isUninstantiated": False, "members": [inst("u_one", "9 sat")]},
                {"kind": "GenerateBlock", "name": "g_off", "isUninstantiated": True, "members": [inst("u_off", "9 sat")]})
    ast = {"kind": "Root", "members": [inst("top", "top", lane, inst("u_ch1", "8 lane"))]}
    got = R.ast_instances(ast, "top")
    assert got == {"u_ch0": "lane", "u_ch0.g_k[2].u_sat": "sat", "u_ch0.g_k[3].u_sat": "sat", "u_ch0.g_one.u_one": "sat",
                   "u_ch1": "lane", "u_ch1.g_k[2].u_sat": "sat", "u_ch1.g_k[3].u_sat": "sat", "u_ch1.g_one.u_one": "sat"}
    assert R.resolve("u_ch0.u_sat", got) == ["u_ch0.g_k[2].u_sat", "u_ch0.g_k[3].u_sat"]
    assert R.resolve("u_ch1.g_k[3].u_sat", got) == ["u_ch1.g_k[3].u_sat"] and R.resolve("u_sat", got) == []


# ---------------------------------------------------------------- guard order, configuration template
def test_guard_guard_denies_right_after_the_marker(proj):
    ready(proj)
    rc, out = run("guard.py", "start", proj, M, "plm-3")
    assert rc == 0 and "probe it now" in out, out
    ev = {"tool_name": "Read", "tool_input": {"file_path": str(proj / "pl/qgain/rtl/qgain.sv")}, "cwd": str(proj)}
    r = subprocess.run([sys.executable, str(SCRIPTS / "guard.py"), "hook"], input=json.dumps(ev), capture_output=True, text=True)
    assert '"deny"' in r.stdout


def test_config_template_names_issue_kinds():
    t = (SCRIPTS.parent / "assets/templates/config.yaml").read_text()   # a template with placeholders, not YAML
    block = t.split("  kinds:", 1)[1].split("company:", 1)[0]
    kinds = yaml.safe_load(block.replace("<role>", "role"))
    assert isinstance(kinds, dict) and {"microarchitecture", "tool", "method", "verification"} <= set(kinds)


def test_variants_row_without_result_file_is_broken_and_the_rest_run(proj, tmp_path):
    ready(proj)
    sim = tmp_path / "tools" / "sim.py"
    sim.write_text(sim.read_text().replace("os.makedirs(out, exist_ok=True)", "os.makedirs(out, exist_ok=True)\nif ex and out.endswith('C_1'): sys.exit(3)"))
    rc, out = run("rtl.py", proj, M, "variants")
    r = result(proj, "variants")
    assert rc == 1 and {x["row"]: x["verdict"] for x in r["variants"]} == {"C-1": "broken", "C-2": "caught"}, out
