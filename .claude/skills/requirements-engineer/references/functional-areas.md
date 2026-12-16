# Activity 2: functional-area grouping

Spec: `process.md` §4 (purpose, output, rules 1–5, done criteria). This file is the procedure. Starts only after the system context gate.

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Tokens written (output + cache written) | 0.4 M (provisional) | Stop and report |
| Questions rounds with the project authority | 3 | Remaining questions go to the issues list; prepare the gate |
| Areas | 12 | Stop: the areas are probably too fine; ask |

## Steps

Checkpoint after each step: run the step's sensors, write the log entry, commit.

1. **Prepare.** `syr config --check`. Point `areas:` of `syr/config.yaml` at `syr/areas-draft/areas.yaml` on the branch. Read the approved system context (`syr/context/product-tree.yaml` and its views). Do not open `syr/areas/` (rule 4 of the skill).
2. **Outline.** By script, from the passage index `syr/stated/passages.yaml`: every section with its heading and its first paragraph; the codes of the requirement tables (for SFU, `SFU-<CODE>-nn`) with their count. Write the outline in the run folder; read it, not the full source.
3. **Areas.** From the system context and the outline: 7 to 9 subjects of the system, each with a one-sentence subject and its basis (identifiers of external systems, interfaces, elements). Check each name against rule 1. Sensor: `syr check areas` (`areas.basis`, `areas.name`).
4. **Section map.** Map every section of the outline to one area by its main subject, other areas touched in the note; general matter to `none` with a note. Read a section's full text only where its heading and opening do not decide it, and log which. Sensor: `syr check areas` (all four checks).
5. **Independent reading.** Give a subagent (`aeo-judgement`) the outline and the system context only, not your draft: it proposes the areas and maps the sections. Compare: areas it splits or merges differently, sections mapped elsewhere. Each difference becomes a fix or a question, decided by you and shown at the gate.
6. **Earlier product.** Now compare with `syr/areas/` at `main`, if any: areas added, missing, renamed; sections mapped elsewhere. Each difference is shown at the gate with your reason.
7. **Gate.** Show the project authority, in this order: the area list (name, subject, basis, sections count); the sections mapped to `none`; the sections whose note names other areas; the differences of steps 5 and 6; the open questions, each with options and a recommendation. Record the answers verbatim in the log, apply them, run the checks again. After approval and on the project authority's answer, the draft replaces `syr/areas/` and the config points back to it.

## Run log

As `system-context.md`, in `runs/RUN-<nnn>-functional-areas/log.md` of the project workdesk; also log, per step, the sections read in full.

## Known effects

The graph files cite areas by identifier: replacing the area file makes `syr check graph` fail on the old identifiers until the import of activity 3 rewrites the graph (for SFU, issue ISS-327). This is expected; record it, do not fix the graph here.
- `syr/config.yaml`, read at step 1, names the earlier area files under `graph.areas`: their keys show the earlier area identifiers, so the draft is not fully blind; say so in the log (run syr-areas-1).
- Write the notes of the section map quoted: YAML flow style splits an unquoted note at its commas (run syr-areas-1).
- A lettered section (for SFU `15.2b`) is filed by the passage index under its parent; map it with its parent and say so in the note.
