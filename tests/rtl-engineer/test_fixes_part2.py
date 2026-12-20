"""Defects found by the runs on a pilot module and fixed in the skill (skill gaps SG-n of the run logs, the findings of
the readings not applied at the first build, and the answers of the implementation gate). One test per defect; the
module, the project and the tools are invented (rtle_support)."""
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml

from rtle_support import proj  # noqa: F401  (fixture)
import common as C  # noqa: E402
import plm as P  # noqa: E402
import rtl as R  # noqa: E402
from rtle_support import SCRIPTS, edit_yaml, git, result, run

M = "qgain"
CFG = "pl/config.yaml"


def ready(proj):
    for cmd in ("readiness", "stub", "doc"):
        rc, out = run("plm.py", proj, M, cmd)
        assert rc == 0, out
    assert run("rtl.py", proj, M, "gen")[0] == 0
    files = ["pl/qgain/uarch/uarch.yaml", "pl/qgain/uarch/UARCH.md", "pl/qgain/uarch/qgain_props.sv", "pl/qgain/controls.yaml",
             "pl/qgain/tb/test_qgain.py"]
    assert run("freeze.py", proj, M, "add", *[proj / f for f in files], "--by", "test")[0] == 0


def guard(proj, activity, tool, inp, cwd=None):
    run("guard.py", "start", proj, M, activity)
    ev = {"cwd": str(cwd or proj), "tool_name": tool, "tool_input": inp}
    r = subprocess.run([sys.executable, str(SCRIPTS / "guard.py"), "hook"], input=json.dumps(ev), capture_output=True, text=True)
    return "deny" if "deny" in r.stdout else "allow"


def script(path, body):
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    return path


# ---------------------------------------------------------------- PLM 1
def test_sg1_guard_start_before_configuration(proj):
    (proj / CFG).unlink()
    rc, out = run("guard.py", "start", proj, M, "plm-1")
    assert rc == 0, out
    assert json.loads((proj / ".rtl-engineer/activity.json").read_text())["activity"] == "plm-1"
    assert run("guard.py", "start", proj, M, "plm-3")[0] == 1   # later activities still need the configuration


def test_sg2_issue_owner_roles(proj):
    (proj / "syr/config.yaml").write_text(yaml.safe_dump({"issues": {"owners": {"project authority": "A. Person", "verification team": "B. Team"}}}))
    args = [proj, M, "--raised-by", "RUN-1, PLM 1", "--text", "Which model?"]
    assert run("issue.py", *args, "--id", "ISS-12", "--kind", "verification", "--owner", "project authority")[0] == 2  # needs issues.kinds
    edit_yaml(proj / CFG, lambda d: d["issues"].update(kinds={"verification": "verification team"}))
    rc, out = run("issue.py", *args, "--id", "ISS-12", "--kind", "verification", "--owner", "project authority")
    assert rc == 0, out                                                      # SG-16: an explicit role is accepted
    assert run("issue.py", *args, "--id", "ISS-13", "--kind", "verification", "--owner", "nobody")[0] == 2
    rc, out = run("issue.py", *args, "--id", "ISS-14", "--kind", "verification")
    assert rc == 0 and "owner verification team" in out, out
    assert run("issue.py", *args, "--id", "ISS-15", "--kind", "wish")[0] == 2


def test_sg3_registers_of_the_generator_form_and_offsets(proj):
    regs = {"block": {"name": "qgain", "registers": [{"name": "GAIN", "offset": "0x4"}]}}
    facts = {"registers": [{"name": "GAIN", "offset": 0}]}
    fails = P.check_agreement({}, {"qgain.yaml": regs}, facts, {})
    assert fails == ["register GAIN: offset 0x0 in the model, 0x4 in regs/*.yaml"]
    assert P.check_agreement({}, {"x.yaml": {"other": 1}}, facts, {}) == ["regs/*.yaml: no register read (neither `registers` nor `block.registers`)"]
    assert "the model's facts list no registers" in P.check_agreement({}, {"qgain.yaml": regs}, {}, {})[0]


def test_sg4_non_plm_budget_held_does_not_stop(proj):
    spec = {"budgets": [{"id": "WRITE_TO_OUTPUT", "value": "ISS-11"}, {"id": "DSP", "value": "ISS-12"}]}
    held = {f: stops for f, _, _, stops in P.held_fields(spec, {})}
    assert held == {"budget WRITE_TO_OUTPUT": False, "budget DSP": True}


