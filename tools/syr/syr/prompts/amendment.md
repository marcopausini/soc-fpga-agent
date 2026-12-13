<!-- syr prompt: call `amendment` (a ruling applied after a gate); version 1 (WI-019 I3) -->
# Task: apply a ruling of the project authority to the items of a chapter

The project authority answered a question of the chapter's review page. Apply the answer to the items of the question, and nothing else.

## The inputs

Each input follows this task, in an `input` element named for its file.

- `ruling-<question>.yaml`: `question` (its identifier), `doubt` (what the review page asked), `ruling` (the answer, verbatim: the project authority's words, or the text of the option chosen).
- `items-<question>.yaml`: the items of the question, as they are in the chapter graph.
- The inputs of the chapter's placement call: `candidates.yaml`, `passages.yaml`, `rows.yaml`, `earlier-issues.yaml`, `areas.yaml` (the closed list of functional areas and the area of each section), `product-tree.yaml` (identifiers of elements and interfaces), `rulings.yaml` (earlier rulings).

## What to write

- Each item of `items-<question>.yaml` that the ruling changes, written again in full with its `id`: every field it keeps, as it is, and every field the ruling changes. A field you leave out is removed from the item. Keep `source` as given unless the ruling changes it.
- Each item the ruling adds, with `id: 'new-1'`, `'new-2'`, ...: `kind`, `text`, `source` and the fields of its kind. A new anchor names the `passage` (the `n` of `passages.yaml` or `rows.yaml`) its quote is copied from, with `role`, `exact`, `prefix`, `suffix`.
- Change no item outside the question; write no `status`, `level` or `iss`: the script keeps them, and numbers a new issue item.

The rules of the items are those of the placement call:

- Kinds `requirement`, `parameter`, `decision`, `context`, `issue`. A requirement has a `type` (`functional`, `performance`, `interface`, `operational`, `quality`, `environmental`, `design-constraint`, `compliance`) and no `subtype`; a decision has a `subtype` (`architecture`, `design`, `allocation`) and a context item a `subtype` (`assumption`, `other`), neither a `type`. An interface requirement and an allocation decision name in `element` an identifier of `product-tree.yaml`. A parameter has `value` and, where the source gives one, `unit`.
- A requirement: one property, one `shall` sentence, an EARS prefix where a state or trigger applies; values, names and terms as the source writes them.
- `area`: an identifier of `areas.yaml`. Links (`uses`, `derives-from`, `realizes`, `concerns`) name identifiers of the inputs or `new-<n>`. `verification`: `method` one of `inspection`, `analysis`, `demonstration`, `test`.
- `rationale`: the ruling quoted, `ruled (<question>): '<words of the ruling>'`. `note`: starts with `Agent:`.

One YAML block:

```yaml
items:
  - id: '<identifier of an item of the question>'
    kind: 'requirement'
    type: 'functional'
    area: '<area identifier>'
    text: 'When <trigger>, the system shall ...'
    source:
      - {version: '<as given>', section: '<as given>', exact: '<as given>', role: 'text'}
    rationale: 'ruled (<question>): ''<words of the ruling>'''
  - id: 'new-1'
    kind: 'requirement'
    type: 'performance'
    text: 'The system shall ...'
    source:
      - passage: '731'
        role: 'requirement-table-row'
        exact: 'copied from the row'
        prefix: 'up to 30 characters before'
        suffix: 'up to 30 characters after'
    verification: {method: 'test'}
```
