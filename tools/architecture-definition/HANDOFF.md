# Handoff: I3a part 2 of WI-033 (`archdef`), second work split

Brief: `soc-fpga-workdesk/WI-033-cw-injection-thread/briefs/i3a-2-driver.md`. Branch `wi-033-arch`, working tree
`worktrees/wi-033/soc-fpga-agent-arch-a`. Read this file first, then `REUSE.md` §3 to §5. Delete this file in the last
commit when everything is done.

## Done, with commits

| Commit | What |
|---|---|
| `03ab8d6`, `fe5732a`, `dc95f9a`, `deea9b6` | First split: defects Y1 to Y12; configuration, call issuer, input adapter; system level on replay; ADE21 |
| `a04f724` | ADE15: corrective calls with the rule text (`prompts/rules.md`, AD §8 "Fails when") and the inputs of the stage; hold issue per rule pruned against every failing item (`checks/run.run` returns `every`); `failures.yaml` by rule, `written`/`placed`, held by cause; information printed; PL product checks not run at the system `check` stage (`correct.NOT_AT`) |
| `8fcc09b` | ADE13 system part: proposals PRPAAA (approved), PRPAAB, PRPAAC (draft) in both SYR forms and the regenerated input form; requests in `system-design-u4` (row of an approved proposal, passage of another unit, a dead row); stand-in proposals `syr/stand-in/proposals.yaml`, match replies `system-match-<unit>`; `requests.proposals` (match calls, proposals held by the unit's open-request issue, `proposals` in the request file); ADA.R105 `interaction: true` passed to `allocate_system`; ADA.R116 and ADA.R49 (`Level.gap_holds`) |
| `65ea89e`, `4ec0352` | `archdef place` (`place.py`), placement replies `fixtures/replies/place/`, ADE10 |
| `4f3c4c0` | PL and PS levels on replay (`fixtures/replies/pl/`, `ps/`): G1 snapshot (ADA.R43, `levels.take_snapshot`, `snapshot_of`), ADA.R44 field ownership, ADA.R120 lock, ADA.R111 refusal, ADA.R119 and ADA.R40 merge logic, `compare` stage call (ADA.R65); ADE11/ADE12 PL-PS parts |
| `ccc4efe` | `REUSE.md` §3, readings 8 to 13, §5 `place`; this file |
| (this commit) | ADA.R46 as revised at `soc-fpga-engineering` 08e6f21 (D-13, option a): one open-request issue per request, with `request` (the request `id`) and `unit`; ADA.R47 proposals held by the issue of their request; schema `request` a string id |

Test state: `uv run pytest` 192 passed. Markers check: empty. `tools/syr/` unchanged against `main`.

## Remaining, in order

1. **Gaps of item 4 to close with fixture cases** (built, untested): ADA.R119 (a `pldec`/`oldec` reply changing the
   `choice` of a placed decision: kept, doubt raised; `Merger.merge`); ADA.R40 (`opscen` outcomes `same`, `another`
   with `piece_item` and `item`, `Merger.opscen_outcome`; `rewrite` left to `plan`/`takeup`); ADA.R118 (every placed
   piece of a level one outcome in `ledgers/placed-outcomes.yaml`; the decision with no options held, marked
   `incomplete`); ADE40 PS part (components of three classes, a function that calls a flow refused). The PL/PS
   recorded replies are thin: `spec-schema` and `empty-view` are held after empty corrective replies
   (`pl-corrective-*`, `ps-corrective-*`); richer replies would let the generated `spec.yaml` pass.
2. **Gate** (`archdef gate <gate>`, ADE18): ADA.R69 to ADA.R79, ADA.R109, ADA.R113, ADA.R122. Read
   `gate/<gate>-doubts.yaml` `raised` (written by `levels.Merger`) and `<gate>-lead.yaml`; merge, consolidation call
   (`prompts/consolidate.md`), spread, class, rank, consent list (`gate.full_form`), prepared edit per option checked
   by the checks, doubts file (`schemas/doubts.schema.json`), answers template, sample. Explorer on branch
   `wi-033-explorer` (`tools/explorer/explorer/inputs.py`, read only): write its inputs file (keys `thread`, `gate`,
   `levels`, `tree`, `tree_additions`, `graphs`, `passages`, `design_statements`, `doubts`, `answers`,
   `earlier_answers`, `ledgers`, `proposals`, `proposals_answers`, `rulings`, `checks`, `sample`, `specs`, `layout`,
   `bound`, `id_form`) and run `explorer build <inputs.yaml> --out <page> --report <report>` (configuration
   `explorer`); a fake explorer in tests.
   **G1 proposals section and template** (P5, D-6, D-10, D-11 and **D-12**, from the lead 2026-12-15):
   - one section per unit of a request file in `architecture/<thread>/requests/` (request files kept, never deleted
     or marked), from syr's `review/proposals-<section>.yaml`, which never changes after the propose run;
   - **D-12 point 2, with the lead's precision:** syr's applied state is a separate file
     `review/proposals-<section>.applied.yaml` (fields `g1_sha256`, `q0`), written only by
     `syr answers proposals --file`. The template **leaves out** a unit whose `.applied.yaml` holds `q0: y`, and
     **includes** a unit with no `.applied.yaml` or with `q0: n` (again with its hash line);
   - **D-13:** `.applied.yaml` also holds `questions_sha256`; leave a unit out only when `q0: y` **and**
     `questions_sha256` equals the SHA-256 of the current `review/proposals-<section>.yaml`; in every other case
     include it with its hash line. syr refuses a G1 file with no hash lines; `Q0n` applies nothing of the section;
   - template lines only: `#` headings, blank lines, `<section> Q<k><option>`, `<section> Q<k>: <text>`,
     `all: recommendation`; one `<section> Q0` per section; per section `<section> sha256: <first 12 hex of the SHA-256
     of review/proposals-<section>.yaml as written>`, in the same gate event;
   - L1 tests with a fake syr review folder: the template's sections equal the request-file units minus those with
     `q0: y`; a unit with `q0: n` included with its hash line.
3. **Answers** (`archdef answers <gate>`, ADE19): ADA.R80 to ADA.R86, ADA.R114, ADA.R121; `ledgers/applied-<gate>.yaml`
   with `approval` (`by: project authority` or `stand-in`, read by `cli.g1_applied`) **and, at G1, `snapshot`**
   (`levels.take_snapshot(cfg, store, <run folder>/snapshot-g1)`; the schema already holds it; tests use
   `test_ade11_12_pl_ps.g1_applied` as the stand-in until then).
   **`archdef answers G1-proposals`** (P4, D-7, D-9, D-10, D-11, **D-12 point 1**): *before* calling
   `syr answers proposals --file architecture/<thread>/answers/g1-proposals.md` (configuration `syr.command`), run
   every check that can refuse archdef's own part: the file committed and parsing in the agreed line forms; each
   section a unit of a request file of the thread, with its hash line; ADA.R96 tree clean in written paths; ADA.R120
   lock free (`<calls>/<thread>-levels.lock`, non-blocking try); the issues to answer exist. Then call syr: exit 1 on
   its refusal, nothing applied (D-7); "already applied" with exit 0 goes on. *After* syr's commit only read syr's
   recorded statuses and apply ADA.R104 (release only `approved`; `issue` keeps draft and releases nothing, the
   open-request issue cites syr's issue number from its `issues.md`, D-11; remove the allocation of a rejected
   proposal); a failure there resumes through syr's "already applied" path. Tests with a fake `syr` command
   (refusal, applied, already applied, an `issue` answer).
   **ADA.R104 as revised at 08e6f21 (lead, option a):** per request, not per unit: answer the issue of each request
   whose proposals are all `approved`, or whose answer is `covered_by` a live stated row (row cited), releasing its
   items; leave open every other request (a `draft` proposal, an answer `none`); remove the allocation of each
   rejected proposal. ADA.R122 unchanged: at G1 one doubt per unit grouping its open requests.
4. **Project run and commits** (ADE20): `gitops.commit` per driver event with the trailer of ADA.R95, wired into
   `run`, `place`, `gate`, `answers`, `compare`; in `cli.cmd_run` the commit goes **before** `lv.release()` (ADA.R120);
   ADA.R94, ADA.R96 tests on a temporary Git repository; under `--out` no commit; the lock test in a project run.
5. Reply schemas per call kind (`schemas/reply-<kind>.schema.json`, `Call.reply_schema`; a failing reply is a failure,
   ADA.R25; D-11: a request without `need` or `passages` fails). Add `syr.review` and `syr.command` to the
   configuration schema if absent.
6. `REUSE.md`: close §3, complete §5 "For the skill" (gate and answers exit codes and messages; the runbook order:
   config --check, inputs, place, sample reading, run system, gate G1, answers G1 and G1-proposals, run pl and ps,
   gate G2, answers G2, compare). Delete this file.

## Decisions and why

- First split's decisions stand (the `syr` agent's `Backends` imported; one generic reply form merged by key; one
  seeded drawer per stage).
- Snapshot outside the project (§2.3 has no snapshot file), recorded in the applied ledger (REUSE.md reading 10).
- Lock taken also around call-stage merges: the call stages write the tree additions too; without it the concurrent
  test lost the PS level's methods (reading 11).
- A hold issue of ADA.R59 also holds the item-less failures of its rule (generated files); other issues do not
  (reading 9).
- No advisor consulted.

## Next step exactly

Write `archdef/gate.py` starting with the G1 proposals section and template of item 2 (D-12 rules), with its L1 test
against a fake syr review folder, then the doubts pipeline of ADE18 on `gate/g1-doubts.yaml` `raised`.
