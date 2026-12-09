# soc-fpga-agent

Implementation of the SoC-FPGA agent of AEO (`aeo-core/architecture/system-architecture.md` §2): the agent that executes the SoC-FPGA methodology on a project workspace. Its specification and evaluations are in `../soc-fpga-engineering`; AEO foundations, architecture and governance are in `../aeo-core` and apply here.

## State

- `.claude/skills/syr/`: the `syr` skill, derived from the first `SYR` run (`../soc-fpga-engineering/records/syr-run-1.md`): how a session runs the five steps on a project workspace, with the type test, the cases the run settled and the form of a requirement. Run on the whole SFU document in two runs (`../soc-fpga-engineering/records/syr-run-1.md`, `syr-run-2-handoff.md`); the findings of the second run decided by the architect are in the skill.
- `tools/statements/settypes.py`: writes Type and Reason into a chapter table (`SYR` step 2); `tools/statements/coverage.py`: checks a requirements file against its statements (`SYR` step 5). Tests: `python3 tests/statements/test_settypes_coverage.py`.
- `tools/statements/compare.py`: candidate lists for the Compare step (`SYR` step 4): values of the requirement tables not found in the sections they cite; parameter names and their statements. Tests: `python3 tests/statements/test_compare.py`.
- `tools/syr/`: the `syr` tool of AE-01 (branch `ae-01-requirements-engineer`, experimental): the procedure of `SYR` (`process.md@9e3275f`) over JSON Lines records in a project workspace (`syr/records/`); one write path (`put`), checks K01 to K22 of §9.2, selections, views V1 to V6, readings with packets, currency, audit. `python3 tools/syr/syr.py -h`. Tests: `python3 -m unittest discover -s tests/syr` (in a clone not beside `soc-fpga-engineering`, set `SYR_METHODOLOGY_REPO` to it, or 13 tests fail on the missing methodology); trial 2 replay report `tests/syr/replay-report.md`.
- `tools/statements/statements.py`: lists the statements of an HTML source document (`SYR` step 1 of `../soc-fpga-engineering/system-requirements-analysis/process.md`). Tests: `python3 tests/statements/test_statements.py`.
- No dedicated agent is implemented: a session that loads the `syr` skill runs the process, directed by the architect (`../soc-fpga-engineering/foundation.md` §8).

## Constraints

- Nothing is implemented here without a specification in `../soc-fpga-engineering` (`aeo-core/architecture/system-architecture.md` SA.R1).
- Project work products belong in the project workspace, never here (SA.R2).
- The previous agent (`/home/marco/work/aeo-v0/soc-fpga-agent-v0`) is a read-only input; nothing more is copied from it, and it is not activated, without a decision (extractor copied under decision SYR-03).
