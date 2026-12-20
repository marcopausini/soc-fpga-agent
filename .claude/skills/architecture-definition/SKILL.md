---
name: architecture-definition
description: Deterministic tools of architecture definition (SYA, PLR, PLA, SWR, SWA) of the SoC-FPGA methodology - validate the configuration, read the SYR output into the input form of a thread, run the checks of the architecture model, generate the module specifications and views, and compare with an earlier architecture. Use when asked to check, generate or compare architecture-definition work products, or to prepare the inputs of a thread. Not for the judgement steps (placement, deriving the levels, gates), which the session does from the method, and not for SYR (syr).
---

# Architecture-definition tools

The method is `../soc-fpga-engineering/architecture-definition/process.md`. This skill holds only its deterministic part; placement, the system, PL and PS levels and the gates with the project authority are done by the session and its subagents, following the method and `aeo-workflow` for stops and records.

`<skill>` is this skill's base directory. One package (Python 3.12, `uv`): `<skill>/scripts/archdef/`. The pages of the architecture are built by the `system-views` skill.

```
cd <skill>/scripts/archdef
uv run archdef config --check --project <project>
uv run archdef inputs --project <project>              # SYR output -> input form of the thread
uv run archdef check [<graph files>] --project <project>
uv run archdef generate --project <project>            # module specifications and views
uv run archdef compare --project <project>             # against the earlier architecture

```

- `--out <folder>` writes an evaluation copy instead of the project. In a project run, `compare` commits its output.
- A check failure is a defect to fix or to raise as an issue, never to ignore.

The earlier driver (placement, levels, gates, answers, corrective calls) is archived at tag `design-record-v1` of this repository.
