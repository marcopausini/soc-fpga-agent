# Activities 4 and 5: statement decomposition and requirement assessment

Spec: `process.md` §5a (purpose, scope, output, rules 1–5, done). This file is the procedure. One functional area per run, named by the architect; starts after the import gate. Main session: Opus, effort high; the independent reading: subagent `aeo-judgement`.

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Tokens written (output + cache written) | 0.7 M for an area of about 10 rows (RUN-006: 0.67 M for 8 rows, reading included) | Stop and report |
| Questions rounds with the project authority | 3 | Remaining doubts go to the issues list |

## Steps

Checkpoint after each step: run every check of the project (SKILL.md rule 5), write the log entry, commit. Commands run from `scripts/syr/`. `<run>` is the run folder in the project workdesk; `<a>` the area.

1. **Prepare.** `syr config --check`; `uv run python -m syr.unit --project <p> --area <a> --out <run>/unit.md`. Log its counts. Read `unit.md`, the area's graph file and the spec; not the earlier graph.
2. **Singularity.** For each row, its requirement statements (rule 1), each a quote, and the passages of the cell that are not one, with the reason: `<run>/singularity.md`.
3. **Decomposition.** In the area's graph file, under each row with more than one statement: `subrequirements` (`id`, `when` where a condition applies, `text`; a shared `when` holds nested `subrequirements`) and `not_requirement` (`exact`, `why`). Verbatim only. Identifiers: `uv run python -m syr.unit --project <p> --new-ids <n> --seed <run>`.
4. **Assessment.** Candidate findings of the kinds of rule 3, each with its quotes and the question it raises: `<run>/findings.md`.
5. **Independent reading.** Start `aeo-judgement` with: read `<run>/unit.md` and spec §5a rules 1 and 3 only; write `<run>/reading.md` with the statements of each row and the findings; do not open `singularity.md`, `findings.md` or the graph files. List each difference from your draft in the log; never apply one.
6. **Gate.** One review page (a local HTML page, not committed): every split, every difference from the reading, every finding, each preset to your recommendation, with a choice and a comment field; it saves the answers as `<run>/gate-answers.md`. Apply them: fix the subrequirements; append the raised findings to `syr/issues.md` (owner: project authority); for each finding "the text adds a condition or value", one issue per row and the reworded subrequirements (`reworded_subrequirements`: `id`, `text` in EARS, `source` quotes, `issue`). Run every check again.
7. **Close.** Rebuild the views (`system-views`, layer 3), commit `[SYR] items <a>: <what>`; record in the log any change of the finding kinds.

## Run log

As `system-context.md`, in `runs/RUN-<nnn>-items-<a>/log.md` of the project workdesk; also the unit counts, the differences of step 5, and the gate answers with what was applied.

## Known effects

- Field names follow SysML: a compound requirement contains its `subrequirements` (SysML 1.6 containment, SysML v2 nested requirements); "parent" and "child" are kept for flow-down to a lower level (`SYA`).
- `syr.unit` names a passage by any `§<n>` it cites, also a section of another document ("OBG IP §11.1"); judge such a passage by its text.
- `graph.number` reports INFO where a part leaves out a section number or identifier of its sentence; not a failure.
