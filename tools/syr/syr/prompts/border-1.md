<!-- syr prompt: call `border-1` (system context and product tree, zoom 0 and 1); version 1 (WI-019 I3) -->
# Task: system context and product tree

Write the system context and the product tree of the system of interest from the inputs below. The views drawn from your answer show, black box first: zoom 0, the system of interest and its external systems; zoom 1, the elements of the system of interest; zoom 2, the parts inside each element of zoom 1.

## The inputs

Each input follows this task, in an `input` element named for its file.

- `documents.yaml`: the documents you may cite: `key`, `file`, `sha256`, `form` (`html` for the main source, `pdf` for a guide or a data sheet, `issues` for the issues list).
- `guide-entries.yaml`: the numbered entries of the lists of the guide that you must account for: `entry`, `list`, `name` (as printed), `page`.
- `main-passages.yaml`: the passages of the chapters of the main source that state the system and its context: `n`, `section`, `tag`, `text`.
- `issues-closed.yaml`: the closed issues of the project: `id`, `question`, `answer` (the project authority's answer).
- For each document read by this call: `<key>-text.md`, the text of its selected pages, and `<key>-outline.txt`, its outline (level, page, title, one entry per line).

## What to write

1. **The system of interest.** One element, `soi: true`, `origin: 'given'`: the system of interest as the closed issues state it. Cite the answer of the issue that states it.
2. **External systems** (`kind: 'external'`): every system outside the system of interest that the inputs state it exchanges signals, data, clocks, power or control with. The closed issues decide what is outside the system of interest.
3. **Elements** (`kind: 'element'`), each with `parent`, the element it is part of:
   - Zoom 1, parent the system of interest: its main parts, grouped as the guide's block diagram and overview group them, so that zoom 1 stays readable (at most about 25 elements). A component of the guide's lists sits under the zoom-1 element that holds it, or is covered by an interface (a connector is covered by the interface that uses it).
   - Zoom 2, parent an element of zoom 1: the parts the inputs state inside it.
   - `origin: 'given'` for hardware as purchased; `origin: 'developed'` for what the project develops: programmable-logic design, processor-system software, device configuration. A developed element is a part of the given element that hosts it.
   - On a given element, write in `constraint` what an input states about its physical structure (part number, count, width, rate, form), copied from a cited source.
   - A developed function is decomposed only where an input states its parts; each such part has `owner: 'SYA'` (a candidate for the architecture process).
   - `parts: true` on each element whose inside is described by a document of form `pdf` in `documents.yaml` whose `<key>-text.md` is not among your inputs (a data sheet of a device): the second call adds those parts.
4. **Interfaces** (`kind: 'interface'`), each with `ends`: the two items it connects, an element and an element or an element and an external system. Put each end at the deepest element the inputs state it reaches. Write an interface between elements where an input states the connection (a bus, a clock, a link, a control line).
5. **Sources.** Every item has one or more `sources`, by the form of its document:
   - `html`: `doc`, `section` (the `section` of the passage), `quote` (inside the `text` of one passage of that section);
   - `pdf`: as the system prompt states; the quote inside that one page, not across a page break;
   - `issues`: `doc`, `issue` (the issue's `id`), `quote` (inside its `answer`).
6. **Questions.** Write a question for the project authority under `questions` where the inputs leave open what is inside or outside the system of interest, or a part the views need; name the passage or page it concerns.
7. **The guide lists.** For each entry of `guide-entries.yaml`, by its number: `covered_by` with the keys or identifiers of the items that hold it, or `exclude` with the reason it is not in the tree (for example: a mechanical part with no interface named by any input; a variant the inputs do not select).

Keys: `a1`, `a2`, ... in the order of your answer.

## Form of the answer

```yaml
items:
  - key: 'a1'
    kind: 'element'
    name: '<short name>'
    soi: true
    origin: 'given'
    sources:
      - {doc: '<key>', issue: '<issue id>', quote: '<exact text>'}
  - key: 'a2'
    kind: 'element'
    name: '<short name>'
    origin: 'given'
    parent: 'a1'
    parts: true
    constraint: '<text copied from a cited source>'
    sources:
      - {doc: '<key>', section: '<outline number>', page: 18, block: '<block id, where given>', quote: '<exact text>'}
    note: 'Agent: <remark>'
  - key: 'a3'
    kind: 'interface'
    name: '<short name>'
    ends: ['a2', '<key of the other end>']
    sources:
      - {doc: '<key>', section: '<section>', quote: '<exact text>'}
coverage:
  - {entry: 1, covered_by: ['a2']}
  - {entry: 2, exclude: '<reason>'}
questions:
  - '<question for the project authority, with the passage or page it concerns>'
```

Leave out a field that does not apply. The documents map of the product tree is written by the script.
