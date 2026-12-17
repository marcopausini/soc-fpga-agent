# Activity 2: structure and allocation

Spec: `process.md` §4 (purpose, scope, output, rules 1–4, done criteria) and §3 rule 5 (level). This file is the procedure.

## Budget

| Measure | Budget | At the limit |
|---|---|---|
| Session tokens, written | 1 M (provisional: the first run calibrates it) | Stop and report |
| Elements of the thread | 40 | Stop: the structure is probably too deep (design definition); ask |
| Question rounds with the project authority | 3, the gate included | Remaining questions go to the issues list |

## Output

`arch/model/<thread>.yaml` in the project repository, block-style YAML (never flow lists; quote values with a comma, a colon or `yes`/`no`):

```yaml
thread: <thread>
elements:
- id: <snake_case, unique>          # PL modules keep their module name
  name: <readable name>
  parent: <product-tree id or element id>
  kind: pl-module | ps-component | device | external
  origin: developed | off-the-shelf
  function: <one sentence>
  basis: [<requirement ids, RC-ids (taken, level system), SD-ids, ISS-n>]
interfaces:
- id: <id>
  ends: [<element or product-tree id>, <...>]
  items: [<what crosses, named as the source names it>]
  methods: [<method ids the interface carries>]   # PS–PL and PS–vendor-driver interfaces
  basis: [...]
methods:
- id: <element>.<method>
  element: <element id>
  purpose: <what it achieves; never a register>
  parameters: [{name: <n>, range: <r>}]
  precondition: <state required>
  completion: <how the caller knows it is done>
  idempotent: "yes" | "no"
  basis: [...]
# off-the-shelf method: element, purpose, vendor: <driver, function, document>, basis
clocks:
- {id, source, consumers: [...], basis: [...]}
resets:
- {id, source, consumers: [...], basis: [...]}
allocations:
- requirement: <id>
  to: [<element or interface ids>]   # or
  issue: ISS-<n>
decisions:
- id: SD-<nnn>
  question, options (2 to 4), choice (one of the options), rationale
  anchors: [<RC-ids, passage ids, ISS-n>]
  status: draft
```

The PS software, by default (spec §4 rule 1): one driver per developed PL module of the thread (`ps-component`, developed), the vendor drivers the thread calls (`ps-component`, off-the-shelf: the board vendor's clock-device driver, the RFDC driver) and one application layer (`ps-component`, developed) that runs the flows. Anything else is a decision.

## Steps

Checkpoint after each step: run the sensors, write the log entry, commit.

1. **Level.** Give every candidate of `arch/recovery/<thread>.yaml` its level (spec §3 rule 5). The test: would a flow of the thread, or the boundary of the card, show the difference if the choice were otherwise? Yes: `system`; no, it is inside the PL: `pl`; inside the PS software: `ps`. Write the counts per level and the `pl` and `ps` decisions as one table in the log. Sensor: `check_recovery.py`.
2. **Elements and interfaces.** After the rulings of the knowledge base on the thread's modules (skill rule 7). From the thread requirements and the taken `system` candidates: the elements of the thread under the first-level elements of the product tree, their interfaces, the clocks and resets that cross them. An earlier element enters only through its candidate. The open issues on the structure (for SFU: the reset tree, the module name) are flagged in the items they hold, not resolved.
3. **Driver methods.** The methods the thread needs: those a requirement names or implies, and those an expected flow of the thread will call (bring-up, configuration, enable, read-back, monitoring). Taken from the driver-method candidates where they fit; never a register name or field (AD-05). Vendor methods cited, not specified.
4. **Allocation.** Every thread requirement to one or more elements or interfaces, or to an issue (spec §4 rule 2), along the whole chain (the architect, decided in the first run of this activity): every element and interface that must act for the requirement to hold, from the external command (the management interface) through the application, the stored value, the interface that carries the call and the module behind it, the vendor driver, its downstream bus and the device it drives, to the signal path where the effect is. The developed drivers and the application-to-developed-driver interfaces, which carry no method, stay out: a driver realizes its module's methods. Write the rule as a comment above `allocations`.
5. **Decisions.** Each taken `system` decision candidate becomes an `SD` decision, rewritten in this thread's terms, its RC-id as an anchor. A design statement of the source in the thread's sections (`syr/stated/passages.yaml`) that the candidates do not cover is taken up as a decision or rejected with its reason in the log (spec §4 rule 3).
6. **Independent reading.** Give a subagent (`aeo-judgement`) the thread requirements and the elements, interfaces and methods, not the allocation. It allocates 20 requirements taken at random (seed in the log), with their texts from `req_texts.py` and the allocation rule of step 4. Each difference from your allocation: fix it or keep it, with the reason, in the log. Above 5 different, stop and report.
7. **Gate.** Generate the structure view (`structure_view.py`; interfaces labelled by id), render it with the `plantuml` skill. Show the project authority, in this order: the view; the elements per first-level element with their methods; the allocation as counts per element and the requirements held by issues; the `SD` decisions as one table (question, choice); the `pl` and `ps` decisions that wait for their level; the open issues with options and a recommendation each, one unit per issue. Record the answers verbatim in the log, apply them, run the checks again.

## Sensors

`uv run <skill>/scripts/check_structure.py <project> <thread>` after steps 2 to 5 and after the gate; `check_recovery.py` after step 1. A failure that an open issue holds is listed in the log with the issue.

## Run log

As activity 1 (`recovery.md`), title `# Structure and allocation, <thread>, <project>, <date>`; at each step also the counts of elements, interfaces, methods, allocations and decisions.
