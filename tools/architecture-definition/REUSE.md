# Reuse record of the trial tools (ADA.R101, ADE22), part 1 of increment I3a

Trial: `soc-fpga-workdesk/WI-033-cw-injection-thread/trial/`. Package: `archdef/`. Tests: `tests/architecture-definition/`
(`uv run pytest` in this folder). Where the trial and the specification differ, the specification wins; each difference is a
row below or a line under "Differences".

## Reused trial files

| Trial file | Package module | What changed | Tests it passes |
|---|---|---|---|
| `model_io.py` | `archdef/modelio.py` | The WI-029 format (level on each item) is no longer read; the revised format only; the SYR input reader kept as it was; `write_level_files` added | `test_ade1_seeded_faults.py` (every check reads through it); `test_ade14_assembly.py` (`set_issue_levels`, `set_basis`) |
| `runconfig.py` | `archdef/config.py` | Renamed; the `--config` argument helper dropped; validation against a schema (ADA.R11) is part 2 | `test_ade1_seeded_faults.py` (pointer documents of rule `pointer-choice`) |
| `ids.py` | `archdef/ids.py` | `secrets` replaced by a generator seeded with the run's seed (ADA.R6, ADA.R7); the namespace read from the configured globs and from Git branches; a keymap keeps one identifier per key | `test_ade14_assembly.py::test_identifiers_are_drawn_unused_in_the_namespace_and_refused_on_another_run_branch`, `test_the_instance_elements_of_the_thread_...` |
| `schema/graph.schema.json` | `archdef/schemas/graph.schema.json` | Legacy format and SYR chapter fields dropped; `thread`; `basis` derived and placed; `allocated-to`, `governs`, `range`, `check`, `cause`, `rev`, `used-rev`, `ears`, `cycle_bound`, `title` (ADA.R50, ADA.R59, ADA.R61, MF-46); a parameter may `derives-from` (MF-59); `element` no longer required on an interface requirement or an allocation decision; step `instance` | `test_ade14_assembly.py` (each field accepted, an unknown one refused); every test of `test_ade1_seeded_faults.py` |
| `schema/product-tree.schema.json` | `archdef/schemas/product-tree.schema.json` | `instance-of`, `role`, `base-address`, `parameters` (instance element), `functions`, `component`, `signals`, `oracle`, `protocol`, `version`; `hsi.class`, `ext-ref`, `reason`, `exclusions`; the trial's `instances` field dropped (the instance elements replace it); validated by the check `schema` (the trial validated it in `tree_check.py` only) | as above |
| `schema/plm-spec.schema.json` | `archdef/schemas/plm-spec.schema.json` | None (the fixture schema, in the form of the real one) | `test_ade1_seeded_faults.py` (`spec-schema`, `spec-trace`, `spec-marks`); `test_ade16_17_generators.py` |
| `graph_check.py` | `archdef/checks/graph.py`, `archdef/checks/runner.py` | Links `allocated-to`, `governs`; quote check on passage records (the HTML parser is the input adapter's, part 2); the `coverage` check of an SYR chapter dropped; what an open issue holds decided centrally by the runner (ADA.R60: the issue's `check` field), not per check; exit 2 on failures (ADA.R16); a failures record by rule and holding cause (ADA.R61); stale links as information | `test_ade1_seeded_faults.py` (all), `test_archdef_check_runs_alone_on_the_fixture_and_exits_2_on_a_failure` |
| `arch_rules.py` | `archdef/checks/rules.py` | `allocation` on `allocated-to` with the leaf rule and the one-target rule (P-1); `hsi` with its class (P-2); `hsi-coverage` new; `tree-form` for instance elements, functions, keys and the instance references (P-3, P-6 d); `derivation` on parameters (MF-59); `decision-fields` on `criteria`; `step-call` on functions and the system step (`via` at an end, no `call`); `method` on functions; `module-instances` dropped | `test_ade1_seeded_faults.py` |
| `seed_faults.py` | `tests/architecture-definition/test_ade1_seeded_faults.py` | Faults 1 to 28 carried or changed (as evaluation 3.2 lists); the new faults of 3.2 added; run in process on a copy of the fixture, not by a subprocess; the check that every rule has a fault | `test_ade1_seeded_faults.py` |
| `tree_check.py` | not a module | Its tree rules are `run_tree` of `rules.py`; its PDF and guide-list checks belong to `SYR` (the product tree of the thread has none) | `test_ade1_seeded_faults.py` |
| `views_arch.py` | `archdef/generators/views.py` | Only the four views of ADA.R62 (PL structure and dataflow, clocks and resets, modes and states, budgets); the PL view shows type and instance elements; written through `Writer`; the explorer's views dropped | `test_ade16_17_generators.py::test_each_view_...`, `test_a_view_with_no_content_is_reported_empty` |
| `views_dupcheck.py` | `archdef/checks/products.py` (`check_fact_twice`) | Also reads the text of the model items and the register width; a requirement is read against the parameters it `uses` | `test_ade1_seeded_faults.py` (`fact-twice` faults) |
| `spec_gen.py` | `archdef/generators/spec.py` | Rewritten from fields (MF-46): the trial read widths, protocol, EARS form, cycle bound and oracle from requirement text; type and instance elements; candidates in the trace file; range; instance parameters and base address | `test_ade16_17_generators.py` (the spec tests), `test_ade1_seeded_faults.py` (`spec-*`) |
| `a4/compare.py`, `a4/render.py` | `archdef/generators/compare.py` | Rewritten on the capability's files (the trial reads a Git work tree, a build log and trial prompts); no judgement generated; `losses_fixed` (ADA.R65) | `test_ade16_17_generators.py::test_compare_...`, `test_a_loss_is_counted_...` |
| `passages.py` | not reused in part 1 | The quote check reads passage records; the HTML parser is part 2 (input adapter) | none |
| `plr.py`, `sya.py`, `swr.py`, `run_call.py`, `syr_input.py`, `a1/*`, `a3c/*` | not in part 1 | Calls, stages, placement, input adapter, gates: part 2 | none |

