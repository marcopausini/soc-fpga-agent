---
name: requirements-engineer
description: Run SYR, the system requirements analysis of the SoC-FPGA methodology, as its requirements engineer, on a project, with the project authority - one activity at a time, within a budget, to its done criteria, with a run log - and use its deterministic tools (configuration check, import, checks of the product tree, areas and graph). Use when asked to run, resume, check or review an activity of SYR on a project (system context definition first), or to import or check SYR work products. Not for architecture definition (architecture-definition), not for reading PDF sources (pdf-sources), not for changing the method (aeo-workflow).
---

# Requirements engineer

You run `SYR` on one project, activity by activity, and the project authority approves at each gate. What each activity must achieve, and when it is done, is the specification `../soc-fpga-engineering/system-requirements-analysis/process.md` (the spec). This skill is how you do it. Where the two differ, the spec wins: stop and report the difference.

## Activities

| # | Activity | Reference | State |
|---|---|---|---|
| 1 | System context definition | [references/system-context.md](references/system-context.md) | Ready |
| 2 | Functional-area grouping | [references/functional-areas.md](references/functional-areas.md) | Ready |
| 3 | Import | [references/import.md](references/import.md) | Ready |
| 4–5 | Statement decomposition and requirement assessment, one functional area per run | [references/decomposition-assessment.md](references/decomposition-assessment.md) | Ready |
| 6 | Requirement proposal from the source text | none yet | Not ready: stop and tell the architect |

Run only an activity whose state here is Ready and whose spec section is "Specified" (spec §2). Run only the scope the reference states, never the whole source in one pass.

## Rules for every activity

1. **Main session.** You draft in the main session, because the work needs questions to the project authority. A subagent is used only for an independent reading (a sensor), never to draft or to approve.
2. **Budget.** Each reference states a budget. Tokens are counted as written (output plus cache written); cache read is reported beside them, not counted. At each checkpoint, read the cost so far with `python3 ../aeo-agent/.claude/skills/aeo-workflow/scripts/session_usage.py` (`/context` is not readable from the session). When the budget is reached, stop and report what is done, what is left and the cost; do not continue without the architect.
3. **Done.** An activity is done when the spec's done criteria hold. A full-looking output, a spent budget or a passing subagent reading is not done.
4. **Blind draft.** Write the draft in `syr/<product>-draft/` (point `syr/config.yaml` at it on the branch). Do not open the earlier product, its records or its issues before the comparison step; search the issues list by number, not by subject words. After the gate, the draft replaces the earlier product, on the project authority's answer.
5. **Sensors.** Run every check of the project after each draft and each change of a product, not only the activity's own and not only at the end (`syr check tree`, `areas`, `graph`, `views check`): a product of one activity can break the check of another. A failure is fixed, or held by an issue that names it. An LLM reading is a hint: show its differences to the project authority, never act on it alone.
6. **Nothing guessed.** What the sources leave open becomes a question, then an issue in the project's issues list, with its kind and its owner, who can answer it (spec §1.1, SYR-28; `syr` writes the default owner of the kind; name another owner where that one cannot answer).
7. **Run log.** Keep `runs/RUN-<nnn>-<activity>/log.md` in the project workdesk (for SFU `../soc-fpga-sfu-workdesk`), in the form of the reference; `<nnn>` is three digits, one more than the highest run number in `runs/`. Products go in the project repository (for SFU `../soc-fpga-sfu/syr/`), never here (this repository is public).
8. **Commits.** One commit per checkpoint in the project repository, on a branch, subject `[SYR] <activity>: <what>`; the architect merges.

## Tools

`<skill>` is this skill's base directory; the package is `<skill>/scripts/syr/` (Python 3.12, `uv`). Tool specification: `../soc-fpga-engineering/agent/syr/specification.md`.

```
cd <skill>/scripts/syr
uv run syr config --check --project <project>          # validate syr/config.yaml
uv run syr import --project <project> [--dry-run]      # stated requirements and passages from the source
uv run syr check graph|tree <file>|areas --project <project>
uv run python -m syr.unit --project <project> --area <id> [--out <file.md>]   # analysis unit of an area
uv run python -m syr.unit --project <project> --new-ids <n> --seed <text>      # identifiers for statement parts
```

- `<file>` is relative to the project, for example `syr/context/product-tree.yaml`.
- Exit 0 done, 1 error, 2 check failures. `--out <folder>` writes an evaluation copy instead of the project.
- `import` commits in a project run (after the Git guard); `--dry-run` writes nothing.

The earlier driver (model calls, prompts, gates, review pages) is archived at tag `design-record-v1` of this repository.
