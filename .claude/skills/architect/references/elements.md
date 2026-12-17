# 4. System-element requirements and specification

Spec §6 (AD-10, AD-11). One developed PL module per run. Product `arch/modules/<module>/` (`spec.md`, `spec.yaml`, `regs/*.yaml`), templates in `assets/module-spec/`; element recovery `arch/recovery/<thread>.<module>.yaml`; sensors `check_element.py`, `check_recovery.py`.

| Budget | Limit |
|---|---|
| Tokens written | 0.8 M for the first module of a thread (gate included), 0.5 M for a later one |
| Element requirements | 40 (more: the module is too wide for one specification; ask) |
| Question rounds | 2, the gate included |

## Steps

1. **Inputs.** From the model: the module, its interfaces, methods, clocks, resets, the decisions that cite it, the allocations to it and to its interfaces (`req_texts.py <ids>` for their texts); from the scenarios, every step that calls one of its methods.
2. **Requirements (4a)**, before reading the earlier specification. One row per obligation in `## Requirements`: *allocated* (cites the subrequirement, worded for the module), *apportioned* (cites the decision that splits the system budget), *derived* (cites the decision that creates it). A subrequirement the inputs cannot turn into a module obligation goes to `held` with its issue. Checkpoint.
3. **Recovery (4b)** of the module's earlier specification, its register files and its decisions, by `recovery.md` steps 1 and 4, with `thread: {name, scope, requirements, element: <module>}` and level `pl`. A candidate is taken only where a requirement of step 2 needs it; cite those requirement keys. Checkpoint.
4. **Specification (4c)** from the templates: sections in the template's order; each fact once (statement in `spec.md`, data in `spec.yaml`, register in `regs/`); keys `<P>-<n>`, features `<P>-F<n>`, requirements `<P>-R<n>`, decisions `<P>-D<n>`. Registers: only those the methods and the required status need, regassist form, offsets left to the µarch where the schema allows. A method added or changed goes into the model first and is flagged for the gate with the flows that call it. Checkpoint.
5. **Blind reading**: the reader writes the requirements it expects from the inputs of step 1 alone, for 10 random allocated subrequirements; then compares with step 2. Limit 3 differences.
6. **Gate** (first module of a thread), in order: requirement counts per kind and the held ones; the decisions; the methods with their registers; changes to the model and the flows; diff against the earlier specification (what was kept, dropped, contradicted); one unit per open issue.
