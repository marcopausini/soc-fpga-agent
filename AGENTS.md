# soc-fpga-agent

Root of the `soc-fpga` workspace: the SoC-FPGA agent of AEO, running the SoC-FPGA methodology on the SFU project. Marco is the project authority: he decides and approves.

## Start
- `git pull` in the repos you will change
- Read `../<repo>/AGENTS.md` before working in that repo

## Repos
- `soc-fpga-agent` (here): skills in `.claude/skills/`, their tools in `.claude/skills/<skill>/scripts/`, tests in `tests/`
- `soc-fpga-brain`: knowledge base, through the `knowledge-base` skill
- `soc-fpga-sfu`: SFU sources and work products
- `soc-fpga-sfu-workdesk`: SFU working material; run records in `runs/<run>/`
- `aeo-agent`: shared skills used here: `human-projection`, `plantuml`, subagent `aeo-judgement`
- Not in this workspace: method and skill specifications (`soc-fpga-engineering`), work items (`soc-fpga-workdesk`)

## Rules
- Approved = Marco approved that revision explicitly, or the architecture supervisor approved it in Marco's name within the scope that `../soc-fpga-sfu/AGENTS.md` states; silence is not approval. A work product is a candidate until then. The architecture supervisor is a separate session that did not draft the product: never the run session, never a subagent of it
- Ask before a step that is hard to undo
- Work products go to `../soc-fpga-sfu`, never here: this repo is public, so no project or vendor content, also in tests and examples
- Project knowledge that no work product holds goes to `../soc-fpga-brain`
- A skill changes only in the `aeo` workspace, after its specification in `soc-fpga-engineering`: here, report the gap and stop
- Established SE terms only; `soc-fpga-terms` skill
- A write the permissions refuse: stop and show the change; no shell workaround

## Git
- Commit `[<TOPIC>] <text>`

## Chat
- `chat-units` style; U numbers continue across replies
