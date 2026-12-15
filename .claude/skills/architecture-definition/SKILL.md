---
name: architecture-definition
description: Run architecture definition (SYA, PLR, PLA, SWR, SWA) of the SoC-FPGA methodology on one thread of a project with the `archdef` driver - the runbook of a project run (configuration check, input adapter, placement and the sample reading, the system, PL and PS levels, gates G1 and G2 and their answers files, merges of the run branch, resume of a stopped level, cost from the dry run, the comparison) and of an evaluation run under `--out` with a stand-in. Use when asked to run, continue or resume architecture definition or `archdef` on a project, to present a gate and apply its answers, to read the sample of placement, or to estimate the cost of a level. Not for writing, repairing or reviewing the driver, its specification or the architecture-definition method (Agent or Method Engineering), and not for SYR (syr).
---

# Architecture definition with the `archdef` driver

The driver issues every call of the method, runs the checks between them and writes every work product; the session starts it, reads its summaries or stop report, and prepares the gates for the project authority. Specification: `../soc-fpga-engineering/agent/architecture-definition/specification.md` (rules `ADA.R…`); the method: `../soc-fpga-engineering/architecture-definition/process.md`.

`<archdef>` below is `uv run --project <soc-fpga-agent>/tools/architecture-definition archdef`, `<soc-fpga-agent>` the path of the working tree that the work item names (never a tree other sessions load; record its path with each run). The first `--project` is uv's; the driver's own `--project <project repo>` and `--out <folder>` come after the subcommand. `<calls>` is the call-records folder that `calls` of `<project>/architecture/config.yaml` names, outside the project repository. Exit status: 0 done (read the warnings), 1 refused before any call or write (the message names the rule), 2 check failure (`check`), 4 a call failed twice or could not be split (`stop.md` in the run folder).

## The session's part, in every run

- Run `<archdef> config --check` before a run. Exit 1 names each failing field.
- Run one command at a time. Start each in the shell tool's background option, wait for its completion notice, take the exit status, read only its `summary:` file or, after a stop, `stop.md`. Do not tail or read call records.
- Issue no call of the method. Write no file the driver writes (graph files, ledgers, views, `spec.yaml`, listings, doubts files, answers templates, `check/`, `rulings/`, `requests/`). The session writes only: the answers files, the lead's doubts file `gate/<gate>-lead.yaml`, `placement/sample-reading.md`, the judgements in `compare/`, and the configuration, outside the window of an intervention. Intervention: any write to a driver file, the driver, its prompts or the configuration between `inputs` and the files of the next gate; the sample reading is the one named session step (ADA.R88).
- In a project run, commit each file the session writes before the next command (the driver refuses uncommitted changes in a path it writes, exit 1). The driver commits its own events, one commit each with a trailer, and creates, switches, merges, pushes or tags no branch.
- A warning of a run bound or of the total bound in a summary: report it to the architect with the cost so far, go on, list it at the next stop of the work item (ADA.R123).
- Check the model alone with `<archdef> check --project <project>`; `generate` and `compare` (below) are run by the commands of the runbook and alone only to repeat them.

## Runbook of a project run

Started on the project authority's direction, in the project working tree, on the branch of `git.branch`, without `--out`. The `method` revision in the configuration must be approved: a draft refuses the run (exit 1).

### Before the first command

1. The call-records folder `<calls>` exists in the project's workdesk (`../<project>-workdesk/`), outside the project repository; `config --check` fails otherwise.
2. Expected cost, from the dry runs (`--dry-run` issues no call; it writes each request, its size and the expected tokens of the level, outputs marked as estimates). Run `place --dry-run` and `run system --dry-run`; `run pl --dry-run` and `run ps --dry-run` once the system level is applied. Give the totals in tokens with their basis: the sizes of the dry run, the output estimates, and the corrective calls apart (they follow only a failed check; not in the dry run). Compare with the run bounds of the configuration, which evaluation §7 sets from the trial's logged cost times 1.5: placement 0.5 M (estimate), system level 2.0 M, G1 answers 1.0 M, PL 5.5 M, PS 2.0 M, each consolidation 0.5 M (estimate), G2 answers 1.0 M (estimate); L3 about 13 M in all. A bound is a warning, not a stop.

### The commands, in order

