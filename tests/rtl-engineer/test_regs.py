"""The register-generation step (scripts/regs.py, `rtl.py gen`): the company register flow run by configured paths on a
copy, the generator's log checked, its file names kept, several blocks per module, and generation as the default. The
company checkout, its scripts and the generator are invented stand-ins (shell scripts), no company or vendor content."""
import json
from types import SimpleNamespace

import pytest
import yaml

from rtle_support import proj  # noqa: F401  (fixture)
import common as C  # noqa: E402
import plm as P  # noqa: E402
import regs as G  # noqa: E402
import rtl as R  # noqa: E402
from rtle_support import edit_yaml, result, run

M = "qgain"
CFG = "pl/config.yaml"


def sh(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n" + body)
    path.chmod(0o755)
    return path


def company(tmp):
    """An invented design checkout `co`: the control template folder `flow/cfg/` (template and a settings file it
    names by a relative path) and the common register folder `lib/common/reg` (scripts reached from the control file
    by a relative path, a template folder)."""
    co = tmp / "co"
    (co / "flow" / "cfg").mkdir(parents=True)
    (co / "flow" / "cfg" / "control.tpl").write_text("@BLOCKS@\nuse ../lib/common/reg/scripts/x.js\n")
    (co / "flow" / "cfg" / "settings.csv").write_text("a,b\n")
    lib = co / "lib" / "common" / "reg"
    (lib / "templates").mkdir(parents=True)
    sh(lib / "scripts" / "tojson.sh", 'mkdir -p out/json; for y in "$@"; do b=$(basename "$y" .yaml); cp "$y" out/json/$b.json; done\n')
    # control build: the copied template, the settings by relative path; prints each block but the map-only root (*_map)
    sh(lib / "scripts" / "build.sh", 't=$1; shift; test -f cfg/settings.csv || exit 3\n'
       'for y in "$@"; do b=$(basename "$y" .yaml); echo "import out/json/$b.json" >> out/control.txt; '
       'case $b in *_map) ;; *) echo $b;; esac; done; sed "s/@BLOCKS@//" "$t" >> out/control.txt\n')
    sh(lib / "scripts" / "x.js", "")
    sh(lib / "scripts" / "logcheck.sh", 'grep -q "^# Error" "$1" && exit 1; exit 0\n')
    sh(lib / "scripts" / "clean.sh", 'sed -i "s/^.. Created .*/\\/\\/ Created <removed>/" "$1"\n')
    gen = sh(tmp / "gen" / "fakegen", 'test -f ../lib/common/reg/scripts/x.js || { echo "# Error: no common folder"; exit 0; }\n'
             'test -n "$TPL_DIR" || { echo "# Error: no template folder"; exit 0; }\n'
             'test -n "$FAKE_REG_ERR" && { echo "# Error: generator failed"; exit 0; }\n'
             'mkdir -p out/rtl; for j in out/json/*.json; do b=$(basename "$j" .json); '
             'printf "// Created by somebody\\nmodule blk_${b}_t; endmodule\\n" > out/rtl/blk_${b}_t.v; done; echo done\n')
    return co, gen


def configure(proj, tmp, **flow):
    co, gen = company(tmp)
    f = {"workdir": "flow", "dirs": ["out"], "env": {"TPL_DIR": "{rules[reg_common]}/templates"},
         "to_json": "{rules[reg_common]}/scripts/tojson.sh {yamls}",
         "control": "{rules[reg_common]}/scripts/build.sh {control} {yamls}",
         "generate": "{tools[reg_generator]} out/control.txt", "errors": ["# Error"],
         "log_check": "{rules[reg_common]}/scripts/logcheck.sh {log}", "blocks": "out/rtl/blk_{block}_t.*"}
    f.update(flow)

    def ed(d):
        d["company"]["design"] = {"path": str(co), "commit": "0000000"}
        d.setdefault("rules", {}).update(reg_common="design:lib/common/reg", reg_control="design:flow/cfg/control.tpl")
        d["tools"]["reg_generator"] = str(gen)
        d["reg_flow"] = f
        d["modules"][M].pop("regs", None)
    edit_yaml(proj / CFG, ed)
    return co


def snapshot(d):
    return sorted((str(p.relative_to(d)), p.read_bytes() if p.is_file() else b"") for p in d.rglob("*"))


def add_reg_yaml(proj, name, text="block: {name: X}\n"):
    (proj / "arch/modules/qgain/regs" / name).write_text(text)


def test_flow_runs_on_a_copy_and_its_files_join_the_rtl(proj, tmp_path):
    co = configure(proj, tmp_path)
    before = snapshot(co)
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == 0, out
    reg = proj / "pl/qgain/gen/regs"
    assert (reg / "blk_qgain_t.v").is_file()                       # the generator's name and extension kept
    assert snapshot(co) == before                                  # nothing written in the company checkout
    assert not (reg / "flow/lib/common/reg").exists()             # the link to the common folder removed
    assert (reg / "flow/flow/cfg/control.tpl").is_file()          # the template's folder copied, at its place
    assert result(proj, "regs")["verdict"] == "pass" and result(proj, "regs")["files"] == ["gen/regs/blk_qgain_t.v"]
    files, _ = R.rtl_files(C.Project(proj, M))
    assert any(f.name == "blk_qgain_t.v" for f in files) and "blk_qgain_t" in R.extra_defined(C.Project(proj, M))
    assert not G.check_fails(C.Project(proj, M))


def test_generator_error_with_exit_0_fails(proj, tmp_path, monkeypatch):
    configure(proj, tmp_path)
    monkeypatch.setenv("FAKE_REG_ERR", "1")
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == C.FAIL, out
    r = result(proj, "regs")
    assert r["verdict"] == "fail" and any("generator log: # Error: generator failed" in f for f in r["failures"])
    assert any(f.startswith("log_check: exit 1") for f in r["failures"])
    assert not list((proj / "pl/qgain/gen/regs").glob("*.v"))


def test_template_folder_variable_and_link_are_needed(proj, tmp_path):
    configure(proj, tmp_path, env={})
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == C.FAIL and "no template folder" in out


def test_several_blocks_per_module_and_renamed_extension(proj, tmp_path):
    configure(proj, tmp_path, suffix=".sv", clean="{rules[reg_common]}/scripts/clean.sh {file}")
    add_reg_yaml(proj, "qgain_noreset.yaml")
    add_reg_yaml(proj, "qgain_map.yaml")                           # map-only root: not printed, not installed
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == 0, out
    names = sorted(p.name for p in (proj / "pl/qgain/gen/regs").glob("*.sv"))
    assert names == ["blk_qgain_noreset_t.sv", "blk_qgain_t.sv"]
    assert "Created <removed>" in (proj / "pl/qgain/gen/regs/blk_qgain_t.sv").read_text()


def test_block_without_file_fails(proj, tmp_path):
    configure(proj, tmp_path, blocks="out/rtl/none_{block}.v")
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == C.FAIL and "block qgain: no file matching out/rtl/none_qgain.v" in out


def test_unset_variable_in_a_register_yaml_fails(proj, tmp_path):
    configure(proj, tmp_path)
    add_reg_yaml(proj, "qgain.yaml", "# a comment with $schema\nblock: {name: X, version: ${VER}}\n")
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == C.FAIL and "variables VER not set" in out and "schema" not in out.split("variables")[1]


def test_common_folder_outside_the_control_checkout_is_a_broken_tool(proj, tmp_path):
    configure(proj, tmp_path)
    other = tmp_path / "other"
    (other / "reg").mkdir(parents=True)
    edit_yaml(proj / CFG, lambda d: (d["company"].update(lib={"path": str(other), "commit": "0"}),
                                     d["rules"].update(reg_common="lib:reg")))
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == C.BROKEN and "must lie in the checkout of reg_control" in out


def test_generation_is_the_default_hand_written_needs_an_answer(proj):
    edit_yaml(proj / CFG, lambda d: d["modules"][M].pop("regs"))
    pr = C.Project(proj, M)
    assert G.required(pr)
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == C.BROKEN and "tools.reg_generator: missing" in out and "reg_flow.generate: missing" in out
    assert any("reg_flow" in f for f in P.check_config(pr, pr.spec(), {}))
    assert G.uarch_fails(pr, pr.uarch())                           # fixture elements are all `inferred`
    assert G.check_fails(pr)                                       # RTL 1 `registers` check
    ua = pr.uarch()
    ua["elements"].append({"id": "E-regs", "does": "registers", "satisfies": ["QG-R4"], "origin": "generated", "reason": "company generator"})
    assert not G.uarch_fails(pr, ua)
    edit_yaml(proj / CFG, lambda d: d["modules"][M].update(regs={"hand_written": {"basis": "answer 1a of an invented gate"}}))
    pr = C.Project(proj, M)
    assert not G.required(pr) and not G.check_fails(pr) and not G.config_fails(pr)
    rc, out = run("rtl.py", proj, M, "gen", "--regs")
    assert rc == 0 and "hand-written block allowed (answer 1a of an invented gate)" in out


def test_schema_refuses_the_former_single_command_form(proj):
    edit_yaml(proj / CFG, lambda d: d["modules"][M].update(regs={"generate": "x {regs} {out}"}))
    with pytest.raises(C.Broken, match="regs"):
        C.Project(proj, M)
