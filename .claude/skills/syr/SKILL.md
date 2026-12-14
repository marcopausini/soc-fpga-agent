---
name: syr
description: Run SYR, the system requirements analysis of the SoC-FPGA methodology, on a project with the `syr` driver - the runbook of a project run (import, split, reconcile in batches of named sections, the gates and their answers, the merges, the resume of a stopped run, the expected cost from the dry run) and an evaluation run under `--out`. Use when asked to run, continue or resume SYR or `syr` on a project, to present an items or proposals gate and apply its answers, to request the proposals of a unit, or to estimate the cost of a run. Not for writing or repairing the driver itself (Agent Engineering) and not for reading PDF sources (pdf-sources).
---

# SYR with the `syr` driver

The driver issues every call of the method, runs the checks between them and writes every work product; the session starts it, reads its summary or stop report, and prepares the gates for the project authority. Specification: `../soc-fpga-engineering/agent/syr/specification.md` (rules `SYRA.R…`); the method: `../soc-fpga-engineering/system-requirements-analysis/process.md`.

`<syr>` below is `uv run --project <soc-fpga-agent>/tools/syr syr`, `<soc-fpga-agent>` the path of this repository. Every command takes `--project <workspace>`, the project repository; `<calls>` is the call-records folder that `calls` of `<workspace>/syr/config.yaml` names. Exit status: 0 done, 1 error or refused, 2 check failures, 3 stopped at a bound, 4 stopped on a failed or cut call.

## The session's part, in every run

- Run `<syr> config --check` before a run (SYRA.R163). Exit 1 names each failing field.
- Start `syr import`, `syr split`, `syr reconcile`, `syr propose` and `syr areas` in the background, one at a time: the driver holds a lock and refuses a second process (SYRA.R214). Read only the run's `summary.md`, or its `stop.md` when it stops, in `<calls>/<run folder>/` (SYRA.R163).
- The calls are the driver's: issue no call of the method yourself, and write no file the driver writes (passage index, graph files, issues list, `rulings.yaml`, `reserved.yaml`, `views.md`, review pages and their questions). The session writes the answers files only (SYRA.R56, SYRA.R55).
- When a run stops or fails, first record in the activity's record each contributing layer (method, harness, model, input, evaluation), or that the cause is not established; only then repair the script or the configuration. A raised bound is, in a project run, the architect's decision; in an evaluation run, the work item's, under the warning of evaluation SYRE.R13 (SYRA.R182).

Run folders, one per unit of work, under `<calls>`: `import/`, `split/<k>/`, `reconcile/<section>/`, `propose/<section>/`, `review/<gate>/`, `answers/<gate>/`, `areas/<k>/`. Each holds `run.json`, `summary.md`, the call records and, after a stop, `stop.md`.

## Runbook of a project run

A project run is started by the project authority, in the project repository on the branch that `git.branch` names, without `--out`. The driver commits each driver event (the import, a split set, a unit, an answers file applied, a page written again) with a trailer, and never creates, switches, merges or pushes a branch (SYRA.R213, SYRA.R166). It stops with exit 1 on another branch, or when a path it writes, or an answers file other than the one it applies, has uncommitted changes (SYRA.R188).

### Before the first run, once

1. The call records: `calls` names a folder in the workdesk of the project (`../<project>-workdesk/`), outside the project repository, one run folder per run under it (§2.2; the driver refuses a `calls` folder inside the project repository, SYRA.R100). The run folders are committed to the workdesk at each merge of the run branch (below).
2. The import, with the seeding of `reserved.yaml` from the project's Git history, which runs this once: `<syr> import --reserve-history` (SYRA.R206). It makes no call.
3. The expected cost, from the dry run of the whole source (EPC.R5): `<syr> split --all --dry-run` and `<syr> reconcile --all --dry-run`, before any split. Each writes, per call, the request and `dry-run/sizes.json` in its run folder, and issues no call. Sum the sizes of every request and the output estimates, and state the basis with the total: which sizes are measured, and which are estimates that `sizes.json` marks as such (a reconcile request before the split holds the row cells in place of their trees, sized by `dry_run.tree_factor`; each output at `dry_run.output` of its call kind) (SYRA.R195). The architect sets `split.rows` and `bounds` from it (SYRA-39) before the first call.

