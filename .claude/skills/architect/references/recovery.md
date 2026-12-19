# 1. Recovery

Spec §1, §3, §8. One list of the system, `arch/recovery/system.yaml`: activity 0 adds its candidates (`for: eli`), activity 1 those of level 1, each device run those of its part type (devices.md), each thread its own at the start of its activity 3; an element's list is `arch/recovery/<module>.yaml` (elements.md). Sensor `check_recovery.py`.

| Budget | Limit |
|---|---|
| Tokens written | 1 M per run (about 6 k per candidate) |
| Candidates | 150 per run (more: split the sources over runs) |
| Question rounds | 2 |

## Product

```yaml
element: <module>                  # element list only, with thread: <thread>
candidates:
- id: RC-<nnn>                     # next free number over every file of arch/recovery/
  kind: operational-scenario | decision | element | interface | clock-reset | driver-method | flow | device-fact
  for: eli | level-1 | <thread> | <part type>   # a part type: device-fact only
  level: system | pl | ps          # spec §3 rule 5
  content: {<fields of the kind>}  # rewritten in your words
  anchors: [<path>#<exact text in the file>]   # under reference/existing-architecture, or <file>@<tag>#<id>
  outcome: taken | excluded | contradicted
  requirements: [<ids>]            # taken
  reason: <text>                   # excluded
  issue: ISS-<n>                   # contradicted
```

| Kind | Content |
|---|---|
| operational-scenario | name, actor, goal, trigger, outcome |
| decision | question, options (at least 2), choice, rationale |
| element | name, parent, origin, function |
| interface | ends (2), items |
| clock-reset | name, source, consumers |
| driver-method | module, name, purpose, parameters with ranges, precondition, completion |
| flow | name, trigger, steps |
| device-fact | item (the list of the device model it enters), fact; level `system` |

A decision stated with one option gets its second from the alternatives the earlier set discusses; if none, write the evident alternative and say so in the rationale.

## Steps

1. **Scope.** List the earlier set's files in scope (spec §3 scope, for the `for` at hand) with their status; drop withdrawn, deprecated, method and tool material, and the micro-architecture of a module. Log what was dropped and why.
2. **Level 1** (activity 1, `for: level-1`). From the earlier architecture description: elements, datapath connections, clock and reset tree, interfaces, system-wide decisions. A thread released before level 1 enters only here: `migrate_thread.py <project> <thread> <tag>` moves its list into this one (ids kept, `for` set) and writes each item of its model as a candidate anchored at the tag; its methods move with their elements (spec §8).
3. **Thread** (start of its activity 3, `for: <thread>`). The driver methods of the modules its scenarios involve, and its earlier flows, which are weak candidates.
4. **Candidates**, every `for`: one per decision, however many documents repeat it; outcome against the requirements of its scope (any requirement for `eli`, `level-1` and a part type, the thread's otherwise). A candidate that contradicts the source gets an issue with the proposed answer "the source counts" (kind `contradiction`, owner the project authority); candidates that conflict with each other become one candidate with an issue (spec §3 rules 3, 4); either is `contradicted` in the same checkpoint.
5. **Blind reading** of 20 candidates with their anchors, without your reasons: content faithful, actor kept, outcome and requirement links right (an unneeded missing link is a nit). Limit 5.
6. **Report**, no gate (the list is read at the gate that takes its candidates): counts per kind and outcome; taken decisions (question, choice); contradictions; reading differences; what no requirement needs.
