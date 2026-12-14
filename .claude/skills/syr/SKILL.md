---
name: syr
description: Run SYR, the system requirements analysis of the SoC-FPGA methodology, on a project with the `syr` driver - the runbook of a project run (iteration 0 and its functional-area gate for a new project, import, split, reconcile in batches of named sections, items and proposals gates and their answers files, merges, resume of a stopped run, expected cost from the dry run) and an evaluation run under `--out`. Use when asked to run, continue or resume SYR or `syr` on a project, to start an evaluation run of the driver, to present a gate and apply its answers, to request the proposals of a unit, or to estimate the cost of a run. Not for writing, repairing or reviewing the driver, its specification or the SYR method (Agent or Method Engineering), and not for reading PDF sources (pdf-sources).
---

# SYR with the `syr` driver

The driver issues every call of the method, runs the checks between them and writes every work product; the session starts it, reads its summaries or stop report, and prepares the gates for the project authority. Specification: `../soc-fpga-engineering/agent/syr/specification.md` (rules `SYRA.R…`); the method: `../soc-fpga-engineering/system-requirements-analysis/process.md`.

`<syr>` below is `uv run --project <soc-fpga-agent>/tools/syr syr`, `<soc-fpga-agent>` the path of this repository. The first `--project` is uv's; the driver's own `--project <project repo>` (default: the current folder) and `--out <folder>` are options of each subcommand and come after it, for example:

    uv run --project <soc-fpga-agent>/tools/syr syr split --all --project <project repo>

`<calls>` is the call-records folder that `calls` of `<project repo>/syr/config.yaml` names. Exit status: 0 done, 1 error or refused, 2 check failures, 3 stopped at a bound, 4 stopped on a failed or cut call.

## The session's part, in every run

- Run `<syr> config --check` before a run (SYRA.R163). Exit 1 names each failing field.
- Run every command one at a time; start the next only after the running one has exited: every command but `config --check` takes the driver's lock and refuses a second process (SYRA.R214).
- Start `import`, `split`, `reconcile`, `propose` and `areas` with the shell tool's background option, wait for its completion notice, take its exit status, then read the summary. Do not tail or read the call records (SYRA.R163).
- A command over several sets or units writes one run folder per set or unit under `<calls>`; read the `summary.md` of each. The last one opened holds the information lines and the dry-run totals. After a stop, read `stop.md` of the folder that the command's error output names.
- The calls are the driver's: issue no call of the method yourself, and write no file the driver writes (passage index, graph files, issues list, `rulings.yaml`, `reserved.yaml`, `views.md`, review pages and their questions). Of the project's files, the session writes the answers files only (SYRA.R56, SYRA.R55).
- When a run stops or fails, first record each contributing layer (method, harness, model, input, evaluation), or that the cause is not established, in the activity's record: `../<project>-workdesk/<activity>/` in a project run, the record of the work item in an evaluation run (SYRA.R182). In a project run the session does not repair the driver: it records the layers and reports; a repair is Agent Engineering's, in its own work item. A configuration change, a raised bound among them, is the architect's decision and is committed before the resume. In an evaluation run, a raised bound is the work item's, under the warning of evaluation SYRE.R13.

Run folders, one per unit of work, under `<calls>`: `import/`, `split/<k>/`, `reconcile/<section>/`, `propose/<section>/`, `review/<gate>/`, `answers/<gate>/`, `areas/<k>/`, `answers/functional-area-gate/<k>/`, `areas-compare/`. Each holds `run.json`, `summary.md`, the call records and, after a stop, `stop.md`.

## Iteration 0: functional areas of a new project

For a new project only: no file exists at the `areas` path of the configuration, which every command but `areas`, `answers functional-area-gate` and `config --check` refuses (SYRA.R102); iteration 0 comes before the import. `<k>` is the build, a whole number from 1; one build in a project run.

1. Expected cost: `<syr> areas --build <k> --dry-run`, read as item 3 of "Before the first run, once" below.
2. `<syr> areas --build <k>`, in the background. It writes the proposal, its issues, its questions and its gate page `gate.md` to `syr/areas/compare/<k>/`, and nothing else in the project (SYRA.R151). A check still failing after its one corrective call becomes an issue row of that folder's `issues.md` and a question of the gate (SYRA.R186). A stop is resumed as in "A stopped run"; its stages for `--from` are `sections`, `facts`, `areas`, `doubts`, `gate`, `summary`.
3. The functional-area gate, as step 3 of "The run of the whole source, batch by batch" below: the page is `syr/areas/compare/<k>/gate.md`, the answers file `syr/answers/functional-area-gate.md`, the same token form, applied with `<syr> answers functional-area-gate --build <k>` (SYRA.R187). `Q0y` writes the approved functional-area file at the `areas` path, appends the build's issue rows to the issues list and its rulings to `rulings.yaml` (SYRA.R220). It refuses with exit 1 and writes none of them when a file already exists there or a check on the answered proposal fails without an open issue holding it; `stop.md` names each failure (SYRA.R175): take each one back to the authority as a question. Without `Q0y`, the answers `issue` and the questions left unanswered become rows of the build's `issues.md`, and the rulings stay in the run folder; the next answers file of the same build starts again from the proposal and keeps those rulings.

