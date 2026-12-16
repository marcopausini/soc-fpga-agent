# Activity 1: system context definition

Spec: `process.md` §3 (purpose, output, rules 1–6, done criteria). This file is the procedure.

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Session tokens, all turns | 2 M (provisional: first run calibrates it) | Stop and report |
| Questions rounds with the project authority | 3 | Remaining questions go to the issues list; prepare the gate |
| Elements of the first level | 40 | Stop: the level is probably too deep; ask |

## Steps

Checkpoint after each step: run the step's sensors, write the log entry, commit.

1. **Prepare.** Confirm the project, its source files and their hashes (`syr config --check`). Ask the project authority for the system of interest and its boundary if no closed issue states them. If an earlier system context exists, do not open it (spec §2; skill rule 4); note its path and commit for step 6.
2. **Locate.** List the chapters and pages that state the system and its context: the source's table of contents, the guide's overview, block diagrams and interface lists (through `pdf-sources`). Write the list in the log; read only those.
3. **Context (black box).** Write the system of interest, the external systems and the interfaces that cross the boundary, each with its quote. Generate the context view. Sensor: `syr check tree`.
4. **First level (white box).** Write the card's parts named by the guide's component and interface lists, and the interfaces between them a source names; developed elements only where a source names them, `origin: developed`. Exclusions with a reason. Generate the first-level view. Sensor: `syr check tree` (guide lists covered).
5. **Independent reading.** Give a subagent (`aeo-judgement`) the source list of step 2 and the system of interest only, not your draft. It returns the external systems and boundary interfaces it finds, with quotes. Compare: each difference becomes a question or a fix, decided by you and shown at the gate.
6. **Earlier product.** Now compare with the earlier system context, if any: items added, missing, changed. Each difference is shown at the gate with your reason.
7. **Gate.** Show the project authority, in this order: the context view; the first-level view; the exclusions; the differences of steps 5 and 6; the open questions, each with options and a recommendation. Record the answers verbatim in the log, apply them, run the checks again.

## Run log

`runs/RUN-<nnn>-system-context/log.md` in the project workdesk:

```
# System context definition, <project>, <date>
spec: soc-fpga-engineering <commit> · skill: soc-fpga-agent <commit> · model: <id>
## Step <n>: <name>
read: <file §section / p.page, ...>
wrote: <files, item counts by kind>
checks: <command> → <OK / FAIL lines>
questions: <raised, to issue ISS-n>
cost: <tokens so far> · <questions rounds so far>
## Result
done criteria: <each, held or not>
budget: <used / budget per measure>
what went wrong or was not needed: <for the next revision of the spec and skill>
```

## Not yet built

The spec §6 checks "no element below the first level" and "no interface inside an element" are not in `syr check tree` yet. Until they are, check both by reading the file at step 4, and say so in the log.
