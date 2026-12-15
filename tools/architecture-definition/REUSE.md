# Reuse record: `archdef`, parts 1 and 2 of increment I3a

**Scope:** The trial tools of WI-033 (`soc-fpga-workdesk/WI-033-cw-injection-thread/trial/`) reused in part 1 of the architecture-definition package: what each became, what changed, the tests it passes (ADA.R101). The authority is the specification (`soc-fpga-engineering/agent/architecture-definition/specification.md`, ADA.R1 to ADA.R126). Where the trial differed from it, the package follows the specification and the difference is listed below.

**Run:** `uv run pytest` in this folder (tests in `tests/architecture-definition/`); `uv run archdef check --project ../../tests/architecture-definition/fixtures/project`, or the files one by one (`uv run archdef check <graph files> --inputs … --tree … --additions …`).

## 1. Trial files reused

| Trial file | Package module | What changed | Tests it passes |
|---|---|---|---|
| `model_io.py` | `archdef/model.py` | The level files only (decision ADA-05); the WI-029 one-file form is not read. The input form without `reconciled` entries. The `allocated` section of the system file (the allocation of a `SYR` item under its identifier) and the `used` section (hashes of the items used, AD §10) added. The product tree joined with its additions. | All four test files; `test_ade14_assembly.py` (split by level, leaves) |
| `arch_rules.py` (`tree_items`, `ps_pl_roots`, `is_ps_pl`, `Modules`) | `archdef/tree.py` | The approved file joined with `<thread>-tree.yaml` (items and fields by identifier) in memory. A PS–PL interface read at any level, by subtree. Type and instance elements by `instance-of` in place of the trial's field `instances` of a module. | All four test files |
| `graph_check.py` (schema, vocabulary, links, cycle, quote, tree-ref; `run`, `main`) | `archdef/checks/rules.py`, `archdef/checks/run.py`, `archdef/cli.py` (`check`) | The schemas of AD §7 (below). A quote anchor checked against its passage record. A failure held only by an open issue that names the rule in its field `check` and concerns the item; the trial held an allocation failure by any open issue. The second table of AD §8 added. Exit 2 on a failure (ADA.R16). | `test_ade1_seeded_faults.py`; `test_ade17_compare_and_cli.py` (`check` alone, exit 0, 1 and 2) |
| `arch_rules.py` (rules 2 to 28, `info_cases`) | `archdef/checks/rules.py`, `archdef/checks/products.py` | Allocation by `allocated-to` (P-1) in place of the field `element`. The leaves of a stated requirement, and the rule for two targets at level pl or ps. `governs` added. The HSI by class `full`, `reference` or `none` (P-2). `tree-form` also covers type and instance elements, the functions of a PS component and the instance sets; the trial's rules `instances` and `module-instances` are folded into it. `derivation` also covers parameters. `step-call` also covers the functions of a PS component and the system form of a step. New rules: `hsi-coverage` and `decision-fields` with the evidence anchor of an option. `info_cases` reads `allocated-to` and `governs`. | `test_ade1_seeded_faults.py` (every rule) |
| `seed_faults.py` (28 faults) | `tests/architecture-definition/test_ade1_seeded_faults.py` | The faults carried to the fixture of evaluation §3.1. Trials 21 and 28 changed to instance elements. Trial 22 carried as `link-kind`. The new faults of evaluation §3.2 added, for 65 faults over 41 rules. Each fault runs on its own copy in memory, not as a file copy. | Itself |
| `views_arch.py` (`View`, `v_pl`, `v_clocks`, `v_modes`, `v_budgets`) | `archdef/generate/views.py` | Only the views the explorer page does not show (§3.7). Allocation read from `allocated-to`. The PL structure shows the type and instance elements and the port signals of each end. The trial's fallback of reading facts by pattern from the text of items is removed: what no field holds is an exception. | `test_ade16_generators.py` (views); `test_ade1_seeded_faults.py` (`empty-view`); `test_ade17_compare_and_cli.py` (byte-identical) |
| `views_dupcheck.py` | `archdef/checks/products.py` (`fact-stated-twice`) | Extended from the Markdown files to the text of the model items, as AD §8 states. Register widths and offsets come from the register lists. Generated files are skipped. | `test_ade1_seeded_faults.py` (both faults of the check) |
| `spec_gen.py` (`Gen`) | `archdef/generate/spec.py` | Port signals, widths and the oracle come from fields. The trial read them from the text of requirements (MF-46). The instances (P-6 d). The range of a parameter. Placed requirements and held requirements are left out and listed in the trace file (P-5). Allocation by `allocated-to`. The base address of each instance is a parameter. A requirement on one instance names it. | `test_ade16_generators.py`; `test_ade1_seeded_faults.py` (`spec-schema`, `spec-trace`, `specification-marks`) |
| `ids.py` | `archdef/ids.py` | The trial drew with `secrets`. The drawer is now seeded and its sequence fixed per seed (ADA.R6, ADA.R7), as `tools/syr/syr/ids.py` does; that file was read, not imported. The namespace of ADA.R7 replaces the paths on the command line: the configured files, the `syr` namespace files, the agent's own files, and the base and open run branches through `git show`. | `test_ade14_assembly.py` (identifiers, run branch) |
| `a4/compare.py`, `a4/render.py` | `archdef/compare.py` | Rewritten. The trial compared two models and their build logs in its work tree. The command reads the selection and the model, lists what is not placed and what is not reused with its reason, and generates no judgement (ADA.R68). The loss count of ADA.R65 is a function. | `test_ade17_compare_and_cli.py` (compare); `test_ade16_generators.py` (losses) |
| `schema/graph.schema.json`, `schema/product-tree.schema.json` | `archdef/schemas/graph.schema.json`, `product-tree.schema.json`, `tree-additions.schema.json`, and `input`, `doubts`, `design-statements`, `placed-outcomes`, `applied`, `pieces` | The fields of AD §7 (ADA.R50): `basis` `derived` or `placed`, `allocated-to`, `governs`, the HSI class with its fields, `functions`, and `instance-of` with the fields of an instance. Level files only. A `$id` per form, with references across forms through a registry. Added tree fields are checked against the item schema. | `test_ade14_assembly.py` (each field accepted, an unknown one refused); `test_ade1_seeded_faults.py` (`schema`) |
| `schema/plm-spec.schema.json` | `tests/architecture-definition/fixtures/project/plm/spec.schema.json` | A made-up schema in its form. Like the real one, it has no instances section and no candidate mark. | `test_ade16_generators.py` |