def test_sg5_readiness_report_marks_held_failures(proj):
    (proj / "pl/qgain/controls.yaml").unlink()
    (proj / "syr/issues.md").write_text((proj / "syr/issues.md").read_text().rstrip("\n") + "\n| ISS-11 | rows? | x | finding | source authority | open |  |\n")
    (proj / "pl/qgain/held.yaml").write_text(yaml.safe_dump({"held": [{"check": "readiness", "match": "controls.yaml missing", "issue": "ISS-11"}]}))
    rc, out = run("plm.py", proj, M, "readiness")
    assert rc == 0, out
    md = (proj / "pl/qgain/readiness.md").read_text()
    assert "| control_rows | pass, failures held | - | controls.yaml missing" in md and "[held by ISS-11]" in md


def test_sg6_refmodel_pin_survives_later_commits(proj):
    (proj / "notes.txt").write_text("a later commit elsewhere\n")
    git(proj, "add", "notes.txt")
    git(proj, "commit", "-q", "-m", "later")
    fails, _ = P.check_refmodel(C.Project(proj, M), dry=False)
    assert not any("pinned" in f for f in fails), fails


def test_sg7_sg21_sg70_1_configuration_of_plm1(proj):
    edit_yaml(proj / CFG, lambda d: (d["modules"][M].update(part="other-part"), d["modules"][M].pop("cdc"),
                                     d["refmodel"].pop("gen"), d["tools"].pop("jasper")))
    rc, out = run("plm.py", proj, M, "readiness")
    assert rc == 2
    f = result(proj, "readiness")["failures"]
    for want in ("part: configuration other-part, specification invented-part", "refmodel.gen: missing",
                 "modules.<m>.cdc.script: missing", "tools.jasper: missing"):
        assert any(want in x for x in f), (want, f)


def test_sg8_no_bytecode_in_model_path(tmp_path):
    log = tmp_path / "env.log"
    C.run([sys.executable, "-c", "import os; print(os.environ.get('PYTHONDONTWRITEBYTECODE'))"], log=log)
    assert log.read_text().strip() == "1"


# ---------------------------------------------------------------- PLM 2
def test_sg9_sg12_budgets_from_provisional_values(proj):
    spec = {"budgets": [{"id": "LATENCY", "value": 4}]}
    ua = {"resources": {"dsp": 3, "lut": 10, "ff": 10, "bram": 0}, "latency": {"cycles": 3}}
    prov = {"DSP": {"value": 2, "issue": "ISS-1", "basis": "x"}, "LUT": {"value": 100, "issue": "ISS-1", "basis": "x"},
            "FF": {"value": 100, "issue": "ISS-1", "basis": "x"}}
    assert P.check_budgets(spec, ua, prov) == ["DSP 3 above the budget 2",
                                              "BRAM: no budget in the specification and no ruled provisional value (§5.2)"]


def test_sg10_freeze_check_empty_before_plm3(proj):
    assert run("freeze.py", proj, M, "check")[0] == 2
    assert run("freeze.py", proj, M, "check", "--allow-empty")[0] == 0


def test_sg11_check_only_parameter(proj):
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d.update(check_only={"F": "fraction held open; cancels in every bit count"}))
    assert C.validate(C.load_yaml(proj / "pl/qgain/uarch/uarch.yaml"), "uarch") == []


def test_sg13_document_compares_every_table(proj):
    ready(proj)
    doc = proj / "pl/qgain/uarch/UARCH.md"
    txt = doc.read_text()
    i = txt.index("<!-- gen:crossings -->")
    doc.write_text(txt[:i] + txt[i:].replace("X-gain", "X-other", 1))
    rc, out = run("plm.py", proj, M, "uarch")
    assert rc == 2 and "generated tables of UARCH.md differ" in out


def test_sg14_gate_page_lists_provisional_budgets(proj):
    edit_yaml(proj / CFG, lambda d: d["modules"][M].update(provisional={"BRAM": {"value": 0, "issue": "ISS-15", "basis": "ruling cited"}}))
    assert run("plm.py", proj, M, "readiness")[0] == 0
    assert run("plm.py", proj, M, "doc")[0] == 0
    page = (proj / "pl/qgain/uarch/gate.md").read_text()
    assert "- BRAM: 0 (ISS-15; ruling cited)" in page and "- ISS-15 (provisional BRAM)" in page


