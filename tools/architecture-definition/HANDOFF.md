# Handoff: I3a part 2 of WI-033 (`archdef`), work split after about 120 tool calls

Brief: `soc-fpga-workdesk/WI-033-cw-injection-thread/briefs/i3a-2-driver.md`. Branch `wi-033-arch`, working tree
`worktrees/wi-033/soc-fpga-agent-arch-a`. Read this file first, then `REUSE.md` §3 to §5. Delete this file in the last
commit when everything is done.

## Done, with commits

| Commit | What |
|---|---|
| `03ab8d6` | Defects Y1 to Y12 of the blind reading of part 1 and the common `evidence` defect: EARS pattern, condition, title and cycle bound as fields (`ears`, `title`, `cycle_bound`), the test compares `control`; PS component by class (`service`, `given`); `owner: PLA` on written instance elements, tested by `tree-form`; clocks from the instance elements; no made-up defaults in `spec.yaml` (verification, protocol, direction, testplan from fields; `testplan` a field of the type element); selection coverage of placed and excluded pieces; `evidence` without a passage index; RAL lists the whole register list; `keymap.yaml` in the default namespace; `ext-ref`; software component specification with parent, given software and version (`depends-on`, `version`), budgets, testplan; AD §7 information cases seeded, the state case read from `ears` |
| `fe5732a` | `config.py` and `schemas/config.schema.json`, `archdef config --check` (ADE8); `calls.py`, the issuer around the `syr` agent's adapter (ADE2 to ADE4); `inputs.py`, readers `syr-agent` and `pilot`, the fixture SYR output in both forms, `archdef inputs` (ADE9); `syr` as a path dependency of the package (`pyproject.toml`, `uv.lock`; `tools/syr/` unchanged) |
| `dc95f9a` | `levels.py` (the system level end to end on `replay`), `prompts/`, `requests.py`, `correct.py`, `gitops.py`, `archdef run`; recorded replies `fixtures/replies/system/` (ADE5 to ADE7, ADE12 system part) |
| (this commit) | `test_ade21_constraints.py`; `REUSE.md` §3 to §5; this file |

Test state: `uv run pytest` 183 passed. Markers check: empty. `tools/syr/` unchanged against `main`.

## Remaining, in order

1. **ADE15** corrective calls: tests on `fake` corrective replies (one that fixes, one that changes a type, one that
   fails again; reassembly pruning the hold issue; an unrelated open issue holding nothing). `correct.py` is built,
   untested; it marks a pruned hold `superseded`; the hold issue is found by `check: [rule]` and its text "The check".
   `failures.yaml`: split by holding cause and placed pieces apart (ADA.R61) is minimal; finish it.
2. **ADE13 / ADE40 system part**: proposals in the fixture `SYR` output (`draft` ones, read in project-run mode
   without a stop, `inputs.answering_proposals` reads `proposals` of the request files); `stand_in` match calls (the
   `proposals` stage in `requests.py` is built, untested); ADA.R104 after the proposals' answers; ADA.R105: pass the
   `alloc` reply's `interaction: true` to `assembly.allocate_system` in `Merger.merge` (now the reply's targets are
   taken as given); a request found only by its passage left open, its unit confirmed; one open-request issue per
   unit (done, test it); ADA.R116 (a step whose callee is not declared held by a gap issue naming the method);
   ADA.R49.
3. **Placement** (`archdef place`, `place.py`, ADE10): from `existing.selection` and the pinned copy; exclusions by
   script from `existing.exclude` and `existing.retired` (ADA.R35); one call per batch of pieces (`prompts/place.md`);
   outcomes into `placement/pieces.yaml`; level of an item without one from its piece's element (ADA.R117); placed flow
   step callee as a draft method (ADA.R115); fixes and link moves (ADA.R37); one hold per level, element and cause
   (ADA.R38); `placement/sample.yaml` of 30 pieces by seed (ADA.R39). Trial reference `trial/a1/`. Recorded replies
   of placement in `fixtures/replies/place/`.
