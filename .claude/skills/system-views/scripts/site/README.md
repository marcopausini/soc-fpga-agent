# Site generator of the system-views skill
Writes the five page kinds (home, system, requirements, software, modules), `assets/` and `data/` from the work products of a project into `<project>/.projections/site/` (or `--out`). Project names, order, layout hints and check targets: `<project>/.projections/presentation.yaml`, read by `common.configure` before any page module is imported.

**Build:** `python3 build.py --project <project> [--out <folder>]` (Python 3.11, PyYAML; Node 22 and `bit-field` on `NODE_PATH` for the register diagrams; the build fails without it).
**Check:** `NODE_PATH=<node_modules with playwright-core> AEO_BROWSER=<chrome> node check.js <site> --project <project> [--page home|modules|requirements|system|software] --shots <folder>`; exit 0 on PASS, report in `<shots>/check[-<page>].txt`.

| Module | Holds |
|---|---|
| `build.py` | entry point: copies `assets/`, writes `latest-rev.js` and the pages |
| `loader.py` | the one reader of tree, thread model, scenarios, module files, requirement graph, issues, methodology |
| `traceability.py` | forward stages, element groups, module requirements, backward rows: the one counting rule of both pages; the funnel strip |
| `lifecycle.py` | `index.html` (life-cycle states in `states.py`) |
| `module.py` | `modules/<module>.html`, one per `arch/modules/<module>/spec.yaml` (register diagrams: `bitfield_render.js`; details on click: `assets/module.js`) |
| `requirements.py` | `requirements.html`: overview (first tab), forward view (strip and tree) and backward view (backward traceability, VCRM); runtime `assets/req.js` |
| `overview.py` | the overview tab: placement of each functional area over the card view (`system.py` `card_view`), the tile data |
| `system.py` | `system.html`; layout and routing in `geometry.py` |
| `common.py`, `links.py` | helpers and page frame; identifier links |
| `software.py`, `sw_procedure.py`, `sw_drivers.py` | `software.html`: procedures, procedure view, driver index; data from `software_reader.py` |
| `software_reader.py`, `check_software_data.py` | `<out>/data/software.json` and its check |
| `opscon.py` | level 0 of `system.html` (operational concept) |
| `states.py` | life-cycle state rules (spec §3 rule 4) |
| `check.js` | browser check of every page kind; targets from `checks` of the presentation file |

History: built in WI-050 and reviewed page by page in WI-062 in `soc-fpga-sfu-workdesk/projections/generator/` (frozen at f52bee9); ported here on 2026-12-20, output byte-equal to that generator on the same input apart from the asset names (`site.css`, `site.js`, `VIEWS_*` globals) and the theme storage key.
