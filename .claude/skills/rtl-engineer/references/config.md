# Project configuration: `pl/config.yaml`

The project names here every path, revision and command the scripts use; the skill holds none (its repository is public). Schema: `<skill>/assets/schemas/config.schema.json`; template: `<skill>/assets/templates/config.yaml`. Written in `PLM` 1 of the first module, from the project's facts and the run's rulings; each later change is named in the run log.

| Key | Holds |
|---|---|
| `format` | `rtl-engineer/1` |
| `issues` | `file`: the issues list; `owners_from`: the YAML file whose `issues.owners` maps kind to owner, or role to holder (the SYR configuration's form); `kinds`: kind to default owner role, needed with the second form; `range`: the run's numbers (`1040-1049`), changed per run |
| `company` | One entry per pinned checkout: `path`, `commit` (PLM §1, D-12). The first entry is the base of the CDC script paths. The company rules are read there at run time, cited by path and rule identifier, never copied into the skill |
| `tools` | Tool name to executable or install root: `xcelium` (root), `imc` (coverage reader that opens the simulator's database), `vivado`, `jasper` (the release's root or `jg`: a root of dated releases gives the newest, so name the release to pin it), `yosys_suite` (root of the suite: `bin/yosys`, `bin/mcy`), `verilator`, `slang`, `reg_generator` (the company register generator, at the path the company plugin's register-management skill names); `yosys_reader`: `slang` (default) or `verilog`; `jasper_args`: extra arguments of `jg`, such as the switch the host's OS needs (read in the tool's documentation and the skill build's record; `PLM` 1 writes it) |
| `refmodel` | `path`, `commit` (pinned, D-11); commands: `test` (its own tests), `facts` (writes the facts JSON to `{out}`), `gen` (vectors), `check` (actual against expected) |
| `modules.<m>` | `spec` (`dir`, optional `ref`: a tag or commit the specification is read at); `part`; `rtl_extra` (list of file paths, absolute or relative to the first company checkout's path, appended to the RTL file list after the generated package: company shared blocks); `provisional` (a field held by an issue, its value ruled by the project authority: `value`, `issue`, `basis`); `lint`; `sim`; `tb_compile`; `tb_dir`; `dut_path`; `deny`; `cdc` (`script`, `waivers`: paths in the first company checkout; `PLM` 1 writes it); `regs` (`generate`: command template of the register generator with `{regs}` and `{out}`; `files`: globs of its SystemVerilog under `{out}`, default `*.sv`) |

Command templates take `{module}`, `{project}`, `{pl}` (`pl/<m>`), `{tools[<name>]}` (a path of `tools`), and per command: `{out}` (result folder), `{rtl}` (file list of the RTL, `.f`), `{tb}` (testbench folder), `{seed}`, `{extra}` (file list of extra sources: a faulty variant's force module), `{target}` (lint target).

## Facts of the reference model (agreement, arithmetic)

`refmodel.facts` writes one JSON, read by `plm.py readiness` and `uarch`:

```json
{"parameters": {"<ID>": 16},
 "streams": [{"port": "<port name of spec.yaml>", "width": 96, "format": "<text>"}],
 "registers": [{"name": "<register>", "offset": 0}],
 "stages": [{"id": "<stage>", "signed": true, "width": "<int or expression>", "frac": "<int or expression>"}]}
```

Where the model has no such command, the run writes an adapter in the project (`pl/<m>/adapter/`) that reads the model's own outputs, never changes the model, and is compared with the unchanged model on shared vectors (D-11); or raises an issue for the model's owner. The adapter and its comparison are named in the readiness report.

## Simulation result file

`sim.command` runs the testbench on `{rtl}` with `{seed}` and leaves `sim.result`, a JSON with `result` (`PASS`/`FAIL`), `tests` or `checks` (each `name` or `id`, `verdict`, and `first_mismatch` or `detail`: the first failing sample and a window of the stream signals), `seed`, `assertion_failures`, `tool_errors`. The company testbench kit writes this form; a cocotb testbench writes it too. `sim.coverage` writes `{out}/coverage.json` (`line` or `block`, `branch`, `uncovered`: `file`, `line`, `kind`; `scope`: `cumulative`) or a text report with the block (line) and branch percentages. The figures are cumulative over the DUT instance and its hierarchy, never the instance's own: a `scope` other than `cumulative` fails the check. Commands run with `PYTHONDONTWRITEBYTECODE=1`.
