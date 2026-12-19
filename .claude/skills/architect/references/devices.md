# 1. Device model

Spec §1, §3 (rule 6), §7, §8 (AD-17, AD-18). Activity 1, one off-the-shelf part type per run, after the recovery list: each part type the product tree names or a requirement needs; a composite part after the part types of its blocks. Product `arch/model/parts/<part type>.yaml`; sensors `check_device.py`, `check_recovery.py`; view `clock_view.py <project> --part <type>`.

| Budget | Limit |
|---|---|
| Tokens written | 0.6 M per run (estimate; a large part type: two runs, at a checkpoint) |
| Items | 100 (more: beyond what the requirements use; ask) |
| Question rounds | 3, the gate included; at most 4 units per round |

## Product

```yaml
part_type: <id>                    # the file name
blocks: [{id, part_type}]          # a composite part: the part types it is made of, each with its own device model
ports: [{id, kind: clock-in | clock-out | sync-in | sync-out | data | control, range, from: [<port or internal ids>], lock: <state or monitor id>}]
interfaces: [{id, to: ps | pl, ports}]
internals: [{id, kind: pll | divider | tile | mux | oscillator | cdr, inputs: [<port or internal ids>]}]   # reference, enough to draw
states: [{id, entry: <condition>, transitions: [{to, when}]}]
monitors: [{id, reads, meaning}]
profile: [{id, range}]             # the parameters we set (AD-18); the values chosen are not here
characteristics: [{id, per: [{configuration, value | range, unit}]}]
methods: [{id, purpose, parameters: [{name, range}], precondition, completion, idempotent: "yes" | "no", access: read | write, errors, vendor: <driver function>} | {id, purpose, gap: ISS-<n>}]   # access as structure.md; written by the thread whose flow calls the method
# every item also: cite: <citation or list>, uses: [<requirement, OPS-, WSF- ids, clock-view, ISS-n>]
```

A range is `{min, max, unit}` (a fixed frequency: min = max) or `{set: [...], unit}` (the unit for numbers only); every clock and sync port has one. An `oscillator` is a clock born in the part; a `cdr` recovers a clock from a `data` port. The lock condition of a clock is on its port. A value no source states is `{tbd: ISS-<n>}`, issue "TBD: <fact> of <part type>", kind `tbd-device`, owner the source authority, or bench where only a measurement gives it. A method we need that the vendor driver lacks is a driver gap, issue "Driver gap: <method> of <part type>", kind `driver-gap`, owner the software team. Citation forms: `pdf-sources` (`<file>.pdf p.<page> (b:<id>)`; a PDF without a derived copy `<file>.pdf p.<page>` with a `quote`; `<path under sources/>.html §<section text>`); driver code `<path under sources/>#<symbol>`. A fact goes to the part type whose boundary shows it; a bought IP is a part type of its own. A flow calls a vendor method on the element the vendor driver drives (`<element>.<method>`, offered by `archmodel.py`).

## Steps

One checkpoint per step.

1. **Needs.** The requirements of `SYR` and the catalogue scenarios that use the part (`req_texts.py`, a search of `syr/graph/` and `eli/opscon.yaml`); the model holds what they use, not the whole part (spec §3 rule 6).
2. **Source map.** The part's vendor documents and driver code in `sources/`; their headings in `derived/INDEX.md` (`pdf-sources`). Read the blocks between markers, never a whole copy; a figure or a suspect table from the PDF. Log what was read.
3. **Draft**, before any candidate: black box (ports, clocks and syncs with their ranges, interfaces); internals; states and monitoring points; profile and characteristics; methods or gaps.
4. **Candidates.** The part's facts in the earlier architecture become `device-fact` candidates, `for: <part type>` (recovery.md); a released thread's vendor methods are already `driver-method` candidates of level 1: decide them here, write no second candidate. The vendor's documents win: a candidate that conflicts with them is `contradicted`, with an issue. Log the counts per kind and outcome.
5. **Sensors.** `check_device.py`, `check_recovery.py`; `clock_view.py --part`, rendered.
6. **Blind reading** of 15 random items: from their names and the source map, the reader finds the value, range and citation. Limit 3.
7. **Device gate**, in order: the part view; the black box with its clocks; states and monitoring points; profile ranges; methods and gaps; the TBD issues; contradicted candidates; the counts of `check_device.py`; differences from the candidates. After approval, release (release.md).

A later change (a method a flow needs, a new vendor revision) is made by these rules and released anew. Its device gate is held alone when no flow needs it and it changes no element, interface, allocation or clock item of level 1; held with the flow's scenario gate when a flow needs it; held with the structure gate when it changes level 1 (spec §8). A device gate held with another gate is approved with that gate.
