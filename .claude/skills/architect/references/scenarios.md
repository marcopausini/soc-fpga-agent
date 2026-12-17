# Activity 3: operational scenarios

Spec: `process.md` §5 (3a scenario identification, 3b flows; rules 1–4; done criteria). This file is the procedure.

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Session tokens, written | 1.2 M (provisional: the first run calibrates it) | Stop and report |
| Scenarios of the thread | 10 | Stop: the thread is probably too wide; ask |
| Question rounds with the project authority | 4: method, scenario list, one round on the flows, the scenario gate | Remaining questions go to the issues list |

## 3a. Scenario identification

The method is not decided (spec §5, AD-07). The first run decides it with the project authority, then this section is rewritten with the chosen method; later runs follow it.

1. **Method.** Present three options of established practice, each with what it gives this thread, its cost and its source, and recommend one:
   - operational concept and use cases: who uses the system, in which situations, for which goals (ISO/IEC/IEEE 29148, operational concept; use cases per actor goal);
   - use-case goal levels: summary goals split into user goals, each user goal one scenario (Cockburn, *Writing Effective Use Cases*);
   - mode-driven scenarios: the system's modes and the transitions between them, one scenario per transition or per mode activity (SEBoK, logical architecture: mode sequences, scenarios per mode).
   Record the choice verbatim in the log.
2. **List.** Apply the method to the thread: actors from the product tree, goals from the thread requirements, life-cycle situations (bring-up, configuration, operation, monitoring, test, fault and recovery). For each scenario: id `OS-nn`, name, primary actor, goal, trigger, the requirements it satisfies. The earlier flows are read only after your own list, then compared: each earlier flow is covered by a scenario or left out with a reason.
3. **List gate.** Show the list, the comparison and what the list leaves out of the thread's requirements. Record the answers verbatim; no flow is written before this gate passes.

## 3b. Flows

Output `arch/scenarios/<thread>.yaml` in the project repository, block-style YAML:

```yaml
thread: <thread>
method: <the 3a choice, one line>
scenarios:
- id: OS-<nn>
  name: <name>
  actor: <element or product-tree id>
  goal: <one sentence>
  trigger: <event>
  preconditions: [<modes, states>]
  outcome: <observable at the system boundary>
  satisfies: [<requirement ids>]
  anchors: [<RC-ids of earlier flows used, passage ids>]
  lifelines: [<element or product-tree ids, in display order>]
  on_call_failure: <what follows any failed call, once per flow; an alt only for a wait or a specific failure>   # provisional, RUN-017
  steps:
  - from: <lifeline>
    to: <lifeline>
    call: <method id of the `to` element>   # or one of:
    # message: <text>   only to or from an external system or a device
    # reply: <text>
    # invoke: OS-<nn>   another scenario of the list, a subfunction (provisional, RUN-017; `from` only)
    # wait: {condition: <awaited state>, deadline: <value with its source> | issue: ISS-<n>}
    args: {<name>: <value>}
    traces: [<requirement ids or ISS-n>]
    alt:
    - when: <failure or other branch>
      steps: [...]
```

4. **Flows.** One scenario at a time, nominal path first, then the branches where a step can fail. Lifelines and methods come from `arch/model/<thread>.yaml`; a step that needs a missing method adds it there, marked in the log for the gate (spec §5 rule 1). A value no source states (deadline, awaited state) is a TBD held by an issue (rule 3). Sensor after each scenario: `check_scenarios.py`, then `check_structure.py` if the model changed.
5. **Independent reading.** Give a subagent (`aeo-judgement`) the requirements of two scenarios taken at random (seed in the log) and the structure model, not the flows. It writes the step list it expects, from the requirement texts of `req_texts.py`. Each difference from your flows: fix it or keep it, with the reason, in the log.
6. **Scenario gate.** Generate the diagrams (`sequence_views.py`), render them with the `plantuml` skill, show them in chat one scenario per unit with its open TBDs, and the methods added since activity 2. Record the answers verbatim, apply them, run the checks again. The approved flows are what the software team receives.

## Run log

As activity 1 (`recovery.md`), title `# Operational scenarios, <thread>, <project>, <date>`; at each step also the counts of scenarios, steps, branches, TBD issues and methods added.
