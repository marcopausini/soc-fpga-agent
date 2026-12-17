# 3. Operational scenarios

Spec §5 (AD-09). Product `arch/scenarios/<thread>.yaml`; sensor `check_scenarios.py`; views `sequence_views.py`.

| Budget | Limit |
|---|---|
| Tokens written | 0.8 M (first run: 0.46 M after the method choice) |
| Scenarios | 10 (more: the thread is too wide; ask) |
| Question rounds | 3: list gate, one flow round, scenario gate |

## 3a. Scenario list

1. **Goals.** Name the thread's summary goal (no flow), then its user goals: one primary actor reaches one goal of value in one sitting (Cockburn's coffee-break test); anything smaller is a step. A system-started goal (power-on, a poll) has the application as actor. Steps two scenarios share form a **subfunction**, callable alone. Unasked events (lock loss, lost reference, drift, saturation) form one **monitoring** scenario.
2. **Coverage walk.** Walk the life-cycle situations (bring-up, configuration, operation, monitoring, test, fault, recovery) over the list: each is covered by a scenario or a branch, or shown at the gate with its reason. Group the thread requirements no scenario satisfies by why (constraint, signal property, IP configuration, structure). Then read the earlier flows and map each to a scenario or a reason.
3. **List gate**: the list, the walk, the uncovered requirements, the comparison. Flows start after this gate.

## 3b. Flows

```yaml
thread: <thread>
method: <3a method, one line>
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
  invokes: [<OS-ids>]
  anchors: [<RC-ids, passage ids>]
  lifelines: [<ids, display order>]
  on_call_failure: <FLOW>_ACCESS in telemetry; <what follows>
  steps:
  - from: <lifeline>
    to: <lifeline>
    call: <method of the `to` element>
    # or message: <text> (to or from an external system or device) · reply: <text>
    # or invoke: OS-<nn> · wait: {condition, deadline | issue: ISS-<n>}
    args: {<name>: <value>}
    traces: [<requirement ids or ISS-n>]
    alt: [{when: <branch>, steps: [...]}]
```

4. **Flows**, one scenario at a time: precondition check first, so a re-run over a system already in that state reaches the same postconditions; nominal path; then branches for waits and specific failures (a failed call is `on_call_failure`, once per flow). Failure codes `<FLOW>_<CLASS>`, classes PRE_CHECK, ACCESS, TIMEOUT, POST_CHECK. A missing method is added to the model and flagged for the gate. An unstated value (deadline, awaited state) is a TBD issue.
5. **Blind reading**: the reader writes the steps it expects for two random scenarios from their requirement texts and the model; each difference fixed or kept with its reason.
6. **Scenario gate**: the diagrams, one scenario per row with its open TBDs; the methods added since activity 2. The approved flows go to the software team.
