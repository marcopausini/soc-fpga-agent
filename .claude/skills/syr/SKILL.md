---
name: syr
description: Deterministic tools of SYR, the system requirements analysis of the SoC-FPGA methodology - validate a project's SYR configuration, import the stated requirements and passages of a source into the project's `syr/` files, and run the checks of the graph, the product tree and the functional areas. Use when asked to import a source for SYR, to check SYR work products, or to validate the SYR configuration of a project. Not for the judgement steps of SYR (splitting, reconciling, proposing, reviewing), which the session does from the method, and not for reading PDF sources (pdf-sources).
---

# SYR tools

The method is `../soc-fpga-engineering/system-requirements-analysis/process.md`. This skill holds only its deterministic part; the judgement steps (split, reconcile, propose, review with the project authority) are done by the session and its subagents, following the method and `aeo-workflow` for stops and records.

`<skill>` is this skill's base directory. The package is `<skill>/scripts/syr/` (Python 3.12, `uv`).

```
cd <skill>/scripts/syr
uv run syr config --check --project <project>          # validate syr/config.yaml
uv run syr import --project <project> [--dry-run]      # stated requirements and passages from the source
uv run syr check graph|tree <file>|areas --project <project>
```

- Exit 0 done, 1 error, 2 check failures. `--out <folder>` writes an evaluation copy instead of the project.
- `import` writes `syr/stated/`, the graph files and new issues, and commits them in a project run (after the Git guard); `--dry-run` writes nothing.
- A check failure that no open issue holds is a defect to fix or to raise as an issue, never to ignore.

The earlier driver (split, reconcile, propose, answers, review pages, iteration 0) is archived at tag `design-record-v1` of this repository.
