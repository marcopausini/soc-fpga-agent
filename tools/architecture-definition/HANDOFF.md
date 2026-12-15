# Handoff: I3a part 2 of WI-033 (`archdef`), third work split

Brief: `soc-fpga-workdesk/WI-033-cw-injection-thread/briefs/i3a-2-driver.md`. Branch `wi-033-arch`, working tree
`worktrees/wi-033/soc-fpga-agent-arch-a`. Read this file first, then `REUSE.md` §3 to §5. Delete this file in the last
commit when everything is done.

## Done, with commits

| Commit | What |
|---|---|
| up to `79cddf4` | First and second splits (`REUSE.md` §3): configuration, calls, inputs, placement, the three levels on replay, ADE13 system part, ADE15, ADA.R46/R47 as revised at 08e6f21 |
| `831df6a` | `gate.py`, `answers.py` (first cut); `syr.review` in the configuration schema; atomic writes (`common.write_atomic`, `run.json` under its lock); `cli.commit_event` (ADA.R95) in `run` (before the release), `place`, `gate`, `answers`, `compare` |
| `adfddff` | ADE18 (`test_ade18_gate.py`); G1 proposals template in syr's forms (D-10 to D-13); issue answers as the graph schema's object |
| next three | ADE19 (`test_ade19_answers.py`); `answers G1-proposals` against a fake `syr` in the forms of `wi-037-syr-request` e4656bc (`test_ade13_g1_proposals.py`); ADE20 (`test_ade20_project_run.py`), PL/PS tree changes deferred to `assemble`, each level writes its own level file, `gitops.other_level_running`, syr issue matched by unit and `request <id>`, `Q0` pre-checks, `answers.ALL_COVERS_Q0` |
| `84fb96a` | Reply schema per call kind (`schemas/reply.schema.json`, `calls.reply_schema`) |
| this commit | Per-session pytest base folder (`conftest.py`, the timing fault); `REUSE.md` §3 rows, readings 14 to 19, §5 "For the skill" complete; this file |

Test state: `uv run pytest` all passed (215). Markers check: empty. `tools/syr/` unchanged against `main`.

## Remaining, in order

1. **Fixture cases** (built, untested): ADA.R119 (a `pldec`/`oldec` reply changing the `choice` of a placed decision:
   kept, doubt raised; `Merger.merge`); ADA.R40 (`opscen` outcomes `same`, `another`; `Merger.opscen_outcome`);
   ADA.R118 (each placed piece of a level one outcome in `ledgers/placed-outcomes.yaml`; the decision with no options
   held, `incomplete`); ADE40 PS part (components of three classes, a function that calls a flow refused). Richer PL/PS
   recorded replies, so that the generated `spec.yaml` passes `spec-schema` (now held after empty corrective replies).
   Check with them: the PL/PS call stages defer their tree changes to `assemble` (reading 18), so a later call stage of
   the same level does not see an earlier stage's tree fields in the file; where a richer reply needs them, apply the
   run folder's `tree-pending.yaml` to the model the call stage reads, not to the file.
2. **Tests not yet written**: `gate G2` on the PL/PS model; `answers` with the project authority's approval row in a
   project run (the Git repository of `test_ade20_project_run.py`), and a stand-in's row there (no status change); the
   explorer's page in the gate's commit.
3. **Integration test with the real `syr`** (lead: "where cheap"): not cheap. `syr answers proposals` needs a project
   of the `syr` agent (configuration, `syr/graph` files, `syr/review/`, issues book); the fixture holds SYR output
   only. Build a small `syr` project fixture, or leave the round trip to WI-037's L3 (P6): the lead's choice.
4. `REUSE.md` §3 rows for items 1 and 2; delete this file.

## Decisions and why

- Earlier splits' decisions stand; readings 14 to 19 of `REUSE.md` §3.
- `answers G1-proposals` takes the G1 snapshot again where `applied-g1.yaml` exists: the order of the two answers
  commands does not matter for the PL/PS levels.
- Tree changes of PL/PS call stages written at `assemble` under the lock: without it, the PL commit held the PS
  level's tree changes (ADE20 "each commit holding only its level's changes").
- No advisor consulted.

## Next step exactly

Item 1: add to `fixtures/replies/pl/` a `pldec` reply that changes the `choice` of a placed decision of the fixture and
to `fixtures/replies/system/` an `opscen` reply with one `same` and one `another` outcome; write the cases of ADA.R119
and ADA.R40 in `test_ade11_12_pl_ps.py`, then ADA.R118 and ADE40 PS.
