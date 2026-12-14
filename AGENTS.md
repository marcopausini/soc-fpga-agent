# soc-fpga-agent

Implementation of the SoC-FPGA agent of AEO (`aeo-core/architecture/system-architecture.md` §2): the agent that executes the SoC-FPGA methodology on a project workspace. Its specification and evaluations are in `../soc-fpga-engineering`; AEO foundations, architecture and governance are in `../aeo-core` and apply here.

## State

- Implemented: the capability `pdf-sources` (specification `../soc-fpga-engineering/agent/pdf-sources/specification.md`): the tool `tools/pdf2md/` (convert a PDF source into a derived Markdown copy, check the copy; locked environment, tests on generated PDFs) and the skill `.claude/skills/pdf-sources/`.
- In development, work item WI-026: the capability `knowledge-base` (specification `../soc-fpga-engineering/agent/knowledge-base/specification.md`): the skill `.claude/skills/knowledge-base/`, which retrieves from and records into the knowledge base `../soc-fpga-brain`.
- The `syr` skill, the statement tools and their tests of the first `SYR` phase were removed for the requirements re-spin of 2026-12-12 (work item WI-013); they are kept in tag `pre-respin`.

## Constraints

- Nothing is implemented here without a specification in `../soc-fpga-engineering` (`aeo-core/architecture/system-architecture.md` SA.R1).
- Project work products belong in the project workspace, never here (SA.R2). This repository is public: no project or vendor content, also in tests and examples.
- The previous agent (`/home/marco/work/aeo-v0/soc-fpga-agent-v0`) is a read-only input; nothing more is copied from it, and it is not activated, without a decision (extractor copied under decision SYR-03).

Locations moved by the workspace reorganization of 2026-12-10 (work item WI-001): `../aeo-core/governance/path-map.md`.