In an evaluation run, several builds go to `syr/areas/compare/<k>/` under `--out`, and `<syr> areas-compare --reference <functional-area file>` prints the measures of evaluation §5 for every build with their spread, and writes them to the run folder `areas-compare/`; it writes no file of the project (SYRA.R161), and is refused while no file exists at the `areas` path (SYRA.R102).

## Runbook of a project run

A project run is started by the project authority, in the project repository on the branch that `git.branch` names, without `--out`. The driver commits each driver event (the import, a split set, a unit, an answers file applied, a page written again) with a trailer, and never creates, switches, merges or pushes a branch (SYRA.R213, SYRA.R166). It stops with exit 1 on another branch, or when a path it writes, or an answers file other than the one it applies, has uncommitted changes (SYRA.R188).

### Before the first run, once

1. The call records: create the folder that `calls` names in the workdesk of the project (`../<project>-workdesk/`), outside the project repository; `config --check` fails on a missing folder, and the driver refuses one inside the project repository (SYRA.R100). One run folder per unit of work (the import, a split set, a unit, a build of iteration 0, the answers of a gate: the term "Run folder" of the specification) goes under it (§2.2); the run folders are committed to the workdesk at each merge of the run branch (below).
2. The import, with the seeding of `reserved.yaml` from the project's Git history, which runs this once: `<syr> import --reserve-history --project <project repo>` (SYRA.R206). It makes no call.
3. The expected cost, from the dry run of the whole source (EPC.R5), before any split: `<syr> split --all --dry-run` and `<syr> reconcile --all --dry-run`, with provisional values of `split.rows` and `bounds` so that the configuration validates (`split.rows` as the specification's `split` field and SYRA-39 state). Each issues no call and writes, per call, the request and `dry-run/sizes.json` in its run folder. Read the dry-run line in the summary of each command: requests in characters, the system prompt of each call counted once per call, output in tokens. Convert the characters to tokens at a stated ratio and give the total in tokens; state as estimates the ratio, the trees sized by `dry_run.tree_factor` (a reconcile request before the split holds the row cells in place of their trees) and the outputs at `dry_run.output` of their call kind (SYRA.R195). The dry run leaves out corrective calls, which follow only a failed check: give their share apart, as an estimate (in the evaluation runs of WI-031 they were about 30 % of a run's tokens). Propose the values of SYRA-39 from it: each call bound 2 × the largest size of its call kind, measured or from the dry run: the largest request, which the dry-run line of split and reconcile gives, converted to tokens, plus the output estimate per call of its kind; for a kind that no dry-run line sizes (`corrective`, `areas-corrective`), a measured size, or no call bound, the call then capped by its run bound only (§2.3); each run bound the total × 1.5. The architect sets the final `split.rows` and `bounds` before the first call.

### Files the run writes, replaces and removes

- Writes, under `syr/`: `stated/passages.yaml`, `stated/reserved.yaml`, the graph files that `graph` names in `syr/graph/` (one per functional area and `none`, the parameters, the issue items), the file new issues go to, `rulings.yaml`, `views.md`, `review/<gate>.md` and `review/<gate>.yaml`.
- Replaces: at the end of the import, the files of `earlier.replace` are removed and their identifiers kept in `reserved.yaml` (SYRA.R170); the answered findings of `earlier.findings` become issue items and issue rows (SYRA.R219), the rulings of `earlier.rulings` are appended to `rulings.yaml` (SYRA.R172). With the last unit of a chapter, the earlier graph file of that chapter in `earlier.graphs` is removed, its identifiers kept in `reserved.yaml` (SYRA.R173).
- Iteration 0 writes its build files to `syr/areas/compare/<k>/` and, on `Q0y` only, the approved functional-area file (SYRA.R220).
- Leaves unchanged every other file: the sources, the approved product-tree file, the approved functional-area file, which `Q0y` writes only where none exists, the files of other processes in `syr/graph/` (SYRA.R174, SYRA.R97).

### The run of the whole source, batch by batch

