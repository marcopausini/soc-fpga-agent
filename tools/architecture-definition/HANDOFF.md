# Handoff: I3a part 1 (variant B), session 1

Brief: `soc-fpga-workdesk/WI-033-cw-injection-thread/briefs/i3a-1-port.md`. Branch `wi-033-arch-b`.

## Done (commit 03653c2 and the one that adds this file)

- Package `archdef` (`tools/architecture-definition/`, `uv run archdef`): `common` (Writer), `config`, `modelio`, `ids`, `assembly`,
  `schemas/` (graph, product-tree, PLM spec), `checks/` (`graph`, `rules`, `products`, `runner`), `generators/` (`views`, `spec`,
  `listings`, `compare`), `cli` (`check`, `generate`, `compare`; the part 2 commands exit 1).
- Tests (`tests/architecture-definition/`): 103, ADE1 (66 seeded faults, each on its own rule only, the clean fixture on every
  rule, every rule has a fault), ADE14, ADE16, ADE17, `archdef check` alone, no project content.
- `REUSE.md`: reused files with tests, differences, open decisions taken, what is left for part 2.
- Fixture `tests/architecture-definition/fixtures/clean/`: made-up widget card; the generated files in it (specs, views, ral, swc,
  compare) are regenerated with `archdef generate ... --regs <fixture root>` and `archdef compare`.

## Remains (part 2, in order)

1. Input adapter (readers `syr-agent`, `pilot`), `passages.py` HTML parser, `archdef inputs`, `archdef config --check` (ADA.R11).
2. Call adapter and call issuer (ADA.R17 to ADA.R33), prompts with SHA-256 in the log (ADA.R100).
3. Placement, the stages of the three levels with `prepare` calling `assembly.instance_elements`, corrective calls
   (`assembly.hold_failures`), gate files, answers, run modes and commits.
4. The rest of the fixture (evaluation 3.1): SYR output in both forms, recorded replies, the 20-doubt file.

## Decisions taken and why

See `REUSE.md`, "Decisions the specification leaves open". The trial's module-level structure was not kept: one `runner` applies the
open-issue rule (ADA.R60) to every check, so no check holds anything itself.

## State of the tests

`uv run pytest` in `tools/architecture-definition/`: 103 passed. Markers check (`git grep -n -E -f project-markers.txt`): no hit.

## Next step

Read `REUSE.md` "Left for part 2", then start with item 1 above (input adapter), reusing `modelio.syr_input_items` and the fixture.