def test_sg15_trace_of_every_specification_item(proj):
    md = (proj / "arch/modules/qgain/spec.md")
    md.write_text(md.read_text().replace("| QG-2 |", "| QG-3 | An item nobody covers. | QG-D1 |\n| QG-2 |"))
    fails = P.check_trace(md.read_text(), C.load_yaml(proj / "pl/qgain/uarch/uarch.yaml"), C.load_yaml(proj / "pl/qgain/controls.yaml"),
                          C.Project(proj, M).testplan())
    assert fails == ["specification item QG-3: no element, control decision or testpoint"]


def test_sg18_sg80_2_stub_declares_bound_parameters(proj):
    props = proj / "pl/qgain/uarch/qgain_props.sv"
    props.write_text(props.read_text().replace("bind qgain qgain_props u_props (.*);",
                                               "bind qgain qgain_props #(.S_AXI_ADDR_W(S_AXI_ADDR_W), .W(W)) u_props (.*);"))
    stub = P.stub_text(C.Project(proj, M))
    assert "parameter int S_AXI_ADDR_W = 4" in stub and "parameter int W = 16" in stub


# ---------------------------------------------------------------- PLM 3
def test_sg22_sg30_coverage_block_figure_and_scope(proj):
    ready(proj)
    out = proj / "pl/qgain/checks/sim"
    out.mkdir(parents=True, exist_ok=True)
    (out / "coverage.json").write_text(json.dumps({"block": 100.0, "branch": 100.0, "uncovered": [], "scope": "cumulative"}))
    a = SimpleNamespace(dry_run=False)
    assert R.chk_coverage(C.Project(proj, M), a, []) == []
    (out / "coverage.json").write_text(json.dumps({"block": 100.0, "branch": 100.0, "uncovered": [], "scope": "instance"}))
    assert any("must be cumulative" in f for f in R.chk_coverage(C.Project(proj, M), a, []))


def test_sg24_plm3_budget():
    import run_record
    assert run_record.BUDGETS["plm-3"]["tokens"] >= 14_000_000


def test_sg80_5_tb_runs_the_coverage_command(proj):
    ready(proj)
    edit_yaml(proj / CFG, lambda d: d["modules"][M]["sim"].update(coverage="false"))
    run("plm.py", proj, M, "tb")
    assert result(proj, "tb")["checks"]["coverage_command"] == "fail"
    edit_yaml(proj / CFG, lambda d: d["modules"][M]["sim"].update(coverage="echo block 0.0 % branch 0.0 %"))
    run("plm.py", proj, M, "tb")
    assert result(proj, "tb")["checks"]["coverage_command"] == "pass"


# ---------------------------------------------------------------- RTL 1
def test_sg32_register_generation_joins_the_rtl(proj):
    gen = script(proj.parent / "reggen", 'mkdir -p "$2"; for f in "$1"/*.yaml; do echo "module qgain_regs; endmodule" > "$2/qgain_regs.sv"; done\n')
    edit_yaml(proj / CFG, lambda d: (d["tools"].update(reg_generator=str(gen)),
                                     d["modules"][M].update(regs={"generate": "{tools[reg_generator]} {regs} {out}", "files": ["*.sv"]})))
    rc, out = run("rtl.py", proj, M, "gen")
    assert rc == 0, out
    pr = C.Project(proj, M)
    assert (proj / "pl/qgain/gen/regs/qgain_regs.sv").is_file()
    files, _ = R.rtl_files(pr)
    assert any(f.name == "qgain_regs.sv" for f in files) and "qgain_regs" in R.extra_defined(pr)
    edit_yaml(proj / CFG, lambda d: d["modules"][M]["regs"].update(generate="false"))
    assert run("rtl.py", proj, M, "gen")[0] == 1


def test_sg81_1_open_issue_is_a_stop_not_a_broken_tool(proj):
    ready(proj)
    edit_yaml(proj / "pl/qgain/uarch/uarch.yaml", lambda d: d.update(issues=["ISS-11"]))
    rc, out = run("rtl.py", proj, M, "check", "--only", "latch")
    assert rc == C.OPEN_ISSUE == 4 and result(proj, "rtl-check")["verdict"] == "open_issue"


