# 0. Operational concept

`ELI` spec §1 to §4 (AD-09, AD-14). The whole system, black box. Product `eli/opscon.yaml`; its candidates in `arch/recovery/system.yaml` (`for: eli`); its decisions in `arch/model/system.yaml` (`decisions`, form of structure.md); sensors `check_opscon.py`, `check_recovery.py`.

| Budget | Limit |
|---|---|
| Tokens written | 1.2 M (estimate; the first run sets it) |
| Scenarios | 40 (more: the granularity is too fine; ask) |
| Question rounds | 3, the catalogue gate included |

## Product

```yaml
method: <AD-09, one line>
actors:
- id: <external item of syr/context/product-tree.yaml>
  summary_goals: [OPS-<nn>]
use_contexts:
- id: UC-<nn>
  situation: bring-up | configuration | operation | monitoring | test | fault-recovery
  actors: [<actor ids>]
  modes: [<modes>]
scenarios:
- id: OPS-<nn>
  name: <name>
  level: summary | user-goal | subfunction
  actor: <actor id>               # primary: the one whose goal it serves
  trigger: <event>
  preconditions: [<modes, states>]
  steps:                          # optional; at the boundary only
  - {by: <actor, external interface or system>, does: <text>, alt: [{when: <failure>, outcome: <at the boundary>}]}
  outcome: <observable at the system boundary>
  satisfies: [<subrequirement ids>]
  issue: ISS-<n>                  # gap, when it satisfies none
  invokes: [OPS-<nn>]
  anchors: [<passage ids, RC-ids>]
coverage:
  situations:
  - {situation: <as above>, scenarios: [OPS-<nn>]}   # or reason: <text>
  uncovered:
  - {requirement: <id>, group: <why, e.g. constraint, signal property, IP configuration, structure>, reason: <text>}
```

A summary scenario has no steps and no `satisfies`: it invokes its user goals, and its trace is theirs. `system` names the system; a first-level element of the product tree may be named, nothing below it.

## Steps

1. **Actors and use contexts.** Each external item of the product tree with a goal towards the system is an actor. One with only a signal or power link is an external interface: an issue of `SYR` (kind `boundary`, owner the project authority), shown at the gate. Each life-cycle situation becomes a use context with its actors and modes.
2. **Goals** (spec §2 rule 2), before any earlier material is read. For each actor its summary goals; split each into user goals: one primary actor reaches one goal of value in one sitting (Cockburn's coffee-break test); anything smaller is a step. A system-started goal (power-on, a poll) has as primary actor the one whose goal it serves. Steps two scenarios share form a **subfunction**, callable alone. A failed called step is a branch (`alt`) with its outcome. Unasked events (lock loss, lost reference, drift, saturation) form one **monitoring** scenario. Checkpoint.
3. **Trace.** `req_texts.py --all`, every area: each scenario's `satisfies`; a scenario that satisfies none gets a gap issue (kind `architecture`, owner the project authority), shown at the gate. Checkpoint.
4. **Coverage.** Walk the life-cycle situations over the catalogue: each covered by a scenario or a branch, else a new scenario or a reason. List every subrequirement no scenario satisfies, grouped by why, with its reason. Checkpoint.
5. **Recovery** of the earlier operational concept, use cases and fault lists, by recovery.md steps 1, 4 and 6, `for: eli`, kind `operational-scenario`. A candidate that contradicts the source or another candidate is contradicted (recovery.md step 4). Otherwise it is taken only where a requirement needs it, or, where it is a goal of an actor that no requirement states, as a scenario held by a gap issue (`ELI` §2 rule 3, §3), shown at the gate; else excluded as not required. A taken one maps to a catalogue scenario or adds one by the rules of step 2; its `requirements` name the subrequirements, or its `issue` the gap. Each difference with the draft is shown at the gate. Checkpoint.
6. **Blind reading**: the reader derives the summary and user goals of two random actors from the `SYR` products alone; compare with step 2. Limit 5 differences.
7. **Catalogue gate**, in order: the actors, and the external items judged interfaces; per actor its summary goals and their user goals, one table; the subfunctions and the monitoring scenario; the situations and their coverage; the uncovered subrequirements by group; the gap issues; the decisions written; the recovery candidates, their outcomes and the differences; one unit per open issue. After approval, release (release.md).

A later change, also one a thread needs, is made by these rules, shown at the catalogue gate (held with the thread's scenario gate where the thread needs it) and released under a new tag.
