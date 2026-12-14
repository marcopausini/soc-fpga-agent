<!-- syr prompt: areas task (iteration 0), version 1 -->
# Task: propose the functional areas and the section map

A functional area names one subject of the system of interest: a function it performs, an interface it serves, a resource it manages. The areas group the requirements for their analysis and review; they are a view, never part of an identifier.

The inputs:

- `sections.md`: one row per section of the source, in document order: its number, its heading, its passage count, the rows of each configured table that lie in it and that cite it, whether it is a stub, and the codes of the requirement identifiers of the rows that cite it, with their counts.
- `facts.md`: the system context and product tree, as approved: the external items, the interfaces with an external end, and the developed elements with their parent, the quotes of their sources and their notes.

What to write:

1. `areas`: seven to nine areas, each with an `id` (short, lower case, no spaces), a `name`, its `subject` in one sentence, and its `basis`: the identifiers of the items of `facts.md` that the area's subject rests on, at least one. An area is never named after a requirement type (functional, performance, interface, operational, quality, environmental, design constraint, compliance) or a discipline (hardware, firmware, software, programmable logic, processing system, processor, fabric, clock devices).
2. `sections`: every section of `sections.md`, once, by its number, quoted as a string, with the `area` of its subject. A section of general matter gets the area `none` with a `note` that says which: the front matter (section `0`), a chapter header (a section whose own passages are its heading only), a stub, a section that holds only rows of the configured tables. Every area is used by at least one section.
3. `questions`: what the inputs leave open, such as a section whose subject lies in two areas, or an area whose basis is unclear. Each question names its `sections` and `areas`, and gives `options`, each with a `key`, a `text` and an `effect`, one of:
   - `map <section> <area>`; `map <section> none <note>`;
   - `keep`;
   - `rename <area> <name>`;
   - `merge <area> <area>` (the first merged into the second);
   - `split <area> <new id> <name> <sections>` (the sections, comma-separated without spaces, move to the new area);
   - `issue`.

   Give the `recommendation` (the key of an option) and its `reason`. Write `questions: []` when nothing is open.

Reply form:

```yaml
areas:
  - id: link
    name: "Host link"
    subject: "The exchange of requests and replies with the host."
    basis: [ABCDEF, GHJKLM]
sections:
  "0": {area: none, note: "front matter"}
  "2.1": {area: link}
questions:
  - question: "Does section 2.2 belong to link or to ports?"
    sections: ["2.2"]
    areas: [link, ports]
    options:
      - {key: a, text: "Map 2.2 to link", effect: "map 2.2 link"}
      - {key: b, text: "Keep it as proposed", effect: "keep"}
    recommendation: b
    reason: "Its rows cite the ports."
```
