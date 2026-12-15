# soc-fpga-agent

Implementation of the SoC-FPGA agent of AEO (`aeo-core/architecture/system-architecture.md` §2): the agent that executes the SoC-FPGA methodology on a project workspace. Its specification and evaluations are in `../soc-fpga-engineering`; AEO foundations, architecture and governance are in `../aeo-core` and apply here.

## State

- Implemented: the capability `pdf-sources` (specification `../soc-fpga-engineering/agent/pdf-sources/specification.md`): the tool `tools/pdf2md/` (convert a PDF source into a derived Markdown copy, check the copy; locked environment, tests on generated PDFs) and the skill `.claude/skills/pdf-sources/`.
- Implemented: the capability `knowledge-base` (specification `../soc-fpga-engineering/agent/knowledge-base/specification.md`): the skill `.claude/skills/knowledge-base/`, which retrieves from and records into the knowledge base `../soc-fpga-brain`.
- Implemented, in initial supervised use (work item WI-031): the capability `syr` (specification `../soc-fpga-engineering/agent/syr/specification.md`, evaluation `../soc-fpga-engineering/agent/syr/evaluation.md`): the driver `tools/syr/` (import, split, reconcile, propose, review pages and answers files, checks, iteration 0 and its comparison; tests on made-up projects) and the skill `.claude/skills/syr/`, the runbook of a project run and of an evaluation run.
- Baselined, not accepted (work item WI-033, approved at its acceptance 2026-12-15, soc-fpga-agent 5ff7a18; one run on the SFU project, parked at its first review page; the form of the review page's questions is open for a later work item): the capability `architecture-definition` (specification `../soc-fpga-engineering/agent/architecture-definition/specification.md`, evaluation `evaluation.md` beside it): the driver `tools/architecture-definition/` (command `archdef`: placement, the system, PL and PS levels, gates and answers, checks, generation, comparison; tests on a made-up project) and the skill `.claude/skills/architecture-definition/`, the runbook of a project run and of an evaluation run.
- The earlier `syr` skill, the statement tools and their tests of the first `SYR` phase were removed for the requirements re-spin of 2026-12-12 (work item WI-013); they are kept in tag `pre-respin`.

## Constraints

- Nothing is implemented here without a specification in `../soc-fpga-engineering` (`aeo-core/architecture/system-architecture.md` SA.R1).
- Project work products belong in the project workspace, never here (SA.R2). This repository is public: no project or vendor content, also in tests and examples.
- The previous agent (`/home/marco/work/aeo-v0/soc-fpga-agent-v0`) is a read-only input; nothing more is copied from it, and it is not activated, without a decision (extractor copied under decision SYR-03).

Locations moved by the workspace reorganization of 2026-12-10 (work item WI-001): `../aeo-core/governance/path-map.md`.
