---
name: syr
description: Drive the `SYR` method (system requirements analysis) on a project workspace through its driver script `syr` - check the configuration, start a chapter run or a border build in the background, read its summary or stop report, present the review page of a gate and apply the answers. Use when running `SYR` on a chapter or a border build of a project workspace, and when applying the answers of a gate. Not for writing or repairing the driver, its prompts or its tests, and not for reading PDF sources (pdf-sources).
---

# SYR

The driver `syr` issues every call of the method, runs the checks between them and writes every work product; the session starts it, reads what it reports and holds the gates with the architect. Specification: `../soc-fpga-engineering/agent/syr/specification.md` (the session's part: §3.7, SYRA.R53 to SYRA.R56; commands: §3.1; files: §2.2).

`<tool>` below is `uv run --project <soc-fpga-agent>/tools/syr syr`, with `<soc-fpga-agent>` the path of this repository, and `<ws>` the path of the project workspace. Every command takes `--project <ws>`; with `--out <folder>` the run writes under that folder and only reads the project. Exit status: 0 done, 1 error or refusal, 2 check failures, 3 stopped at a bound, 4 stopped on a failed or cut call.

## Run a chapter or a border build

1. `<tool> config --check --project <ws>`. Go on at `OK config`; on exit 1, treat it as a failure (step 4).
2. Start the run in the background (the Bash tool with `run_in_background`), and wait for it to exit:
   - a chapter: `<tool> chapter <n> --project <ws>`; `--dry-run` first, to see the first request and the input sizes of every call in `syr/graph/<n>/dry-run/` with no call issued;
   - a border build: `<tool> border --form <pdf or markdown> --build <k> --project <ws>`; after the builds, `<tool> border-compare --project <ws>`.
3. Read the run's `summary.md`, and `stop.md` when the run stopped: `syr/graph/<n>/` for a chapter, `syr/border/compare/<form>-<k>/` for a border build. These two files are the run's whole report to the session: its outcome per stage, the calls and tokens against the bounds, the check counts, the doubts and the path of the review page.
4. A run that stops or fails: before any repair of the script or the configuration, record in the activity's record each contributing layer (method, harness, model, input, evaluation), or that the cause is not established. A bound reached (exit 3) goes to the architect: raising a bound is the architect's decision. Then resume with the command `stop.md` gives; the driver resumes from the first stage not finished.

## Hold an items gate

1. Present `syr/graph/<n>/review.md` to the architect: the questions `Q<k>`, each with its options and the calls' recommendation; `Q0` approves the chapter's items as a set.
2. Ask for the answers in the form the driver reads, one per line: `Q<k><option>` for a choice, `Q<k>: <the architect's words>` for a ruling, and `time: <minutes>`, the review time, a whole number.
3. Write the architect's answers verbatim to `<ws>/syr/answers/items-gate-<n>.md`.
4. Start `<tool> answers items-gate-<n> --project <ws>` in the background; read `syr/answers/items-gate-<n>-run/summary.md`, and `stop.md` when it stopped (step 4 above).
5. An answers file the driver refuses (exit 1, nothing written): put each reason it prints back to the architect as a question, write the new answers verbatim, and run step 4 again.

## The session's own part

The session's writes are the answers file of a gate and, after the record of step 4, a repair of the configuration `<ws>/syr/config.yaml`. Every other file under `<ws>/syr/` is the driver's: it changes only through a command. Every call of the method goes through the driver; the session reads the requests and replies under `calls/` only to diagnose a stop. To regenerate the views and review page from a graph, `<tool> review <n> --project <ws>`; to run the checks of a work product alone, `<tool> check graph <n>`, `<tool> check tree <file>` or `<tool> check areas`, each with `--project <ws>`.
