# Activity 3: import

Spec: `process.md` §5 (purpose, output, rules 1–5, done criteria). This file is the procedure. Starts only after the functional-area gate.

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Tokens written (output + cache written) | 0.3 M (provisional) | Stop and report |
| Questions rounds with the project authority | 2 | Remaining placements go to the issues list; prepare the gate |

The import itself is a script: the tokens go to the placement proposals and the gate.

## Steps

Checkpoint after each step: run the step's sensors, write the log entry, commit. Commands run from `scripts/syr/`.

1. **Prepare.** On a branch `syr-import-<n>` of the project:
   - `uv run python -m syr.placement adopt-ids --project <p> --out <p>/syr/stated/earlier-ids.yaml` (identifiers only, rule 4);
   - remove the earlier graph files of `syr/graph/` (`git rm`); they stay in Git history and are not read again;
   - in `syr/config.yaml`: `graph.areas` names one file `syr/graph/<id>.yaml` per area of `syr/areas/areas.yaml` and `none`; `adopt.graph: syr/stated/earlier-ids.yaml`; remove the `earlier` block (findings, rulings, graphs, files to replace); `git.branch` is this branch; `calls` a new run folder in the project workdesk;
   - `syr config --check`.
2. **Dry run.** `uv run syr import --dry-run --project <p>`. Compare the counts with the source: rows of the requirement tables (live and withdrawn), parameters, passages. A difference stops the activity: report it.
3. **Import.** `uv run syr import --project <p>`. Sensors: the import's own checks (`graph.schema`, `graph.quote`, `graph.import`, `graph.id`), then `uv run syr check graph --project <p>`. Log the counts, the identifiers adopted, the issue items added.
4. **Placement list.** `uv run python -m syr.placement list --project <p>`: every row, the area of its file, its cited sections with their areas, `provisional` where they lie in more than one area or none (rule 3). Write the table in the run folder.
5. **Placement proposals.** For each provisional row, read its cells and the headings and opening of its cited sections (`syr/stated/passages.yaml`), and propose one area with a one-line reason: the subject the row constrains, by the area subjects of `syr/areas/areas.yaml`. Do not read the earlier graph's placements. A row no area fits stays in `none`, with an issue.
6. **Gate.** Show the project authority: the counts of step 2; the rows placed by the script without doubt (area, count); then the provisional rows grouped by proposed area, each with its row code, a short form of its text, its cited sections and the reason, as one question per group with the recommendation and the exceptions to choose. Record the answers verbatim in the Answer column of the log's proposal table, apply them with `python -m syr.placement move --sid <code> --area <id>`, then `python -m syr.placement list --project <p> --decided <log.md>` must report 0 open; run every check of the project again (SKILL.md rule 5).
7. **Close.** After approval, commit; on the project authority's answer the branch is merged. Build the views (`system-views`) when the requirements layer exists.

## Run log

As `system-context.md`, in `runs/RUN-<nnn>-import/log.md` of the project workdesk; also the counts of step 2, the placement table of step 4 and each proposal of step 5 with its answer.

## Known effects

- The graph files of the earlier method are removed; anything that cites their identifiers outside `SYR` keeps working only for the identifiers adopted (rows and parameters).
- `syr import` reports every row that cites more than one section as provisional, whatever the areas; `placement list` marks only rows whose sections lie in several areas or in none. The second is the list for the gate.
