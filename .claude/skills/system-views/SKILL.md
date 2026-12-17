---
name: system-views
description: Build and check the views of a SoC-FPGA project's work products that the project authority reads - one layer per activity (layer 1, the system context and first-level white-box views, from the SYR product tree; layer 2, the functional areas over them; layer 3, the stated requirements of each area; layer 4, their subrequirements), composed into one self-contained page `<project>-views.html`. Use when an activity's work products changed and its views must be rebuilt, before showing a gate of SYR, or when asked to build, compose, check or open the views page of a project. Not for judging or changing a work product (requirements-engineer), not for chat replies or decision pages (human-projection).
---

# System views

You build the views of a project's work products, one layer per activity, and compose them into one page. What the views must show and the checks they must pass are the specification `../soc-fpga-engineering/agent/system-views/specification.md` (the spec); where this skill and the spec differ, the spec wins: stop and report the difference.

## Layers

| Layer | Built from | Command | State |
|---|---|---|---|
| 1 System context (skeleton) | `syr/config.yaml` key `tree` (the product tree) | `views layer context` | Ready |
| 2 Functional areas | `syr/config.yaml` key `areas` (area list and section map) | `views layer areas` | Ready |
| 3 Stated requirements | `syr/config.yaml` key `graph` (area files, parameters, issue items, as imported) | `views layer requirements` | Ready |
| 4 Subrequirements | `syr/config.yaml` key `graph` (subrequirements, reworded subrequirements, not a requirement) and the issues list | `views layer subrequirements` | Ready |

Build a layer only after its activity has passed its gate. A layer holds nothing its work products do not hold; a draft item (`status` other than `approved`) is left out.

## Commands

Run from `scripts/views/` (uv; Python 3.11 or later):

```bash
uv run views layer context --project <project>      # writes <project>/.projections/layers/01-system-context.json
uv run views layer areas --project <project>        # writes <project>/.projections/layers/02-functional-areas.json
uv run views layer requirements --project <project> # writes <project>/.projections/layers/03-stated-requirements.json
uv run views layer subrequirements --project <project>  # writes .../04-subrequirements.json
uv run views compose --project <project>            # writes <project>/.projections/<project>-views.html (SFU: sfu-views.html)
uv run views check --project <project>              # each layer against its files; anchors; coverage
node views/assets/check_page.mjs <page.html> <screens folder> 1440 900   # and 1920 1080
```

Exit codes: 0 done, 1 error, 2 a check failed. The page check needs Node with `playwright` resolvable (`NODE_PATH=$(npm root -g)` where it is installed globally); it clicks into every view, screenshots it, opens the details of every row, issue, element and interface, runs one search, and fails on a script error, a URL loaded, a page wider than the window, a view not reached, text outside its block, details wider than the panel or a search that finds nothing.

## Rules

1. **Order.** After a gate: build the layer, run `views check`, compose, run the page check at 1440 and 1920 px, look at the screenshots, then commit the layer JSON and the page in the project repository on a branch, subject `[VIEWS] <layer>: <what>`. The architect merges.
2. **Drawing is not engineering.** Geometry and short names go in `<project>/.projections/presentation.yaml`, keyed by identifier; a view without an entry is laid out automatically. Never add a fact there; never edit the page or a layer JSON by hand.
3. **Line kinds.** A line takes the kind of its interface's first flow item (data, signal, clock, control, energy, material). An interface whose end is the system of interest and that has `delegated_to` is drawn to the first element it is delegated to; the details panel shows its true ends.
4. **Quotes.** Source quotes are checked by `syr check tree` of the requirements-engineer skill; `views check` proves the layer equals the file, so run both.
5. **Failures.** A coverage or crossing failure is fixed in the presentation file or the layout code, never by dropping an item. A spec check this tool does not yet run is reported, not skipped silently.
6. **Public repository.** Tests use the made-up project of `tests/system-views/fixtures/`; no project or vendor content in this repository.

## Code

- `views/layers.py`: layer builders (`BUILDERS`), one per activity.
- `views/compose.py`: anchors, the drawing tree, coverage, the page.
- `views/geometry.py`: model, auto-layout and routing, ported from the WI-020 generator (`aeo-workdesk/WI-020-sfu-system-explorer/explorer/build.py`).
- `views/assets/`: page template, CSS, JS (ported from WI-020) and the page check.
