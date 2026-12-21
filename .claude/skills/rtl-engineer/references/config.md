# Configuration, layout and records

## Project configuration: `pl/config.yaml`

The project names here every path, revision and command the scripts use; the skill holds none (its repository is public). Schema: `<skill>/assets/schemas/config.schema.json`; template: `<skill>/assets/templates/config.yaml`. Written in `PLM` 1 of the first module, from the project's facts and the run's rulings; each later change is named in the run log.

| Key | Holds |
|---|---|
| `format` | `rtl-engineer/1` |
| `issues` | `file`: the issues list; `owners_from`: the YAML file whose `issues.owners` maps kind to owner, or role to holder (the SYR configuration's form); `kinds`: kind to default owner role, required with the second form (without it `issue.py` refuses every kind; the template lists the kinds); `range`: the run's numbers (`1040-1049`), changed per run |
| `company` | One entry per pinned checkout: `path`, `commit` (PLM §1, D-12). The first entry is the base of the CDC script paths. The company rules are read there at run time, cited by path and rule identifier, never copied into the skill |
| `rules` | The company rules the session reads at run time, role to `<company entry>:<path>` (a string, or a list): `reset_policy`, `conventions`, `coding_standard`, `shared_blocks`, `uarch_template`, `self_check` (the semantic self-check of the company's RTL coder), `tb_kit` (the testbench kit), `lint` (makefile with its rule and waiver files, also the simulation target), `reg_common` (the common register folder: scripts, templates; inside the checkout of `reg_control`), `reg_control` (the design's control-file template; its folder is copied). The skill names roles, never the company's paths; `PLM` 1 writes them |
| `tools` | Tool name to executable or install root: `xcelium` (root), `imc` (coverage reader that opens the simulator's database), `vivado`, `jasper` (the release's root or `jg`: a root of dated releases gives the newest, so name the release to pin it), `yosys_suite` (root of the suite: `bin/yosys`, `bin/mcy`, `bin/sby`), `verilator`, `slang`, `reg_generator` (the company register generator's executable, at the path the company plugin's register-management skill names); `yosys_reader`: `slang` (default) or `verilog`; `jasper_args`: extra arguments of `jg`, such as the switch the host's OS needs (read in the tool's documentation and the skill build's record; `PLM` 1 writes it) |
| `refmodel` | `path`, `commit` (pinned, D-11); commands: `test` (its own tests), `facts` (writes the facts JSON to `{out}`), `gen` (vectors), `check` (actual against expected) |
| `modules.<m>` | `spec` (`dir`, optional `ref`: a tag or commit the specification is read at); `part`; `rtl_extra` (list of file paths, absolute or relative to the first company checkout's path, appended to the RTL file list after the generated package: company shared blocks); `provisional` (a field held by an issue, its value ruled by the project authority: `value`, `issue`, `basis`); `lint`; `sim`; `tb_compile`; `tb_dir`; `dut_path`; `deny`; `cdc` (`script`, `waivers`: paths in the first company checkout; `PLM` 1 writes it); `regs` (`hand_written`: `basis`, the answer that allows a hand-written register block, optional `issue`; `files`: globs of the installed register files, default `*.v`, `*.sv`) |
| `reg_flow` | The company register flow, read in the design's register target, that `rtl.py gen` runs (`scripts/regs.py`) on a copy in `pl/<m>/gen/regs/flow/` mirroring the checkout of `reg_control`; commands run in `workdir` (relative to that checkout): `to_json` (`{yamls}`: copies of the specification's register YAMLs), `control` (`{control}`: the copied template; prints the blocks to install), `generate` (`{tools[reg_generator]}`; output in `{log}`), optional `log_check` (`{log}`), `clean` (`{file}`); `dirs` (folders made first), `env` (such as the generator's template-folder variable), `errors` (patterns of an error line of the log), `blocks` (glob of a block's files with `{block}`), optional `suffix` (the extension the design installs them with) |

Command templates take `{module}`, `{project}`, `{pl}` (`pl/<m>`), `{tools[<name>]}` (a path of `tools`), `{rules[<role>]}` (a role's path), and per command: `{out}` (result folder), `{rtl}` (file list of the RTL, `.f`), `{tb}` (testbench folder), `{seed}`, `{extra}` (file list of extra sources: a faulty variant's force module), `{target}` (lint target).

### Facts of the reference model (agreement, arithmetic)

`refmodel.facts` writes one JSON, read by `plm.py readiness` and `uarch`:

```json
{"parameters": {"<ID>": 16},
 "streams": [{"port": "<port name of spec.yaml>", "width": 96, "format": "<text>"}],
 "registers": [{"name": "<register>", "offset": 0}],
 "stages": [{"id": "<stage>", "signed": true, "width": "<int or expression>", "frac": "<int or expression>"}]}
```

Where the model has no such command, the run writes an adapter in the project (`pl/<m>/adapter/`) that reads the model's own outputs, never changes the model, and is compared with the unchanged model on shared vectors (D-11); or raises an issue for the model's owner. The adapter and its comparison are named in the readiness report.

### Simulation result file

`sim.command` runs the testbench on `{rtl}` with `{seed}` and leaves `sim.result`, a JSON with `result` (`PASS`/`FAIL`), `tests` or `checks` (each `name` or `id`, `verdict`, and `first_mismatch` or `detail`: the first failing sample and a window of the stream signals), `seed`, `assertion_failures` (a count, or the labels of the failed properties, which the variants check matches against `a_<row>`), `tool_errors`. The company testbench kit writes this form; a cocotb testbench writes it too. `sim.coverage` writes `{out}/coverage.json` (`line` or `block`, `branch`, `uncovered`: `file`, `line`, `kind`; `scope`: `cumulative`) or a text report with the block (line) and branch percentages. The figures are cumulative over the DUT instance and its hierarchy, never the instance's own: a `scope` other than `cumulative` fails the check. Commands run with `PYTHONDONTWRITEBYTECODE=1`.

## Layout in the project

Work products of `PLM` and `RTL` live in `<project>/pl/<m>/`, never in the module specification's folder (the architect's):

