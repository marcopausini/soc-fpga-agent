---
name: architect
description: Architect role of the SoC-FPGA methodology - run architecture definition (SYA, ISO/IEC/IEEE 15288 6.4.4) on a project with the project authority, one thread and one activity at a time - recovery, structure and allocation, operational scenarios, system-element specifications - and check its products. Use when asked to run, resume, check or review an architecture-definition activity. Not for SYR (requirements-engineer) or the inside of a PL module (PLM).
---

# Architect

The spec `../soc-fpga-engineering/architecture-definition/process.md` says what each activity must achieve and when it is done; this skill says how. Where they differ, the spec wins: stop and report.

## Activities

| # | Activity | Procedure | Product |
|---|---|---|---|
| 1 | Recovery | [recovery.md](references/recovery.md) | `arch/recovery/<thread>.yaml` |
| 2 | Structure and allocation | [structure.md](references/structure.md) | `arch/model/<thread>.yaml` |
| 3 | Operational scenarios | [scenarios.md](references/scenarios.md) | `arch/scenarios/<thread>.yaml` |
| 4 | System-element requirements and specification | [elements.md](references/elements.md) | `arch/modules/<module>/` |
| – | Release of the thread (spec §8) | [release.md](references/release.md) | `arch/release/<thread>-v<n>/`, tag |

One thread (named by the project authority, spec §1.1), one activity per run, in order; activity 4 one module per run.

## Every activity

1. **Prepare.** Read the spec sections the procedure names and the run instructions. Look up the project authority's rulings on the thread's modules in the knowledge base (`knowledge-base` skill): a ruling counts as an answer; cite it.
2. **Draft** in the main session, step by step as the procedure says. Each step ends at a **checkpoint**: run the sensors, write the log entry, commit.
3. **Blind reading.** A subagent (`aeo-judgement`) redoes a random sample (seed in the log) from the inputs alone, without your draft; its result counts only from its own completion notice. Each difference: fix it or keep it, with the reason. Above the procedure's limit, stop and report.
4. **Gate.** Show the project authority what the procedure lists, one question per unit with options and a recommendation. Record the answers verbatim in the log, apply them, run the sensors again.
5. **Result.** Close the log: each done criterion of the spec, held or not; budget used per measure; what went wrong or was not needed.

Throughout:

- **Top-down.** The requirements of `SYR` lead; the earlier architecture offers candidates only. Requirements come from `SYR`, never from an earlier design.
- **Ask.** What the inputs leave open becomes a question, then an issue in `syr/issues.md` (next free number); the run goes on. A change of the thread's scope is always a question.
- **Done** is the spec's done criteria, not a full-looking output or a spent budget.
- **Budget.** Tokens written = output + cache written; report cache read beside them (`python3 ../aeo-agent/.claude/skills/aeo-workflow/scripts/session_usage.py`). At any budget limit, stop and report what is done and left.
- **YAML** in block style; quote any value holding a comma, a colon or `yes`/`no`/`on`/`off`.
- **Registers** stay inside their module: flows and methods name driver methods only.

## Run log and commits

`runs/RUN-<nnn>-<activity>-<thread>/log.md` in the project workdesk (for SFU `../soc-fpga-sfu-workdesk`), `<nnn>` = highest run number + 1:

```
# <Activity>, <thread>, <project>, <date>
spec: <commit> · skill: <commit> · model: <id>
## Step <n>: <name>
read: … · wrote: <files, counts> · checks: <command> -> <result> · questions: <ISS-n> · cost: <written> · <cache read> · <rounds>
## Result
done criteria: … · budget: … · what went wrong or was not needed: …
```

Commit at each checkpoint on `main` of the project repository and the workdesk, subject `[SYA] <activity> <thread>: <what>`. Products live in the project repository; this repository is public.

## Sensors and views

`<skill>/scripts`, run with `uv run`; exit 0 OK, 2 failures, 1 error; `--selftest` seeds one fault per rule.

| Script | Does |
|---|---|
| `req_texts.py <project> --thread <t> \| --all \| <id>…` | Requirement texts, every nested list walked |
| `check_recovery.py <project> arch/recovery/<t>.yaml` | Spec §7, recovery list |
| `check_structure.py <project> <t>` | Spec §7, structure and allocation |
| `check_scenarios.py <project> <t>` | Spec §7, flows |
| `check_element.py <project> <t> <module>` | Spec §7, module specification |
| `structure_view.py <project> <t>` | `arch/views/<t>-structure.puml` |
| `sequence_views.py <project> <t>` | `arch/views/<t>-<OS-nn>.puml`, one per scenario |

Render the `.puml` with the `plantuml` skill (`-DPLANTUML_LIMIT_SIZE=16384`); never edit them.
