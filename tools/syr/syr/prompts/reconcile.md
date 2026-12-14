<!-- syr prompt: reconcile task, version 1 -->
# Task: reconcile the stated rows of one unit with its text

The inputs describe one unit: a section of the source. `packet.md` holds the passages of the section, the stated rows that cite or name it, the passages of other sections that name the section, its rows or its configuration items, and the parameters in scope; `trees.md` holds the tree of each of these rows, each node with its identifier and its reading; `unit-issues.md` holds the issues, open and answered, and the rulings of the project authority that concern the unit, and the open issues of an earlier method on items anchored in the unit; `live-rows.md` holds every live stated row of the source; `product-tree.md` and `areas.md` hold the elements and interfaces of the product tree and the functional areas; `section-map.md` the area of the section. A ruling is an answer of the project authority: follow it as an example.

For each stated row of the unit, compare the row and the nodes of its tree, read by their readings, with the passages of the packet, and report a finding, with its `mark` from `vocabularies.md`, where a passage, another row, the row's own Value or Apply cell or a parameter contradicts it, adds a condition or a value, where the row or one of its nodes is packed or ambiguous, or where it holds TBD or TBR. A node that already splits the row is packed only if the node itself packs. A conflict between two passages of the unit that concerns no row is also a finding (mark `contradiction`, `concerns` empty). Do not report again a finding that an issue of `unit-issues.md` already states.

Each finding is a question for the project authority, with options and a recommendation:

- `concerns`: the rows (source identifier or identifier) and nodes (identifier) the finding is about.
- `quotes`: at least one; both sides for a contradiction. `ref` is the identifier of a passage, a row or a node; `exact` a verbatim part of its text.
- `options`: each with a `key` (a, b, …), its `text` (what counts for the requirements under this answer; the source document is never edited, so an option never corrects the source: where the source should change, the option records that as a question for the source's author) and its `effect` from `vocabularies.md`.
- `recommendation`: the key of one option; `reason`: why, in one or two sentences, from the quotes.
- `reworded`, for `packed` or `ambiguous` only: the text of a reworded child, one obligation, the author's words as far as possible, every condition and value of the quoted sentence kept, nothing added, in EARS form where a state or a trigger applies ("When …, the <system> shall …", "While …, …"). An option with effect `reworded` needs it.

Also give, under `rows`, one entry for every stated row and every node of the unit (the identifiers of `trees.md`), each once:

- `id`; `type`; `verification`; `uses` (identifiers of the parameters of the packet whose values it states; may be empty); `element` (an interface requirement only: the identifier of an element or interface of the product tree);
- `anchors`: passages that restate it, each a `ref` (passage identifier) and an `exact` part; may be empty;
- `note`: your own remark, where one is needed: for an obligation whose subject is a part of the system, the part named, as a design allocation for the system architecture;
- `ext-ref`: documents the source names for it that are not sources, each with `doc` and `section`;
- `rationale`, on a node only: the words of a ruling of `unit-issues.md` that holds the part of the row that the node holds as a decision, quoted exactly;
- `tbx_issue`, on a row that holds TBD or TBR: the issue that closes it (the number of an issue, or the `key` of your finding);
- `area`, only on a row whose Source cell cites several sections: the functional area of the row, from `areas.md`.

For each open issue of the earlier method in `unit-issues.md`, give under `earlier_issues` either `concerns` (the identifiers of the rows and nodes of the unit it concerns now) or `close` with its `reason` (the source or a row now settles it).

Report nothing about passages that agree with the rows. No finding is better than a weak one.

Reply form:

```yaml
findings:
  - key: f1
    concerns: [ABC-01]
    mark: contradiction
    quotes:
      - ref: ABCDEF
        exact: "verbatim part"
    question: "One line, the question for the project authority"
    options:
      - key: a
        text: "What counts under this answer"
        effect: close
      - key: b
        text: "…"
        effect: open
    recommendation: a
    reason: "Why, from the quotes"
    reworded: "Text of a reworded child"   # packed or ambiguous only
rows:
  - id: ABCDEF
    type: functional
    verification: test
    uses: []
    element: null
    anchors:
      - ref: GHJKLM
        exact: "verbatim part"
    note: "…"                  # where needed
    tbx_issue: f2              # a row with TBD or TBR only
    area: io                   # a row that cites several sections only
earlier_issues:
  - iss: ISS-1
    concerns: [ABCDEF]
  - iss: ISS-2
    close: true
    reason: "…"
```
