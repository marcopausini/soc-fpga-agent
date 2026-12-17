# 1. Recovery

Spec §1, §3. Product `arch/recovery/<thread>.yaml`; sensor `check_recovery.py`.

| Budget | Limit |
|---|---|
| Tokens written | 1 M (about 6 k per candidate) |
| Candidates | 150 (more: the scope is too wide; ask) |
| Question rounds | 2 |

## Product

```yaml
thread:
  name: <thread>
  scope: <one sentence>
  requirements: [<SYR ids>]
candidates:
- id: RC-001
  kind: decision | element | interface | clock-reset | driver-method | flow
  scope: skeleton | thread
  level: system | pl | ps          # spec §3 rule 5
  content: {<fields of the kind>}  # rewritten in your words
  anchors: [<path under reference/existing-architecture>#<exact text in the file>]
  outcome: taken | excluded | contradicted
  requirements: [<ids>]            # taken
  reason: <text>                   # excluded
  issue: ISS-<n>                   # contradicted
```

| Kind | Content |
|---|---|
| decision | question, options (2 to 4), choice, rationale |
| element | name, parent, origin, function |
| interface | ends (2), items |
| clock-reset | name, source, consumers |
| driver-method | module, name, purpose, parameters with ranges, precondition, completion |
| flow | name, trigger, steps |

A decision stated with one option gets its second from the alternatives the earlier set discusses; if none, write the evident alternative and say so in the rationale.

## Steps

1. **Scope.** List the earlier set's files in scope (spec §3) with their status; drop withdrawn, deprecated, method and tool material. Log what was dropped and why.
2. **Thread requirements.** `req_texts.py --all`, every area. Write `thread:`. A requirement implied by another answer is asked, not added.
3. **Skeleton.** From the earlier architecture description: elements, datapath connections, clock and reset tree, system-wide decisions. One candidate each; outcome against the whole graph.
4. **Thread.** From the decision records, interface documents, module specifications and flows the thread touches. One candidate per decision, however many documents repeat it. Earlier flows are weak candidates. A contradiction (with the source or another candidate) gets its issue and `contradicted` in the same checkpoint.
5. **Blind reading** of 20 candidates with their anchors, without your reasons: content faithful, actor kept, outcome and requirement links right (an unneeded missing link is a nit). Limit 5.
6. **Report**, no gate (the list is read at the structure gate): counts per kind and outcome; taken decisions (question, choice); contradictions; reading differences; what no requirement needs.
