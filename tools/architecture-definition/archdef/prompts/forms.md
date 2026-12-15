## requirement
An entry of the top-level section `items` (never a section named `requirement`). Fields: key, kind (requirement), type (functional, performance, interface, operational, quality, environmental,
design-constraint, compliance), text, verification {method: test, analysis, inspection, demonstration},
derives-from [ids], allocated-to [element or interface ids], uses [parameter ids], source [anchors]; for a control row
of a PL module also title, ears {pattern: event, state, unwanted, optional; condition}, cycle_bound (parameter id).
```yaml
items:
  - key: r1
    kind: requirement
    type: functional
    text: 'The module shall apply a new step at the next sample.'
    verification:
      method: test
    derives-from: [CHDAAA]
    allocated-to: [TONEPL]
    title: 'Step at next sample'
    ears:
      pattern: event
      condition: 'When the step is written'
```
## parameter
An entry of the top-level section `items` (never a section named `parameter`). Fields: key, kind (parameter), text (its name), value {all: <value>} or per variant, unit, range {min, max},
derives-from or source, clock {name} for a clock domain, budget {quantity, unit, limit, allocations [{element, value}]} (`value` the share of the element, in the budget's unit).
```yaml
items:
  - key: p1
    kind: parameter
    text: 'Sample word width'
    value:
      all: '16'
    unit: bit
    derives-from: [DECAAA]
```
## decision
An entry of the top-level section `items` (never a section named `decision`). Fields: key, kind (decision), subtype (architecture, design, allocation), text, summary (In the context of ..., facing ..., we chose ... over ...), question, criteria [names], options
[{name, evaluation {criterion: text}, evidence: 'passage:<id>' or 'item:<id>', chosen: true on one}], choice,
rationale, assumptions [ids of issues of subtype assumption: the premises it rests on], consequences [texts],
confirmation, governs [ids], realizes [ids], project_wide (true where the whole project carries the decision); no
`derives-from` (a requirement that follows from a decision derives from it). A decision has at least two options, a project-wide one at least
three; the evidence of an option is a passage, an item, or a public practice named precisely in words (a standard and
its clause, a handbook and its section, a public repository and its file). An allocation that the source does not
state is an allocation decision (subtype allocation) that `governs` the elements it allocates to.
```yaml
items:
  - key: d1
    kind: decision
    subtype: design
    text: 'Where the step takes effect.'
    question: 'When does a new step take effect?'
    criteria: [delay]
    options:
      - name: 'a. Next sample'
        evaluation:
          delay: 'one sample'
        evidence: 'passage:PSGAAB'
        chosen: true
      - name: 'b. Next frame'
        evaluation:
          delay: 'one frame'
        evidence: 'passage:PSGAAB'
    choice: 'The next sample.'
    rationale: 'Shortest delay.'
    consequences:
      - 'Not aligned to a frame.'
    confirmation: 'A test of the control rows.'
    governs: [TONEPL]
```
## context
An entry of the top-level section `items` (never a section named `context`). Fields: key, kind (context), subtype (operational-scenario, other), text, source [anchors], instances: the instance sets the scenario runs on, each `{name, elements}`: `name` an identifier (a letter, then letters, digits, `_` or `-`; no space), `elements` a mapping from the key of each module used more than once to its instance element's id (never a list).
```yaml
items:
  - key: c1
    kind: context
    subtype: operational-scenario
    text: 'The host starts a tone and reads the levels.'
    instances:
      - name: downlink
        elements:
          gain: GAINDL
    source:
      - passage: PSGAAP
        exact: 'The host starts a test tone'
```
## issue
An entry of the top-level section `items` (never a section named `issue`). Fields: key, kind (issue), subtype (assumption, contradiction, gap), text (the question), concerns [ids].
```yaml
items:
  - key: i1
    kind: issue
    subtype: gap
    text: 'Which clock drives the link?'
    concerns: [DATAIF]
```
## scenario
An entry of the top-level section `items` (never a section named `scenario`). Fields: key, kind (scenario), text, derives-from [the operational scenario], realizes [requirement ids], trigger,
preconditions (modes, states), outcome (what is observable at the system boundary), test_case (the integration test
it becomes), scope [the participants of its steps], instances (as for an operational scenario: `[{name, elements: {<module key>: <instance element id>}}]`), steps [{id, element, item, via, guard} at level system; {id, call: '<module or component key>.<name>',
args, wait {predicate, deadline, on_expiry}} at level ps]. At level system every step has `element` (its participant)
and `item` (the requirement, child or decision of `items.yaml` it performs; never a text), and `via` where it crosses an
interface; a step states no value, names no register and calls no driver method. Where no item states what a step
performs, write a request for the missing obligation (its `waiting` the scenario's key) and give the step the nearest
item with a `note` naming what is missing.
```yaml
items:
  - key: s1
    kind: scenario
    text: 'Start a tone.'
    derives-from: [OPSAAA]
    instances:
      - name: downlink
        elements:
          gain: GAINDL
    trigger: 'The host asks for a tone.'
    preconditions: 'The data path is running.'
    outcome: 'The tone is present on the output.'
    test_case: 'Start a tone and measure it on the output.'
    scope: [PSSOFT, TONEPL]
    steps:
      - id: s1
        element: PSSOFT
        item: REQAAC
        via: PSPLIF
```
## tree
Product-tree additions: `tree: {items: [elements and interfaces in the form of the product tree, each with a `ref` unique in the reply (other entries refer to it as `key:<ref>`); `key` is the key of a PL module or PS component], fields: {<id>: {<field>: <value>}}}`.
```yaml
tree:
  items:
    - ref: e1
      kind: element
      name: 'PS software'
      level: ps
      origin: developed
      owner: SWA
      parent: PSPROC
  fields:
    PSPLIF:
      hsi:
        class: full
        blocks: [TONE_CFG]
        apply: immediate
        timing: 'one bus access per write'
```
## allocation
`allocations: [{id: <requirement or child of SYR>, allocated-to: [ids], interaction: true where the obligation is the interaction of the PL and the PS}]`.
```yaml
allocations:
  - id: CHDAAA
    allocated-to: [PLFABR]
```
## placement
`outcomes: [{piece: <piece id>, outcome: placed, excluded or held, kind: <kind of the model>, container: <element id>, level: system, pl or ps, items: [ids or key:...], reason: <for excluded>, cause: <for held>}]`, with the items in `items`, each with its `level`.
```yaml
outcomes:
  - piece: P02
    outcome: placed
    kind: requirement
    container: TONEPL
    level: pl
    items: ['key:r1']
items:
  - key: r1
    kind: requirement
    type: functional
    level: pl
    text: 'The tone runs at the set step.'
```
## comparison
`compare: {fixed: [<loss path>], raised: {<loss path>: <issue key or id>}}`, with the items that fix a loss in `items`.
```yaml
compare:
  fixed: ['/params[WIDTH]/value']
  raised:
    '/clocks[clk]/freq': 'key:i1'
```
## outcome
`outcomes: [{piece: <piece id>, outcome: taken-up, merged or held, item: <id or key:...>, cause: <for held>, reason}]`.
`taken-up`: `item` the piece's own item, kept with its identifier (completed or changed in `items`; a requirement with
its `derives-from` to the item of the level above it serves); a piece that becomes another item, a new item of the level, is `merged`; `merged`: `item` the
item of the level it merges into (the driver removes the piece's item, carries its anchor and moves its links);
`held`: `cause`, one of: system-level (it belongs to the system level), outside-thread, micro-architecture (inside a
module, left to its design), not-a-decision, no-options (a decision that cannot be completed for want of options),
needs-answer (a question the inputs do not settle), or another cause in a few words. Keep the existing options and
choice of a decision; where you would choose another, write a doubt.
```yaml
outcomes:
  - piece: P02
    outcome: taken-up
    item: PLRAAA
```
For a placed operational scenario of another level (task `opscen`): `outcome` is `same` (`item`: the system operational scenario it equals), `another` (with its `reason`) or `rewrite`; the piece names the placed item.
## statement
`statements: [{passage: <passage id>, outcome: decision, requirement, context, covered or rejected, item: <id or key>, reason}]`,
and one entry per answered issue of SYR in `items.yaml`: `{ruling: <the issue's id>, outcome, item, reason}`, outcome
`decision` where its answer holds a part of a stated requirement as a decision (`item` that decision), else `covered`.
A design statement that a decision of `items.yaml` already states (same question, same choice): outcome `decision`,
`item` that decision's id. One that contradicts a decision of `items.yaml`: the same, and a doubt with cause
`contradiction with the source` (the source counts). A passage that states no design (an obligation, a reference, a
heading, context) is `context` with its context item, `covered` with the item that covers it, or `rejected` with its
`reason`.
```yaml
statements:
  - passage: PSGAAB
    outcome: decision
    item: 'key:d1'
  - ruling: RULAAA
    outcome: covered
    item: REQAAD
    reason: 'The answer keeps the row as written.'
```
## request
`requests: [{passages: [passage ids], need: <what is missing>, waiting: [ids or keys], row: <id>}]`; `row` only where a
stated requirement or an approved proposal of `items.yaml` already covers the need (the driver then closes the
request, citing it).
```yaml
requests:
  - passages: [PSGAAP]
    need: 'A requirement on how often the host reads the levels.'
    waiting: ['key:s1']
```
## match
The answer of each request of `request.yaml`, by its `id`: `requests: [{id: <the request's id, copied>, proposals: [ids of the proposals of `proposals.yaml` that answer it; empty to leave it open], allocations: [{id: <a proposal of this request>, allocated-to: [element ids]}]}]`. Every request of `request.yaml` has one entry; no other section.
```yaml
requests:
  - id: RQAAAB
    proposals: [PRAAAC]
    allocations:
      - id: PRAAAC
        allocated-to: [PLFABR]
  - id: RQAAAD
    proposals: []
```
## doubt
`doubts: [{question, items [ids changed], context [ids], options [{name, text}], edits [{option, changes [{id, set}], adds}], recommendation, reason, cause}]`. One prepared edit per option: the fields each option sets on the items it changes (an option that keeps the model has `changes: []`).
```yaml
doubts:
  - question: 'Is the drain state needed?'
    items: [TONEPL]
    options:
      - name: a
        text: 'Keep it.'
      - name: b
        text: 'Remove it.'
    edits:
      - option: a
        changes: []
      - option: b
        changes:
          - id: TONEPL
            set:
              note: 'No drain state.'
    recommendation: a
    reason: 'The source names it.'
    cause: choice
```

## consolidation
`clusters: [{id, question, doubts [numbers]}]`, `verdicts: [{number, verdict confirm|rewrite|withdraw, reason, question, options, recommendation}]` (a rewrite gives the new parts), `against: [{number, gate, row, text}]` (the earlier ruling a recommendation goes against: `row` the `issue` of the
ruling in `rulings.yaml`, `text` its answer); `verdicts` only for the doubts of `stale.yaml`, `merges: {issues: [{keep, merge [ids]}], parameters: [{keep, merge [ids]}]}`.
```yaml
clusters:
  - id: C1
    question: 'Where is the tone generated?'
    doubts: [1, 4]
verdicts:
  - number: 7
    verdict: withdraw
    reason: 'The item it names was removed at the last assembly.'
against:
  - number: 3
    gate: G1
    row: 2
    text: 'Keep the gain stage one module.'
merges:
  issues:
    - keep: ISSAAA
      merge: [ISSAAB]
  parameters: []
```
## change
An existing item or element changed, never added: an entry of `items` with its `id` and no `key`, holding only the
fields that change, never `kind` or `type`; a field you write replaces the whole field (give a list in full). A field
of an element or interface of the product tree: `tree: {fields: {<id>: {<field>: <value>}}}`.
```yaml
items:
  - id: REQAAC
    text: 'The module shall apply a new step at the next sample.'
    derives-from: [CHDAAA, DECAAA]
tree:
  fields:
    TONEPL:
      register_list: regs/tone_cfg.yaml
```
