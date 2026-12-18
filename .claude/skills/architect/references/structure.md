# 2. Structure and allocation

Spec §3 rule 5, §4 (AD-15). Level 1, the whole system. Product `arch/model/system.yaml`; sensor `check_structure.py`; view `structure_view.py`.

| Budget | Limit |
|---|---|
| Tokens written | 1 M per run; level 1 about 3 M (estimate: the first thread's 0.77 M for 23 elements and 109 allocations, the whole system about five times its subrequirements) |
| Elements | 100 (more: design definition; ask) |
| Question rounds | 3, the gate included |

## Product

```yaml
elements:
- id: <snake_case>                 # PL modules keep their module name
  name: <name>
  parent: <product-tree or element id>
  kind: pl-module | ps-component | device
  origin: developed | off-the-shelf
  function: <one sentence>
  basis: [<requirement ids, passage ids, RC-ids (taken, system), SD-ids, ISS-n>]
interfaces:
- {id, ends: [a, b], items: [<as the source names them>], methods: [<method ids>], basis}
methods:
- id: <element>.<method>
  element: <element id>
  purpose: <what it achieves>
  parameters: [{name, range}]
  precondition: <state required>
  completion: <how the caller knows it is done>
  idempotent: "yes" | "no"
  basis: [...]
  # off-the-shelf: element, purpose, vendor: <driver, function, document>, basis
clocks: [{id, source, consumers, basis}]
resets: [{id, source, consumers, basis}]
crossings: [{id, from, to, at, basis}]   # clock or reset ids; at: element or interface
allocations:
- {requirement: <id>, to: [<element or interface ids>]}   # or issue: ISS-<n>
decisions:
- {id: SD-<nnn>, question, options (at least 2; 3 for a project-wide decision, judged at the gate), choice, rationale, anchors, status: draft}
subfunctions: [...]                # white-box, added by threads (scenarios.md)
flows: [...]                       # added by threads (scenarios.md)
```

PS software by default: one driver per developed PL module, the vendor drivers (off-the-shelf), one application layer that runs the flows. Anything else is a decision.

## Steps

Run once for the whole system after the catalogue gate; one checkpoint per step, and per functional area in step 4.

1. **Level** every candidate of `for: level-1` and of a thread released before level 1: if the choice went otherwise, would a flow or the card boundary show it? Yes `system`; else `pl` or `ps`, parked (spec §3 rule 5): outcome `excluded`, reason "level pl: decided in activity 4 of its module" or "level ps: waits for the PS level"; the gate lists them apart from the exclusions. Log counts per level and the parked decisions. Sensor `check_recovery.py`.
2. **Elements and interfaces** under every first-level element of the product tree, with their clocks, resets and crossings: the elements an allocated requirement or an interface needs. Earlier elements enter only through their candidates. Open issues are flagged on the items they hold.
3. **Driver methods** are not written here: the thread whose flow or allocated requirement needs one writes it (spec §4 rule 4; scenarios.md, elements.md). The methods of a thread released before level 1 move with their elements.
4. **Allocation** of every subrequirement of `SYR`, one functional area at a time (`syr/areas/`), along the **whole chain**: every element and interface that must act for the requirement to hold, from the external command through the application, the stored value, the interface carrying the call and the module behind it, the vendor driver, its bus and device, to the signal path. Developed drivers and application-to-driver interfaces carry no method and stay out. Write this rule as a comment above `allocations`.
5. **Decisions.** Each taken `system` decision candidate becomes an `SD`, its RC-id an anchor. Each design statement of the source (`syr/stated/passages.yaml`) is taken up or rejected with its reason.
6. **Blind reading**: the reader allocates 20 random subrequirements (texts from `req_texts.py`, the step-4 rule) from the elements, interfaces and methods. Limit 5.
7. **Structure gate**, in order: the view; elements per first-level element with their methods; allocation counts per element and requirements held by issues; `SD` decisions (question, choice); the recovery list with its exclusions; parked candidates (a `pl` one whose module step 2 did not keep: reason "not required"); for a thread released before level 1, its candidates' outcomes and its scenario mapping (scenarios.md, held with this gate); one unit per open issue. After approval, release (release.md).

A later change a thread needs (an element, an interface, an allocation) is made by these rules, flagged, and approved at the structure gate held with the thread's scenario gate; then released anew.
