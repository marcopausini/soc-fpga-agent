"""Consolidation of the skill: faulty variants of flags below the DUT and of a row with no flag (parameter override),
held and ruled in one record (held.yaml), SymbiYosys when JasperGold has no licence (D-18)."""
import yaml

from rtle_support import proj  # noqa: F401  (fixture)
from rtle_support import edit_yaml, result, run
from test_fixes_part2 import M, jasper_env, ready, script

V = "pl/qgain/checks/variants/variant_{}.sv"
SUB = {"FAKE_SUB": "1"}  # the stand-in slang writes a hierarchy below the top


def test_variant_flag_forced_at_its_instance_path(proj):
    ready(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["controls"][0]["flags"][0].update(path="u_lane0.g_k[1].u_sat"))
    rc, out = run("rtl.py", proj, M, "variants", env=SUB)
    assert rc == 0, out
    assert "force tb_top.dut.u_lane0.g_k[1].u_sat.s1_v = 0;" in (proj / V.format("C_1")).read_text()
    assert "force tb_top.dut.gain_q = 0;" in (proj / V.format("C_2")).read_text()


def test_variant_flag_path_refused_by_schema(proj):
    ready(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["controls"][0]["flags"][0].update(path="u_lane; $finish"))
    rc, out = run("plm.py", proj, M, "uarch")
    assert rc != 0 and "path" in out, out


def test_variant_row_without_flag_by_parameter_override(proj):
    ready(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["controls"][1].update(
        flags=[], override={"parameter": "SATURATE", "value": 0, "path": "u_sync"}))
    rc, out = run("rtl.py", proj, M, "variants", env=SUB)
    assert rc == 0, out
    v = (proj / V.format("C_2")).read_text()
    assert "defparam tb_top.dut.u_sync.SATURATE = 0;" in v and "force" not in v
    r = result(proj, "variants")
    assert {x["row"]: x["flag"] for x in r["variants"]}["C-2"] == "SATURATE=0"
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["controls"][1].pop("override"))
    rc, _ = run("rtl.py", proj, M, "variants", env=SUB)
    assert rc == 2 and any("C-2: no flag and no override" in x for x in result(proj, "variants")["failures"])


def test_held_and_ruled_in_one_record(proj):
    ready(proj)
    held = proj / "pl/qgain/held.yaml"
    held.write_text(yaml.safe_dump({"held": [{"issue": "ISS-11", "basis": "project authority, test"},
                                             {"issue": "ISS-11", "check": "uarch", "match": "x"}]}))
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d.update(issues=["ISS-11"]))
    rc, out = run("rtl.py", proj, M, "check", "--only", "latch")
    assert rc == 0 and result(proj, "rtl-check")["ruled_issues"] == {"ISS-11": "project authority, test"}, out
    for bad in ({"issue": "ISS-11"}, {"issue": "ISS-11", "check": "uarch"}, {"basis": "b"}):
        held.write_text(yaml.safe_dump({"held": [bad]}))
        rc, out = run("rtl.py", proj, M, "check", "--only", "latch")
        assert rc == 1 and "held.yaml" in out, (bad, out)
    held.write_text(yaml.safe_dump({"held": []}))
    (proj / "pl/qgain/ruled.yaml").write_text(yaml.safe_dump({"ruled": [{"issue": "ISS-11", "basis": "b"}]}))
    rc, out = run("rtl.py", proj, M, "check", "--only", "latch")
    assert rc == 1 and "merged into held.yaml" in out


def sby_env(proj, tmp_path, prove="PASS", cover="PASS", reached=("c_C_1", "c_C_2", "c_latency"), status=True):
    """A stand-in sby in the Yosys suite: writes each task's status and log as SymbiYosys does."""
    suite = tmp_path / "suite"
    (suite / "bin").mkdir(parents=True, exist_ok=True)
    st = 'echo {s} > formal_{t}/status' if status else 'true'
    lines = "".join(f'echo "summary: Reached cover statement {c} at props.sv:1 in step 2" >> formal_cover/logfile.txt; ' for c in reached)
    body = (f'mkdir -p formal_prove formal_cover; [ -f formal.sby ] || exit 9; grep -q "bind qgain qgain_sby_reset" qgain_sby_reset.sv || exit 8\n'
            f'{st.format(s=prove, t="prove")}; {st.format(s=cover, t="cover")}\n'
            f'echo "Assert failed in qgain: props.sv:3 (a_C_2)" > formal_prove/logfile.txt; : > formal_cover/logfile.txt; {lines}\n')
    script(suite / "bin" / "sby", body)
    edit_yaml(proj / "pl/config.yaml", lambda d: d["tools"].update(yosys_suite=str(suite)))


def test_d18_symbiyosys_when_jaspergold_has_no_licence(proj, tmp_path):
    ready(proj)
    jasper_env(proj, tmp_path, lic_fails=99)
    sby_env(proj, tmp_path)
    rc, out = run("rtl.py", proj, M, "impl", "--licence-poll", "1", "--licence-wait", "2")
    r = result(proj, "impl")
    assert rc == 0 and r["checks"]["formal"] == "pass" and r["figures"]["formal_engine"] == "symbiyosys", out
    assert "no JasperGold licence" in r["figures"]["formal_no_licence"]
    job = (proj / "pl/qgain/checks/impl/sby/formal.sby").read_text()
    assert "prove: mode prove" in job and "cover: mode cover" in job and "prep -top qgain" in job
    assert "sim -clock clk -clock clk_ctl -reset rst -rstlen 2 -n 2 -w" in job and "multiclock on" in job


def test_d18_same_pass_rule_on_symbiyosys(proj, tmp_path):
    ready(proj)
    jasper_env(proj, tmp_path, lic_fails=99)
    sby_env(proj, tmp_path, prove="UNKNOWN", reached=("c_C_1",))
    rc, out = run("rtl.py", proj, M, "impl", "--licence-poll", "1", "--licence-wait", "2")
    f = result(proj, "impl")["failures"]
    assert rc == 2, out
    assert any("a_C_2: cex" in x for x in f) and any("a_C_1: undetermined" in x for x in f)
    assert any("c_C_2: unreached" in x for x in f) and not any("c_C_1:" in x for x in f)


def test_d18_symbiyosys_without_status_is_broken(proj, tmp_path):
    ready(proj)
    jasper_env(proj, tmp_path, lic_fails=99)
    sby_env(proj, tmp_path, status=False)
    rc, out = run("rtl.py", proj, M, "impl", "--licence-poll", "1", "--licence-wait", "2")
    r = result(proj, "impl")
    assert rc == 1 and r["checks"]["formal"] == "broken" and "no status of task prove" in r["broken"], out


def test_d18_jaspergold_when_licensed(proj, tmp_path):
    ready(proj)
    jasper_env(proj, tmp_path, lic_fails=0)
    rc, out = run("rtl.py", proj, M, "impl")
    assert rc == 0 and result(proj, "impl")["figures"]["formal_engine"] == "jaspergold", out


def test_d18_symbiyosys_error_is_broken(proj, tmp_path):
    ready(proj)
    jasper_env(proj, tmp_path, lic_fails=99)
    sby_env(proj, tmp_path, cover="ERROR")
    rc, out = run("rtl.py", proj, M, "impl", "--licence-poll", "1", "--licence-wait", "2")
    r = result(proj, "impl")
    assert rc == 1 and r["checks"]["formal"] == "broken" and "task cover: ERROR" in r["broken"], out
