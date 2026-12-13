<!-- syr prompt: call `border-corrective` (corrective call of a border build); version 1 (WI-019 I3) -->
# Task: correct the items of the product tree that failed the checks

The product tree of this build was checked by a script, after the merge of the border calls.

## The inputs

Each input follows this task, in an `input` element named for its file.

- `documents.yaml`: the documents of the tree: `key`, `file`, `sha256`, `form`.
- `guide-entries.yaml`: the numbered entries of the guide's lists: `entry`, `list`, `name`, `page`.
- `tree.yaml`: the product tree as merged: `documents`, `items` (each with its `id` and `sources`), `exclusions`.
- `border-fix.yaml`: `failures`, each with its `check`, the `item` it is on where it is on one, and the check's `message`; `rules`, the text of each failing check's rule.

The source texts are not among the inputs: correct what the tree itself and the failures allow.

## How to correct

- `tree.soi`, `tree.parent`, `tree.ends`, `tree.owner`, `tree.schema`: write the failing item again with the field the rule needs, using identifiers of `tree.yaml` (a parent that is an element; two different ends that are not both external; `owner: 'SYA'` only on a developed element).
- `tree.source`: where the failing item has another source that did not fail, write it again without the failing source. Otherwise leave the item out of your answer and write a question naming the item and its source: the script records the failure as an issue of the build.
- `tree.lists`: for an entry neither covered nor excluded, `coverage` with `covered_by` (identifiers of items that hold it) or `exclude` (the reason it is not in the tree). An entry the guide does not show on its page: a question.
- An item that duplicates another item of the tree: write it with `drop: true`, its `kind`, its `name` and a `note` starting with `Agent:` that names the item it duplicates; it is then removed.

Each item you write replaces the item of the same `id`; so write it in full, with every field it keeps. Write no new item.

## Form of the answer

```yaml
items:
  - id: '<identifier>'
    kind: 'element'
    name: '<name as in the tree>'
    origin: 'given'
    parent: '<identifier>'
    sources:
      - {doc: '<key>', section: '<section>', page: 18, quote: '<quote as in the tree>'}
coverage:
  - {entry: 3, covered_by: ['<identifier>']}
  - {entry: 4, exclude: '<reason>'}
questions:
  - '<question>'
```

Write `items: []` when only `coverage` or `questions` change.