### Files the run writes, replaces and removes

- Writes, under `syr/`: `stated/passages.yaml`, `stated/reserved.yaml`, the graph files that `graph` names in `syr/graph/` (one per functional area and `none`, the parameters, the issue items), the file new issues go to, `rulings.yaml`, `views.md`, `review/<gate>.md` and `review/<gate>.yaml`.
- Replaces: at the end of the import, the files of `earlier.replace` are removed and their identifiers kept in `reserved.yaml` (SYRA.R170); the answered findings of `earlier.findings` become issue items and issue rows (SYRA.R219), the rulings of `earlier.rulings` are appended to `rulings.yaml` (SYRA.R172). With the last unit of a chapter, the earlier graph file of that chapter in `earlier.graphs` is removed (SYRA.R173).
- Leaves unchanged every other file: the sources, the approved product-tree and functional-area files, the files of other processes in `syr/graph/` (SYRA.R174, SYRA.R97).

### The run of the whole source, batch by batch

1. Split. Named rows first, to try them: `<syr> split --rows <sid>…`; then the rest: `<syr> split --all`, in sets of `split.rows` rows without a tree, in source order (SYRA.R117).
2. Reconcile in batches of named sections, in source order: `<syr> reconcile <section> <section>…`. The calls run one at a time, each built from the files as they are then (SYRA.R215). Each unit writes the review page of its items gate, `syr/review/items-<section>.md`.
3. Review session of the batch: answer every gate of the batch before the next batch starts; the review is divided into sessions by batch. For each gate, one answers file at a time:
   1. Present `syr/review/<gate>.md` to the project authority and ask for the review time (SYRA.R55).
   2. Write the answers verbatim to `syr/answers/<gate>.md`: `Q<k><option>` tokens, one or more per line (`Q1a Q2c`), `Q<k>: <ruling>` in the authority's words, `time: <minutes>`, and at the gate of a chapter's last unit `misses: <n>` followed by one line `- <text>` per miss named at the sampled section.
   3. Run `<syr> answers <gate>`. Exit 1 refuses the whole file and writes nothing; its message names each line. Take each refused answer back to the authority as a question, and correct that file before any other command (SYRA.R180, SYRA.R188).
   4. When the file leaves a question unanswered, run `<syr> review <gate>`: the page is written again with the questions still unanswered, which the next gates of the same kind carry too, each with its first gate (SYRA.R209, SYRA.R210). A question left unanswered applies nothing; silence is not approval.
   5. When the summary lists rows split again (`resplit`), run `<syr> split --rows <sid>…`, then `<syr> review <gate>`, which asks the new split.
4. After each review session, the project authority merges the run branch into `main` by fast-forward or merge commit, never by squash; the run branch continues. Commit the run folders of `<calls>` to the workdesk. Then run `<syr> check graph` on the merge result: an identifier or an issue number held twice fails there (SYRA-23).
5. Proposals of a unit, on the project authority's request only (standing for the request of `SYA`, M19): `<syr> propose <section>`, then its gate `proposals-<section>` as in step 3.

### A stopped run

- Read `stop.md`: why, the evidence, the tokens against the bounds, and the command that resumes. Record the contributing layers first (above).
- Resume with the same command: the driver resumes from the first stage not finished or whose inputs changed, and issues no call again whose request is unchanged and whose reply is recorded (SYRA.R29). `--from <stage>` discards that stage and those after it.
- Exit 3, a bound: the run goes on only with the bound raised in `bounds`, the architect's decision. Exit 4, a failed or cut call: a cut reply is not issued again (SYRA.R190); report it with the stop report. Exit 1: correct the input the message names.
- `summary.md` lists the runs of `<calls>` whose events have no commit (SYRA.R168).

## Evaluation run

The Agent Engineer verifies in evaluation mode only: `--out <folder>` on every command, the folder a disposable copy outside every repository; the driver writes the project tree there, reads the project where the folder holds no file, and commits nothing (SYRA.R218). `calls` names a folder outside every repository; the call records and the other raw data are kept as evaluation SYRE.R24 states. The gates are answered by a stand-in for the project authority, in the copy only.
