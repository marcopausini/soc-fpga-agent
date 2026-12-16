---
name: pdf-sources
description: Read, quote and keep current the derived Markdown copy of a project's PDF sources - each block carries its PDF page. Use before reading or quoting a PDF in a project's `sources/`, when a PDF is added to or replaced in `sources/`, and when a derived copy is reported stale, edited or not covered. Not for HTML sources, which are read directly, and not for scanned PDFs without a text layer.
---

# PDF sources

A project keeps its PDF sources as received in `sources/` and a **derived copy** of each in `derived/<stem>/`, written by the tool `pdf2md`. The derived copy is what you read; the PDF stays the authority. Specification: `../soc-fpga-engineering/agent/pdf-sources/specification.md` (rules PDS.R1 to PDS.R26).

`<tool>` below is `uv run --project <soc-fpga-agent>/.claude/skills/pdf-sources/scripts/pdf2md pdf2md`, with `<soc-fpga-agent>` the path of this repository. Run every command from the root of the project repository (for example `cd ../soc-fpga-sfu`), where `<soc-fpga-agent>` is `../soc-fpga-agent`.

## Read and cite

1. Find the source in `derived/INDEX.md`: its headings, each with page and block id.
2. Before the first use of a copy in a session, run `<tool> check derived/<stem>`. A finding of staleness (PDS.R19) or a hand edit (PDS.R20): regenerate (below), then check again. A finding "source not found" or exit status 1: the check did not run; find the PDF, pass it with `--source <pdf>`, and check again. Otherwise use the copy, keeping the report's suspect tables and pages not covered for step 5.
3. Read `derived/<stem>/<stem>.md`. Every block opens with `<!-- b:<id> p:<page> -->`, or `<!-- b:<id> p:<first>-<last> -->` for a block continued over pages; `p:` is the physical page index of the PDF, as a viewer shows it.
4. Quote as `<file>.pdf p.<page> (b:<id>)`, with the page that holds the quoted text, for example `widget-datasheet.pdf p.57 (b:0412)`. A data sheet covering several device variants: name the variant the value applies to. An HTML source is read directly and cited as `<file>.html §<section> #<n>`.
5. A table the check lists as suspect, a page reported as not covered, or a figure: open the PDF at that page and take the value from it. Where the copy and the PDF disagree, the PDF wins: report the disagreement as a defect of the derived copy.

The copy is regenerated, never edited: a defect is fixed by reporting it and converting again.

## Convert

When a PDF is added to `sources/`, or its copy is stale:

1. `<tool> convert sources/<file>.pdf --out derived --rules register,electrical`. Docling converts about 4 s per page on the CPU; OpenDataLoader supplies the tables of a PDF without tag structure and needs `java` on the `PATH`.
2. `<tool> check derived/<stem>`. Done when the report says `coverage: 100 %` and holds no finding of PDS.R12, PDS.R19 or PDS.R20. Otherwise report the pages not covered or the finding, and commit nothing.
3. Commit `derived/<stem>/` and `derived/INDEX.md` to the project repository, never to this one. The report's suspect tables go in the commit message or the project's issue list.