# ---------------------------------------------------------------- RTL 2
def test_sg70_2_dated_tool_releases(proj, tmp_path):
    root = tmp_path / "jasper"
    for rel in ("jasper_2001.01", "jasper_2002.02"):
        script((root / rel / "bin").mkdir(parents=True) or root / rel / "bin" / "jg", "exit 0\n")
    edit_yaml(proj / CFG, lambda d: d["tools"].update(jasper=str(root)))
    assert C.Project(proj, M).tool("jasper", "jg").endswith("jasper_2002.02/bin/jg")


def test_sg70_3_structure_generate_scopes_and_dsp(proj):
    ua = {"stages": [{"id": "S_out", "registers": ["y_q"], "levels": 2}, {"id": "S_m", "registers": ["m_q"], "levels": 1, "dsp": ["MREG"]},
                     {"id": "S_r", "registers": ["r_q"], "levels": 1}]}
    paths = [{"startpoint": "u/g[0].r_q_reg[1]/C", "endpoint": "u/g[0].y_q_reg[3]/D", "logic_levels": "2"},
             {"startpoint": "u/g[0].p_next/DSP_A_B_DATA_INST/CLK", "endpoint": "u/g[0].p_next/DSP_M_DATA_INST/U[1]", "logic_levels": "2"},
             {"startpoint": "u/g[0].p_next/DSP_OUTPUT_INST/CLK", "endpoint": "u/g[0].r_q_reg[0]/D", "logic_levels": "1"},
             {"startpoint": "a", "endpoint": "u/r_q_sat_reg/D", "logic_levels": "9"}]
    worst, groups = R.structure(ua, paths)
    assert worst == {"S_out": 2, "S_m": 0, "S_r": 1}            # levels inside one DSP48E2 do not count
    g = {x["group"]: x for x in groups}
    assert g["u/g[].p_next/DSP_M_DATA"]["inside_one_dsp"] == 1 and g["u/r_q_sat_reg"]["stage"] is None
    assert "u/g[].y_q_reg[]" in g                                 # every endpoint group reported


def test_sg70_4_cdc_waiver_by_object(tmp_path):
    (tmp_path / "cdc_report_full.csv").write_text("src_clk,dst_clk,row,id,severity,description,from,to,waived\n"
                                                  "a,b,1,CDC-10,Critical,comb before sync,x,u_sync/r_reg[0]/PRE,N\n"
                                                  "a,b,2,CDC-10,Critical,comb before sync,x,u_other/q_reg/D,N\n")
    w = [{"file": "*", "rule": "CDC-10", "tool": "cdc", "object": "u_sync/r_reg[0]/PRE, from a reset", "reason": "r"}]
    fails = R.parse_cdc(tmp_path, w)
    assert len(fails) == 1 and "u_other/q_reg/D" in fails[0]
    try:
        R.parse_cdc(tmp_path, [{"file": "*", "rule": "CDC-10", "tool": "cdc", "reason": "r"}])
        assert False, "a rule-wide CDC waiver must be refused"
    except C.Broken:
        pass


def jasper_env(proj, tmp_path, lic_fails):
    """A stand-in jg that reports no licence `lic_fails` times, then proves every property; a stand-in Vivado that
    copies prepared results."""
    res = tmp_path / "prepared"
    from test_rtl import write_results
    write_results(res, levels=2)
    (res / "cdc_report_full.csv").write_text("src_clk,dst_clk,row,id,severity,description,from,to,waived\n")
    viv = script(tmp_path / "vivado", f'for a; do p="$a"; done; mkdir -p "$p/results"; cp {res}/* "$p/results/"\n')
    cnt = tmp_path / "count"
    jg = script(tmp_path / "jg", f'''n=$(cat {cnt} 2>/dev/null || echo 0); echo $((n+1)) > {cnt}
[ -d jgproject ] && {{ echo "ERROR: project locked"; exit 1; }}
if [ $n -lt {lic_fails} ]; then echo "License checkout failed: feature not available"; exit 1; fi
mkdir -p results; echo property,type,status > results/jg.csv
for l in a_C_1 c_C_1 a_C_2 c_C_2 a_latency c_latency; do t=assert; s=proven; case $l in c_*) t=cover; s=covered;; esac; echo "u.$l,$t,$s" >> results/jg.csv; done
''')
    edit_yaml(proj / CFG, lambda d: d["tools"].update(vivado=str(viv), jasper=str(jg)))
    (proj / "pl/qgain/checks/impl/jgproject").mkdir(parents=True, exist_ok=True)   # SG-70-6: lock of a killed run


