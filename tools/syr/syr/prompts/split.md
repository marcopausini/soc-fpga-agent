<!-- syr prompt: split task, version 1 -->
# Task: split stated rows into a tree of their obligations

The input `rows.md` holds stated rows of the source: for each, its source identifier, its requirement cell, and its Value, Apply mechanism and Source cells. Split the requirement cell of each row into the obligations it states, with the codebook's test of an obligation (criteria 1 and 2 and the clarification of criterion 1, input `codebook-split.md`), and arrange them as a tree.

The tree states each word of the author once. A node holds a part of the cell, copied character for character:

- `when`: a condition, state, event or mode that governs this node and every node below it ("When the link is enabled", "while the supply is low", "on variant B"). Optional.
- `text`: what the system does, holds, provides or must not do, or, below a parent, the part that this node adds (a range, a resolution, a scope, a source of a value, a moment, a variant). Optional on a node that only groups children under a `when`.
- `children`: nodes below it, each inheriting the subject, the `when` and the `text` of its ancestors.

Rules:

1. Every `when` and `text` is a verbatim part of the requirement cell, as short as it can be while it holds its whole meaning. No two nodes overlap.
2. Read a node with its ancestors: their `when`, then their `text`, then its own. That reading must state one obligation of the row, and nothing the row does not state. Put a condition once, on the highest node it governs; never repeat it below.
3. A leaf is one obligation. A node with one obligation and no variants has no children.
4. Where a node cannot be read with its ancestors as a requirement in the author's words (the cell names the subject only in an earlier sentence that is not an ancestor, or a pronoun points outside the path), give `reworded`: the obligation as one sentence ("The <system> shall …", "When …, the <system> shall …", "While …, the <system> shall …"), built only from words of the row, keeping every condition, value and identifier that governs it, adding none, its subject the one the row gives; and `reason`. Use it only where the tree cannot carry the reading.
5. List under `no_obligation` each part of the cell that states no obligation (a reason, an explanation, a reference to another section or row, a note on another unit), with `why`.
6. Give each node a `key`, unique within its row: `1`, `2`, … for the top nodes, `<parent key>.1`, `<parent key>.2`, … below a node.
7. Give one entry per row of the input, in the order of the input, each row once.

Do not use the Value, Apply mechanism or Source cells as nodes: they stay with the row. Read them to understand the cell.

Reply form:

```yaml
rows:
  - row: ABC-01                 # the source identifier of the row
    tree:
      - key: "1"
        when: "verbatim condition"
        text: "verbatim: what the system does"
        children:
          - key: "1.1"
            text: "verbatim: a variant or value of it"
          - key: "1.2"
            when: "verbatim: on variant B"
            text: "verbatim: another variant"
      - key: "2"
        text: "verbatim"
        reworded: "The <system> shall …"
        reason: "Its subject is named only in the first sentence"
    no_obligation:
      - exact: "verbatim part of the cell"
        why: "explanation"
```
