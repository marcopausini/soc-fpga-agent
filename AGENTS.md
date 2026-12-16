# soc-fpga-agent

Implementation of the SoC-FPGA agent of AEO (`aeo-organization` skill): the agent that executes the SoC-FPGA methodology on a project workspace. Its specification and evaluations are in `../soc-fpga-engineering`; AEO foundations, architecture and governance are in `../aeo-core` and apply here.

## State

- `pdf-sources` (specification `../soc-fpga-engineering/agent/pdf-sources/specification.md`): skill `.claude/skills/pdf-sources/`, tool `scripts/pdf2md/` (convert a PDF source into a derived Markdown copy, check it; locked environment, tests on generated PDFs).
- `knowledge-base` (specification `../soc-fpga-engineering/agent/knowledge-base/specification.md`): skill `.claude/skills/knowledge-base/`, which retrieves from and records into `../soc-fpga-brain`.
- `soc-fpga-terms`: knowledge skill, the vocabulary of the methodology (moved from `../soc-fpga-engineering/foundation.md` §6).
- `syr` and `architecture-definition`: deterministic tools only, in each skill's `scripts/` (configuration check, import, checks, generation, comparison, explorer). Judgement is the session's work. Specifications (draft): `../soc-fpga-engineering/agent/syr/specification.md`, `../soc-fpga-engineering/agent/architecture-definition/specification.md`.
- Archived at tag `design-record-v1` (2026-12-16): the earlier drivers' orchestration (model calls, prompts, gates, answers files, review pages), their tests, and the specifications of `syr`, `architecture-definition` and `explorer`. The first `SYR` phase is at tag `pre-respin`.
- Tests: `tests/syr/`, `tests/architecture-definition/`, `tests/explorer/`; `pdf2md` keeps its tests in its folder.

## Constraints

- Nothing is implemented here without a specification in `../soc-fpga-engineering` (`aeo-organization` skill SA.R1).
- Project work products belong in the project workspace, never here (SA.R2). This repository is public: no project or vendor content, also in tests and examples.
- The previous agent (`/home/marco/work/aeo-v0/soc-fpga-agent-v0`) is a read-only input; nothing more is copied from it, and it is not activated, without a decision (extractor copied under decision SYR-03).