def test_sg70_5_sg70_6_licence_wait_and_lock(proj, tmp_path):
    ready(proj)
    jasper_env(proj, tmp_path, lic_fails=2)
    rc, out = run("rtl.py", proj, M, "impl", "--licence-poll", "1", "--licence-wait", "30")
    assert "no licence" in out and result(proj, "impl")["checks"].get("formal") == "pass", out


def test_sg70_5_partial_result_when_no_licence(proj, tmp_path):
    ready(proj)
    jasper_env(proj, tmp_path, lic_fails=99)
    rc, out = run("rtl.py", proj, M, "impl", "--licence-poll", "1", "--licence-wait", "2")
    assert rc == 1, out
    r = result(proj, "impl")
    assert r["verdict"] == "broken" and r["checks"]["formal"] == "broken" and r["checks"]["timing"] == "pass"
    assert "no JasperGold licence within 2 s" in r["broken"]
    assert "rtl-2" in (proj / "pl/qgain/checks/check-log.md").read_text()


# ---------------------------------------------------------------- guard and run record
def test_sg80_3_guard_searches_reaching_the_rtl(proj):
    ready(proj)
    assert guard(proj, "plm-3", "Grep", {"pattern": "ADDR_W", "path": str(proj / "pl")}) == "deny"
    assert guard(proj, "plm-3", "Grep", {"pattern": "ADDR_W"}) == "deny"                       # the project root
    assert guard(proj, "plm-3", "Grep", {"pattern": "x", "path": str(proj / "pl/qgain/uarch")}) == "allow"
    assert guard(proj, "plm-3", "Bash", {"command": "grep -rn ADDR_W pl/"}) == "deny"
    assert guard(proj, "plm-3", "Bash", {"command": "find . -name '*.sv'"}) == "deny"
    assert guard(proj, "plm-3", "Bash", {"command": "grep -n x pl/qgain/uarch/uarch.yaml"}) == "allow"


