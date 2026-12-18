# 4. System-element requirements and specification

Spec §6 (AD-10, AD-11). One developed PL module per run. Product `arch/modules/<module>/` (`spec.md`, `spec.yaml`, `regs/*.yaml`, `testplan.yaml`), templates in `assets/module-spec/`; element recovery `arch/recovery/<thread>.<module>.yaml`; sensors `check_element.py`, `check_recovery.py`.

| Budget | Limit |
|---|---|
| Tokens written | 0.8 M per module, gate included (RUN-018 to RUN-023: 0.36 M to 0.78 M) |
| Element requirements | 40 (more: the module is too wide for one specification; ask) |
| Question rounds | 3, the gate included; at most 4 units per round |

## Steps

0. **Register schema**, once per project: the register tool's schema decides whether offsets are required. If required, pack placeholder offsets in order, one comment line per file ("placeholder; µarch assigns") and one issue for the µarch (architect, RUN-018).
1. **Inputs.** From the model: the module, its interfaces, methods, clocks, resets, the decisions that cite it, the allocations to it and to its interfaces (`req_texts.py <ids>` for their texts); from the scenarios, every step that calls one of its methods.
2. **Requirements (4a)**, before reading the earlier specification. One row per obligation in `## Requirements`: *allocated* (the module alone satisfies the subrequirement; cites it, worded for the module), *apportioned* (cites the decision that splits the system budget), *derived* (cites the decision that creates it, also where a subrequirement needs other elements or a decision fixed how the module meets it). A subrequirement the inputs cannot turn into a module obligation goes to `held` with its issue. Checkpoint.
3. **Recovery (4b)** of the module's earlier specification (its verification scenarios included), its register files and its decisions, by `recovery.md` steps 1 and 4, with `thread: {name, scope, requirements, element: <module>}` and level `pl`. A candidate is taken only where a requirement of step 2 needs it; its `requirements` cite those keys and the subrequirements. A value taken from it that no system source states becomes a provisional decision `<P>-D<n>` citing the candidate, shown at the gate. Checkpoint.
4. **Specification (4c)** from the templates: sections in the template's order; each fact once (statement in `spec.md`, data in `spec.yaml`, register in `regs/`); keys `<P>-<n>`, features `<P>-F<n>`, requirements `<P>-R<n>`, decisions `<P>-D<n>`. Registers: only those the methods and the required status need, regassist form, offsets left to the µarch where the schema allows. A method added or changed, including what it clears or resets, goes into the model first and is flagged for the gate with the flows that call it. Checkpoint.
5. **Verification scenarios** in `testplan.yaml` (form `testplan/1`): one testpoint per scenario, id `<P>-T<n>`, `shows` the requirement keys, `test` (simulation) or `check` (static), `stimulus` with the expected result; every requirement shown at least once. The earlier scenarios are recovered: the file header maps each to the scenario that takes it, or says why not (outside the thread, no requirement, contradicted). The testbench is not this activity (architect, 2026-12-18). Checkpoint.
6. **Blind reading**: the reader writes the requirements it expects from the inputs of step 1 alone, for 10 random allocated subrequirements; then compares with step 2. Limit 3 differences.
7. **Gate.** A later module of a thread: light gate, only the provisional decisions taken from earlier values, the changes to the model and the flows, and the new issues (AD-12). The first module, in order: requirement counts per kind and the held ones; the decisions; the methods with their registers; changes to the model and the flows; diff against the earlier specification (what was kept, dropped, contradicted); one unit per open issue.

Run the gate in the same session as the draft: a gate rebuilt in a later session cost 0.15 M to 0.23 M more in RUN-020 to RUN-023. Cite flow steps by the numbers `check_scenarios.py` reports.
