<!-- syr prompt: call `triage` (iteration 1); version 1 (WI-019 I3) -->
# Task: triage of the passages of a chapter

Give every passage of `passages.yaml` exactly one category.

## The inputs

Each input follows this task, in an `input` element named for its file.

- `passages.yaml`: every passage of the chapter: `n` (its number), `section`, `area` (the functional area of the section), `tag` (the HTML element), `text`.
- `earlier-issues.yaml`: the rows of the project's issues files that cite the chapter: `id`, `status` (`open` or `closed`), `question`, `answer`, `cites` (the sections cited). Read them to recognise a passage an earlier issue is about.
- `rulings.yaml`: the rulings of the project authority on earlier chapters.

## Categories

- `requirement`: the passage states a property seen or set at the boundary of the system, or a choice imposed from outside the project, that the system shall have or do.
- `parameter`: the passage gives the value of a named quantity (a number with its unit, per variant where the source gives variants), a table row of such values included.
- `decision`: the passage states a structure, a mechanism or an allocation of a function to a part inside the system boundary, as the source's choice.
- `context`: the passage tells what another unit does, an operating scenario, a goal, an assumption or a mode that others rely on.
- `issue`: the passage records an open point, a contradiction, a TBD or TBR, or something an open earlier issue is about.
- `information`: a heading, caption, definition, cross-reference sentence, explanation or example that adds no item. It is listed as a passage without an item.

A passage that carries several categories gets the one that carries most of its content that must not be lost; a passage with a requirement and anything else is `requirement`.

## What to write

One YAML block:

```yaml
triage:
  '435': 'context'
  '436': 'information'
notes:
  - 'Agent: a remark, one per line, only where a passage was hard to place.'
```

`triage` holds every passage number of `passages.yaml`, each exactly once, with one of the six categories. `notes` is optional.
