# Activities 4 and 5: statement decomposition and requirement assessment

Spec: `process.md` §5a (purpose, scope, output, rules 1–7, done criteria). This file is the procedure. One functional area per run, named by the architect; starts only after the import gate. Main session: Opus, effort high; the independent reading: subagent `aeo-judgement` (Opus, effort high).

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Tokens written (output + cache written) | 0.5 M (provisional, for an area of about 10 rows) | Stop and report |
| Questions rounds with the project authority | 3 | Remaining doubts go to the issues list; prepare the gate |

## Steps

Checkpoint after each step: run every check of the project (SKILL.md rule 5), write the log entry, commit. Commands run from `scripts/syr/`. `<run>` is the run folder in the project workdesk; `<a>` the area.

1. **Prepare.** On a branch `syr-items-<a>-<n>` of the project: `syr config --check`; `uv run python -m syr.unit --project <p> --area <a> --out <run>/unit.md` (the analysis unit, by script). Log its counts. Read only `unit.md`, the area's graph file and the spec; not the earlier graph, not `<run>/golden-reference.md` (rule 5).
2. **Singularity.** For each row, list the requirement statements of its cell by criteria 1 and 2 (spec rule 1), each a quote, and the passages of the cell that are not one, each with the reason. One requirement statement: singular. Write the table in `<run>/singularity.md`: row, singular or not, statements, not a requirement statement.
3. **Decomposition.** For each row not singular, write its statement parts in the area's graph file, under the row: `tree` (list of parts: `id`, `when` where a condition applies, `text`; a condition shared by several parts is a part with `when` and `children`), and `no_obligation` (`exact`, `why`) for each passage that is not a requirement statement. Every `when` and `text` is copied from the cell, never reworded (rule 3). Identifiers: `uv run python -m syr.unit --project <p> --new-ids <n> --seed <run>`. Sensors: `syr check graph` (`graph.verbatim`, `graph.schema`, `graph.id`, `graph.cycle`).
4. **Assessment.** By criterion 4 for each row and criterion 3 for each requirement statement of the unit's passages (covered by row X, stated in the text only, or in conflict), write the candidate findings in `<run>/findings.md`: number, row or passage identifier, criterion, kind (not singular, ambiguous, TBD or TBR, text adds a condition or value, text only, conflict), the quotes, the question it raises. Nothing goes to the issues list yet (rule 4).
5. **Independent reading.** Start the subagent `aeo-judgement` with this brief: read `<run>/unit.md` and spec §5a rules 1 and 2 only; for each row, the singularity call and its requirement statements; the candidate findings by criteria 3 and 4; write `<run>/reading.md`; do not open `singularity.md`, `findings.md`, the graph files or `golden-reference.md`. Then list each difference from your draft in the log. Never apply one (rule 6).
6. **Comparison** (first area of an activity). Only now ask the project authority for `<run>/golden-reference.md`; when it is committed, write `<run>/comparison.md`: per row, the singularity call, the parts and the findings, run against golden reference, same or different; the counts (singularity calls agreed, parts matched, findings in both, run only, golden only).
7. **Gate.** Show the project authority, one question each with options and a recommendation: each decomposition the golden reference or the reading contradicts; each kind of candidate finding with its count and two examples, asking whether that kind counts; the findings of the accepted kinds one by one where they differ from the golden reference. Record the answers verbatim in the log. Apply them: fix the parts, append the accepted findings to `syr/issues.md` in its table form (owner: project authority), run every check again.
8. **Close.** After approval, commit `[SYR] items <a>: <what>`; on the project authority's answer the branch is merged. Record in the log which kinds of finding count for the next areas.

## Run log

As `system-context.md`, in `runs/RUN-<nnn>-items-<a>/log.md` of the project workdesk; also the unit counts of step 1, the singularity table, each difference of step 5, the counts of step 6, each gate question with its answer, and the kinds of finding accepted.

## Known effects

- The graph form keeps the field names of the earlier method: `tree` and `children` hold the statement parts, `no_obligation` the passages that are not requirement statements (`soc-fpga-terms`: decomposition, parts). A rename is a later change of the tool and its tests.
- `syr.unit` names a passage by any `§<n>` it cites, also a section of another document (for example "OBG IP §11.1"); judge such a passage by its text.
