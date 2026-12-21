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

The specs, in the workspace that holds the project, `../soc-fpga-engineering/pl-micro-architecture-design/process.md` (`PLM`) and `../soc-fpga-engineering/rtl-coding/process.md` (`RTL`) say what each activity must achieve and when it is done; this skill says how. A spec out of reach is a broken input: stop. Where they differ, the spec wins: follow it and record the difference in the run log under "Skill gaps".

`<skill>` is this skill's folder, `<project>` the project repository, `<m>` the module. Scripts: `python3 <skill>/scripts/<script> <project> <m> <command>`. Exit 0 pass, 2 fail, 1 broken tool or error, 3 stopped by a loop limit or at the budget (`run_record.py --budget`), 4 stopped on an open issue the activity may not start on (report and stop; not a broken tool). `--dry-run` prints the commands and runs no tool.

Before the first step read [config.md](references/config.md): configuration, layout of `pl/<m>/`, held record, run log, start prompt.

## Activities

One activity per run, in order. Each starts only when the one before met its exit criteria: its result file in `pl/<m>/checks/` says `pass`, or its gate is approved.

| Run | Activity | Spec | Procedure | Ends at |
|---|---|---|---|---|
| 1 | `PLM` 1 input readiness | PLM §4 | [plm-1-inputs.md](references/plm-1-inputs.md) | readiness report; issues |
| 2 | `PLM` 2 micro-architecture | PLM §5 | [plm-2-uarch.md](references/plm-2-uarch.md) | µarch gate (the project authority's) |
| 3 | `PLM` 3 unit testbench | PLM §6 | [plm-3-testbench.md](references/plm-3-testbench.md) | frozen testbench |
| 4 | `RTL` 1 RTL coding loop | RTL §4.1 | [rtl-1-coding.md](references/rtl-1-coding.md) | RTL passing §4.1 |
| 5 | `RTL` 2 implementation and formal | RTL §4.2 | [rtl-2-impl-formal.md](references/rtl-2-impl-formal.md) | parsed Vivado and formal results passing §4.2 |
| 6 | `RTL` 3 negative control and completion report | RTL §4.3, §5 | [rtl-3-completion.md](references/rtl-3-completion.md) | completion report; release question |

## Every activity

1. **Mark, then prepare.** `git pull`, then, before any other read, `guard.py start <project> <m> <activity>` (`plm-1` … `rtl-3`; `plm-1` also before `pl/config.yaml` exists); `PLM` 3 probes it at once (step 2). Read the activity's spec section and procedure. Check: the earlier result says `pass`, the gate is approved where there is one, `freeze.py <project> <m> check` passes (`check --allow-empty` in `PLM` 1, `PLM` 2, and in `PLM` 3 before its first freeze). An `RTL` run carries into `pl/<m>/held.yaml` every ruling of the module's earlier gate answers, cited by run and answer. Else stop, report.
2. **Guard.** It denies `PLM` 3 every read of the RTL (`pl/<m>/rtl/`, `modules.<m>.deny`), also a search over a folder that holds it, and denies the `RTL` activities writes to frozen files, the testbench or `checks/`. A hook: it runs when the skill is invoked through the Skill tool, or in every session started after `guard.py install <project>` (`PLM` 1 runs it; it writes the untracked `.claude/settings.local.json`). `PLM` 3 probe: Read `pl/<m>/rtl/x.sv`; refused as "kept from every RTL file", else stop (broken tool).
3. **Work** as the procedure says. Every check is a script's exit status: the agent never judges a check. A tool out of reach (missing, no licence, crash) is a broken tool, never a pass (RTL D-16). No agent writes Tcl (RTL §1; fixed Tcl in `<skill>/assets/tcl/`) or a register block: the company register flow generates it, unless `modules.<m>.regs.hand_written` cites an answer.
4. **Ask nothing, guess nothing.** What the inputs leave open becomes an issue on the project's issues list, with kind and owner (`soc-fpga-terms`): `issue.py <project> <m> --id ISS-<n> --kind <kind> [--owner <role>] --raised-by "<run>, <activity>" --text "<question; proposed answer, marked provisional>"`, numbers from the run's range (after `PLM` 3 froze the configuration: `--range <a>-<b>`, never an edit of it). A check failure the run cannot fix and an open issue holds goes in `pl/<m>/held.yaml` (`check`, `match`, `issue`); never hold a failure without an open issue, never a failure of `rtl-check`, `impl` or `variants`. A ruling of an open µarch issue goes in the same record (`issue`, `basis`); `ruled.yaml` is refused ([config.md](references/config.md)). A ruling of the project authority, in the knowledge base (`knowledge-base` skill) or in the run's prompt, is an answer: cite it.
5. **Budget.** Per activity: tokens with cache reads, subagents' included (and shown apart in the record), turns, wall-clock (`run_record.py` `BUDGETS`, estimates). At each step: `run_record.py auto --activity <a> --budget`. At the budget, stop: the stop report in the run log says what is complete and what is left; the next run resumes from the log.
6. **Record.** The run log at each step. At the end the run record: `run_record.py auto --activity <a> --project <project> --module <m> [--session <id>] [--approvals <n>] --out <run folder>/record.yaml` (D-13).
7. **End.** `guard.py stop <project>`. Commit the products on the project's run branch, the run log in the workdesk. The result: each exit criterion held or not, the issues raised, the next activity's start prompt.

## Gates, headless runs, approval

The run never waits: it writes a gate or a release question (gate page, decisions with options and a recommendation, the evidence) and ends; a later run records the answer verbatim. In an unattended chain whose rules say so, the next run goes on as if the recommendation were taken: every product that depends on it is marked provisional, and a freeze made on it says so (`--by "provisional: <gate> recommendation of <run>, not approved"`).

Approved means the project authority's explicit answer on an identified revision, or the architecture supervisor's in the project authority's name within the scope the project's `AGENTS.md` states: a separate session, never the run session or its subagent. A run approves nothing and never releases.

## Scripts

| Script | Does |
|---|---|
| `plm.py … readiness` | `PLM` §4: specification, reference model (pinned, own tests), agreement, control rows, configuration; `readiness.md` |
| `plm.py … stub` | Port-only stub from `spec.yaml` (and the µarch's bundles and reset ports) |
| `plm.py … open-cases` | The combinations of reset, input gap, register write, frame end and saturation each control row still has to decide |
| `plm.py … doc` | Generated tables of `UARCH.md`, block diagram, gate page |
| `plm.py … uarch` | `PLM` §5.2: schema, instance paths, arithmetic, trace, document, properties (slang; SymbiYosys front end, PLM D-15), budgets, open cases |
| `plm.py … tb` | `PLM` §6: compile against the stub, not vacuous, trace |
| `freeze.py … add/check/list` | Freeze list |
| `rtl.py … gen` | Generated package, register blocks (company register flow on a copy; `--regs` alone, `PLM` 2), constraints, testbench configuration (RTL §1) |
| `rtl.py … check` | `RTL` §4.1 (instance paths of the µarch included), with the loop limit |
| `rtl.py … impl` | `RTL` §4.2, with the round limit; formal on JasperGold, else SymbiYosys (D-18) |
| `rtl.py … variants`, `mutants`, `report` | `RTL` §4.3 (every row run, caught at its row), §5 |
| `issue.py`, `run_record.py`, `guard.py` | Issues; run record and budget; activity marker and guard (step 2) |
