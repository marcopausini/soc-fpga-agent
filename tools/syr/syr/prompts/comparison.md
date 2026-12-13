<!-- syr prompt: call `comparison` (iteration 3, comparison with the earlier set); version 1 (WI-019 I3) -->
# Task: comparison of the earlier set with the items of the chapter

Two sets of items were written from the same chapter of the source: an earlier set of requirements and the items of the new chapter graph. Pair them.

## The inputs

Each input follows this task, in an `input` element named for its file.

- `earlier-set.yaml`: the requirements of the earlier set: `id`, `text`, and `author_row` (the rows of the source's own requirement tables the earlier requirement names, where given).
- `graph-items.yaml`: the items of the new graph: `id`, `kind`, `type` or `subtype`, `text`, `sections` (the source sections they cite).

## What to write

For every earlier requirement, the new items that state the same property, and one difference:

- `same`: one new requirement states it, wording aside;
- `split`: several new requirements state it together;
- `merged`: one new requirement states it together with other earlier requirements;
- `other-kind`: a new item of another kind (decision, context, parameter, issue) states it; the note says which;
- `partial`: new items state only part of it; the note says which part is missing;
- `missing`: no new item states it.

Judge by meaning: values, conditions and modes must agree; a value that differs is `partial`, with the difference named in the note. Then list under `new_only` the new requirements that state a property no earlier requirement states, each with one line on what it adds.

One YAML block:

```yaml
pairs:
  - old: '<id of the earlier requirement>'
    new: ['<id>', '<id>']
    difference: 'split'
    note: 'One line, only where the difference is not same.'
  - old: '<id of the earlier requirement>'
    new: []
    difference: 'missing'
    note: 'What no new item states.'
new_only:
  - new: '<id>'
    note: 'One line: what it adds.'
```

Every earlier requirement is in `pairs` exactly once; every identifier is an `id` of the inputs.
