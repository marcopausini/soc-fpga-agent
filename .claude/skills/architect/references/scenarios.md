# Activity 3: operational scenarios

Spec: `process.md` §5 (3a scenario identification, 3b flows; rules 1–4; done criteria). This file is the procedure.

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Session tokens, written | 0.8 M (RUN-017, the first run: 0.46 M for the list and 9 flows, after a method choice of 0.2 M that later runs do not repeat) | Stop and report |
| Scenarios of the thread | 10 | Stop: the thread is probably too wide; ask |
| Question rounds with the project authority | 3: scenario list, one round on the flows, the scenario gate | Remaining questions go to the issues list |

## 3a. Scenario identification

The method is spec §5 3a (AD-09, chosen by the architect in RUN-017): use-case goal levels for the cut, the life-cycle situations as the coverage check.

1. **Goals.** From the actors of the product tree and the thread requirements, name the summary goal of the thread (no flow of its own), then its user goals: one primary actor reaches one goal of value in one sitting (Cockburn's coffee-break test); anything smaller is a step. A system-started goal (power-on, a poll) has `sfu_app` or its element as actor and its event as trigger. A sequence of steps that two or more scenarios need is a subfunction, `level: subfunction`, invoked by them and callable alone. The events nobody asks for (lock loss, lost reference, drift, saturation) are one monitoring scenario; a failure of a called step is not a scenario, it is a branch of the flow.
2. **List and coverage.** For each scenario: id `OS-nn`, name, level, primary actor, goal, trigger, preconditions, outcome, the scenarios it invokes, the requirements it satisfies, anchors. Then walk the life-cycle situations (bring-up, configuration, operation, monitoring, test, fault and recovery) over the list: a situation no scenario or branch covers becomes a scenario or is shown at the gate with its reason. List the thread requirements no scenario satisfies, grouped by why no flow shows them (constraint, signal property, IP configuration, structure). The earlier flows are read only after your own list, then compared: each earlier flow is covered by a scenario or left out with a reason.
3. **List gate.** Show the list, the coverage walk, the comparison and what the list leaves out of the thread's requirements. Record the answers verbatim; no flow is written before this gate passes.

## 3b. Flows

Output `arch/scenarios/<thread>.yaml` in the project repository, block-style YAML:

```yaml
thread: <thread>
method: <the 3a choice, one line>
scenarios:
- id: OS-<nn>
  name: <name>
  level: user-goal | subfunction
  actor: <element or product-tree id>
  goal: <one sentence>
  trigger: <event>
  preconditions: [<modes, states>]
  outcome: <observable at the system boundary>
  satisfies: [<requirement ids>]
  invokes: [<OS-ids of the subfunctions it calls>]
  anchors: [<RC-ids of earlier flows used, passage ids>]
  lifelines: [<element or product-tree ids, in display order>]
  on_call_failure: <FLOW>_ACCESS in telemetry; <what follows>   # once per flow; an alt only for a wait or a specific failure (spec §5 rule 5)
  steps:
  - from: <lifeline>
    to: <lifeline>
    call: <method id of the `to` element>   # or one of:
    # message: <text>   only to or from an external system or a device
    # reply: <text>
    # invoke: OS-<nn>   another scenario of the list, a subfunction (`from` only)
    # wait: {condition: <awaited state>, deadline: <value with its source> | issue: ISS-<n>}
    args: {<name>: <value>}
    traces: [<requirement ids or ISS-n>]
    alt:
    - when: <failure or other branch>
      steps: [...]
```

4. **Flows.** One scenario at a time, nominal path first, then the branches where a wait or a step can fail otherwise than by a failed call; failure codes `<FLOW>_<CLASS>`, classes PRE_CHECK, ACCESS, TIMEOUT, POST_CHECK (architect's ruling, 2026-10-28). A flow first checks its preconditions, so that it reaches the same postconditions over a system already in that state. Lifelines and methods come from `arch/model/<thread>.yaml`; a step that needs a missing method adds it there, marked in the log for the gate (spec §5 rule 1). A value no source states (deadline, awaited state) is a TBD held by an issue (rule 3). Sensor after each scenario: `check_scenarios.py`, then `check_structure.py` if the model changed.
5. **Independent reading.** Give a subagent (`aeo-judgement`) the requirements of two scenarios taken at random (seed in the log) and the structure model, not the flows. It writes the step list it expects, from the requirement texts of `req_texts.py`. Each difference from your flows: fix it or keep it, with the reason, in the log.
6. **Scenario gate.** Generate the diagrams (`sequence_views.py`), render them with the `plantuml` skill, show them in chat one scenario per unit with its open TBDs, and the methods added since activity 2. Record the answers verbatim, apply them, run the checks again. The approved flows are what the software team receives.

## Run log

As activity 1 (`recovery.md`), title `# Operational scenarios, <thread>, <project>, <date>`; at each step also the counts of scenarios, steps, branches, TBD issues and methods added.