4. **PL and PS levels** (ADE11, ADE12, ADE40): recorded replies for every stage of `STAGES["pl"]` and `STAGES["ps"]`
   on the fixture after a G1 applied in evaluation mode; snapshot of the system level at the G1 application with
   hashes (ADA.R43); ADA.R44 field-by-field assembly of `methods`; the lock of ADA.R120 (a file lock in the calls
   folder from `assemble` to the end of the level's last event) and both orders giving the same tree; ADA.R118,
   ADA.R119 (the placed choice kept, with a doubt); ADA.R40 `opscen` outcomes and ADA.R111; the `compare` stage call
   (ADA.R65) using `compare.count`.
5. **Gate** (`archdef gate <gate>`, ADE18): ADA.R69 to ADA.R79, ADA.R109, ADA.R113, ADA.R122. Read
   `gate/<gate>-doubts.yaml` `raised` (the calls' doubts, written by `levels.Merger`) and `<gate>-lead.yaml`; merge,
   consolidation call (`prompts/consolidate.md`), spread, class, rank, consent list (`gate.full_form`), prepared edit
   per option checked by the checks, doubts file in the form of `schemas/doubts.schema.json`, answers template, sample.
   **Explorer** (lead, 2026-12-15): the explorer is on branch `wi-033-explorer` (tip b47c203, working tree
   `worktrees/wi-033/soc-fpga-agent-explorer`, `tools/explorer/explorer/inputs.py`, read only). `archdef gate` writes
   its "inputs file" (keys `thread`, `gate`, `levels`, `tree`, `tree_additions`, `graphs`, `passages`,
   `design_statements`, `doubts`, `answers`, `earlier_answers`, `ledgers`, `proposals`, `proposals_answers`,
   `rulings`, `checks`, `sample`, `specs` [{spec, trace}], `layout`, `bound` {full_form, words, major_words, groups,
   class_threshold}, `id_form`; paths relative to the inputs file's folder) and runs
   `explorer build <inputs.yaml> --out <page> --report <report>` (configuration `explorer`, the argv prefix, already
   in the schema). Tests: a fake explorer command, or skip when the package is absent.
   **G1 proposals** (syr interface agreement P4, P5, D-6, D-7, D-9, D-10, D-11): the G1 proposals section and the
   template `answers/g1-proposals.md` cover exactly the units of the request files in `requests/`, each from syr's
   `review/proposals-<section>.yaml`; the template holds only `#` headings, blank lines and answer lines
   `<section> Q<k><option>`, `<section> Q<k>: <text>`, `all: recommendation`; one `<section> Q0` per section; per
   section one line `<section> sha256: <first 12 hex of the SHA-256 of review/proposals-<section>.yaml as rendered>`
   written in the same gate event. L1 test: the template's sections equal the set of request files.
6. **Answers** (`archdef answers <gate>`, ADE19): ADA.R80 to ADA.R86, ADA.R114, ADA.R121; `ledgers/applied-<gate>.yaml`
   with an `approval` mapping (`by: project authority` or `by: stand-in`): `cli.g1_applied` already reads it for
   ADA.R42. **`archdef answers G1-proposals`**: commit check of the file (D-9), run `syr answers proposals --file
   architecture/<thread>/answers/g1-proposals.md` (configuration `syr.command`) first; exit 1 on its refusal and apply
   nothing (D-7); "already applied" with exit 0 goes on; then ADA.R104 from the statuses syr recorded, releasing only
   proposals `approved` (D-10: `issue` keeps them draft, releases nothing); the open-request issue of a proposal syr
   answered `issue` cites the syr issue number from syr's `issues.md` (D-11). Test with a fake `syr` command.
7. **Project run and commits** (ADE20): `gitops.commit` per driver event with the trailer of ADA.R95 (run id, driver
   revision, prompt SHA-256s, model, effort, seed, summed tokens, run folder) wired into `run`, `place`, `gate`,
   `answers`, `compare`; ADA.R94 and ADA.R96 tests on a temporary Git repository; under `--out` no commit.
8. Reply schemas per call kind (specification §2.1 "Schemas ... each reply form"): now one generic form; write
   `schemas/reply-<kind>.schema.json` and pass them as `Call.reply_schema` (a reply failing it is a failure, ADA.R25;
   D-11: a request without `need` or `passages` fails).
9. `REUSE.md`: close §3, complete §5 "For the skill" (each command's exit codes and messages, the runbook order:
   config --check, inputs, place, sample reading, run system, gate G1, answers G1 and G1-proposals, run pl and ps,
   gate G2, answers G2, compare). Delete this file.

## Decisions and why

- The call adapter: the `syr` agent's `Backends` (its `--backend` parsing, `replay`, `read_stream`, `parse_reply`,
  `FLAGS`) is imported, not copied (ADA-06, brief source 6); its `Adapter.issue` and log are not used, because the
  log of ADA.R18 to ADA.R20 belongs to the issuer (specification §9 gap of SYRA.R12). `cli` and `fake` are extended in
  a subclass for `DISABLE_PROMPT_CACHING=1`, the time-out of the call kind and the partial usage of a time-out.
- One generic reply form for every call kind, merged by key (`levels.Merger`): the trial's per-level scripts shared
  their merge; a key of a reply is scoped by its call name, and `keymap.json` gives the same identifier to the same key
  on a rerun. Tree items use `ref` as their reply key, since `key` is a field of a PL module.
- Identifiers drawn by one seeded drawer per stage, avoiding the namespace plus every identifier in the files under
  `--out` and in the keymap, so that the stages of one run never collide.
- No advisor consulted.

## Next step exactly

Write `tests/architecture-definition/test_ade15_corrective.py` on the `fresh` fixture of
`test_ade5_6_7_12_levels.py`: break one recorded reply (e.g. a decision without `summary`) so that `decision-fields`
fails at `check`, give a `fake` map (`--backend fake:<file>`, entries with `backend: replay` for the others, since
`Backends.backend_of` reads a per-call `backend`) for `system-corrective-decision-fields`, and assert the content of
ADA.R57 in its request, then continue with item 2 above.