Written new (no trial file): `archdef/assembly.py` (ADA.R51 to ADA.R54, ADA.R59, ADA.R105, ADA.R110, ADA.R126),
`archdef/common.py` (`Writer`, ADA.R4, ADA.R5), `archdef/checks/products.py` (the checks of the generated work products and
ledgers), `archdef/generators/listings.py` (ADA.R66, ADA.R67), `archdef/cli.py`.

## Differences from the trial, by the specification

- `allocation`, `hsi`, `tree-form`, `derivation`, `step-call`, `method`, `decision-fields`: see the table (ADA.R55, P-1 to P-6).
- Held (ADA.R60): an open issue holds a failure only by its `check` field naming the rule; the trial held a failure by any open
  issue that concerned the item.
- The trial's exit status 1 on failures is 2 (ADA.R16).
- The vocabulary fault "a field of AD 7 with a value outside its vocabulary" fails the rule `vocabulary`, not `schema`: the
  schema check leaves enum errors to `vocabulary`, as the trial does. Evaluation 3.2 lists it on the row `Schema`.

## Decisions the specification leaves open, taken here (each to be confirmed)

- Representation of `signals` "on the end" of an interface: a map from the identifier of the end to its signal list, on the
  interface (`signals: {<end>: [...]}`). The width is the identifier of a parameter.
- Reference to an instance in an instance set of a scenario: `<module key>/<instance element key>`; a step's `instance` names
  the instance element. The check `tree-form` fails where the instance element is not `instance-of` the module.
- A PS component is an element at level `ps` with `component: {class: service | computation | given}`.
- `hsi-coverage` accepts an exclusion in `hsi.exclusions` (register and reason) or an open issue that states the check; a
  "decision" that states why is not read (no form for it in AD 7).
- The highest level of an issue (ADA.R52) is ordered system, pl, ps.
- Forms of the ledgers, the doubts file and the pieces file are the package's own (specification 2.3 names the files, explorer
  4.4 the fields of a doubt); the fixture holds a doubts file of 6 doubts and 40 pieces.

## Left for part 2

| Requirement | What is left |
|---|---|
| ADA.R1 (Skill, Call issuer, Call adapter, Input adapter, Placement, Gate, Answers, Prompts, Project configuration) | Everything but the package skeleton, Assembly functions, Checks, Generators, Schemas, Tests |
| ADA.R2, ADA.R3, ADA.R8 to ADA.R11, ADA.R16 (commands other than `check`, `generate`, `compare`) | The stages and commands; `archdef config --check` and the configuration schema (ADA.R11); `check` exits 2 (built) |
| ADA.R7 (the run branch reading in a project run) | The functions read branches (`ids.used_ids`, `refused_on_branches`); wiring to `git.branch` and the configuration is part 2 |
| ADA.R54 | `next_issue_number` takes the texts of the issues files; reading them from the configured files and branches is part 2 |
| ADA.R59 | `hold_failures` is built; the corrective call (ADA.R57, ADA.R58) and the stage that calls it are part 2 |
| ADA.R100 | No prompt exists yet; the test asserts none holds a marker and that the folder is empty; the SHA-256 of each prompt in the log is part 2 |
| ADA.R126 | `instance_elements` is built; the `prepare` stage that calls it and writes the tree is part 2 |
| ADA.R65 | `losses_fixed` is built; the compare call and the stage are part 2 |
| ADA.R6 | Byte-identical writing is tested for the generators; the ledgers and the graph files are written in part 2 |
| Fixture (evaluation 3.1) | Part 1 holds the model, the tree, register lists, passages, the ledgers, 40 pieces and outcomes, a doubts file of 6 doubts; the SYR output in both forms, the recorded replies of every stage and the 20-doubt file with its cluster, stale premise and consent list are part 2 |
