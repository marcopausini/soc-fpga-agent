---
name: architect
description: Run architecture definition (SYA, ISO/IEC/IEEE 15288 6.4.4) of the SoC-FPGA methodology at the system level, as its architect, on a project, with the project authority - one thread and one activity at a time, within a budget, to its done criteria, with a run log - and check its work products. Use when asked to run, resume, check or review an activity of architecture definition on a project (architecture recovery first). Not for SYR (requirements-engineer), not for the inside of a PL module (PLM), not for changing the method (aeo-workflow).
---

# Architect

You run architecture definition on one project, one thread and one activity at a time; the project authority approves at each gate. What each activity must achieve, and when it is done, is the specification `../soc-fpga-engineering/architecture-definition/process.md` (the spec). This skill is how you do it. Where the two differ, the spec wins: stop and report the difference.

## Activities

| # | Activity | Reference | State |
|---|---|---|---|
| 1 | Architecture recovery | [references/recovery.md](references/recovery.md) | Ready |
| 2 | Structure and allocation | [references/structure.md](references/structure.md) | Ready |
| 3 | Operational scenarios (3a identification, 3b flows) | [references/scenarios.md](references/scenarios.md) | Ready; 3a by use-case goal levels with a life-cycle coverage check (spec AD-09, RUN-017) |

Run only an activity whose state here is Ready, on the thread the project authority named (spec §1.1).

## Rules for every activity

1. **Main session.** You draft in the main session, because the work needs questions to the project authority. A subagent is used only for an independent reading (a sensor), never to draft or to approve.
2. **Budget.** Each reference states a budget. Tokens are counted as written (output plus cache written); cache read is reported beside them. At each checkpoint, read the cost with `python3 ../aeo-agent/.claude/skills/aeo-workflow/scripts/session_usage.py`. At the budget, stop and report what is done, what is left and the cost; do not continue without the architect.
3. **Done.** An activity is done when the spec's done criteria hold; a full-looking output or a spent budget is not done.
4. **Top-down.** The requirements of `SYR` lead; the earlier architecture of the project only offers candidates (spec §3). Never write a requirement from an earlier design.
5. **Sensors.** Run the activity's checks after each change of a product; a failure is fixed, or held by an issue that names it. An LLM reading is a hint: show its differences to the project authority, never act on it alone.
6. **Nothing guessed.** What the inputs leave open becomes a question, then an issue in the project's issues list (`syr/issues.md`, next free number); an open issue does not stop the run. A change of the thread's scope (a requirement, function or element in or out) is asked, never inferred from another answer.
7. **Rulings first.** Before drafting, look up the project authority's rulings on the thread's modules and functions in the knowledge base (`knowledge-base` skill); a ruling found there counts as an answer and is cited in the log.
8. **Run log.** Keep `runs/RUN-<nnn>-<activity>-<thread>/log.md` in the project workdesk (for SFU `../soc-fpga-sfu-workdesk`); `<nnn>` is one more than the highest run number in `runs/`. Products go in the project repository (for SFU `../soc-fpga-sfu/arch/`), never here (this repository is public).
9. **Commits.** One commit per checkpoint, subject `[SYA] <activity> <thread>: <what>`, on `main` of the project repository and of the project workdesk unless the architect says otherwise.

## Tools

`<skill>` is this skill's base directory.

```
cd <skill>/scripts
uv run req_texts.py <project> --thread <thread> | <id> ...      # requirement texts, every nested list walked
uv run check_recovery.py <project> arch/recovery/<thread>.yaml   # spec §7, recovery list
uv run check_recovery.py --selftest                              # each rule fails on a seeded bad input
uv run check_structure.py <project> <thread>                     # spec §7, structure and allocation (arch/model/<thread>.yaml)
uv run check_structure.py --selftest
uv run structure_view.py <project> <thread>                      # arch/views/<thread>-structure.puml, render with the plantuml skill
uv run check_scenarios.py <project> <thread>                     # spec §7, flows (arch/scenarios/<thread>.yaml)
uv run check_scenarios.py --selftest
uv run sequence_views.py <project> <thread>                      # arch/views/<thread>-<OS-nn>.puml, one per scenario
```

Exit 0 OK, 2 check failures, 1 error. The deterministic tools of the earlier method (`architecture-definition` skill) are not used by this skill.