Not reused in part 1 (see §4 for part 2): `tree_check.py`, whose rules for PL and PS reach the package through `arch_rules.py`; its checks of the approved file (system of interest, parents, documents, sources) belong to `SYR`, and the file is read only here (ADA.R5). `passages.py`, `syr_input.py`, `runconfig.py`, `run_call.py`, `sya.py`, `plr.py`, `swr.py`, `a1/`, `a3c/`, `a4/compare_models.py`, `a4/judgement_tables.py`, `mockups/` and the trial's `fixtures/` and `tests/` are not reused either: they belong to part 2 (§3), or the package has its own made-up fixture (evaluation §3.1).

Written new, with no trial code behind them: `archdef/common.py`, `archdef/forms.py` and `archdef/cli.py`, which follow the conventions of `tools/syr/` (read, not imported, see §2 item 12); `archdef/store.py`; `archdef/assembly.py`; `archdef/generate/listings.py`. The package has no code dependency on `tools/syr/`. Part 2 adds one, for the call adapter of the `syr` agent once it is on `main` (decision ADA-06).

## 2. Differences from the trial

Where the trial and the specification differ, the specification wins.

1. **Identifiers.** The trial drew them unseeded with `secrets`. The package draws them seeded and avoids the whole namespace of ADA.R7, open run branches included (ADA.R6, ADA.R7).
2. **Holds.** The trial counted any open issue that concerned an item as holding it. The package counts a failure as held only when an open issue names that check and concerns the item. An answered issue holds nothing (ADA.R51, ADA.R60).
3. **Allocation.** The trial read the field `element`. The package reads `allocated-to`, takes the allocation of an inner node and a stated requirement from their leaves, and allocates the interaction of the PS and the PL to their interface (ADA.R53, ADA.R105).
4. **HSI.** The trial checked one form. The package checks three classes, and checks `hsi-coverage` against the type element of an instance (ADA.R106, ADA.R107).
5. **Instances.** The trial kept a field `instances` on a module. The package uses type and instance elements linked by `instance-of`, and renders a module from its type element and the ends of its instances (ADA.R50, ADA.R63, ADA.R126).
6. **`spec.yaml`.** The trial took widths, ports and the oracle from the text of requirements. The package takes them only from fields. A width that only a text states is absent, and `spec-schema` fails (ADA.R63, ADE16).
7. **Left out.** The trial rendered placed requirements and held requirements. The package leaves them out and lists them in the trace file (ADA.R64, P-5).
8. **Views.** The trial wrote the context, allocation and interface views and read facts by pattern from the text of items. The package writes only the views of ADA.R62, from fields, each opening with its exceptions.
9. **Fact stated twice.** The trial looked only in Markdown. The package also looks in the texts of model items (AD §8).
10. **Comparison.** The trial generated judgement tables. The package lists each difference with its reason and generates no judgement (ADA.R68).
11. **Graph format.** The trial also read the WI-029 one-file format. The package reads level files only; an item in the other form fails `schema` (ADA-05, evaluation §3.2).
12. **Exit statuses.** The trial exited 1 on any failure. The package exits 0 when done, 1 on an error and 2 on a check failure (ADA.R16).