1. `<archdef> config --check --project <project>`.
2. `<archdef> inputs`. Exit 1 lists the items of the thread not approved at their items gate of `SYR`: report them to the project authority; run nothing further.
3. `<archdef> place`, then the sample reading (ADA.R89): read `architecture/<thread>/placement/sample.yaml` (30 placed pieces, each with its anchor) against the anchors; write in `placement/sample-reading.md` each piece in the wrong kind or container; commit it. More than 6: stop and report to the architect before the system level.
4. `<archdef> run system`. It runs every stage to `generate`; no session step between stages. Requests of proposals left open by the lookup stay issues and the items that wait on them stay held; the level is not run again from `proposals` (ADA.R45, ADA.R92).
5. `<archdef> gate G1`: the doubts file, the answers template `answers/g1.md`, the sampled sections, the explorer's page `architecture/<thread>/gate/g1.html`. Read the summary: the doubts in full form, the consent list, the major doubts, the words to read and any `WARNING load bound` line (report it). It makes one doubt per section for each request left open (ADA.R122).
6. Answers of G1 (below), then `<archdef> answers G1`.
7. The project authority merges the run branch into `main` by fast-forward or merge commit, never by squash; the run branch continues (ADA.R98).
8. `<archdef> run pl` and `<archdef> run ps`: together (start both in the background) or in either order; the driver holds a lock while one writes the files both write. Each refuses (exit 1) while the answers of G1 are not applied or the snapshot of G1 changed.
9. `<archdef> gate G2`; answers of G2 (below); `<archdef> answers G2`; merge as in step 7.
10. `<archdef> compare --project <project>`; the session writes its judgements in `compare/`, commits them.

Requests of proposals: in a project run the session does not hand them to the `syr` agent. Do not fill `answers/g1-proposals.md` and do not run `<archdef> answers G1-proposals`; the driver's template of that file stays unanswered. The round trip with the `syr` agent is verified in a later work item.

### The answers of a gate

1. Give the project authority the path of the explorer's page to open in the browser, and the doubts file path; do not restate the doubts in your own words. Ask for the review time.
2. The answers file `architecture/<thread>/answers/<gate>.md` is the table the gate wrote, rows `| Row | Answer |`: one row per doubt number, `consent` (the consent list as a set, or the doubts taken out of it), `approval` (the approval of the gate's items as a set), `review time`. Write the answers in the authority's words, verbatim, with no pre-filled answer. Forms: an option's key; `keep …`; `status <draft|rejected|superseded>`; `ruling: …` (or an answer naming an item of a lower level); `ask <party>: …`; any other text is new wording, which the driver turns into an amendment call. Never convert a prose answer into an option's key without the authority confirming it.
3. Commit the file; run `<archdef> answers <gate>`. Exit 1 "the answers file is refused, nothing applied (ADA.R91)" names each doubt without an answer: take each back to the authority as a question, correct the file, commit, run again. The summary lists the approval, the items left `draft` with what holds each, the refusals of the guard (a change outside the doubt, ADA.R82; each is an issue) and the checks after the answers (`check/failures.yaml`); report them to the project authority.
4. A gate is done when `answers` exits 0. The template is not written again over a file that holds answers.

### A stopped run

- Read `stop.md` of the run folder `<calls>/<thread>-<command>-<n>/`: why, the evidence, the tokens against the bounds, the command that resumes.
- Resume: run the same command again. The driver reuses the last run folder of that command that is not complete, takes the finished stages as done where the files equal the recorded outputs, and issues no call again whose reply is recorded. `--from <stage>` discards that stage and those after it; `--fresh` starts a new run folder.
- Exit 4, a call failed twice or could not be split: record the contributing layers (below), report to the architect with `stop.md`.
- Exit 1 by its cause: a configuration field, a draft `method`, a run branch other than `git.branch`, uncommitted changes in a path the command writes: report to the project authority or architect and change nothing but a file the session writes; the lock held by the other level: wait for it to exit, then run again.
- Record, in the activity's record in `../<project>-workdesk/<activity>/`, each contributing layer (method, harness, model, input, evaluation) or that the cause is not established, before any repair (ADA.R90).
- In a project run that verifies no level, the session repairs nothing and returns the failure to Agent Engineering (ADA.R125). A configuration change is the architect's decision, committed before the resume.

## Evaluation run (L2)

The Agent Engineer's verification: `--out <folder>` on every command, the folder empty at the start, outside every repository; nothing is committed; the `SYR` input read through the reader `pilot`; sources and the pinned existing design read from the project's `main`. Run the driver from the working tree of the work branch, record its path with each run.

1. In the order of the runbook to `gate G1`, each with `--out <folder>` (`place` with recorded replies on `--backend replay:<map>`, targeted calls on `cli`; the other commands `cli` by default). The sample reading is the same step.
2. A stand-in, a fresh session that did not run the chain, answers G1 from the explorer's page and the doubts file. Its answers file states "not an approval of the project authority"; each row is marked as the stand-in's with its basis; its `approval` row names the stand-in ("stand-in") (ADA.R85, ADA.R86). The session writes it verbatim in `<folder>/architecture/<thread>/answers/g1.md`, then runs `answers G1 --out <folder>`.
3. `run pl` and `run ps` together; `gate G2`; the stand-in answers G2 as in 2; `answers G2`; `compare`.
4. For ADE25: `run system` again in a second copy with another seed.
5. Count the interventions as the specification's term states (from `inputs` to the files of G1, the sample reading excepted, and from `answers G1` to the files of G2). A repair after a failed level is made only as ADA.R90 allows; where AEP.R11 does not allow it, stop for the architect (ADA.R124).
6. The raw data (call records, outputs, stand-ins' answers and notes) go to the branch `evaluation` of `soc-fpga-brain` at the end (SA.R13); the call records stay outside the work tree.
