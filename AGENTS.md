# soc-fpga-agent

Skills and tools of the SoC-FPGA agent. Public repo.

## Layout
- `.claude/skills/`: `requirements-engineer`, `architect`, `system-views`, `pdf-sources`, `knowledge-base`, `soc-fpga-terms`; deterministic tools in each skill's `scripts/`
- `tests/<skill>/`: tests of the tools (import paths broken since the move into skill scripts)
- Earlier drivers and specifications: tag `design-record-v1`

## Rules
- Build a skill only after its process is specified in `../soc-fpga-engineering`; accept it only after evaluation
- No project or vendor content, also in tests and examples
- Project work products go to the project repo, never here
