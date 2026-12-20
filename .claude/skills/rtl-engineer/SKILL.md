---
name: rtl-engineer
description: RTL engineer role of the SoC-FPGA methodology - for one PL module, from its released module specification to RTL that meets its exit criteria, in six activities, one per run - PLM (pl-micro-architecture-design) 1 input readiness, 2 micro-architecture and its gate, 3 unit testbench; RTL (rtl-coding) 1 RTL coding loop, 2 implementation and formal, 3 negative control and completion report - every check decided by a script, against the project's reference model and the company design rules read from pinned checkouts. Use when asked to run, resume or check an activity of PLM or RTL on a module, a µarch gate, a unit testbench, the RTL of a module or its completion report. Not for the module specification itself (architect) or SYR (requirements-engineer).
hooks:
  PreToolUse:
    - matcher: "Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash"
      hooks:
        - type: command
          command: "sh -c 'd=$PWD; while [ \"$d\" != / ]; do g=\"$d/.rtl-engineer/guard\"; if [ -x \"$g\" ]; then exec \"$g\"; fi; d=$(dirname \"$d\"); done; exit 0'"
---

# RTL engineer

The specs `../soc-fpga-engineering/pl-micro-architecture-design/process.md` (`PLM`) and `../soc-fpga-engineering/rtl-coding/process.md` (`RTL`) say what each activity must achieve and when it is done; this skill says how. Where they differ, the spec wins: follow it, record the difference in the run log under "Skill gaps".

`<skill>` is this skill's folder; `<project>` the project repository; `<m>` the module. Scripts: `python3 <skill>/scripts/<script> <project> <m> <command>`; exit 0 pass, 2 fail, 1 broken tool or error, 3 stopped by a loop limit, 4 stopped on an open issue the activity may not start on (report and stop, not a broken tool); `--dry-run` prints the commands and runs no tool.

## Activities

One activity per run, in order; each starts only when the one before it met its exit criteria (its result file in `pl/<m>/checks/` says `pass`, or its gate is approved).

| Run | Activity | Spec | Procedure | Ends at |
|---|---|---|---|---|
| 1 | `PLM` 1 input readiness | PLM §4 | [plm-1-inputs.md](references/plm-1-inputs.md) | readiness report; issues |
| 2 | `PLM` 2 micro-architecture | PLM §5 | [plm-2-uarch.md](references/plm-2-uarch.md) | µarch gate (the project authority's) |
| 3 | `PLM` 3 unit testbench | PLM §6 | [plm-3-testbench.md](references/plm-3-testbench.md) | frozen testbench |
| 4 | `RTL` 1 RTL coding loop | RTL §4.1 | [rtl-1-coding.md](references/rtl-1-coding.md) | RTL passing §4.1 |
| 5 | `RTL` 2 implementation and formal | RTL §4.2 | [rtl-2-impl-formal.md](references/rtl-2-impl-formal.md) | parsed Vivado and JasperGold results passing §4.2 |
| 6 | `RTL` 3 negative control and completion report | RTL §4.3, §5 | [rtl-3-completion.md](references/rtl-3-completion.md) | completion report; release question |

## Layout in the project

Work products of `PLM` and `RTL` live in `<project>/pl/<m>/`, never in the module specification's folder (the architect's):

| Path | Holds | Written in |
|---|---|---|
| `pl/config.yaml` | Project configuration: issues list, company checkouts with revisions, tools, reference model, modules ([config.md](references/config.md)) | `PLM` 1, first module |
| `pl/<m>/controls.yaml` | Control rows read from the specification (`controls/1`) | `PLM` 1 |
| `pl/<m>/readiness.md` | Readiness report (generated) | `PLM` 1 |
| `pl/<m>/stub/<m>.sv` | Port-only stub (generated) | `PLM` 1, again after the gate |
| `pl/<m>/uarch/` | `uarch.yaml`, `UARCH.md`, `<m>_props.sv`, `gate.md` and the block diagram (generated) | `PLM` 2 |
| `pl/<m>/tb/` | Unit testbench | `PLM` 3 |
| `pl/<m>/freeze.yaml` | Freeze list | `PLM` 2 gate, `PLM` 3 |
| `pl/<m>/gen/` | Generated package `<m>_pkg.sv` | `PLM` 3 (`rtl.py gen`) |
| `pl/<m>/gen/regs/` | Register block from the company register generator (`modules.<m>.regs`), never edited | `RTL` 1 (`rtl.py gen`) |
| `pl/<m>/rtl/` | RTL, `waivers.yaml` (lint, methodology and CDC check waivers; no Tcl) | `RTL` 1 |
| `pl/<m>/held.yaml` | Check failures held by an open issue: `held: [{check, match, issue}]`; a held failure does not fail its check and is listed in the result | any activity, when it raises the issue |
| `pl/<m>/ruled.yaml` | Open µarch issues whose provisional answer the project authority ruled: `ruled: [{issue, basis}]`, the basis citing the ruling; `rtl.py` does not stop on them and names them in the result | the run that cites the ruling; each `RTL` run's Prepare carries in every ruling of an earlier gate answer of the module |
| `pl/<m>/checks/` | Result of every check (`<check>.json`), check log, tool logs | every activity |
| `pl/<m>/reports/` | Convention reading, completion report | `RTL` 3 |

Schemas: `<skill>/assets/schemas/`. Fixed Tcl: `<skill>/assets/tcl/` (no agent writes or edits Tcl, RTL §1).

## Every activity

