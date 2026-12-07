# soc-fpga-agent

Implementation of the SoC-FPGA agent of AEO (`aeo-core/architecture/system-architecture.md` §2): the agent that executes the SoC-FPGA methodology on a project workspace. Its specification and evaluations are in `../soc-fpga-engineering`; AEO foundations, architecture and governance are in `../aeo-core` and apply here.

## State

- `tools/statements/statements.py`: lists the statements of an HTML source document (`SYR` step 1 of `../soc-fpga-engineering/methodology/syr/process.md`). Tests: `python3 tests/statements/test_statements.py`.
- No agent is implemented: until a run shows that a dedicated agent is needed, a process is run in an architect-directed session that follows its process specification (`../soc-fpga-engineering/foundation.md` §8).

## Constraints

- Nothing is implemented here without a specification in `../soc-fpga-engineering` (`aeo-core/architecture/system-architecture.md` SA.R1).
- Project work products belong in the project workspace, never here (SA.R2).
- The previous agent (`/home/marco/work/aeo-v0/soc-fpga-agent-v0`) is a read-only input; nothing more is copied from it, and it is not activated, without a decision (extractor copied under decision SYR-03).