## 3. Left for part 2: state

Part 2 closes the rows of this list as it builds them; `HANDOFF.md` holds the order of what remains.

| What | Requirement | State |
|---|---|---|
| Configuration schema, `archdef config --check`, paths, SHA-256 of the inputs read, call records outside the work tree | ADA.R8 to ADA.R11 | Done: `config.py`, `schemas/config.schema.json`; `test_ade8_config.py`, `test_ade2_4_calls.py` (parallel 12 refused) |
| Input adapter, readers `syr-agent` and `pilot`, gating | ADA.R12 to ADA.R15 | Done: `inputs.py`; the fixture SYR output in both forms (`fixtures/project/syr/out/`, `syr/pilot/`); `test_ade9_inputs.py` |
| Calls: issuer, adapter, prompts, log | ADA.R17 to ADA.R33, ADA.R100 | Done: `calls.py` (the `syr` agent's `Backends`, `read_stream`, `parse_reply` used; `cli` and `fake` extended for ADA.R17, ADA.R19, ADA.R22), `prompts/`; `test_ade2_4_calls.py`, `test_ade5_6_7_12_levels.py`, `test_ade21_constraints.py`. Reply schemas per call kind: one generic reply form, checked by the merge, not yet a JSON schema per kind |
| Placement (`archdef place`) | §3.3 | Done: `place.py`, `prompts/place.md` (form "placement"), recorded replies `fixtures/replies/place/`; `test_ade10_placement.py` |
| Levels | §3.4 | The three levels run end to end on recorded replies (`fixtures/replies/system/`, `pl/`, `ps/`); snapshot of G1 (ADA.R43), field ownership of a PL module (ADA.R44), lock (ADA.R120), ADA.R111 refusal, the `compare` stage call (ADA.R65), ADA.R46 to ADA.R48, ADA.R105, ADA.R112, ADA.R116, ADA.R49: `test_ade11_12_pl_ps.py`, `test_ade13_requests.py`. Built, no fixture case yet: ADA.R119 (placed choice kept with a doubt, `Merger.merge`), ADA.R40 outcomes `same`/`another` (`Merger.opscen_outcome`), ADA.R118 outcome ledger per placed piece at a level |
| Wiring of the assembly functions | ADA.R51 to ADA.R54, ADA.R105, ADA.R110, ADA.R126 | Done in the `assemble` and `prepare` stages; `allocate_system` called on an `alloc` reply with `interaction: true` |
| Keymap of a run folder | ADA.R7, ADA.R6 | Done: `keymap.json` of the run folder (`levels.Merger`) |
| Corrective calls, hold issue per rule, pruning | ADA.R57 to ADA.R59 | Done: `correct.py`, the text of each rule in `prompts/rules.md`; `test_ade15_corrective.py` |
| `check/failures.yaml` | ADA.R61 | Done: by rule, then `written` and `placed` apart, each held failure under the cause of its issue; information cases printed |
| Compare stage call | ADA.R65 | Done: `Level.compare_stage`, `compare/losses.yaml`; `test_ade11_12_pl_ps.py` (a claimed fix not in the regenerated `spec.yaml` counted not fixed) |
| Gate, answers | §3.8, §3.9 | Not built |
| Run folders | ADA.R4 | Done: `calls.RunFolder` |
| Fixture parts that part 2 reads | Evaluation §3.1 | SYR output in both forms and the recorded replies of the system level done; proposals, the replies of placement and of the PL and PS levels, the doubts of a stale premise, a ruling and a note not yet |
| Skill | ADA.R1, ADA.R3 | Part 3 |

## 4. Part 2: trial files reused and new modules

| Trial file | Package module | What changed | Tests |
|---|---|---|---|
| `runconfig.py` | `archdef/config.py` | A schema for the fields of §2.4; the checks of ADA.R8 and ADA.R11 | `test_ade8_config.py` |
| `syr_input.py` (`SyrOutputAdapter`, `PilotAdapter`) | `archdef/inputs.py` | One reader per form kept; the `syr-agent` reader added; the pilot's review page not parsed (each finding takes the recommendation of its reconcile reply, the rule of the answers file checked present); the writer writes the input form of the package; quote anchors with the passage identifier by script, the passage found by section, prefix and exact text | `test_ade9_inputs.py` |
| `run_call.py` | `archdef/calls.py` | Replaced as specification §4 states: the `syr` agent's adapter used for its backends and parsing; logging by the issuer, one writer; partial usage; split, retry, parallel, bounds as warnings, resume, dry run | `test_ade2_4_calls.py` |
| `sya.py`, `plr.py`, `swr.py`, their prompt templates | `archdef/levels.py`, `archdef/prompts/` | One driver, the stage table of ADA.R41; one generic reply form merged by key with a seeded drawer and a keymap; the forms and one example per kind in each request; the trial's templates not copied (written new from the stage descriptions of ADA.R41, no project text) | `test_ade5_6_7_12_levels.py` |
| `a1/hold_failures.py` | `archdef/correct.py` | One hold issue per rule that states the check (`check: [rule]`), pruned after each assembly | (ADE15: to write) |
| — | `archdef/requests.py`, `archdef/gitops.py` | New | `test_ade5_6_7_12_levels.py` (request closed by a live row, one left open) |

Readings taken in part 2 (passages found unclear):

1. ADA.R11 "the SHA-256 of each source and input file it reads": the `SYR` files the input adapter read, recorded in `inputs/manifest.yaml`, and `existing.sha256` where given.
2. ADA.R112 "covers its obligation": a script cannot judge coverage; a request closes where its call names a candidate (`row`) that is a live stated row or an approved proposal. A cited passage alone closes nothing.
3. PS component (Y2): the classes `service` and `given` are PS components; `flow-layer`, `register-access-layer` and `driver` are not.
4. A port with no interface requirement takes its verification method from the port's field `verification` (no default, Y8).
5. The type element of a module with instances is placed under the configured `thread.pl` where the tree does not yet show a single PL (a fresh thread: the PL has no `pl` child before the system level).
6. The design-statement ledger: a passage that a stated requirement, a parameter or an issue of `SYR` cites is covered by it, written by the script at `assemble`; every other passage and every ruling takes its outcome from the `design` call.
8. Checks of the PL products at the system level: `spec-schema`, `spec-trace`, `specification-marks` and `empty-view` are not run at the `check` stage of the system level, where the products of the PL level cannot yet have content (`correct.NOT_AT`).
9. A failure that names no item (a generated file) is held by the hold issue of ADA.R59 of its rule, which concerns the thread's PL element (`checks/run.holders`).
10. The snapshot of ADA.R43: §2.3 holds no snapshot file, so the snapshot is copied into the run folder of `archdef answers G1` (outside the project) and its folder and the SHA-256 of each file recorded in `ledgers/applied-g1.yaml` under `snapshot` (`levels.take_snapshot`, `snapshot_of`). The PL and PS levels read the system graph and the input form from it and never write the system graph.
11. ADA.R120: the lock is a file lock `<calls>/<thread>-levels.lock`, held from `assemble` to the end of the level (released by `cli.cmd_run` after the summary, later after the commit), and taken briefly around the merge of each call stage, since the call stages also write the tree additions; only the long holds are recorded in `run.json` `lock`.
12. Placement: a piece rests on a retired ground where the version string of `existing.retired` is in its text; a piece the call holds is placed and held; an item with no element named is held by an issue at level `system` that states the check `selection-coverage` (the piece lacks its container and level).
13. Proposals in a project run: without `stand_in`, the `proposals` stage reads the answers syr recorded for each unit from `<syr.review>/proposals-<unit>.yaml` where the configuration names `syr.review` (not yet in the configuration schema); otherwise it does nothing (ADA.R45).
7. Resume (ADA.R31): the stages recorded finished, in order, are skipped where the files of the thread equal the outputs recorded for the last of them; otherwise the level runs from its first stage, its recorded replies not issued again.

## 5. For the skill

The facts part 3 needs, as built so far (complete when the work split ends):

| Command | Does | Exit codes and messages |
|---|---|---|
| `uv run archdef config --check --project <p> [--out <o>]` | ADA.R8, ADA.R11 | 0 "configuration of <thread>: valid; ..."; 1 "configuration check failed (ADA.R11, ADA.R8):" with one line per failure, naming the field, file or path |
| `uv run archdef inputs --project <p> [--out <o>]` | The input adapter | 0 "wrote the input form: n stated requirements, ..."; 1 "items of the thread not approved at their items gate of SYR (ADA.R15)" listing the items (project run), or "the reader pilot is for evaluation mode only (ADA.R13)" |
| `uv run archdef run <system\|pl\|ps> --project <p> [--out <o>] [--dry-run] [--from <stage>] [--only <call>...] [--backend cli\|replay:<map>\|fake:<script>] [--fresh]` | The stages of the level | 0 done, the summary path printed (`summary: <run folder>/summary.md`), warnings of ADA.R27 in it and on the output; 1 refused before any call (configuration, method not approved in a project run, ADA.R42 for `pl`/`ps`, branch or dirty path ADA.R96); 4 a call failed twice or could not be split, `stop.md` in the run folder |
| `uv run archdef check`, `generate`, `compare` | Part 1 | As part 1: check 0, 2 on a failure, 1 on an unreadable input |
| `uv run archdef place --project <p> [--out <o>] [--dry-run] [--backend …] [--fresh]` | Placement (§3.3) | 0 done, `summary: <run folder>/summary.md`, the sample at `architecture/<thread>/placement/sample.yaml` for the lead's reading; 1 refused before any call (configuration, no `existing.selection`, ADA.R94, ADA.R96); 4 a call failed twice |
| `archdef gate`, `answers` | Not built | 1 "not built yet" |

Paths of the call records: `<calls>/<thread>-<command>-<n>/` (commands `place`, `run-system`, `run-pl`, `run-ps`), the lock `<calls>/<thread>-levels.lock` (`calls` of the configuration, outside the project's work tree): `run.json`, `keymap.json`, `calls/<name>.request.md`, `.reply.md`, `.stream.jsonl`, `.yaml`, `calls/usage.jsonl`, `summary.md`, `stop.md`, `dry-run/` with `sizes.json` (expected summed tokens, an estimate). Resume: run the same command again; the last run folder of the command that is not complete is reused, its finished stages and recorded replies kept (`--fresh` starts a new run folder).
