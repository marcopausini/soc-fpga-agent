"""RTL checks of the rtl-engineer skill: §4.1 loop with its limit, §4.2 parsers and broken tools, §4.3 variants and
mutants, §5 report; the guard, issues and run records."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import yaml

from rtle_support import proj  # noqa: F401  (fixture)
import rtl as R  # noqa: E402  (on the path through rtle_support)
from rtle_support import SCRIPTS, edit_yaml, result, run

M = "qgain"


def ready(proj):
    for cmd in ("readiness", "stub", "doc"):
        assert run("plm.py", proj, M, cmd)[0] == 0
    assert run("rtl.py", proj, M, "gen")[0] == 0
    files = ["pl/qgain/uarch/uarch.yaml", "pl/qgain/uarch/UARCH.md", "pl/qgain/uarch/qgain_props.sv", "pl/qgain/controls.yaml",
             "pl/qgain/tb/test_qgain.py"]
    assert run("freeze.py", proj, M, "add", *[proj / f for f in files], "--by", "test")[0] == 0


def test_gen(proj):
    ready(proj)
    pkg = (proj / "pl/qgain/gen/qgain_pkg.sv").read_text()
    assert "parameter int LATENCY = 3;" in pkg and "function automatic int N_OUT_W(int W);" in pkg
    assert "parameter int unsigned ADDR_GAIN = 'h0;" in pkg and "localparam" not in pkg
    xdc = (proj / "pl/qgain/checks/gen/ooc.xdc").read_text()
    assert "create_clock -name clk -period 3.478 [get_ports clk]" in xdc
    assert "set_clock_groups -asynchronous" in xdc
    assert "set_input_delay -clock clk_ctl 0 [get_ports {s_axi_awaddr}]" in xdc
    assert "set_output_delay -clock clk 0 [get_ports {m_axis_tdata}]" in xdc


def test_check_passes(proj):
    ready(proj)
    rc, out = run("rtl.py", proj, M, "check", "--seed", "7")
    assert rc == 0, out
    r = result(proj, "rtl-check")
    assert r["seed"] == 7 and set(r["checks"]) == {"frozen", "lint", "latch", "ports", "hierarchy", "registers", "simulation", "coverage", "trace"}
    assert "rtl-1" in (proj / "pl/qgain/checks/check-log.md").read_text()


def test_check_failures(proj):
    ready(proj)
    rc, _ = run("rtl.py", proj, M, "check", env={"FAKE_DROP_PORT": "s_axi_rready", "FAKE_LATCH": "1", "FAKE_SIM_FAIL": "1"})
    assert rc == 2
    f = result(proj, "rtl-check")["failures"]
    assert any("port s_axi_rready: missing" in x for x in f)
    assert any("LATCH" in x for x in f)
    assert any("simulation seed" in x for x in f) and any("sample 0" in x for x in f)
    assert any("testpoint QG-T1: test test_gain did not pass" in x for x in f)


def test_check_frozen_changed(proj):
    ready(proj)
    p = proj / "pl/qgain/controls.yaml"
    p.write_text(p.read_text() + "# edit\n")
    rc, _ = run("rtl.py", proj, M, "check", "--only", "frozen")
    assert rc == 2 and any("controls.yaml: hash" in x for x in result(proj, "rtl-check")["failures"])


def test_check_lint_waiver(proj):
    ready(proj)
    edit_yaml(proj / "pl/config.yaml", lambda d: d["modules"][M]["lint"].update(command="echo '%Warning-WIDTH: qgain.sv:4: width' ; true"))
    rc, _ = run("rtl.py", proj, M, "check", "--only", "lint")
    assert rc == 2
    (proj / "pl/qgain/rtl/waivers.yaml").write_text(yaml.safe_dump({"waivers": [{"file": "qgain.sv", "line": 4, "rule": "WIDTH", "reason": "test"}]}))
    rc, out = run("rtl.py", proj, M, "check", "--only", "lint")
    assert rc == 0, out


def test_loop_limit(proj):
    ready(proj)
    codes = [run("rtl.py", proj, M, "check", env={"FAKE_SIM_FAIL": "1"})[0] for _ in range(6)]
    assert codes[:5] == [2] * 5 and codes[5] == 3
    assert "loop limit" in result(proj, "rtl-check")["failures"][0]


def test_impl_missing_tool_is_broken(proj):
    ready(proj)
    rc, out = run("rtl.py", proj, M, "impl", "--dry-run")
    assert rc == 1 and "tool vivado not named" in out


def write_results(d, synth_wns=0.12, levels=4, dsp=2, meth=""):
    d.mkdir(parents=True)
    base = {"lut": 90, "ff": 100, "dsp": dsp, "bram": 0, "latches": 0, "stall_fanout": None, "vivado": "x"}
    (d / "summary_synth.json").write_text(json.dumps({**base, "stage": "synth", "wns_ns": synth_wns, "whs_ns": 0.02}))
    (d / "summary_routed.json").write_text(json.dumps({**base, "stage": "routed", "wns_ns": -0.1, "whs_ns": 0.01}))
    (d / "paths_synth.csv").write_text("slack_ns,logic_levels,startpoint,endpoint\n"
                                       f"0.1,{levels},u/s1_x_reg[3]/C,u/s2_p_reg[5]/D\n0.3,2,in,u/s1_x_reg[0]/D\n")
    (d / "methodology_synth.rpt").write_text(meth)
    (d / "utilization_synth.rpt").write_text(f"| CLB LUTs                |   91 |     0 |\n| CLB Registers           |  101 |     0 |\n| DSPs      |    {dsp} |     0 |\n")


def test_parse_impl(proj, tmp_path):
    from common import Project
    pr = Project(proj, M)
    ua = pr.uarch()
    write_results(tmp_path / "r1")
    res, fig = R.parse_impl(pr, ua, tmp_path / "r1", [])
    assert not any(res.values()), res
    assert fig["logic_levels"] == {"S2": 4, "S1": 2}
    assert fig["synth"]["lut"] == 91 and fig["synth"]["ff"] == 101  # the report's rows win over the Tcl counts
    assert fig["wns_at_target_ns"] == round(-0.1 + (4.0 - 3.478), 3)
    write_results(tmp_path / "r2", synth_wns=-0.05, levels=7, dsp=3,
                  meth="| TIMING-6 | Critical Warning | No common primary clock | 1 |\n| TIMING-9 | Warning | other | 2 |\n")
    res, _ = R.parse_impl(pr, ua, tmp_path / "r2", [])
    assert res["timing"] and "stage S2: 7 logic levels, budget 6" in res["structure"]
    assert "DSP 3, µarch 2" in res["resources"]
    assert len(res["methodology"]) == 1 and "TIMING-6" in res["methodology"][0]
    res, _ = R.parse_impl(pr, ua, tmp_path / "r2", [{"file": "*", "rule": "TIMING-6", "reason": "test", "tool": "vivado"}])
    assert not res["methodology"]


def test_parse_formal_and_cdc(tmp_path):
    (tmp_path / "jg.csv").write_text("property,type,status\nu.a_C_1,assert,proven\nu.c_C_1,cover,covered\nu.a_latency,assert,undetermined\nu.c_latency,cover,unreachable\n")
    fails, rows = R.parse_jg(tmp_path / "jg.csv")
    assert len(rows) == 4 and len(fails) == 2
    (tmp_path / "cdc_report_full.csv").write_text("src_clk,dst_clk,row,id,severity,description,from,to,waived\n"
                                                  "clk_ctl,clk,1,CDC-1,Critical,1-bit unknown CDC circuitry,a,x/gain_q,N\n"
                                                  "clk_ctl,clk,2,CDC-3,Info,safe,a,b,N\nclk_ctl,clk,3,CDC-4,Warning,waived row,a,b,Y\n")
    assert len(R.parse_cdc(tmp_path, [])) == 1
    assert R.parse_cdc(tmp_path, [{"file": "*", "rule": "CDC-1", "object": "x/gain_q, note", "reason": "synchronizer of the shared block", "tool": "cdc"}]) == []


def test_variants(proj):
    ready(proj)
    rc, out = run("rtl.py", proj, M, "variants")
    assert rc == 0, out
    r = result(proj, "variants")
    assert [v["row"] for v in r["variants"]] == ["C-1", "C-2"] and all(v["verdict"] == "caught" for v in r["variants"])
    assert "force tb_top.dut.s1_v = 0;" in (proj / "pl/qgain/checks/variants/variant_C_1.sv").read_text()
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["controls"][1].update(flags=[]))
    rc, _ = run("rtl.py", proj, M, "variants")
    assert rc == 2 and any("C-2: no flag" in x for x in result(proj, "variants")["failures"])


def test_mutants_and_report(proj):
    ready(proj)
    rc, out = run("rtl.py", proj, M, "mutants", "--count", "4", "--seed", "3")
    assert rc == 0, out
    r = result(proj, "mutants")
    assert r["count"] == 4 and r["killed"] == 2 and r["kill_rate_pct"] == 50.0 and len(r["survivors"]) == 2
    assert (proj / "pl/qgain/rtl/qgain.sv").read_text().count("&&") == 1  # the RTL itself is untouched
    rc, out = run("rtl.py", proj, M, "report", "--records", "runs/RUN-1/record.yaml")
    assert rc == 0, out
    rep = (proj / "pl/qgain/reports/completion.md").read_text()
    assert "kill rate 50.0 %" in rep and "runs/RUN-1/record.yaml" in rep


def guard(proj, activity, tool, inp):
    assert run("guard.py", "start", proj, M, activity)[0] == 0
    ev = {"cwd": str(proj / "pl"), "tool_name": tool, "tool_input": inp}
    r = subprocess.run([sys.executable, str(SCRIPTS / "guard.py"), "hook"], input=json.dumps(ev), capture_output=True, text=True)
    return json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] if r.stdout.strip() else "allow"


def test_guard(proj):
    ready(proj)
    assert guard(proj, "plm-3", "Read", {"file_path": str(proj / "pl/qgain/rtl/qgain.sv")}) == "deny"
    assert guard(proj, "plm-3", "Bash", {"command": "cat legacy/rtl/top.sv"}) == "deny"
    assert guard(proj, "plm-3", "Read", {"file_path": str(proj / "pl/qgain/uarch/uarch.yaml")}) == "allow"
    assert guard(proj, "rtl-1", "Edit", {"file_path": str(proj / "pl/qgain/uarch/uarch.yaml")}) == "deny"
    assert guard(proj, "rtl-1", "Write", {"file_path": str(proj / "pl/qgain/tb/new_test.py")}) == "deny"
    assert guard(proj, "rtl-1", "Bash", {"command": "sed -i s/a/b/ pl/qgain/controls.yaml"}) == "deny"
    assert guard(proj, "rtl-1", "Write", {"file_path": str(proj / "pl/qgain/rtl/qgain.sv")}) == "allow"
    run("guard.py", "stop", proj)
    ev = {"cwd": str(proj), "tool_name": "Read", "tool_input": {"file_path": str(proj / "pl/qgain/rtl/qgain.sv")}}
    r = subprocess.run([sys.executable, str(SCRIPTS / "guard.py"), "hook"], input=json.dumps(ev), capture_output=True, text=True)
    assert r.stdout.strip() == ""


def test_issue(proj):
    args = [proj, M, "--kind", "finding", "--raised-by", "RUN-1, PLM 1", "--text", "Is the bound 3 cycles?"]
    rc, out = run("issue.py", *args, "--id", "ISS-12")
    assert rc == 0, out
    last = (proj / "syr/issues.md").read_text().strip().splitlines()[-1]
    assert last == "| ISS-12 | Is the bound 3 cycles? | RUN-1, PLM 1 | finding | source authority | open |  |"
    assert run("issue.py", *args, "--id", "ISS-12")[0] == 2      # taken
    assert run("issue.py", *args, "--id", "ISS-30")[0] == 2      # outside the range
    assert run("issue.py", proj, M, "--kind", "wish", "--raised-by", "x", "--text", "y", "--id", "ISS-13")[0] == 2


def test_run_record(tmp_path):
    t = tmp_path / "s.jsonl"
    rows = [{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "message": {"content": "start prompt"}},
            {"type": "assistant", "timestamp": "2026-01-01T00:10:00Z", "message": {"id": "a1", "usage": {"input_tokens": 10, "output_tokens": 5, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000}}},
            {"type": "assistant", "timestamp": "2026-01-01T00:10:01Z", "message": {"id": "a1", "usage": {"input_tokens": 10, "output_tokens": 5, "cache_creation_input_tokens": 100, "cache_read_input_tokens": 1000}}},
            {"type": "user", "timestamp": "2026-01-01T00:11:00Z", "message": {"content": [{"type": "tool_result", "content": "x"}]}},
            {"type": "user", "timestamp": "2026-01-01T00:20:00Z", "message": {"content": "a person's message"}},
            {"type": "assistant", "timestamp": "2026-01-01T00:30:00Z", "message": {"id": "a2", "usage": {"input_tokens": 1, "output_tokens": 1}}}]
    t.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    r = subprocess.run([sys.executable, str(SCRIPTS / "run_record.py"), str(t), "--activity", "plm-1", "--budget"], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    rec = yaml.safe_load(r.stdout)
    assert rec["tokens"]["total_with_cache_reads"] == 1117 and rec["turns"] == 2
    assert rec["human_interventions"] == 1 and rec["wall_clock_min"] == 30.0 and rec["over_budget"] == []


def test_public_content():
    """AC-5: no user path, host path or project marker in the skill or its tests."""
    root = SCRIPTS.parents[3]
    bad = ["/work" + "area", "/us" + "ers/", "/ho" + "me/", "/tools/" + "Cadence", "/tools/" + "Yosys", "/tools/" + "Xilinx"]
    hits = []
    for base in (SCRIPTS.parent, Path(__file__).parent):
        for p in base.rglob("*"):
            if p.is_file() and p.suffix in (".py", ".md", ".yaml", ".json", ".tcl", ".sv", ""):
                txt = p.read_text(errors="replace")
                hits += [f"{p.relative_to(root)}: {b}" for b in bad if b in txt]
    assert not hits, hits


def test_frontmatter_hook_command(proj, tmp_path):
    """The PreToolUse hook command of SKILL.md denies a read while a guard is active, and is silent otherwise."""
    text = (SCRIPTS.parent / "SKILL.md").read_text()
    cmd = yaml.safe_load(text.split("---")[1])["hooks"]["PreToolUse"][0]["hooks"][0]["command"]
    ready(proj)
    assert run("guard.py", "start", proj, M, "plm-3")[0] == 0
    payload = json.dumps({"cwd": str(proj / "pl"), "tool_name": "Read",
                          "tool_input": {"file_path": str(proj / "pl/qgain/rtl/qgain.sv")}})

    def hook(cwd, inp):
        return subprocess.run(cmd, shell=True, cwd=cwd, input=inp, capture_output=True, text=True)

    r = hook(proj / "pl", payload)
    assert r.returncode == 0, r.stderr
    assert json.loads(r.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    run("guard.py", "stop", proj)
    r = hook(proj / "pl", payload)
    assert r.returncode == 0 and r.stdout == ""
    free = tmp_path / "free"
    free.mkdir()
    r = hook(free, "{}")
    assert r.returncode == 0 and r.stdout == ""


# ---- items of the second round --------------------------------------------------------------------------
import argparse  # noqa: E402

import pytest  # noqa: E402

import common as C  # noqa: E402


def sim_cmd(proj, cmd):
    edit_yaml(proj / "pl/config.yaml", lambda d: d["modules"][M]["sim"].update(command=cmd))


def test_stale_result_and_seed(proj):
    ready(proj)
    assert run("rtl.py", proj, M, "check", "--only", "simulation", "--seed", "5")[0] == 0
    sim_cmd(proj, "false")  # exits non-zero; the earlier result file must not be read
    rc, out = run("rtl.py", proj, M, "check", "--only", "simulation")
    assert rc == 1 and "no result file" in out
    sim_cmd(proj, f"{sys.executable} {proj.parent / 'tools/sim.py'} {{rtl}} {{out}} {{extra}} 99")
    rc, out = run("rtl.py", proj, M, "check", "--only", "simulation", "--seed", "5")
    assert rc == 1 and "seed 99" in out
    with pytest.raises(C.Broken):
        R.parse_cdc(proj, [])  # no cdc_report_full.csv


def test_partial_check(proj):
    ready(proj)
    rc, _ = run("rtl.py", proj, M, "check", "--only", "latch")
    assert rc == 0 and result(proj, "rtl-check")["verdict"] == "partial"
    assert not (proj / "pl/qgain/checks/check-log.md").read_text().count("rtl-1")
    rc, _ = run("rtl.py", proj, M, "check", "--only", "latch", env={"FAKE_LATCH": "1"})
    assert rc == 2 and result(proj, "rtl-check")["verdict"] == "partial"


def test_loop_limit_sticky(proj):
    ready(proj)
    codes = [run("rtl.py", proj, M, "check", env={"FAKE_SIM_FAIL": "1"})[0] for _ in range(6)]
    assert codes[5] == 3 and (proj / "pl/qgain/checks/rtl-1.stopped").is_file()
    before = (proj / "pl/qgain/checks/check-log.md").read_text()
    rc, out = run("rtl.py", proj, M, "check")
    assert rc == 3 and "rtl-1.stopped" in out and (proj / "pl/qgain/checks/check-log.md").read_text() == before


def test_open_uarch_issue(proj):
    ready(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d.update(issues=["ISS-11"]))
    rc, out = run("rtl.py", proj, M, "check", "--only", "latch")
    assert rc == 4 and "open µarch issue ISS-11" in out
    rc, out = run("rtl.py", proj, M, "impl", "--dry-run")
    assert rc == 4 and "open µarch issue ISS-11" in out


def test_public_clock_of_interface():
    clocks = [{"id": "clk"}, {"id": "clk_ctl"}]
    assert C.clock_of_interface({"protocol": "AXI4-Lite; in clk_ctl"}, clocks) == "clk_ctl"
    assert C.clock_of_interface({"protocol": "AXI4-Stream; in clk"}, clocks) == "clk"
    assert C.clock_of_interface({"protocol": "none"}, clocks) is None


def test_coverage_waiver_needs_file_and_line(proj):
    pr = C.Project(proj, M)
    out = pr.checks / "sim"
    out.mkdir(parents=True)
    (out / "coverage.json").write_text(json.dumps({"line": 90, "branch": 100, "uncovered": [{"file": "qgain.sv", "line": 4, "kind": "line"}]}))
    a = argparse.Namespace(dry_run=False)
    assert R.chk_coverage(pr, a, [{"file": "*", "rule": "coverage", "reason": "r"}])
    assert R.chk_coverage(pr, a, []) 
    assert R.chk_coverage(pr, a, [{"file": "qgain.sv", "line": 4, "rule": "coverage", "reason": "r"}]) == []


def test_formal_labels(proj):
    props = proj / "pl/qgain/uarch/qgain_props.sv"
    rows = [{"property": "u.a_C_1"}, {"property": "u.c_C_1"}, {"property": "u.a_latency"}]
    miss = R.jg_missing(props, rows)
    assert sorted(m.split(":")[0] for m in miss) == ["property a_C_2", "property c_C_2", "property c_latency"]


def test_variants_tool_errors_and_all_flags(proj):
    ready(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["controls"][0]["flags"].append({"name": "s2_v", "reset": 0, "next": "s1_v"}))
    assert run("rtl.py", proj, M, "variants")[0] == 0
    v = (proj / "pl/qgain/checks/variants/variant_C_1.sv").read_text()
    assert "force tb_top.dut.s1_v = 0;" in v and "force tb_top.dut.s2_v = 0;" in v
    rc, out = run("rtl.py", proj, M, "variants", env={"FAKE_TOOL_ERRORS": "1"})
    assert rc == 1 and "tool errors" in out


def test_rtl_extra_and_gen_path(proj):
    from common import Project
    edit_yaml(proj / "pl/config.yaml", lambda d: d["modules"][M].update(rtl_extra=["shared/sync.sv", "/abs/x.sv"]))
    assert run("rtl.py", proj, M, "gen")[0] == 0
    pr = Project(proj, M)
    files = [str(f) for f in R.rtl_files(pr)[0]]
    assert files[0].endswith("pl/qgain/gen/qgain_pkg.sv") and files[-2].endswith("common/shared/sync.sv") and files[-1] == "/abs/x.sv"
    assert not (proj / "pl/qgain/rtl/gen").exists()


def test_guard_marker_in_working_directory(proj, tmp_path):
    assert run("guard.py", "start", proj, M, "plm-3")[0] == 0
    here = tmp_path / "work" / ".rtl-engineer"
    assert (here / "activity.json").is_file() and (here / "guard").is_file()
    run("guard.py", "stop", proj)
    assert not (here / "activity.json").exists() and not (here / "guard").exists()
    assert not (proj / ".rtl-engineer" / "activity.json").exists()


# ---------------------------------------------------------------- defects found on a parametric, hierarchical module
def test_gen_package_parametric_widths(proj):
    """A width naming a µarch parameter is a constant function of it (a package cannot see module parameters); a
    number stays a package parameter; the package compiles on its own."""
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d.update(parameters={"W": [16, 18], "WG": [18]}) or
              d["nodes"][1].update(width="W + WG", frac="WG - 3"))
    assert run("rtl.py", proj, M, "gen")[0] == 0
    pkg = (proj / "pl/qgain/gen/qgain_pkg.sv").read_text()
    assert "function automatic int N_IN_W(int W);" in pkg and "return W;" in pkg
    assert "function automatic int N_PROD_W(int W, int WG);" in pkg and "return W + WG;" in pkg
    assert "function automatic int N_PROD_F(int WG);" in pkg and "parameter int N_IN_F = 15;" in pkg
    assert not re.search(r"^\s*(local)?parameter int \w+ = [^;]*\bW", pkg, re.M)
    slang = shutil.which("slang")
    if slang:  # the real compiler, when installed: the package elaborates alone
        r = subprocess.run([slang, "-q", str(proj / "pl/qgain/gen/qgain_pkg.sv")], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr


def slang_like_ast():
    """A slang AST JSON as slang writes it: a repeated instance whose body is the string "<address> <definition>",
    an interface instance, a block with its own sub-block, ports below the top."""
    port = lambda n, d, w=1: {"kind": "Port", "name": n, "direction": d, "type": f"logic[{w - 1}:0]" if w > 1 else "logic"}  # noqa: E731
    body = lambda name, *m: {"kind": "InstanceBody", "name": name, "members": list(m)}  # noqa: E731
    return {"kind": "Root", "members": [{"kind": "Instance", "name": "top", "body": body(
        "top", port("clk", "In"), port("a", "In", 16), port("y", "Out", 18),
        {"kind": "Instance", "name": "u0", "body": body("lane", port("x", "In", 16), port("ly", "Out", 18))},
        {"kind": "Instance", "name": "u1", "body": "5740999138872 lane", "connections": [port("x", "In", 16)]},
        {"kind": "Instance", "name": "bi", "body": body("bus_if")},
        {"kind": "Instance", "name": "us", "body": body("sync_x", port("d", "In"),
                                                       {"kind": "Instance", "name": "u", "body": body("inner_bit", port("q", "Out"))})})}]}


def test_ast_modules_repeated_instance():
    """A repeated instance (body given as a string) neither crashes the walk nor hides its definition."""
    assert R.ast_modules(slang_like_ast()) == {"top", "lane", "bus_if", "sync_x", "inner_bit"}


def test_ast_ports_top_only():
    """The ports of the top only: the ports of the instances below it are not ports of the module."""
    assert R.ast_ports(slang_like_ast(), "top") == [("clk", "in", 1), ("a", "in", 16), ("y", "out", 18)]


def hierarchical(proj, tmp_path):
    """The fixture with a submodule of the µarch and a shared block file (a module with its own sub-block, an interface)."""
    shared = tmp_path / "common" / "shared"
    shared.mkdir(parents=True, exist_ok=True)
    (shared / "sync.sv").write_text("// shared blocks (test fixture)\ninterface qgain_bus_if; logic a; endinterface\n"
                                    "module qgain_bit (input logic d); endmodule\n"
                                    "module qgain_sync (input logic d);\n  qgain_bit u_bit (.d);\nendmodule\n")
    edit_yaml(proj / "pl/config.yaml", lambda d: d["modules"][M].update(rtl_extra=["shared/sync.sv"]))
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d["modules"].append(
        {"name": "qgain_lane", "implements": ["E-mul"], "top": False, "instances": ["u_lane0", "u_lane1"]}) or d["modules"].append(
        {"name": "qgain_sat", "implements": ["E-mul"], "top": False, "instances": ["u_lane0.u_sat", "u_lane1.u_sat"]}))


def test_check_hierarchical_top(proj, tmp_path):
    """`rtl.py check` on a top with a repeated submodule, an interface and a shared block that holds a sub-block:
    no crash, no sub-instance port counted, no shared module or interface counted as undeclared."""
    hierarchical(proj, tmp_path)
    ready(proj)
    rc, out = run("rtl.py", proj, M, "check", "--seed", "3", env={"FAKE_SUB": "1"})
    assert rc == 0, out
    r = result(proj, "rtl-check")
    assert r["checks"]["ports"] == "pass" and r["checks"]["trace"] == "pass" and r["checks"]["hierarchy"] == "pass"


def test_check_undeclared_module_still_fails(proj, tmp_path):
    """The fix does not hide a module of the RTL that the µarch does not declare, nor a shared file that is missing."""
    hierarchical(proj, tmp_path)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d.update(modules=[m for m in d["modules"] if m["name"] != "qgain_lane"]))
    ready(proj)
    rc, out = run("rtl.py", proj, M, "check", "--seed", "3", env={"FAKE_SUB": "1"})
    assert rc == 2 and "module qgain_lane: elaborated, not declared in uarch.yaml" in out
    (tmp_path / "common" / "shared" / "sync.sv").unlink()
    rc, out = run("rtl.py", proj, M, "check", "--seed", "3", env={"FAKE_SUB": "1"})
    assert rc == 1 and "rtl_extra file" in out


def test_ruled_uarch_issue(proj):
    """An open µarch issue whose provisional answer the project authority ruled does not stop the check: ruled in
    pl/<m>/held.yaml (an entry with its basis) or by a `provisional` entry of the configuration; it is named in the result.
    An open issue without a ruling, or a ruling without its basis, still stops."""
    ready(proj)
    issues = proj / "syr/issues.md"
    issues.write_text(issues.read_text().rstrip("\n") + "\n| ISS-12 | A gain width. | test | finding | source authority | open | |\n")
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d.update(issues=["ISS-11", "ISS-12"]))
    ruled = proj / "pl/qgain/held.yaml"
    ruled.write_text(yaml.safe_dump({"held": [{"issue": "ISS-11", "basis": "project authority, test prompt"}]}))
    rc, out = run("rtl.py", proj, M, "check", "--only", "latch")
    assert rc == 4 and "open µarch issue ISS-12" in out
    edit_yaml(proj / "pl/config.yaml", lambda d: d["modules"][M].update(
        provisional={"gain width": {"value": 18, "issue": "ISS-12", "basis": "project authority, test"}}))
    rc, out = run("rtl.py", proj, M, "check", "--only", "latch")
    assert rc == 0, out
    assert result(proj, "rtl-check")["ruled_issues"] == {"ISS-11": "project authority, test prompt", "ISS-12": "project authority, test"}
    ruled.write_text(yaml.safe_dump({"held": [{"issue": "ISS-11", "basis": " "}]}))
    rc, out = run("rtl.py", proj, M, "check", "--only", "latch")
    assert rc == 1 and "held.yaml" in out
