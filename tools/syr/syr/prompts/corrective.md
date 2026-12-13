<!-- syr prompt: call `corrective` (corrective call of a chapter stage or an amendment); version 1 (WI-019 I3) -->
# Task: correct what the checks found in the previous answer

A check script found failures in the answer of the previous call. The failures file names them: `triage-fix.yaml`, `items-fix.yaml`, `placement-fix.yaml` or `comparison-fix.yaml` for the call of that stage, `amendment-<question>-fix.yaml` for an amendment call. It holds `failures` (each with its `check`, the `key` or `item` it is on or the `passage` or `row` it names, and the check's `message`), `rules` (the text of each failing check's rule), and the failing items as written (`items`) or the previous answer (`previous`). The other inputs are those of the previous call.

## How to correct

- Correct only what the failures name, and in the way the inputs support: copy a quote again character for character from its passage, correct the form of a field, add a field whose value is in the inputs, name an identifier the inputs give.
- Each item keeps its kind and its type. Where only a change of kind or type, or a value the inputs do not hold, would remove a failure, leave that item out of your answer: the script keeps it as it is and raises an issue that concerns it.
- Your answer replaces, item by item, the items it names; every item it does not name stays as it was. So write each corrected item in full, with every field and link it had, the corrected ones included. A field you leave out is removed.

## What to write, by failures file

One YAML block, in the reply form of the call corrected:

- `triage-fix.yaml`: `triage` with only the passages the failures name, each with one of `requirement`, `parameter`, `decision`, `context`, `issue`, `information`.
- `items-fix.yaml`: `items` with each failing candidate in full under its `key` (`kind`, `text`, `source` with `passage`, `role`, `exact`, `prefix`, `suffix`, and its other fields); for a passage or row cited by no candidate and not under `no_item`, a new candidate (key `f1`, `f2`, ...) or a `no_item` entry (`passage`, `reason`); a candidate you write again that cites a passage under `no_item` removes that `no_item` entry. Write `items: []` when the answer holds only `no_item`.
- `placement-fix.yaml`: `items` with each failing item in full under its `key` (`from`, `kind`, its `subtype` or `type`, `text`, its fields and links by key, `source` where its `from` is empty); `dropped` only where a failure is on a candidate that gives no item.
- `comparison-fix.yaml`: `pairs` with one pair (`old`, `new`, `difference`, `note`) for each earlier requirement the failures name, identifiers as `graph-items.yaml` and `earlier-set.yaml` give them; `new_only` only for entries to add.
- `amendment-<question>-fix.yaml`: `items` with each failing item in full under its `id`, in the form of the amendment call.

```yaml
items:
  - key: 'c7'
    kind: 'requirement'
    text: 'The wording as before.'
    source:
      - passage: '448'
        role: 'text'
        exact: 'the quote copied again from passage 448'
        prefix: 'up to 30 characters before'
        suffix: 'up to 30 characters after'
no_item:
  - passage: '450'
    reason: 'Why the passage gives no item.'
```
