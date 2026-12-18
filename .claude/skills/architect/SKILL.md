---
name: architect
description: Architect role of the SoC-FPGA methodology - run, with the project authority, the operational concept of the whole system (ELI, ISO/IEC/IEEE 15288 6.4.2) and architecture definition (SYA, 15288 6.4.4) - recovery, structure and allocation of level 1 for the whole system, then one thread at a time its operational scenarios and system-element specifications, release and re-check - one activity per run, and check its products. Use when asked to run, resume, check or review the operational concept, level 1, a thread or an architecture-definition activity. Not for SYR (requirements-engineer) or the inside of a PL module (PLM).
---

# Architect

The specs `../soc-fpga-engineering/requirements-elicitation/process.md` (`ELI`, operational concept) and `../soc-fpga-engineering/architecture-definition/process.md` say what each activity must achieve and when it is done; this skill says how. Where they differ, the spec wins: stop and report.

## Activities

| # | Activity | Procedure | Product |
|---|---|---|---|
| 0 | Operational concept (`ELI`), whole system | [opscon.md](references/opscon.md) | `eli/opscon.yaml` |
| 1 | Recovery | [recovery.md](references/recovery.md) | `arch/recovery/system.yaml` |
| 2 | Structure and allocation, level 1 | [structure.md](references/structure.md) | `arch/model/system.yaml` |
| 3 | Operational scenarios, one thread | [scenarios.md](references/scenarios.md) | `arch/threads/<thread>.yaml`; flows in `arch/model/system.yaml` |
| 4 | System-element requirements and specification | [elements.md](references/elements.md) | `arch/modules/<module>/` |
| – | Release at each gate, re-check (spec §8, `ELI` §4) | [release.md](references/release.md) | tags; `arch/release/<thread>-v<n>/` |

Activities 0 to 2 run once for the whole system, in order, and are revised by change; a long one takes several runs, each ending at a checkpoint. Then one thread at a time (named by the project authority from the approved catalogue, spec §1.1), activities 3 and 4, one activity per run; activity 4 one module per run.

One model: every element, interface, method, clock, reset, allocation, decision, white-box subfunction and flow is written once, in `arch/model/system.yaml`. A thread file selects catalogue scenarios and holds nothing the model holds; its elements, interfaces and requirements are derived (`archmodel.py`).

## Every activity

1. **Prepare.** Run an activity only when the one before it is done and its spec section is reviewed by the architect (the spec's status line records the architect's review or acceptance of that revision); otherwise stop and report. Read the spec sections the procedure names and the run instructions. Look up the project authority's rulings in the knowledge base (`knowledge-base` skill): a ruling counts as an answer; cite it.
2. **Draft** in the main session, step by step as the procedure says. Each step ends at a **checkpoint**: run the sensors, write the log entry, commit.
3. **Blind reading.** A subagent (`aeo-judgement`) redoes a random sample (seed in the log) from the inputs alone, without your draft; its result counts only from its own completion notice. Each difference: fix it or keep it, with the reason. Above the procedure's limit, stop and report.
4. **Gate.** Show the project authority what the procedure lists, one question per unit with options and a recommendation. Record the answers verbatim in the log, apply them, run the sensors again.
5. **Result.** Close the log: each done criterion of the spec, held or not; budget used per measure; what went wrong or was not needed.

Throughout:

- **Top-down.** The requirements of `SYR` lead; the earlier architecture offers candidates only. Requirements come from `SYR`, never from an earlier design.
- **Ask.** What the inputs leave open becomes a question, then an issue in `syr/issues.md` (next free number); the run goes on. A change of the thread's scope is always a question.
- **Draft first.** Write the draft before reading the earlier product of the same kind (an earlier run; recovery candidates excepted); show each difference at the gate.
- **Done** is the spec's done criteria, not a full-looking output or a spent budget.
- **Budget.** Tokens written = output + cache written; report cache read beside them (`python3 ../aeo-agent/.claude/skills/aeo-workflow/scripts/session_usage.py`). At any budget limit, stop and report what is done and left.
- **YAML** in block style; quote any value holding a comma, a colon or `yes`/`no`/`on`/`off`.
- **Registers** stay inside their module: flows and methods name driver methods only.
- **Model by slices.** Read the model through `archmodel.py`, by element, thread or scenario, not whole.

## Run log and commits

`runs/RUN-<nnn>-<activity>-<scope>/log.md` in the project workdesk named in the project's `AGENTS.md`, `<nnn>` = highest run number + 1, `<scope>` `system` or the thread:

```
# <Activity>, <scope>, <project>, <date>
spec: <commit> · skill: <commit> · model: <id>
## Step <n>: <name>
read: … · wrote: <files, counts> · checks: <command> -> <result> · questions: <ISS-n> · cost: <written> · <cache read> · <rounds>
## Result
done criteria: … · budget: … · what went wrong or was not needed: …
```

Commit at each checkpoint on `main` of the project repository and the workdesk, subject `[ELI] <activity>: <what>` for activity 0, `[SYA] <activity> <scope>: <what>` otherwise. Products live in the project repository; this repository is public.

## Sensors and views

`<skill>/scripts`, run with `uv run`; exit 0 OK, 2 failures, 1 error; `--selftest` seeds one fault per rule.

| Script | Does |
|---|---|
| `req_texts.py <project> --thread <t> \| --all \| <id>…` | Requirement texts, every nested list walked |
| `archmodel.py <project> --thread <t> \| --element <id> \| --scenario <id>` | The slice of the model asked for; a thread's derived elements, interfaces and requirements |
| `check_opscon.py <project>` | `ELI` §3, operational concept |
| `check_recovery.py <project> arch/recovery/<file>.yaml` | Spec §7, recovery list |
| `migrate_thread.py <project> <thread> <tag> [--flows]` | Spec §8: a thread released before level 1 into the recovery list; with `--flows`, its mapped flows into the model |
| `check_structure.py <project>` | Spec §7, structure and allocation of level 1 |
| `check_scenarios.py <project> <t>` | Spec §7, flows of a thread |
| `check_element.py <project> <t> <module>` | Spec §7, module specification |
| `structure_view.py <project> [<t>]` | `arch/views/system-structure.puml`, or `<t>-structure.puml` from the thread's lifelines |
| `sequence_views.py <project> <t>` | `arch/views/<scenario id>.puml`, one per scenario of the thread |

Render the `.puml` with the `plantuml` skill (`-DPLANTUML_LIMIT_SIZE=16384`); never edit them.
