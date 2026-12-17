# 2. Structure and allocation

Spec §3 rule 5, §4. Product `arch/model/<thread>.yaml`; sensor `check_structure.py`; view `structure_view.py`.

| Budget | Limit |
|---|---|
| Tokens written | 1 M (first run: 0.77 M) |
| Elements | 40 (more: design definition; ask) |
| Question rounds | 3, the gate included |

## Product

```yaml
thread: <thread>
elements:
- id: <snake_case>                 # PL modules keep their module name
  name: <name>
  parent: <product-tree or element id>
  kind: pl-module | ps-component | device | external
  origin: developed | off-the-shelf
  function: <one sentence>
  basis: [<requirement ids, RC-ids (taken, system), SD-ids, ISS-n>]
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
allocations:
- {requirement: <id>, to: [<element or interface ids>]}   # or issue: ISS-<n>
decisions:
- {id: SD-<nnn>, question, options (2 to 4), choice, rationale, anchors, status: draft}
```

PS software by default: one driver per developed PL module, the vendor drivers the thread calls (off-the-shelf), one application layer that runs the flows. Anything else is a decision.

## Steps

1. **Level** every recovery candidate: if the choice went otherwise, would a flow or the card boundary show it? Yes `system`; else `pl` or `ps`. Log counts per level and the parked `pl`/`ps` decisions. Sensor `check_recovery.py`.
2. **Elements and interfaces** of the thread under the product tree's first-level elements, with their clocks and resets. Earlier elements enter only through their candidates. Open issues are flagged on the items they hold.
3. **Driver methods** a requirement or an expected flow needs (bring-up, configuration, enable, read-back, monitoring). Vendor methods cited.
4. **Allocation** along the **whole chain**: every element and interface that must act for the requirement to hold, from the external command through the application, the stored value, the interface carrying the call and the module behind it, the vendor driver, its bus and device, to the signal path. Developed drivers and application-to-driver interfaces carry no method and stay out. Write this rule as a comment above `allocations`.
5. **Decisions.** Each taken `system` decision candidate becomes an `SD`, its RC-id an anchor. Each design statement of the thread's sections (`syr/stated/passages.yaml`) is taken up or rejected with its reason.
6. **Blind reading**: the reader allocates 20 requirements (texts from `req_texts.py`, the step-4 rule) from the elements, interfaces and methods. Limit 5.
7. **Gate**, in order: the view; elements per first-level element with their methods; allocation counts per element and requirements held by issues; `SD` decisions (question, choice); parked `pl`/`ps` decisions; one unit per open issue.
