---
name: syr
description: Drive the `SYR` method (system requirements analysis) on a project workspace through its driver script `syr` - check the configuration, start a chapter run or a border build in the background, read its summary or stop report, resume a stopped run, compare the border builds, present the review page of a chapter's items gate and apply the answers. Use when running `SYR` on a chapter or a border build of a project workspace, and when holding or applying the items gate of a chapter. Not for writing or repairing the driver, its prompts or its tests, and not for reading PDF sources (pdf-sources).
---

# SYR

The driver `syr` issues every model call of the method, runs the checks between them and writes every work product. The session starts the driver, reads what it reports, and holds the gates with the architect. Specification: `../soc-fpga-engineering/agent/syr/specification.md` (the session's part: §3.7, SYRA.R53 to SYRA.R56; commands: §3.1; files: §2.2).

## The session's part

- **Writes:** the answers file of a gate, and, after the record of "Run" step 5, a repair of `<ws>/syr/config.yaml` other than its `bounds`. Every other file the driver writes (the run folders, the graphs, `rulings.yaml`, the configured issues file, everything under `--out`) changes only through a command.
- **Calls:** every model call goes through the driver. The session does no call's work itself (triage, items, placement, a recommendation, the amendment of a ruling) and issues no `claude -p` call.
- **Reads:** of a run, only its `summary.md` and, when it stopped, its `stop.md`; on exit 1, the reason the command prints. After `border-compare`, `comparison.md`.
- **Repairs** of the driver, its prompts or its tests are an Agent Engineer change, outside this skill.

`<tool>` is `uv run --project <soc-fpga-agent>/tools/syr syr`: this first `--project` is uv's and names the driver's package. `<ws>` is the project workspace, given to the driver as `--project <ws>` on every command. With `--out <folder>`, the driver writes under that folder and only reads the project: its reports are there. Exit status: 0 done, 1 error or refusal, 2 check failures, 3 stopped at a bound, 4 stopped on a failed or cut call.

## Run a chapter or a border build

1. `<tool> config --check --project <ws>`. Go on at `OK config`; on exit 1, go to step 5.
2. Start the run in the background (the Bash tool with `run_in_background`) and wait for it to exit:
   - a chapter: `<tool> chapter <n> --project <ws>`;
   - a border build: `<tool> border --form <pdf or markdown> --build <k> --project <ws>`. After every build, `<tool> border-compare --project <ws>`, then read `syr/border/compare/comparison.md`: its recommendation goes to the architect.
3. Read the run's `summary.md`, and `stop.md` when the run stopped: in `syr/graph/<n>/` for a chapter, in `syr/border/compare/<form>-<k>/` for a border build. They hold the outcome per stage, the calls and tokens against the bounds, the check counts, the doubts and the path of the review page.
4. To redo a stage after a repair of the configuration: `<tool> chapter <n> --from <stage> --project <ws>`. To write the views and the review page again from the graph: `<tool> review <n> --project <ws>`. To run the checks of a work product alone: `<tool> check graph <n>`, `check tree <file>` or `check areas`, each with `--project <ws>`.
5. A run that stops (exit 3 or 4) or fails (exit 1): before any repair, record in the execution record of the current work item each contributing layer (method, harness, model, input, evaluation), or that the cause is not established. The evidence is `stop.md`, or on exit 1 the printed reason: exit 1 writes no stop report. A bound reached (exit 3) goes to the architect: raising a bound is the architect's decision. Then resume with the command `stop.md` gives; the driver resumes from the first stage not finished.

## Hold the items gate of a chapter

1. Present `syr/graph/<n>/review.md` to the architect as written, the whole page: items 1 to 7, the questions `Q<k>` with their options and the calls' recommendation (`Q0` approves the chapter's items as a set), and the field for the review time.
2. Ask for the answers in the form the driver reads, one per line: `Q<k><option>` for a choice, `Q<k>: <the architect's words>` for a ruling, and `time: <minutes>`, the review time in whole minutes.
3. Check the reply before writing it: a line for every question the architect answers, and a `time:` line. A reply in another form goes back to the architect with the form of step 2; the session never rewords it.
4. Write the architect's answers verbatim to `<ws>/syr/answers/items-gate-<n>.md`.
5. Run "Run" step 1, then start `<tool> answers items-gate-<n> --project <ws>` in the background. Read `syr/answers/items-gate-<n>-run/summary.md`, and `stop.md` when it stopped ("Run" step 5). Compare its list of applied and not applied answers with the questions answered, and report each answer not applied to the architect.
6. A refusal `answers refused, nothing written (SYRA.R71)`: put each reason printed back to the architect as a question, write the new answers verbatim, and run step 5 again. A refusal under SYRA.R76 means the file was applied in full already: report it and ask nothing.
