# soc-fpga-agent

Implementation of the SoC-FPGA agent of AEO (`aeo-organization` skill): the agent that executes the SoC-FPGA methodology on a project workspace. Its specification and evaluations are in `../soc-fpga-engineering`; AEO foundations, architecture and governance are in `../aeo-core` and apply here.

## State

- `pdf-sources` (specification `../soc-fpga-engineering/agent/pdf-sources/specification.md`): skill `.claude/skills/pdf-sources/`, tool `scripts/pdf2md/` (convert a PDF source into a derived Markdown copy, check it; locked environment, tests on generated PDFs).
- `knowledge-base` (specification `../soc-fpga-engineering/agent/knowledge-base/specification.md`): skill `.claude/skills/knowledge-base/`, which retrieves from and records into `../soc-fpga-brain`.
- `soc-fpga-terms`: knowledge skill, the vocabulary of the methodology (moved from `../soc-fpga-engineering/foundation.md` §6).
- `requirements-engineer` (method `../soc-fpga-engineering/system-requirements-analysis/process.md`): role skill that runs `SYR` with the project authority, activity by activity (activities 1 system context, 2 functional areas, 3 import, and 4–5 statement decomposition and requirement assessment, ready); its deterministic tools in `scripts/syr/` (specification (draft) `../soc-fpga-engineering/agent/syr/specification.md`).
- `architect` (method `../soc-fpga-engineering/architecture-definition/process.md`, rewritten 2026-12-17): role skill that runs architecture definition at the system level with the project authority, one thread and one activity at a time (activities 1 recovery, 2 structure and allocation, 3 operational scenarios, ready; 4 system-element specifications, ready for its first run); its checks and view generators in `scripts/`.
- `system-views` (specification (draft) `../soc-fpga-engineering/agent/system-views/specification.md`): builds the views of a project's work products, one layer per activity, and composes them into `<project>-views.html` (layers 1 system context, 2 functional areas, 3 stated requirements and 4 subrequirements, ready); tool `scripts/views/`.
- `architecture-definition`: deterministic tools only, in the skill's `scripts/` (configuration check, generation, comparison, explorer). Judgement is the session's work. Specification (draft): `../soc-fpga-engineering/agent/architecture-definition/specification.md`.
- Archived at tag `design-record-v1` (2026-12-16): the earlier drivers' orchestration (model calls, prompts, gates, answers files, review pages), their tests, and the specifications of `syr`, `architecture-definition` and `explorer`. The first `SYR` phase is at tag `pre-respin`.
- Tests: `tests/syr/`, `tests/system-views/`, `tests/architecture-definition/`, `tests/explorer/`; `pdf2md` keeps its tests in its folder.

## Constraints

- No skill is built here before its process is specified in `../soc-fpga-engineering`; it is accepted only after evaluation against that specification (`aeo-organization` skill SA.R1).
- Project work products belong in the project workspace, never here (SA.R2). This repository is public: no project or vendor content, also in tests and examples.
- The previous agent (`/home/marco/work/aeo-v0/soc-fpga-agent-v0`) is a read-only input; nothing more is copied from it, and it is not activated, without a decision (extractor copied under decision SYR-03).

