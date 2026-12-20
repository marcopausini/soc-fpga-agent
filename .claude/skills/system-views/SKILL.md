---
name: system-views
description: Build and check the pages a SoC-FPGA project's teams and authority read - home (life cycle), system explorer, requirements, software, one page per module - from the project's work products into `<project>/.projections/site/`. Use when work products changed and the pages must be rebuilt, when a run is done and its pages are due, or when asked to build, check, fix or open a project page. Not for judging or changing a work product (requirements-engineer, architect), not for chat replies or decision pages (human-projection).
---

# System views

You build the site of a project's work products and check it. What the pages show and the checks they pass are the specification `../soc-fpga-engineering/agent/system-views/specification.md` (the spec); where this skill and the spec differ, the spec wins: stop and report the difference.

## Commands

From `scripts/site/` (Python 3.11+, PyYAML; Node 22 with `bit-field` and `playwright-core` on `NODE_PATH`):

```bash
python3 build.py --project <project>                    # about 1 min; writes <project>/.projections/site/
NODE_PATH=<node_modules> AEO_BROWSER=<chrome> \
  node check.js <project>/.projections/site --project <project> --page <home|system|requirements|software|modules> --shots <folder>
```

`--out <folder>` builds elsewhere (an evaluation copy). The check without `--page` runs every page kind (several minutes); run it before a page is shown as done and after a change to shared code (`common.py`, `loader.py`, `assets/site.*`).

## Rules

1. **Presentation file.** Project names, drawing order, layout hints and check targets are in `<project>/.projections/presentation.yaml`; never an engineering fact. This repository is public: no project or vendor content in the code, the tests or the examples.
2. **No hand edits.** Never edit a built page or the data under `site/data/`; change the code or the presentation file and rebuild. A gap in a work product shows "not stated" and goes to its owner as a finding; never infer it.
3. **Fast loop.** Edit, build, check the one page kind, look at the screenshots, show the page. One review agent, with the page's role-test questions, only before the page is called done.
4. **Commit.** The site in the project repository on a branch, subject `[VIEWS] <page>: <what>`; a code change here, subject `[VIEWS] <what>`. The project authority merges.
5. **Failures.** A check failure is fixed in the code or the presentation file, never by dropping an item or skipping the check. A build that cannot render a view fails.

## Code

`scripts/site/README.md`: one line per module (readers, page builders, assets, check).
