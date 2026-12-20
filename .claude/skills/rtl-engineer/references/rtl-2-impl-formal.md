# RTL activity 2: implementation and formal checks (RTL §4.2, D-16)

The session runs Vivado and JasperGold itself, with the skill's fixed Tcl (`<skill>/assets/tcl/ooc.tcl`, `cdc.tcl`, `jg.tcl`; no agent writes or edits Tcl). Inputs: RTL passing §4.1, `uarch.yaml`, budgets, check waivers, the company CDC script, the frozen properties. Output: `checks/impl.json` and the parsed results in `checks/impl/results/`. Exit: `rtl.py impl` passes; a failure returns to `RTL` 1.

## Steps

1. **Tools.** `tools.vivado`, `tools.jasper` and `tools.jasper_args` in `pl/config.yaml`; `modules.<m>.part`; `modules.<m>.cdc`: `script` `lint/cdc/cdc_check.tcl` and `waivers` `cdc_waivers.tcl`, paths in the first company checkout (all written by `PLM` 1 and frozen by `PLM` 3). A missing tool is a broken tool: record it and stop (exit 1). JasperGold without a free licence is started again every `--licence-poll` s (default 120) until `--licence-wait` s (default 3600); after that bound formal is a broken tool, and `checks/impl.json` keeps the verdicts of the checks already run (verdict `broken`, formal `broken`) with a round in the check log. A lock of a killed run (`checks/impl/jgproject`) is removed before each start.
2. **Run.** `rtl.py <project> <m> impl` (`--dry-run` first to see the commands). One round:
   - Vivado out-of-context synthesis and implementation, every clock at 1.15 times its target frequency, input and output delays 0 (`checks/gen/ooc.xdc`);
   - timing: no negative setup slack after synthesis; the routed slack is a measurement, with the slack at the target clock computed as routed slack plus the target period minus the constrained period;
   - structure: the logic levels of the paths ending at each stage's registers within the stage's budget (registers found by cell name, in `generate` scopes too; registers a DSP48E2 absorbs through the stage's `dsp` registers; levels inside one DSP48E2 not counted); every endpoint group reported (`figures.endpoint_groups`); the stall signal's fan-out reported;
   - resources within the budgets, the DSP count equal to the µarch's;
   - methodology: no `report_methodology` violation of severity Critical Warning or Error, no latch;
   - CDC: a Vivado project's `synth_1` run, the company CDC waivers sourced, then the company CDC script; no unwaived row of severity Warning or Critical. A check waiver of a CDC row is an entry of `rtl/waivers.yaml` with `tool: cdc`, the rule and the row's object (`object`, or `file`, found in the row's `from` or `to`); one without an object is refused;
   - formal: every property of the frozen file proved on JasperGold within the time limit (`--time-limit`, default 600 s), every cover reached; bounded or undetermined fails.
3. **Read** `checks/impl.json` (verdicts, figures) and the parsed results, never the tool logs (D-6).
4. **A failure** is fixed in `RTL` 1 (the RTL, then `rtl.py check` again until it passes), then `impl` again. A failure that needs one more stage or a change of the µarch is an issue for `PLM`.
5. **Round limit.** At most 3 rounds of this activity in all; a fourth is refused (exit 3) and written as `checks/rtl-2.stopped`: stop and report; `rtl.py impl` refuses to start while the file exists, and the file is removed only on the project authority's recorded decision.
6. **Result.** On `pass`: commit; record the figures in the run record; next `RTL` 3.
