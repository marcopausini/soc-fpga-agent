# Activity 1: architecture recovery

Spec: `process.md` §3 (purpose, scope, output, rules 1–4, done criteria). This file is the procedure.

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Session tokens, written | 1 M (RUN-015: about 6 k per candidate, readings included) | Stop and report |
| Candidates | 150 | Stop: the scope is probably too wide; ask |
| Question rounds with the project authority | 2 | Remaining questions go to the issues list |

## Output

`arch/recovery/<thread>.yaml` in the project repository:

```yaml
thread:
  name: <thread>
  scope: <one sentence: the operational scenarios and functions it covers>
  requirements: [<ids of stated requirements, subrequirements and parameters of syr/graph>]
candidates:
- id: RC-001
  kind: decision | element | interface | clock-reset | driver-method | flow
  scope: skeleton | thread
  level: system | pl | ps   # spec §3 rule 5
  content: {...}        # the fields of the kind, below; rewritten, never pasted
  anchors: [<path under reference/existing-architecture>#<exact text found in the file>]
  outcome: taken | excluded | contradicted
  requirements: [<ids>] # taken: the requirements that need it
  reason: <text>        # excluded
  issue: ISS-<n>        # contradicted
```

| Kind | Content fields |
|---|---|
| decision | question, options (at least 2), choice, rationale |
| element | name, parent, origin (`developed` or `off-the-shelf`), function |
| interface | ends (2), items (what crosses) |
| clock-reset | name, source, consumers |
| driver-method | module, name, purpose, parameters (with ranges), precondition, completion |
| flow | name, trigger, steps |

Write every candidate in YAML block style, each list item on its own line and quoted where it holds a comma, a colon or a word YAML reads as a boolean (`yes`, `no`, `on`, `off`); never flow lists (`[a, b]`): RUN-015 lost options to inner commas.

A decision the earlier set states with one option only gets its second option from the alternatives the set discusses or rejects; if it names none, write the evident alternative and say so in `rationale`.

## Steps

Checkpoint after each step: run the sensors, write the log entry, commit.

1. **Prepare.** Read the spec §1, §3. Read the README of the earlier set (pinned revisions). List the files in scope (spec §3 Scope) with their status; drop withdrawn and deprecated files and the set's method and tool material; write the list, with what was dropped and why, in the log.
2. **Thread requirements.** From `syr/graph/*.yaml` (rows, subrequirements, reworded subrequirements, parameters) and `syr/context/product-tree.yaml`, list the requirements of the thread: those the thread's functions involve. Walk every row, its nested `subrequirements` and `reworded_subrequirements`, and the parameters (`req_texts.py --all`); search all areas, not only the one named after the thread. A requirement you would add because another answer implies it is asked, not added (a first run took a timing input by inference; the next run removed it). Write `thread:` of the output. Ask the project authority to confirm the scope in one question round if a function's inclusion is unclear.
3. **Skeleton.** From the earlier architecture description: the decomposition into elements, the datapath connections, the clock and reset tree, the system-wide invariants and decisions. One candidate per element, connection, clock or reset domain, decision. Give each an outcome against the whole graph (any requirement of the project).
4. **Thread and contradictions.** From the earlier decision records, interface documents, module specifications and flows that the thread touches: its decisions, interfaces, driver methods, flows. One candidate per decision, however many documents repeat it (spec §3 rule 3); outcome against the thread's requirements. Earlier flows and scenarios are weak candidates: take their steps only where a requirement needs them; their shape is decided in activity 3. A candidate that contradicts the source, or another candidate, gets an issue on the issues list (spec §3 rule 4) and outcome `contradicted`, in the same checkpoint (the check needs the issue).
5. **Independent reading.** Give a subagent (`aeo-judgement`) 20 candidates taken at random (seed in the log) with their anchors, not your reasons. It reads each anchor and reports whether the content is faithful, whether the actor of each statement is kept, and whether the outcome and its requirement links are right; a missing link that is not needed is a nit, not an error. Each disagreement: fix it or keep it, with the reason, in the log. Above 5 wrong, stop and report.
6. **Report.** In chat, to the project authority: counts per kind and outcome; the taken decisions as one table (question, choice); the contradictions with their issues; the reading's disagreements; what the earlier set holds that no requirement needs. No gate: the list is read at the structure gate.

## Sensors

`uv run <skill>/scripts/check_recovery.py <project> arch/recovery/<thread>.yaml` after steps 2 to 4; the views check of the project is not affected by this activity.

## Run log

```
# Architecture recovery, <thread>, <project>, <date>
spec: soc-fpga-engineering <commit> · skill: soc-fpga-agent <commit> · model: <id>
## Step <n>: <name>
read: <files §sections>
wrote: <files, counts by kind and outcome>
checks: <command> -> <OK / FAIL lines>
questions: <raised, to issue ISS-n>
cost: <tokens written so far> · <cache read> · <question rounds>
## Result
done criteria: <each, held or not>
budget: <used / budget per measure>
what went wrong or was not needed: <for the next revision of the spec and skill>
```
