# 3. Operational scenarios

Spec §1.1, §5 (AD-16). One thread. Products `arch/threads/<thread>.yaml`; in `arch/model/system.yaml` the thread's flows and white-box subfunctions; driver methods in the file of their element; sensor `check_scenarios.py`; views `sequence_views.py`, `structure_view.py <project> <thread>`.

| Budget | Limit |
|---|---|
| Tokens written | 0.8 M (first thread: 0.46 M for 9 scenarios) |
| Scenarios | 10 (more: the thread is too wide; ask) |
| Question rounds | 2: one flow round, scenario gate |

## 3a. Scenarios of the thread

```yaml
thread: <thread>
scope: <one sentence>
scenarios: [OPS-<nn>]              # named by the project authority from the approved catalogue
agrees_with: {catalogue: <tag>, level1: <tag>, parts: {<part type>: <tag>}}   # written at release
mapping:                           # only a thread released before level 1
- {was: <earlier scenario id>, to: <OPS-<nn> or WSF-<nn>>}   # or reason: <text>
```

1. **Selection.** Write the scenarios the project authority named; the subfunctions they invoke follow from the catalogue. Nothing else: elements, interfaces and requirements are derived (`archmodel.py --thread`).
2. **Recovery** of the thread's candidates (recovery.md step 3).
3. **Allocation re-check** (a reading, not the re-check of release.md), before any flow: each subrequirement of the thread (kinds `row`, `sub`, `reworded`; parameters carry no allocation) read again with the statements above it (`req_texts.py <project> --thread <thread>`), against structure.md step 5 and its conventions. A miss (structure.md step 7: an element or interface missing, wrong or in excess) or a departure from a convention is a change of level 1, made and flagged by structure.md and approved at the structure gate held with the scenario gate; a departure may instead be kept with its reason. Log the count read, the misses and the departures. A requirement that a flow traces later (step 5) and this step did not read is read the same way before the scenario gate.
4. **Gaps.** A scenario at the boundary a flow needs and the catalogue lacks is added to the catalogue (opscon.md, later change), shown at the scenario gate. No scenario-list gate.

A thread released before level 1 (spec §8): map each earlier scenario to a catalogue scenario, or, where several flows share it, to a white-box subfunction; one that maps to neither is listed with its reason. Then `migrate_thread.py <project> <thread> <tag> --flows` moves the mapped flows into the model. The mapping is shown at the scenario gate, held with the structure gate.

## 3b. Flows

```yaml
subfunctions:                      # white-box, in the model; callable by any thread
- id: WSF-<nn>
  name: <name>
  actor: <element id>              # primary element
  trigger: <event>
  preconditions: [<modes, states>]
  outcome: <state reached>
  satisfies: [<requirement ids>]
  invokes: [<OPS- or WSF-ids>]
  lifelines, on_call_failure, steps: as below
flows:                             # in the model, one per catalogue scenario
- scenario: OPS-<nn>               # the catalogue entry, cited, not copied
  anchors: [<RC-ids, passage ids>]
  lifelines: [<ids, display order>]
  on_call_failure: <FLOW>_ACCESS in telemetry; <what follows>
  steps:
  - from: <lifeline>
    to: <lifeline>
    call: <method of the `to` element>   # a vendor method: <driven element>.<method>
    # or message: <text> (to or from an actor or external interface) · reply: <text>
    # or invoke: <OPS- or WSF-id> · wait: {condition, deadline | issue: ISS-<n>}
    args: {<name>: <value>}
    traces: [<requirement ids or ISS-n>]
    alt: [{when: <branch>, steps: [...]}]
```

5. **Flows**, one scenario at a time: precondition check first, so a re-run over a system already in that state reaches the same postconditions; nominal path; then branches for waits and specific failures (a failed call is `on_call_failure`, once per flow). Failure codes `<FLOW>_<CLASS>`, classes PRE_CHECK, ACCESS, TIMEOUT, POST_CHECK. A sequence of calls two flows share becomes a `WSF`. A missing method is added to the model, on an element and interface of level 1, and flagged for the gate; a vendor method is called on the element the vendor driver drives, and a missing one is added to its device model or written as a driver gap (devices.md); a missing element or interface is a change of level 1 (structure.md). An unstated value (deadline, awaited state) is a TBD issue.
6. **Blind reading**: the reader writes the steps it expects for two random scenarios from their requirement texts and the model; each difference fixed or kept with its reason.
7. **Scenario gate**: the diagrams, one scenario per row with its open TBDs; the white-box subfunctions; the methods added; changes of level 1, of a device model or of the catalogue, each with its own gate held here. After approval, release (release.md): the approved flows go to the software team.