1. Split. Named rows first, to try them: `<syr> split --rows <sid>…`; then the rest: `<syr> split --all`, in sets of `split.rows` rows without a tree, in source order (SYRA.R117).
2. Reconcile in batches of named sections, in source order: `<syr> reconcile <section> <section>…`. The project authority names the sections of each batch; propose the next sections in source order from the section map of the functional-area file (`areas` of the configuration). Sections that hold only table rows are skipped and listed in the summary (SYRA.R124). Use `reconcile --all` only with `--dry-run`. The calls run one at a time, each built from the files as they are then (SYRA.R215). Each unit writes the review page of its items gate, `syr/review/items-<section>.md`.
3. Review session of the batch: answer every gate of the batch before the next batch starts; the review is divided into sessions by batch. For each gate, one answers file at a time:
   1. Give the project authority the path of `syr/review/<gate>.md` to open in the Markdown preview; do not restate the questions in your own words. Ask for the review time (SYRA.R55).
   2. Ask the authority to answer in the token form, and write the answers to `syr/answers/<gate>.md`. The file holds only these lines; any other line refuses the whole file:
      - token lines, `Q<k><option>`, one or more per line, separated by spaces or commas (`Q1a Q2c`);
      - a ruling on one line, `Q<k>: <text>`, in the authority's words, verbatim;
      - `time: <whole minutes>`;
      - when the page holds the sampled section (item 6), `misses: <n>` followed by one line `- <text>` per miss named;
      - blank lines, `#` headings and HTML comments.

      Never convert a prose answer into tokens without the authority confirming the tokens. `Q0y` approves the gate's set, applied after every other answer; `Q0n` approves none, and without `Q0y` every item stays `draft`. Before running `syr answers`, confirm with the authority that `Q0` is answered, or left unanswered on purpose (SYRA.R208).
   3. Run `<syr> answers <gate>`. Exit 1 refuses the whole file and writes nothing; its message names each line. Take each refused answer back to the authority as a question, and correct that file before any other command (SYRA.R180, SYRA.R188).
   4. When the file leaves a question unanswered, run `<syr> review <gate>`: the page is written again with the questions still unanswered, each keeping its number, which the next gates of the same kind carry too, each with its first gate (SYRA.R209, SYRA.R210). A question left unanswered applies nothing; silence is not approval. Return to sub-step 1. For the next answers file of the same gate, replace the content of `syr/answers/<gate>.md` with the new answers only; the applied file stays in the commit of its event (SYRA.R213).
   5. When the summary lists rows under `Split again`, run `<syr> split --rows <sid>…`, then `<syr> review <gate>`, which asks the new split; return to sub-step 1.
   6. The gate is done when every question is answered or left unanswered on purpose, and the summary lists no `Split again` row.
4. After each review session, the project authority merges the run branch into `main` by fast-forward or merge commit, never by squash; the run branch continues. Commit the run folders of `<calls>` to the workdesk. Then run `<syr> check graph --project <tree>` on a working tree of `main` (a checkout or a separate worktree), and return to the run branch: an identifier or an issue number held twice fails there (SYRA-23). Exit 2: give the `FAIL` lines to the project authority, edit nothing, and record it as a stop (SYRA.R182).
5. Proposals of a unit, on the project authority's request only (standing for the request of `SYA`, M19): `<syr> propose <section>`, then its gate `proposals-<section>` as in step 3.

### A stopped run

- Read `stop.md`: why, the evidence, the tokens against the bounds, and the command that resumes. Record the contributing layers first (above).
- Resume with the same command: the driver resumes from the first stage not finished or whose inputs changed, and issues no call again whose request is unchanged and whose reply is recorded (SYRA.R29). `--from <stage>` discards that stage and those after it.
- Exit 3, a bound: the run goes on only with the bound raised in `bounds`, the architect's decision, committed before the resume.
- Exit 4, a call failed twice or a cut reply (a cut reply is not issued again, SYRA.R190): record the layers and report to the architect with `stop.md`. The run goes on only on the architect's decision on the remedy, such as a smaller `split.rows`, then resumes as `stop.md` states, or with `--from <stage>` where the decision changes a stage's inputs.
- Exit 1, by its cause:
  - a refused answers file: sub-step 3.3;
  - a configuration field: report to the architect, who decides and commits the change;
  - a file the driver writes, the branch, or uncommitted changes: report to the project authority and edit nothing;
  - the lock: wait for the running process to exit; when no process of the lock still runs (the session ended, the process was killed), rerun the same command: the driver takes over a lock whose process has ended (SYRA.R214). A lock of another host is not taken over: report it to the project authority.
- `summary.md` lists the runs of `<calls>` whose events have no commit (SYRA.R168): report each to the project authority; an event stopped before its commit wrote nothing and is resumed with its command.

## Evaluation run

The Agent Engineer verifies in evaluation mode only: `--out <folder>` on every command, the folder empty at the start and outside every repository; the driver copies each file of the project before writing it there, reads the project where the folder holds no file, and commits nothing (SYRA.R218). Put in the folder `syr/config.yaml`, a copy of the project's with `calls` set to an existing folder outside every repository, so that the call records and the lock stay out of the project's workdesk; the driver reads the configuration from that file. The call records and the other raw data are kept as evaluation SYRE.R24 states. The gates are answered by a stand-in for the project authority, in `<out>/syr/answers/<gate>.md`; each later answers file of a gate replaces the earlier one there, which the run's record keeps.
