<!-- syr prompt: call `placement` (iteration 3); version 1 (WI-019 I3) -->
# Task: placement of the items

Place the candidate items in the graph: kind, subtype or type, functional area, wording, fields and links; apply the closed answers of earlier issues; make the issue items.

## The inputs

Each input follows this task, in an `input` element named for its file.

- `candidates.yaml`: the candidate items of the previous call, with their quotes (`items`), and the passages and rows with no item (`no_item`).
- `passages.yaml`, `rows.yaml`: the passages of the chapter and the table rows citing it, as before; each with the functional `area` of its section.
- `earlier-issues.yaml`: the rows of the project's issues files that cite the chapter, with the answers of the project authority.
- `areas.yaml`: the closed list of functional areas (`areas`: `id`, `name`, `subject`) and the area of each section of the chapter (`sections`).
- `product-tree.yaml`: the identifier, kind and name of each element and interface of the system's product tree.
- `rulings.yaml`: the rulings of the project authority on earlier chapters.

## Rules

**Kind.** `requirement`: a property seen or set at the boundary of the system of interest, or a choice imposed from outside the project. A structure or mechanism inside the boundary is a `decision`. A source "shall" about the inside of the system is judged case by case: follow a ruling that decided a like case, and say in `note` why you placed the item as you did. `parameter`: one per named quantity. `context`: what another unit does, a scenario, a goal, an assumption. `issue`: see below. A candidate keeps its kind unless the rules above place it otherwise.

**Subtype.** Decisions: `architecture`, `design` or `allocation`; an allocation names in `element` the identifier of the element of `product-tree.yaml` the source allocates to. Context items: `assumption` (an assumption others rely on; a false one invalidates what derives from it) or `other`.

**Type** (requirements only): `functional`, `performance`, `interface`, `operational`, `quality`, `environmental`, `design-constraint`, `compliance`. A mode or state is the `While` condition of the wording, not a type. A requirement of type `interface` names in `element` the identifier of the interface of `product-tree.yaml` it constrains; where no interface of the tree fits, choose another type and say so in `note`.

**Wording** (requirements): one property, one `shall` sentence; an EARS prefix where a state or trigger applies (`While <state>, ...`, `When <trigger>, ...`, `Where <feature>, ...`, `If <condition>, then ...`); values, names and terms as the source writes them; a sentence with a TBD or TBR keeps it and has `tbx`. A value that has a name is stated through a `uses` link to its parameter item.

**Area.** The script writes the area of the item's section. Write `area` only where the item's subject is the subject of another area of `areas.yaml`, or where its section's area is `none`; then choose the area by subject, from the identifiers of `areas.yaml`.

**Links**, each a list of keys of items of this answer, from the item that depends to the item it depends on:

- `uses`: requirement or decision to the parameter items whose values it states.
- `derives-from`: requirement to a context item or a parent requirement it is derived from or rests on.
- `realizes`: decision to the requirement it serves, where the source states it.
- `concerns`: issue to each item it is about; a contradiction concerns each item it sets against another.

**Earlier issues.** A closed earlier issue: apply its answer to the items it touches, in their wording or fields, and quote the answer in `rationale` (`ruled (<issue id>): '<words of the answer>'`). An open earlier issue is an `issue` item with `iss` (its `id` as given), `concerns` the items it touches, and its question as `text`. Every earlier issue of `earlier-issues.yaml` appears in `issues_applied`.

**Issue items.** An issue item of the source (an open open-issue row that bears on an item, a contradiction, a TBD or TBR) has no `iss`: the script gives it the next free number. A section whose body is only a stub marker gets its issue item from the script: write none for it, and put a candidate that holds only that stub under `dropped`.

**Other fields**, only where the source or a ruling gives them: `rationale` (words of the source, or a ruling quoted as `ruled (<ruling id>): '<words of the answer>'`), `verification`, `apply`, `tbx`, `ext-ref` (a list of `{doc, section}` naming a document that is not the source), `note` (starts with `Agent:`). The script writes identifiers, issue numbers of new issues, `status` and `level`.

## What to write

One YAML block:

```yaml
items:
  - key: 'r1'
    from: ['c1']
    kind: 'requirement'
    type: 'performance'
    text: 'While <state>, the system shall ...'
    uses: ['p1']
  - key: 'p1'
    from: ['c2']
    kind: 'parameter'
    text: 'Name of the quantity as the source writes it.'
  - key: 'd1'
    from: ['c4']
    kind: 'decision'
    subtype: 'allocation'
    element: '<identifier of product-tree.yaml>'
    text: 'The structure or allocation as the source states it.'
    realizes: ['r1']
  - key: 'i1'
    from: []
    kind: 'issue'
    iss: '<id of the earlier issue>'
    area: '<area identifier>'
    text: 'The question.'
    concerns: ['r1']
    source:
      - passage: '448'
        role: 'text'
        exact: 'copied from the passage'
        prefix: 'up to 30 characters before'
        suffix: 'up to 30 characters after'
issues_applied:
  - iss: '<id of the earlier issue>'
    state: 'closed'
    items: ['r1']
    effect: 'One sentence: what changed in the items, or what the issue item holds.'
dropped:
  - key: 'c9'
    reason: 'Why the candidate gives no item.'
```

- `key`: a new key per item (`r`, `p`, `d`, `x` and `i` followed by a number, by kind); `from`: the candidates whose quotes the item takes, one or several (a text and its table row). The script takes the quotes from the candidates; write `source` only on an item whose `from` is empty, quotes as in `candidates.yaml`.
- Every candidate of `candidates.yaml` is in the `from` of at least one item or in `dropped`. Two items may share a candidate (a sentence with two properties).
- `tbx`, `verification`, `apply`, `value`, `unit` and `note` of a candidate carry over unless you write the field again.
- `state` in `issues_applied` is `closed` or `open`; `items` holds the keys of the items that apply the answer, or of the issue item that holds the question.
- Write no item, field or link the inputs do not support.
