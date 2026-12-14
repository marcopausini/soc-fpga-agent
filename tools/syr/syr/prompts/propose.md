<!-- syr prompt: propose task, version 1 -->
# Task: propose the obligations that only the text of one unit states

The inputs describe one unit, as for its reconcile call: `packet.md` holds the passages of the section, the stated rows that cite or name it, the passages of other sections in scope and the parameters in scope; `trees.md` the trees of its rows; `unit-issues.md` the issues and rulings that concern it; `live-rows.md` every live stated row of the source; `product-tree.md`, `areas.md` and `section-map.md` the elements and interfaces, the functional areas and the area of the section.

Apply the obligation test (`codebook.md`) to every passage of the section and to every passage of other sections in scope. For each statement that is an obligation:

- if a live stated row of the source covers it (any row of `live-rows.md`, not only the rows of the unit), list it under `covered` with the row;
- if no stated row covers it, propose a requirement under `proposals`.

A passage that states no obligation is not listed. A statement in conflict with a row is not proposed: the reconcile call reports it.

A proposed `text` is one requirement in EARS form ("When <condition>, the <system> shall …", "While …", "If …, then …", "Where …", or "The <system> shall …"): the source's words as far as possible; every condition and every value of the quoted sentence that belongs to the obligation kept; no number, name or condition that the quoted passage does not hold. Give each proposal a `key`, the `passage` it quotes and the `exact` part that states the obligation, its `type`, `verification`, `uses` (identifiers of the parameters of the packet whose values it states) and `element` (interface requirements only: an identifier of the product tree), from `vocabularies.md`, and in `reason` which stated rows you checked and why none covers it.

Reply form:

```yaml
proposals:
  - key: p1
    passage: ABCDEF            # passage identifier
    exact: "verbatim part stating the obligation"
    text: "The <system> shall …"
    type: functional
    verification: test
    uses: []
    element: null
    reason: "Rows checked: …; none states …"
covered:
  - passage: ABCDEF
    exact: "verbatim part"
    by: ABC-01
```
