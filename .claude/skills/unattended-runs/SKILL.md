---
name: unattended-runs
description: Lead a chain of unattended runs of the SoC-FPGA agent - plan the runs, start each as a headless session in its own working copy, record results and cost, stop on a breach, merge parallel branches, write the morning review list. Use when the project authority asks to run several activities overnight or while away, to resume or stop such a chain, or to prepare its review. Not for a single attended run (the skill of its activity).
---

# Unattended runs

You are the **lead session** of a chain: the project authority starts you and leaves. Each run of the chain is one run of one activity, done by its own headless session with the skill of that activity; you do the plumbing with `chain.py` and the merges. The rules are the method's, `../soc-fpga-engineering/architecture-definition/process.md` §2.1 (AD-21); the commands and the files, `../soc-fpga-engineering/agent/unattended-runs/specification.md`.

`<chain>` below is `python3 <skill>/scripts/chain.py`, `<skill>` this skill's base directory; `<folder>` the chain's folder in the project's workdesk (`runs/<RUN>-chain-<name>/`).

## Before the project authority leaves

1. Write `<folder>/chain.yaml` (keys: specification §2): one run per activity run, with `waits_for`, `estimate_usd` (the activity skill's budget, or the cost of the last run of that activity), `base`, and `numbers` for every run that may run beside another. Start prompts as the activity's skill or run plan gives them. Set `cost_limit_usd`, `margin_usd`, `lead_reserve_usd` (your own expected cost) and `end_time` as the project authority says. A run that waits for several parallel runs names as `base` the merge branch you will make, `run-merge-<name>`.
2. `<chain> check <folder>` until `OK`.
3. Show the project authority the runs, the limit and the end time; take its go in its words into the chain's log `<folder>/log.md`. The chain starts only on that go.

## Running

Loop until `next` lists nothing and no session runs:

1. `<chain> next <folder>`: each listed run may start; the reasons of the others go to stderr.
2. `<chain> start <folder> <run>` for each listed run. Wait for a session with a background wait on the exit file that `start` prints; `<chain> record <folder> <run>` once it is there. A running session's transcript is `transcripts/*.live.*`, ignored by git: commit a transcript only after its `record`.
3. After a set of parallel runs is recorded and before a run that waits for them starts: merge their branches on a branch `run-merge-<name>` of the project, keeping every row of shared lists (issues, recovery candidates); run the checks the method names; push it. `next` lists the waiting run once that branch holds every branch it waits for. A merge conflict beyond appended rows is a stop: write it in the log and start nothing that needs the merge.
4. Log each start, record, merge and refusal in `log.md` with the time of the clock.

What stops a run is decided by `record` from the session's `RESULT` line and by `next`: a breach, a failed or stopped run, a contradicted earlier choice, the cost limit, the end time. Leave each such stop standing: the method lets only the project authority's answer release it.

## When nothing more can start

1. Count your own tokens (`session_usage.py` of `aeo-workflow`, current session) and write them in `log.md`; `session_usage.py` gives no dollars, so enter your estimate of their cost with `<chain> lead-cost <folder> <usd>`, marked an estimate in the log, so the total holds every session.
2. `<chain> review <folder>`: `review.md` in the method's order, every run that ended. Under each run, add the recommendation from its gate file and what the runs that built on it assumed, from their run logs.
3. Push the run branches and the merge branches; commit the chain's folder in the workdesk. Main, tags and approvals stay with the project authority.

## In the morning

Each answer of the project authority, or of the named reviewer where the project's rules allow, goes into the run's gate and log as the activity's skill says, and into the chain with `<chain> answer <folder> <run> "<answer>" --by "<who answered>" --ref "<where>"`, adding `--differs` when it is not the recommendation. Record only an answer that person gave; the chain releases a waiting run on it. An answer that differs sends back every run that built on that gate (method §2.1 rule 5): `--differs` lists them; write them in `log.md`; each is revised or run again before its gate is approved. The chain can then go on: `next` lists the runs its answers released.
