# PLM activity 3: unit testbench (PLM §6, D-14)

Its own run, after the µarch gate, apart from every µarch and RTL session, kept from every RTL file by the guard (`guard.py start … plm-3` denies every tool call naming `pl/<m>/rtl/` or a path of `modules.<m>.deny`, such as an earlier design's RTL). Inputs: frozen µarch, specification and testplan, reference model, company checkout, stub; testpoints returned by `RTL` 3. Output: `pl/<m>/tb/`, frozen. Exit: `plm.py tb` passes; the testbench is frozen.

## Steps

1. **Form.** The company testbench kit `AST_FPGA_Common/rtl/sim/tb_kit` on Xcelium (read its documentation and examples at run time from the pinned checkout); cocotb where no Xcelium licence is available now (check one with the licence tool before writing; record the result). The form is fixed at the freeze; a later missing licence is a broken tool.
2. **Oracle.** Stimulus and expected outputs from the reference model's generator (`refmodel.gen`); outputs checked by its check command (`refmodel.check`), which returns the first mismatch. The testbench writes no model of its own.
3. **Tests.** One test per testpoint verified by test, named as the testplan's `test`. For each control row one sequence and one port monitor; random input gaps, and backpressure where the interface has it, from a logged seed; the latency of `uarch.yaml` (from `checks/gen/tb_config.json`, written by `rtl.py gen`) checked on every sample. The bound properties file is compiled in.
4. **Runner.** Set `modules.<m>.sim` and `tb_compile` in `pl/config.yaml` so that one command runs the testbench on `{rtl}` with `{seed}` and `{extra}` and writes the result file of [config.md](config.md); set `sim.coverage`. Use the company kit's make targets where they fit; a wrapper script of the run goes in `pl/<m>/tb/`.
5. **Check.** `plm.py <project> <m> tb`: compiles against the stub; not vacuous (every test that compares an output with the reference model fails on the stub); trace (every testpoint verified by test names a test of the testbench, and it ran). Fix and rerun.
6. **Freeze.** `freeze.py <project> <m> add pl/<m>/tb/<file>… --by "PLM 3, <run>"` for every testbench file and the runner.
7. **Return from `RTL` 3.** A testpoint returned at the ports (stimulus and expected difference) is added as a test or sequence; a new testpoint is an issue for the testplan's owner; rerun step 5, then `freeze.py add` again (the earlier hash stays in the note); the addition is named in the completion report.