def test_sg80_3_guard_install_for_sessions_without_the_skill(proj):
    assert run("guard.py", "install", proj)[0] == 0
    s = json.loads((proj / ".claude/settings.local.json").read_text())
    import guard as G
    assert s["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == G.HOOK_CMD
    run("guard.py", "install", proj)
    assert len(json.loads((proj / ".claude/settings.local.json").read_text())["hooks"]["PreToolUse"]) == 1
    skill = (SCRIPTS.parent / "SKILL.md").read_text()
    assert yaml.safe_load(skill.split("---")[1])["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == G.HOOK_CMD


def test_sg70_7_guard_read_only_copy_and_checks(proj):
    ready(proj)
    assert guard(proj, "rtl-1", "Bash", {"command": "cp pl/qgain/uarch/uarch.yaml /tmp/x.yaml"}) == "allow"
    assert guard(proj, "rtl-1", "Bash", {"command": "cp /tmp/x.yaml pl/qgain/uarch/uarch.yaml"}) == "deny"
    assert guard(proj, "rtl-1", "Bash", {"command": "echo pass > pl/qgain/checks/rtl-check.json"}) == "deny"
    assert guard(proj, "rtl-1", "Write", {"file_path": str(proj / "pl/qgain/checks/impl.json")}) == "deny"


def test_sg70_8_run_record_notifications_and_subagents(tmp_path):
    import run_record
    t = tmp_path / "s.jsonl"
    u = {"input_tokens": 1, "output_tokens": 1, "cache_creation_input_tokens": 1, "cache_read_input_tokens": 7}
    rows = [{"type": "user", "timestamp": "2026-01-01T00:00:00Z", "message": {"content": "start"}},
            {"type": "user", "timestamp": "2026-01-01T00:01:00Z", "message": {"content": "<task-notification> done </task-notification>"}},
            {"type": "assistant", "timestamp": "2026-01-01T00:02:00Z", "message": {"id": "a", "usage": u}}]
    t.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    (tmp_path / "s" / "subagents").mkdir(parents=True)
    (tmp_path / "s" / "subagents" / "x.jsonl").write_text(json.dumps(rows[2]) + "\n")
    r = subprocess.run([sys.executable, str(SCRIPTS / "run_record.py"), str(t), "--activity", "rtl-1", "--approvals", "1"],
                       capture_output=True, text=True)
    rec = yaml.safe_load(r.stdout)
    assert rec["human_interventions"] == 0 and rec["gate_approvals"] == 1
    assert rec["tokens"]["subagents_with_cache_reads"] == 10 and rec["tokens"]["total_with_cache_reads"] == 20


# ---------------------------------------------------------------- findings of the independent reading of this fix
def test_reading_guard_testbench_search_allowed_and_long_options(proj):
    ready(proj)
    assert guard(proj, "plm-3", "Bash", {"command": "grep -rn foo pl/qgain/tb"}) == "allow"
    assert guard(proj, "plm-3", "Bash", {"command": "python3 plm.py tb P qgain --find-x"}) == "allow"
    assert guard(proj, "plm-3", "Bash", {"command": "grep --recursive foo pl"}) == "deny"
    assert guard(proj, "plm-3", "Bash", {"command": "git grep foo"}) == "deny"
    assert guard(proj, "plm-3", "Glob", {"pattern": f"{proj}/pl/*/r*/*.sv", "path": str(proj / "pl/qgain/tb")}) == "deny"


def test_reading_guard_other_writing_commands(proj):
    ready(proj)
    for c in ("cp /tmp/a pl/qgain/checks", "cp -t pl/qgain/checks /tmp/a", "rsync /tmp/a pl/qgain/checks/r.json",
              "dd of=pl/qgain/tb/x.py if=/dev/zero", "ln -sf /tmp/a pl/qgain/tb/x.py"):
        assert guard(proj, "rtl-1", "Bash", {"command": c}) == "deny", c
    assert guard(proj, "rtl-1", "Bash", {"command": "cat pl/qgain/checks/rtl-check.json"}) == "allow"


def test_reading_issue_unknown_kind_refused(proj):
    args = [proj, M, "--raised-by", "x", "--text", "y", "--id", "ISS-12"]
    assert run("issue.py", *args, "--kind", "bogus", "--owner", "finding")[0] == 2


def test_reading_dsp_pins_before_name_and_strict_names():
    ua = {"stages": [{"id": "S1", "registers": ["a_q"], "levels": 1, "dsp": ["AREG", "BREG"]},
                     {"id": "S2", "registers": ["m"], "levels": 1, "dsp": ["MREG"]}, {"id": "S3", "registers": ["acc"], "levels": 1}]}
    worst, _ = R.structure(ua, [{"startpoint": "x_reg/C", "endpoint": "acc_reg/DSP_A_B_DATA_INST/A[0]", "logic_levels": "5"},
                                {"startpoint": "in_reg[0]/C", "endpoint": "acc_reg/DSP_M_DATA_INST/U[0]", "logic_levels": "1"}])
    assert worst == {"S1": 5, "S2": 1}
    assert not R.reg_match("u/data_reg_valid_reg", "data")
    assert R.endpoint_cell("u/DSP_CORE/acc_reg/D") == ("u/DSP_CORE/acc_reg", None)


def test_reading_licence_message_and_string_offsets(tmp_path):
    assert not R.LICENCE_RE.search("INFO: Checking out license 'X' (will wait up to 0 min)")
    assert not R.LICENCE_RE.search("License server: ok. ERROR: elaboration failed")
    assert R.LICENCE_RE.search("License checkout failed: feature not available")
    regs = {"r.yaml": {"registers": [{"name": "G", "offset": 4}]}}
    assert P.check_agreement({}, regs, {"registers": [{"name": "G", "offset": "0x4"}]}, {}) == []


def test_reading_cdc_waiver_object_bounded(tmp_path):
    (tmp_path / "cdc_report_full.csv").write_text("src_clk,dst_clk,row,id,severity,description,from,to,waived\n"
                                                  "a,b,1,CDC-1,Critical,x,s,u_cfg/metadata_q_reg/D,N\n")
    assert len(R.parse_cdc(tmp_path, [{"file": "*", "rule": "CDC-1", "tool": "cdc", "object": "data", "reason": "r"}])) == 1


def test_reading_release_order_and_folder_refused(proj, tmp_path):
    root = tmp_path / "jg"
    for rel in ("jg_2025.3", "jg_2025.12"):
        script((root / rel / "bin").mkdir(parents=True) or root / rel / "bin" / "jg", "exit 0\n")
    edit_yaml(proj / CFG, lambda d: d["tools"].update(jasper=str(root)))
    assert C.Project(proj, M).tool("jasper", "jg").endswith("jg_2025.12/bin/jg")
    assert any("folder of releases" in f for f in P.check_config(C.Project(proj, M), C.Project(proj, M).spec(), {}))
