# PLM activity 1: input readiness (PLM §4)

Shows that the specification, the testplan and the reference model agree before any design. Output: `pl/<m>/controls.yaml`, `pl/<m>/readiness.md`, `checks/readiness.json`, the port-only stub, issues. Exit: every check passes, or each failure is an issue; a field of PLM §2.1 held by an issue stops `PLM` unless the project authority ruled a provisional value for it.

## Steps

1. **Configuration.** If `pl/config.yaml` is missing, write it from `<skill>/assets/templates/config.yaml` with the project's facts and the run's rulings ([config.md](config.md)): company checkouts by path and commit (check each `git -C <path> rev-parse HEAD` against the pin; a mismatch is a broken tool), tool installs, reference model and its commands, the module's specification folder and revision. A field held by an issue with a ruled provisional value goes in `modules.<m>.provisional`, citing the ruling. Set `issues.range` to the run's numbers.
2. **Control rows.** Read `spec.md` (Requirements, Operation, Error and status) and write `controls.yaml` (`controls/1`): one row `C-<n>` per requirement or statement that states a response of the module to a condition (reset, register write, input gap, saturation, a state change), each with `requirement` (the keys it reads), `condition`, `response`, `cycle_bound` (a number of cycles, or the issue that holds it) and `verification`. Copy the specification's words; decide nothing. A row without a bound the specification gives: the issue that holds it, or a new one.
3. **Check.** `python3 <skill>/scripts/plm.py <project> <m> readiness`. It checks:
   - specification: the §2.1 fields of `spec.yaml` (parameters, clocks with periods, resets, interfaces, budgets), requirement rows in `spec.md`, `regs/*.yaml`, `testplan.yaml` against `testplan/1`, the reference model named; fields held by an issue listed;
   - reference model: at the pinned commit, unchanged, its own tests pass (`refmodel.test`);
   - agreement: the model's parameters, stream ports and widths, decoded registers against the specification (`refmodel.facts`);
   - control rows: valid, each requirement exists, each bound a number or an issue; every requirement verified by test has a testpoint.
4. **Each failure** is fixed where it is the run's own (`controls.yaml`, the configuration) or raised as an issue for the owner of the input: specification and testplan the architect's (kind and owner from `issues.owners`), the reference model its owner's (D-11). The role never changes the specification or the model. Rerun until every failure is fixed or held by an issue.
5. **Stub.** `plm.py <project> <m> stub`: the port-only stub for `PLM` 2 and 3.
6. **Result.** Readiness report and result file; the issues that stop `PLM` named at the top of the result; next: `PLM` 2.
