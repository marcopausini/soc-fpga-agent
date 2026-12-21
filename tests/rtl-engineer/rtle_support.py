"""Fixture and helpers of the rtl-engineer tests: an invented module `qgain` (a gain on one stream) in a made-up
project, an invented reference model, and stand-in tools (`fixture/tools`): slang, Verilator, Yosys and a testbench
runner that behave as the checks expect, so that every rule is tried without the real tools. No project, vendor or
company content. No conftest.py: the module name `conftest` is shared with other suites of this repository."""
import itertools
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

HERE = Path(__file__).resolve().parent
FIX = HERE / "fixture"
SCRIPTS = HERE.parents[1] / ".claude" / "skills" / "rtl-engineer" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import common as C  # noqa: E402

GIT_ENV = {"GIT_AUTHOR_NAME": "Fixture", "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
           "GIT_COMMITTER_NAME": "Fixture", "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}

DIMS = ["reset", "gap", "reg_write", "saturation"]


def uarch():
    cases = [list(c) for k in range(1, 5) for c in itertools.combinations(DIMS, k)]
    return {
        "format": "uarch/1", "module": "qgain", "status": "Proposed (test fixture)",
        "parameters": {"W": [16, 18]},
        "elements": [{"id": "E-mul", "does": "gain product", "satisfies": ["QG-R1", "QG-1"], "origin": "inferred", "reason": "one DSP"},
                     {"id": "E-io", "does": "stream and register ports", "satisfies": ["QG-R4", "QG-2"], "origin": "inferred", "reason": "one domain"}],
        "stages": [{"id": "S1", "registers": ["s1_x"], "levels": 4, "reason": "input register"},
                   {"id": "S2", "registers": ["s2_p"], "levels": 6, "reason": "product"}],
        "latency": {"cycles": 3, "write_pickup": 2, "reason": "three registers"},
        "nodes": [{"id": "N-in", "stage": "S1", "signed": True, "width": "W", "frac": 15, "rounding": "none", "saturation": "none", "ref_stage": "input", "reason": "input format"},
                  {"id": "N-prod", "stage": "S2", "signed": True, "width": "W+18", "frac": 30, "rounding": "none", "saturation": "none", "reason": "full product"},
                  {"id": "N-out", "stage": "S2", "signed": True, "width": "W", "frac": 15, "rounding": "half_even", "saturation": "saturate", "ref_stage": "output", "reason": "QG-1"}],
        "stall": {"mechanism": "none", "signal": None, "reason": "valid-only stream, no backpressure"},
        "crossings": [{"id": "X-gain", "from": "clk_ctl", "to": "clk", "signals": ["GAIN"], "block": "a shared synchronizer", "reason": "register to datapath"}],
        "resets": [{"id": "rst", "port": "rst", "active": "high", "clock": "clk", "groups": ["datapath", "registers"], "class": "synchronous", "reason": "policy"}],
        "controls": [{"id": "K-gap", "rows": ["C-1"], "mechanism": "valid delayed with the data", "flags": [{"name": "s1_v", "reset": 0, "next": "s_axis_tvalid"}], "reason": "gap passes"},
                     {"id": "K-rst", "rows": ["C-2"], "mechanism": "gain register reset", "flags": [{"name": "gain_q", "reset": 0, "next": "write ? wdata : gain_q"}], "reason": "reset value"}],
        "open_cases": [{"row": "C-1", "cases": cases, "decision": "K-gap", "reason": "the valid pipeline covers them"},
                       {"row": "C-2", "cases": cases, "declared_freedom": "a write in the reset cycle is lost", "reason": "the specification leaves it open"}],
        "resources": {"dsp": 2, "lut": 100, "ff": 120, "bram": 0, "reason": "two products"},
        "modules": [{"name": "qgain", "implements": ["E-mul", "E-io"], "top": True}],
        "registers": [{"name": "GAIN", "offset": 0, "reset": 0, "access": "rw"}],
        "bundles": [{"port": "s_axi", "protocol": "axi4-lite", "addr_width": 4, "data_width": 32}],
        "issues": [],
    }


CONTROLS = {"format": "controls/1", "module": "qgain", "rows": [
    {"id": "C-1", "requirement": ["QG-R2"], "condition": "input gap", "response": "output gap", "cycle_bound": 3, "verification": "test"},
    {"id": "C-2", "requirement": ["QG-R3"], "condition": "rst", "response": "GAIN 0", "cycle_bound": 1, "verification": "test"}]}

UARCH_MD = """# qgain µarch (test fixture)

## Stages

""" + "".join(f"\n## {t}\n\n<!-- gen:{t} -->\n<!-- /gen:{t} -->\n" for t in
                ("elements", "stages", "latency", "nodes", "stall", "crossings", "resets", "controls", "open_cases", "resources", "modules", "registers"))

PROPS = """// properties of qgain, ports only, in the D-15 subset (test fixture)
module qgain_props (input logic clk, input logic rst, input logic s_axis_tvalid, input logic m_axis_tvalid);
  logic [2:0] v_q;  // helper register: s_axis_tvalid 1 to 3 cycles back
  logic rst_q;
  always_ff @(posedge clk) begin v_q <= {v_q[1:0], s_axis_tvalid}; rst_q <= rst; end
  a_C_1: assert property (@(posedge clk) disable iff (rst) v_q[2] || !m_axis_tvalid);
  c_C_1: cover property (@(posedge clk) !s_axis_tvalid);
  a_C_2: assert property (@(posedge clk) !rst_q || !m_axis_tvalid);
  c_C_2: cover property (@(posedge clk) rst);
  a_latency: assert property (@(posedge clk) disable iff (rst) !v_q[2] || m_axis_tvalid);
  c_latency: cover property (@(posedge clk) v_q[2] && m_axis_tvalid);
endmodule
bind qgain qgain_props u_props (.*);
"""

RTL = """// qgain RTL (test fixture; not a design)
module qgain (input logic clk);
  logic s1_v;
  always_ff @(posedge clk) if (s1_v && 1'b1) s1_v <= 1'b0;
  assign y = a + b;
endmodule
"""


def git(root, *args):
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def proj(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("[init]\n\tdefaultBranch = main\n[commit]\n\tgpgsign = false\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    for k, v in GIT_ENV.items():
        monkeypatch.setenv(k, v)
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    root = tmp_path / "proj"
    shutil.copytree(FIX / "project", root)
    tools = tmp_path / "tools"
    shutil.copytree(FIX / "tools", tools)
    py = sys.executable
    pl = root / "pl" / "qgain"
    (pl / "uarch").mkdir(parents=True, exist_ok=True)
    (pl / "rtl").mkdir(parents=True, exist_ok=True)
    (pl / "tb").mkdir(parents=True, exist_ok=True)
    (pl / "controls.yaml").write_text(yaml.safe_dump(CONTROLS, sort_keys=False))
    (pl / "uarch" / "uarch.yaml").write_text(yaml.safe_dump(uarch(), sort_keys=False))
    (pl / "uarch" / "UARCH.md").write_text(UARCH_MD)
    (pl / "uarch" / "qgain_props.sv").write_text(PROPS)
    (pl / "rtl" / "qgain.sv").write_text(RTL)
    (pl / "tb" / "test_qgain.py").write_text("def test_gain(): pass\ndef test_gaps(): pass\ndef test_reset(): pass\n")
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "fixture")
    head = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    cfg = {
        "format": "rtl-engineer/1",
        "issues": {"file": "syr/issues.md", "owners_from": "syr/config.yaml", "range": "10-19"},
        "company": {"common": {"path": str(tmp_path / "common"), "commit": "0000000"}},
        "tools": {"slang": str(tools / "slang"), "verilator": str(tools / "verilator"), "yosys_suite": str(tools / "suite"),
                  "yosys_reader": "verilog", "jasper": str(tools / "jg")},
        "refmodel": {"path": "model", "commit": head[:7], "test": f"{py} model/selftest.py", "facts": f"{py} model/facts.py {{out}}",
                     "gen": "true {module} {out}", "check": "true {out}"},
        "modules": {"qgain": {
            "spec": {"dir": "arch/modules/qgain"}, "part": "invented-part",
            "tb_dir": "pl/qgain/tb", "dut_path": "tb_top.dut", "deny": ["legacy/rtl"],
            "lint": {"command": "true {target}", "targets": ["syntax", "lint"]},
            "sim": {"command": f"{py} {tools / 'sim.py'} {{rtl}} {{out}} {{extra}} {{seed}}", "result": "{out}/results.json",
                    "coverage": "true"},
            "tb_compile": "true",
            "cdc": {"script": "lint/cdc/check.tcl", "waivers": "lint/cdc/waivers.tcl"},
            "regs": {"hand_written": {"basis": "fixture: register block written in the fixture RTL (test_regs.py drops it)"}}}},
    }
    (root / "pl" / "config.yaml").write_text(yaml.safe_dump(cfg, sort_keys=False))
    pr = C.Project(root, "qgain")
    ports, _ = C.expected_ports(pr.spec(), pr.uarch())
    params = {"W": 16, "SSR": 2}
    (tmp_path / "ports.json").write_text(json.dumps([(n, d, C.width(w, params)) for n, d, w in ports]))
    monkeypatch.setenv("FAKE_PORTS", str(tmp_path / "ports.json"))
    for k in ("FAKE_DROP_PORT", "FAKE_LATCH", "FAKE_SIM_FAIL", "FAKE_VACUOUS", "FAKE_SLANG_FAIL", "FAKE_SUB"):
        monkeypatch.delenv(k, raising=False)
    return root




def run(script, *args, env=None):
    e = dict(os.environ)
    e.update(env or {})
    r = subprocess.run([sys.executable, str(SCRIPTS / script), *map(str, args)], capture_output=True, text=True, env=e)
    return r.returncode, r.stdout + r.stderr


def result(root, check):
    return json.loads((Path(root) / "pl" / "qgain" / "checks" / f"{check}.json").read_text())


def edit_yaml(path, fn):
    d = yaml.safe_load(Path(path).read_text())
    fn(d)
    Path(path).write_text(yaml.safe_dump(d, sort_keys=False))
