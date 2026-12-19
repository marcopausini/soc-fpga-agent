# 2. Structure and allocation

Spec §3 rule 5, §4 (AD-15, AD-17, AD-18, AD-19). Level 1, the whole system, after the device gate of every part type it uses (devices.md). Product the element files and `arch/model/system.yaml`; sensor `check_structure.py`; views `structure_view.py`, `clock_view.py`.

| Budget | Limit |
|---|---|
| Tokens written | 1 M per run; level 1 about 3 M (estimate: the first thread's 0.77 M for 23 elements and 109 allocations, the whole system about five times its subrequirements) |
| Elements | 100 (more: design definition; ask) |
| Question rounds | 3, the gate included |

## Product

```yaml
# arch/model/elements/<id>.yaml, one per element
id: <snake_case>                   # PL modules keep their module name; a first-level element: its product-tree id, no parent
name: <name>
parent: <product-tree or element id>
kind: device | block | ip | pl-firmware | ps-software | pl-module | ps-component
origin: developed | off-the-shelf  # device, block, ip off-the-shelf; ps-component either
function: <one sentence>
basis: [<requirement ids, passage ids, RC-ids (taken, system), SD-ids, ISS-n>]
part_type: <part type>             # off-the-shelf: its approved device model (devices.md); a vendor driver: the part types it drives (a list); or issue: ISS-<n>
allocated_to: <element id>         # pl-firmware, ps-software: the bought block that hosts it, never its parent
values: [{profile: <item>, value (or {<clock mode>: value}), unit, basis}]   # an off-the-shelf element with no developed element above it (AD-18); clock frequencies are clock items
interfaces:                        # held by its first end that is an element
- {id, ends: [a, b], items: [<as the source names them>], methods: [<method ids>], basis}
clocks:                            # held by its source; from an external source, by its first consumer
- {id, source: <element or external item>, port: <clock-out of its part type>, consumers: [<element or element.port>],   # a clock-in port, or a data port for a lane's clock
   from: [<clock ids>],            # a clock derived in a developed element
   modes: [<clock modes>],         # only where it is absent in some mode
   frequency: {<clock mode>: <value or {tbd: ISS-n}>}, unit, basis}
syncs: [<as clocks, sync-out and sync-in ports, no frequency>]
resets: [{id, source, consumers, basis}]
crossings: [{id, from, to, at, basis}]   # clock, sync or reset ids; held by the element it is at
methods:                           # a developed pl-module only
- id: <element>.<method>
  element: <element id>
  purpose: <what it achieves>
  parameters: [{name, range}]
  precondition: <state required>
  completion: <how the caller knows it is done>
  idempotent: "yes" | "no"
  access: read | write             # write: a call can change a state another call or the signal path observes (register value, configuration, enable, cleared or clear-on-read event, started sequence, reset, driver instance state); else read (spec §4, AD-05)
  basis: [...]
```

```yaml
# arch/model/system.yaml
clock_modes: [{id, name, basis}]
allocations:
- {requirement: <id>, to: [<element or interface ids>]}   # or issue: ISS-<n>
decisions:
- {id: SD-<nnn>, question, options (at least 2; 3 for a project-wide decision, judged at the gate), choice, rationale, anchors, status: draft}
subfunctions: [...]                # white-box, added by threads (scenarios.md)
flows: [...]                       # added by threads (scenarios.md)
```

A bought part is a `device` element, its blocks `block` elements below it; a bought IP an `ip` element below the module that wraps it. The firmware of the programmable logic and the software of the processors are `pl-firmware` and `ps-software`, allocated to their block, with their modules and components below them (AD-17). A vendor method is in the device model and is called on the element the vendor driver drives (`<element>.<method>`); a vendor driver component carries none.

PS software by default: one driver per developed PL module, the vendor drivers (off-the-shelf), one application layer that runs the flows. Anything else is a decision.

## Steps

Run once for the whole system after the catalogue gate; one checkpoint per step, and per functional area in step 5.

1. **Level** every candidate of `for: level-1` and of a thread released before level 1: if the choice went otherwise, would a flow or the card boundary show it? Yes `system`; else `pl` or `ps`, parked (spec §3 rule 5): outcome `excluded`, reason "level pl: decided in activity 4 of its module" or "level ps: waits for the PS level"; the gate lists them apart from the exclusions. Log counts per level and the parked decisions. Sensor `check_recovery.py`.
2. **Elements and interfaces** under every first-level element of the product tree, with their resets and crossings: the elements an allocated requirement or an interface needs. Each bought part and its blocks refer to their part type; each developed whole is allocated to its block; the values chosen for a part no developed element holds or wraps go in its file, within the profile's range. Earlier elements enter only through their candidates. Open issues are flagged on the items they hold.
3. **Clocks and synchronization.** The clock modes; every clock and sync from its source (an external item, an `oscillator` of a part, or a lane's clock through a `cdr`) through the parts' ports to the clock domains of the elements, its frequency in each of its modes within the ports' ranges; the lock conditions come from the device models. `clock_view.py`, rendered to SVG.
4. **Driver methods** are not written here: the thread whose flow or allocated requirement needs one writes it (spec §4 rule 4; scenarios.md, elements.md). The methods of a thread released before level 1 move with their elements; its vendor methods go to the device model of the driven part (devices.md) and its calls to `<driven element>.<method>`, at the scenario gate held with this gate.
5. **Allocation** of every subrequirement of `SYR`, one functional area at a time (`syr/areas/`), each read in `req_texts.py` with the statements above it (spec §4 rule 2):
   - a stated requirement (kind `row`): along its **whole chain**, once: every element and interface that must act for it to hold, from the external command through the application, the stored value, the interface carrying the call and the module behind it, the vendor driver, its bus and device, to the signal path;
   - a subrequirement below it (kind `sub` or `reworded`): only the elements and interfaces its own words name, read with the statements above it; it does not repeat their chain. A tap point it names: the elements that provide the tap, not the command path to it.

   Developed drivers and application-to-driver interfaces carry no method and stay out. Conventions where the rule leaves room:
   - **Hosts.** Where a stated requirement's chain crosses between the processors and the programmable logic, the processor system and the interface between them are on that chain; its subrequirements do not repeat them.
   - **Order between modules.** A subrequirement that orders a module against another (before, after, fed by) goes to the module it constrains and its interfaces on the path to the modules named, not to the neighbouring modules.
   - **Element that acts.** A subrequirement goes to the element that holds the value or performs the behaviour its words name: the application where it writes or decides; the programmable-logic module where it holds or computes; the firmware as a whole only where the words name it as a whole. Two elements that only pass the command on stay on the stated requirement's chain: the developed module that commands a bought block through the IP it wraps (the subrequirement goes to the IP and the block), and the application where it only forwards a value to the element that acts.

   Write this rule and its conventions as a comment above `allocations`.
6. **Decisions.** Each taken `system` decision candidate becomes an `SD`, its RC-id an anchor. Each design statement of the source (`syr/stated/passages.yaml`) is taken up or rejected with its reason.
7. **Blind reading**: the reader allocates 20 random subrequirements from the elements, interfaces and methods, given each text with the statements above it (`req_texts.py`) and step 5 in full, both kinds and the conventions. Each difference is a **difference of convention** or a **miss**:
   - a difference of convention: one that a convention of step 5 decides (Hosts, Order between modules, Element that acts); the side that departs from the convention is corrected or kept with its reason. Reported apart, by cause; not counted against the limit.
   - a miss: any other difference, an element or interface missing, wrong or in excess on either side. Limit 5 misses.

   A difference that the rule leaves open and no convention decides is a miss, and the gate gets a question on a new convention. Each difference is fixed or kept with its reason.
8. **Structure gate**, in order: the structure view; the clock views; elements per first-level element with their methods, part types and hosts; allocation counts per element and requirements held by issues; the blind reading's misses and differences of convention, by cause; `SD` decisions (question, choice); the recovery list with its exclusions; parked candidates (a `pl` one whose module step 2 did not keep: reason "not required"); for a thread released before level 1, its candidates' outcomes and its scenario mapping (scenarios.md, held with this gate); one unit per open issue. After approval, release (release.md).

A later change a thread needs (an element, an interface, an allocation) is made by these rules, flagged, and approved at the structure gate held with the thread's scenario gate; then released anew.