1. **Prepare.** `git pull` the project. Read the spec section of the activity and its procedure. Check the input: the earlier activity's result file says `pass`, the gate is approved where there is one, the freeze list passes (`freeze.py <project> <m> check`; before `PLM` 3, which makes the first freeze, `check --allow-empty`). Otherwise stop and report. Mark the activity: `python3 <skill>/scripts/guard.py start <project> <m> <activity>` (`plm-1` … `rtl-3`; `plm-1` before `pl/config.yaml` exists); the guard keeps `PLM` 3 from every RTL file, searches over a folder holding them included, and the `RTL` activities from writing frozen files, the testbench or `checks/`. The guard is a hook: it runs when the skill is invoked through the Skill tool, or in every session started after `guard.py install <project>` (`PLM` 1 runs it). In `PLM` 3, probe it: a Read of `pl/<m>/rtl/` must be denied; if it is not, stop (broken tool).
2. **Work** as the procedure says. Every check is a script's exit status: the agent writes and fixes, never judges a check. A tool out of reach (missing, licence, crash) is a broken tool: record it, never count it as a pass (trial §6, RTL D-16).
3. **Ask nothing, guess nothing.** What the inputs leave open becomes an issue on the project's issues list, with kind and owner (`soc-fpga-terms`; the kinds and default owners of the project's `issues.owners`): `python3 <skill>/scripts/issue.py <project> <m> --id ISS-<n> --kind <kind> [--owner <role>] --raised-by "<run>, <activity>" --text "<question; proposed answer, marked provisional>"`; numbers from the run's range. Where `issues.owners` maps role to holder, the kind's default owner comes from `issues.kinds` of `pl/config.yaml`, or is given with `--owner`. After the freeze of `pl/config.yaml` (PLM 3) the range is given with `issue.py --range <a>-<b>`, never by editing the configuration. A check failure the run cannot fix and an issue holds goes in `pl/<m>/held.yaml` with the text it matches; never hold a failure without an open issue. A ruling of the project authority in the knowledge base (`knowledge-base` skill) or in the run's prompt counts as an answer: cite it.
4. **Budget.** Per activity: tokens counted with cache reads, subagents' included, turns, wall-clock (`run_record.py` `BUDGETS`, estimates). Check at each step: `python3 <skill>/scripts/run_record.py auto --activity <a> --budget`. At the budget, stop: report what is complete and what is left (stop report in the run log); the next run resumes from the log.
5. **Record.** Run log at each step (form below); at the end the run record: `python3 <skill>/scripts/run_record.py auto --activity <a> --project <project> --module <m> [--session <id>] [--approvals <n>] --out <run folder>/record.yaml` (D-13: tokens with cache reads, subagents' apart, wall-clock, human interventions, gate approvals apart, the figures of the checks).
6. **End.** Remove the marker (`guard.py stop <project>`). Commit the products on the project's run branch, the run log in the workdesk. Write the result: each exit criterion held or not, the issues raised, the next activity's start prompt.

Headless: the run never waits. A gate or a release question is written (gate page, decisions with options and a recommendation, the evidence) and the run ends there; the answer comes in a later run or session and is recorded verbatim in the log. In an unattended chain whose rules say so, the next run goes on as if the recommendation were taken: it marks every product that depends on it provisional, and a freeze made on it says so (`--by "provisional: <gate> recommendation of <run>, not approved"`).

Approved: only the project authority's explicit answer on an identified revision (or a reviewer within the scope the project's `AGENTS.md` states). A run approves nothing, never writes an approval, never releases.

## Run log

`runs/RUN-<nnn>-<activity>-<m>/log.md` in the project workdesk named in the project's `AGENTS.md`:

```
# <Activity>, <m>, <project>, <date>
spec: <commit> · skill: <commit> · company: <checkout>@<rev>, … · refmodel: <rev> · model: <id>
## Step <n>: <name>
read: … · wrote: <files> · checks: <command> -> <exit, verdict, failures> · issues: <ISS-n> · budget: <tokens> · <turns> · <minutes>
## Skill gaps
## Result
exit criteria: … · issues: … · budget used: … · next: <start prompt>
```

## Start prompt of an activity

Each works headless; the run reads everything else from the project:

```
Use the rtl-engineer skill: <PLM|RTL> activity <n>, <name>, module <m>. Project: <path>. Run folder:
<workdesk>/runs/RUN-<nnn>-<activity>-<m>/. Issue numbers ISS-<a> to ISS-<b>. <Rulings that apply, cited.>
```

## Scripts

| Script | Does |
|---|---|
| `plm.py … readiness` | `PLM` §4: specification, reference model (pinned, own tests), agreement, control rows; `readiness.md` |
| `plm.py … stub` | Port-only stub from `spec.yaml` (and the µarch's bundles and reset ports) |
| `plm.py … open-cases` | The combinations of reset, input gap, register write, frame end and saturation each control row still has to decide |
| `plm.py … doc` | Generated tables of `UARCH.md`, block diagram, gate page |
| `plm.py … uarch` | `PLM` §5.2: schema, arithmetic, trace, document, properties, budgets, open cases |
| `plm.py … tb` | `PLM` §6: compile against the stub, not vacuous, trace |
| `freeze.py … add/check/list` | Freeze list |
| `rtl.py … gen` | Generated package, register block (company generator), constraints, testbench configuration (RTL §1) |
| `rtl.py … check` | `RTL` §4.1 with the loop limit |
| `rtl.py … impl` | `RTL` §4.2 with the round limit |
| `rtl.py … variants`, `mutants`, `report` | `RTL` §4.3, §5 |
| `issue.py`, `run_record.py`, `guard.py` | Issues, run record and budget, activity marker and guard (`install` puts the hook in the project's settings) |