| Path | Holds | Written in |
|---|---|---|
| `pl/config.yaml` | Project configuration (above) | `PLM` 1, first module |
| `pl/<m>/controls.yaml` | Control rows read from the specification (`controls/1`) | `PLM` 1 |
| `pl/<m>/readiness.md` | Readiness report (generated) | `PLM` 1 |
| `pl/<m>/stub/<m>.sv` | Port-only stub (generated) | `PLM` 1, again after the gate |
| `pl/<m>/uarch/` | `uarch.yaml`, `UARCH.md`, `<m>_props.sv`, `gate.md` and the block diagram (generated) | `PLM` 2 |
| `pl/<m>/tb/` | Unit testbench | `PLM` 3 |
| `pl/<m>/freeze.yaml` | Freeze list | `PLM` 2 gate, `PLM` 3 |
| `pl/<m>/gen/` | Generated package `<m>_pkg.sv` | `PLM` 3 (`rtl.py gen`) |
| `pl/<m>/gen/regs/` | Register blocks from the company register flow (`reg_flow`), never edited; `flow/` its work copy | `PLM` 2 (`rtl.py gen --regs`), `RTL` 1 (`rtl.py gen`) |
| `pl/<m>/rtl/` | RTL, `waivers.yaml` (lint, methodology and CDC check waivers; no Tcl) | `RTL` 1 |
| `pl/<m>/held.yaml` | What an open issue holds (below) | any activity |
| `pl/<m>/checks/` | Result of every check (`<check>.json`), check log, tool logs | every activity |
| `pl/<m>/reports/` | Convention reading, completion report | `RTL` 3 |

## Held failures and rulings: `pl/<m>/held.yaml`

One record, `held: [...]`; each entry names its `issue` and is one of two kinds:

- **A held failure**: `check`, `match`. A failure of that check whose text contains `match` does not fail the check and is listed in the result (`held_by_issue`). The issue must be open. Never a check of the RTL exit criteria (`rtl-check`, `impl`, `variants`). Written by the run that raises the issue.
- **A ruling**: `basis`, citing the project authority's ruling (gate, answer, date). An open µarch issue with a ruling does not stop `rtl.py`, which names it in the result (`ruled_issues`); so does a `provisional` entry of the configuration. Each `RTL` run's Prepare carries in every ruling of the module's earlier gate answers, cited by run and answer.

An entry with neither kind, or a `check` without `match`, is a broken tool. The former `pl/<m>/ruled.yaml` is refused: its entries move here as rulings.

## Run log

`runs/RUN-<nnn>-<activity>-<m>/log.md` in the project workdesk named in the project's `AGENTS.md`:

```
# <Activity>, <m>, <project>, <date>
spec: <commit> · skill: <commit> · company: <checkout>@<rev>, … · refmodel: <rev> · model: <id>
## Step <n>: <name>
read: … · wrote: <files> · checks: <command> -> <exit, verdict, failures> · issues: <ISS-n> · budget: <tokens> · <turns> · <minutes>
## Skill gaps
## Result
exit criteria: … · issues: … · budget used: … · next: <start prompt>
```

The run record (`record.yaml`, D-13): tokens with cache reads, subagents' included and shown apart, wall-clock, human interventions, gate approvals apart, the figures of the checks.

## Start prompt of an activity

Each run works headless and reads everything else from the project:

```
Use the rtl-engineer skill: <PLM|RTL> activity <n>, <name>, module <m>. Project: <path>. Run folder:
<workdesk>/runs/RUN-<nnn>-<activity>-<m>/. Issue numbers ISS-<a> to ISS-<b>. <Rulings that apply, cited.>
```
