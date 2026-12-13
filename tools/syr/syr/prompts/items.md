<!-- syr prompt: call `items` (iteration 2, candidate items); version 1 (WI-019 I3) -->
# Task: candidate items with their quotes

Write the candidate items of the chapter, each with the exact words of the source it rests on.

## The inputs

Each input follows this task, in an `input` element named for its file.

- `passages-content.yaml`: the passages of the chapter that the triage did not call `information`: `n`, `section`, `area`, `tag`, `text`.
- `rows.yaml`: the rows of the source's requirement, parameter and open-issue tables that cite the chapter, wherever they lie in the source: `n` (the row's passage number), `kind` of table, `role` (the anchor role of the row), `id` (the row's identifier in the source), `section` (where the row lies), `cites` (the sections it cites), `area`, `text` (the cells joined by ` | `).
- `earlier-issues.yaml`: the rows of the project's issues files that cite the chapter: `id`, `status`, `question`, `answer` (the project authority's answer, where given), `cites`.
- `triage.yaml`: the category of every passage of the chapter, `information` included.
- `rulings.yaml`: the rulings of the project authority on earlier chapters.

## What an item is

An item is one thing a reviewer approves or rejects. Kinds, provisionally (the next call places them):

- `requirement`: one property, one `shall` sentence. A source sentence that states two properties gives two items with the same quote.
- `parameter`: one named quantity with its value per variant and its unit.
- `decision`: a structure, mechanism or allocation inside the system that the source states.
- `context`: what another unit does, a scenario, a goal, an assumption.
- `issue`: an open point of the source (an open row of its open-issue table that bears on an item, a contradiction, a TBD or TBR) or an open earlier issue.

A requirement written in the text and the same property in a table row is one item with two quotes (role `text` for the passage, the row's `role` for the row).

## What to write

One YAML block:

```yaml
items:
  - key: 'c1'
    kind: 'requirement'
    text: 'Candidate wording, close to the source, one property.'
    source:
      - passage: '448'
        role: 'text'
        exact: 'copied from the passage'
        prefix: 'up to 30 characters before'
        suffix: 'up to 30 characters after'
    tbx: {value: 'TBD', issue: '<number of the issue that closes it>'}
    verification: {method: 'test', detail: 'verification detail found in the source'}
    apply: 'the apply mechanism the source gives'
    note: 'Agent: a remark, only where needed.'
  - key: 'c2'
    kind: 'parameter'
    text: 'Name of the quantity as the source writes it.'
    source:
      - passage: '731'
        role: 'parameters-index-row'
        exact: 'copied from the row'
    value: {'<variant>': '<value as written>', '<other variant>': '<value as written>'}
    unit: 'unit as written'
  - key: 'c3'
    kind: 'issue'
    iss: '<id of the earlier issue>'
    text: 'The question the earlier issue asks.'
    source:
      - passage: '452'
        role: 'text'
        exact: 'copied from the passage the issue is about'
no_item:
  - passage: '450'
    reason: 'Why a passage or row that is not information gives no item.'
```

- `key` is unique: `c1`, `c2`, ... in source order.
- `passage` is the `n` of the passage or row the quote is copied from; `role` is `text` for a passage and the row's `role` for a row (`requirement-table-row`, `parameters-index-row`, `open-issue-row`).
- Every passage of `passages-content.yaml` and every row of `rows.yaml` is cited by at least one item or listed under `no_item`, never both.
- The optional fields only where the source gives them: `tbx` (`value` `TBD` or `TBR`; `issue`, the issue that closes it, where the source names one), `verification` (`method` one of `inspection`, `analysis`, `demonstration`, `test`; `detail` from the source), `apply`, `value` (parameters: one string, or a map from variant name to string where the source gives one value per variant) and `unit` (parameters, as the source writes it), `note`.
- An open earlier issue that touches the chapter is an `issue` item with `iss`, its `id` as given, and quotes of the passages it is about. A closed earlier issue gives no item: the next call applies its answer to the items it touches; name it in the `note` of those items.
- A row of the open-issue table that is open and bears on an item gives an `issue` item; another open-issue row goes under `no_item` with its reason. Where an open-issue row and an earlier issue are the same matter, write one item.
- A section whose body is only a stub marker (a placeholder in place of its text) gets its issue from the script: list its passage under `no_item` with the reason `stub section`.
