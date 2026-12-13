<!-- syr prompt: call `border-2` (zoom 2, parts inside elements); version 2 (WI-019 I3) -->
# Task: parts inside the elements (zoom 2)

The first call wrote the system context and the product tree; the tree so far is in `tree-for-border-2.yaml`. Add, from the documents of this call (data sheets of the devices the tree names), the parts inside each element that one of them describes, and the interfaces of those parts. Write only new items. Keep the answer short: the main functional blocks of each device, and the interfaces they need.

## The inputs

Each input follows this task, in an `input` element named for its file.

- `documents.yaml`: the documents you may cite: `key`, `file`, `sha256`, `form`.
- `guide-entries.yaml`: the numbered entries of the guide's lists: `entry`, `list`, `name`, `page`.
- `tree-for-border-2.yaml`: the items of the tree so far (`id`, `kind`, `name`, `soi`, `origin`, `parent`, `owner`, `ends`), without sources, constraints and notes. Its elements are the parents and ends you may name, by `id`.
- For each document of this call: `<key>-text.md`, the text of its selected pages and sections, and `<key>-outline.txt`, its outline (level, page, title).

## What to write

1. **Parts inside a device.** For each element of the tree that is a device a document describes (matched by name; where the document covers several variants, the variant the element's name names): the main functional blocks that the document's description or block diagram names, as `kind: 'element'`, `origin: 'given'`, `parent` the device element's `id`. Keep to the blocks that an interface of the tree uses or that the document's overview names.
2. **The device's configuration.** Where the tree or the inputs state that the device is programmed or configured by the system (registers written over a serial interface), one element `origin: 'developed'`, parent the device element, named for the configuration it holds. Do not decompose it.
3. **Interfaces** inside a device, between its parts, and from a part to an element of the tree, where the document states the connection (input pins, output pins, serial control pins). An interface already in the tree is not written again.
4. **Sources**: `doc` (the document's key), `section` (the number of the outline entry that covers the page; `'cover'` for a page before the first entry), `page`, `quote`, and `block` where the text comes in blocks.
5. **Notes and questions**: `note` starting with `Agent:`; under `questions`, what the inputs leave open.
6. **Guide lists.** Only where a new item covers an entry of `guide-entries.yaml`: `coverage` with `entry` and `covered_by`. Leave `coverage` out otherwise.

Every item of your answer is new and has a `key`: `b1`, `b2`, ... in the order of your answer. An item of the tree is named by its `id` in `parent` and `ends` only; an item of the tree written again would replace it.

## Form of the answer

```yaml
items:
  - key: 'b1'
    kind: 'element'
    name: '<short name>'
    origin: 'given'
    parent: '<id of the device element>'
    constraint: '<text copied from a cited source>'
    sources:
      - {doc: '<key>', section: '<outline number>', page: 1, block: '<block id, where given>', quote: '<exact text>'}
  - key: 'b2'
    kind: 'interface'
    name: '<short name>'
    ends: ['b1', '<id of an element of the tree>']
    sources:
      - {doc: '<key>', section: '<outline number>', page: 7, quote: '<exact text>'}
coverage:
  - {entry: 12, covered_by: ['b1']}
questions:
  - '<question>'
```

Leave out a field that does not apply.
