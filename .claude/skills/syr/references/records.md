# SYR records

The records of a project are JSON Lines under `syr/records/`, in git. You write them only through `$SYR` (the tool, run from the workspace root). Never edit a record file by hand. The tool refuses a field a kind does not hold, so no derived state, count or reverse link can be written. Each write is one commit.

## Writing

- `$SYR put <kind> [--activity A<n>] [--issue I-xxxx] [--message <text>]`: JSON objects on stdin, one per line. The kind is the file name or its singular. The commit is `[A<n>] ...`; the default activity is in the table. Every record is validated, and nothing is written if one fails.
- `--issue` is required for activity A13 (applying an answer). It is also needed to change a requirement that a release covers, and a context row or condition row that is confirmed (apart from `basis`, `other_names`, `added_since_confirmation`, `defined_by`, `why_not`, `by`); the issue must hold an answer and have that item in question.
- A record whose key already exists replaces it: `put` of `context`, `conditions`, `topics`, `names`, `sources`, `requirements`, `issues`, `findings` by the key; `items` by `figure` and `fact`; `parts` replaces all parts of every statement named in the input. `start` and `settlements` are appended.
- After each `put` the tool prints what remains (checks failing). That is the work left, not an error.
- Not written by `put`: `statements` and the `file` and `sha256` of a source (`$SYR list`), `approvals` (`$SYR confirm`, `$SYR approve`), an issue's `acts` (`$SYR answer`), `departures` (`$SYR departure`), readings (`$SYR reading submit`, by readers), the methodology line of `start` (`$SYR init`).
- Revisions are named by their full identifier in every record; a tag is a name beside it, never instead of it.

## The `by` stamp

Every record except `start` carries `by: {"role": "writer", "instance": "<your instance>", "model": "<model>"}`, all three non-empty. Readings carry theirs in the header, filled by `reading submit`.

## Identifiers

- Statements: `<prefix>-<section>-<n>`, figures `<prefix>-<section>-F<n>` (e.g. `FX-1-2.1`, `FX-1-F1`), given by `list`. Quoted `words` must occur verbatim in the statement's text, a cell or a figure label.
- Requirements `R-xxxx`, issues `I-xxxx`, findings `F-xxxx`: four lowercase hex digits chosen at random, not already used, never reused. Records are never deleted: a requirement is withdrawn, an issue is closed.
- Other keys are the item's own name: context `name`, conditions `dimension`, topics `topic` (number), names `name`, sources `id`.
- References in an issue's `items[].ref`: a statement id, `R-xxxx`, `I-xxxx`, `context:<name>[.<field>]`, `condition:<dimension>`, `item:<figure> <fact>`, `topic:<n>`, `source:<id>`, `start:<field>`, `name:<x>`.

## Kinds

| File | Written by | One line per | Fields (allowed values) |
|---|---|---|---|
| `start` | `put start` (A1) | start condition | `field`, `words` (verbatim), `who`, `when`, `where`, `input`, `span` (all but `input`, `span` required; no `by`) |
| `statements` | `list` | statement | filled by the tool |
| `sources` | `put` (A3) | source document | `id`, `analysed` (true/false), `marks`, `handed_to`, `system_terms`, `superseded_by`, `by`. `file`, `sha256` filled by `list` |
| `context` | `put` (A3) | context row | `name`, `part` (`edge`, `interface`, `outside`), `other_names` (`{name, sameness}`), `side` (`inside`, `outside`, `undecided`; edge), `port`, `far_end`, `entries` (`{what, direction}`; direction `in`, `out`, `both`, `not stated`), `governing`, `basis` (statement ids, `item` keys, `start:<field>`), `status` (`draft`, `confirmed`, `undecided`, `withdrawn`; `withdrawn` only by an applied answer, with its issue in `issue`), `issue`, `why_not`, `added_since_confirmation`, `drafted` (true where the agent drafted the name: not found verbatim in what the row cites), `by` |
| `conditions` | `put` (A3) | condition dimension | `dimension`, `alternatives`, `wordings` (`{alternative: [wordings]}`), `defined_by`, `set_by`, `status` (as context), `issue`, `why_not`, `drafted`, `by` |
| `topics` | `put` (A3) | topic of the methodology list | `topic`, `name`, `tailored` (`applies`, `does not apply`), `found` (statement ids), `tailoring` (the authority's words: `{words, input, span, who, when, where}`), `by` |
| `names` | `put` (A10) | named thing checked | `name`, `by` |
| `items` | `put` (A5) | kept figure reading item | `figure`, `fact`, `labels` (quoted), `relation`, `direction`, `basis`, `sure` (`yes` or `unsure: ...`), `readings` (`same in both`, `one reading only`, `differ`), `reading_2`, `against_body` (`{same: [ids], differs: issue, figure_only: issue}`), `type`, `kind`, `ground`, `names`, `by`. Needs V1 confirmed |
| `parts` | `put` (A6) | part of a statement | `statement`, `words` (list, verbatim), `type` (`information`, `context`, `verification`, `decision`, `requirement`, `open`), `kind` (type `context` only: `interface characteristic`, `external constraint`, `assumption`), `ground` (type `requirement` only: `external need`, `imposed`, `ruled`, or null), `names`, `reason` (the deciding words), `rests_on` (ids of the statements outside the part on which its type rests, §5.2), `at` (per words, `[start, end]` where they stand in the Text, or null), `added_by_reading`, `restates`, `by`. Needs V1 confirmed. The type, kind and ground recorded are never rewritten by an answer: the current ones are derived from the issue's dispositions |
| `requirements` | `put` (A8) | requirement | `id`, `text` (markers `⟨... : I-xxxx⟩` at a gap), `object`, `citations` (`{statement, words, role}` or `{item, role}`; role `from`, `with`), `answers` (issue ids with a recorded answer), `method` (`test`, `demonstration`, `inspection`, `analysis`), `withdrawn` (null or `{reason, successors}`), `by`. Each statement cited `from` is classified |
| `issues` | `put` (A11) | issue | `id`, `question`, `family`, `items` (`{ref, words, as}`; `as` `question` or `rests`), `who_can_answer`, `analysis` (prose: search, reasoning), `admissible` (`[{label, text, changes: [{ref, how}], open}]`, one `open: true`, the answer that leaves the issue open or defers it), `recommended` (`{label, rationale}`), `proposes` (`[{requirement, basis: implication or gap, derivation}]`), `follows` (`{issue, map: {its label: this label or null}}`: the issue this one's answer follows), `same_decision` (`[{issue, map}]`), `status` (the resolution: `open`, `closed`), `acts` (by `answer`), `dispositions` (`[{ref, words, disposition: stands, rejected or changed, type, kind, ground, names}]`, when applying the answer), `closed_how` (`applied`, `source answers`, `same items`, `nothing in question`, or null), `closed_on` (what a closure without an answer rests on), `remark`, `by` |
| `settlements` | `put` (A7) | settled difference of a reading | `reading`, `item`, `difference`, `settled`, and for a third reading's finding that stands `recurs`, `cause`, `selector`, `reading_kind`, `by` |
| `approvals` | `confirm`, `approve` | act of the authority | filled by the tool |
| `findings` | `put` (A14) | finding reference | `id`, `owner` (`Method Engineering`, `Agent Engineering`), `owner_id` (the owner's identifier, as the owner gives it), `rule` (the rule or implementation part), `what`, `items` (the project items it leaves not done), `reading_kind`, `settled_by` (`{revision (full), record}`, the owner's), `by` |
| `departures` | `departure` | direction departing from the specification | filled by the tool: `id`, `rule`, `followed`, the words with input, span, who, when, where |
| `readings/<id>.jsonl` | `reading submit` (readers) | reading result | header and rows by the tool |

## One example per kind

Each line is one stdin record, with `W` standing for `{"role":"writer","instance":"w1","model":"opus"}` written out in full.

```
put start         {"field":"system_of_interest","words":"the UNIT","who":"project authority","when":"2026-12-01","where":"chat"}
put sources       {"id":"SRC-FX","analysed":true,"by":W}
put context       {"name":"REF input","part":"interface","port":"REF connector","far_end":"clock source","entries":[{"what":"10 MHz reference","direction":"in"}],"basis":["FX-1-2.1","FX-1-2.2"],"status":"draft","by":W}
put context       {"name":"clock source","part":"outside","basis":["FX-1-2.2"],"status":"draft","by":W}
put conditions    {"dimension":"mode","alternatives":["A","B"],"wordings":{},"defined_by":["FX-1.1-2.1"],"set_by":"configuration","status":"draft","by":W}
put topics        {"topic":1,"name":"Power","tailored":"applies","found":["FX-1-4"],"by":W}
put names         {"name":"UNIT","by":W}
put items         {"figure":"FX-1-F1","fact":"a line joins clock source and UNIT","labels":["clock source","UNIT"],"relation":"connection","direction":"in","basis":"line from x=20 to x=90","sure":"yes","readings":"same in both","against_body":{"same":["FX-1-2.2"]},"type":"context","by":W}
put parts         {"statement":"FX-1-2.1","words":["The UNIT shall accept a 10 MHz reference at the REF input."],"type":"requirement","ground":"external need","names":["REF input"],"reason":"shall","by":W}
put parts         {"statement":"FX-1-2.2","words":["The REF input is driven by the clock source."],"type":"context","kind":"interface characteristic","names":["REF input"],"reason":"driven by","by":W}
put requirements  {"id":"R-0a01","text":"The UNIT shall accept a 10 MHz reference at the REF input.","method":"test","answers":[],"citations":[{"statement":"FX-1-2.1","words":["The UNIT shall accept a 10 MHz reference at the REF input."],"role":"from"}],"withdrawn":null,"by":W}
put requirements  {"id":"R-0a03","text":"Where mode is A, the UNIT shall output at 5 dBm.","method":"test","answers":[],"citations":[{"statement":"FX-1.1-2.1","words":["the UNIT outputs at 5 dBm"],"role":"from"},{"statement":"FX-1.1-2.1","words":["In mode A"],"role":"with"}],"withdrawn":null,"by":W}
put issues        {"id":"I-0001","question":"Is the FPGA given or chosen?","family":"given or chosen","who_can_answer":"HW lead","items":[{"ref":"FX-1-5","words":["The UNIT uses an FPGA to process data."],"as":"question"}],"status":"open","analysis":"Searched ...","admissible":[{"label":"a","text":"given","changes":[{"ref":"FX-1-5","how":"record kind"}],"open":false},{"label":"b","text":"chosen","changes":[{"ref":"FX-1-5","how":"record kind"}],"open":false},{"label":"c","text":"left open or deferred","changes":[{"ref":"FX-1-5","how":"nothing"}],"open":true}],"recommended":{"label":"c","rationale":"the source does not say"},"closed_how":null,"proposes":[],"by":W}
put issues        {"id":"I-0003","question":"What is the output power in mode B?","family":"coverage per condition: mode","items":[{"ref":"R-0a04","as":"question"},{"ref":"condition:mode","as":"rests"}],"status":"open","analysis":"...","admissible":[...],"recommended":{...},"proposes":[{"requirement":"R-0a04","basis":"gap","derivation":"mode B is an alternative of the condition row mode"}],"by":W}
put settlements   {"reading":"context-1","item":"REF input","difference":"far end","settled":"corrected","by":W}
put findings      {"id":"F-0a01","owner":"Method Engineering","owner_id":"","rule":"process.md §<n>","items":["FX-1-5"],"what":"the rule could not be applied because ...","by":W}
```

(The settlement and finding lines are not in the fixture; their fields are those the tool accepts.)

## The authority's words

The authority's reply is saved exactly as received to a new file in `syr/inputs/`. The words of an act are the span `start:end` (characters, end exclusive) of that file; the tool copies them from the file, you never retype them. A span that holds no words, or a file outside `syr/inputs/`, is refused.

- Acts on issues: `$SYR answer` (forms in `cli.md`, "Acts of the authority"). Each act is appended to the issue's `acts`: `{act: answer, deferral or forwarding, words, input, span, who, when, where, chosen, disposing, conditions, from}`. The disposition (answered, deferred, forwarded) is that of the last act, derived. A deferral or forwarding leaves the issue `open`; nobody writes after an answer.
- After applying an answer (A13, `put --issue I-xxxx`), give each part and reading item in question its disposition in the issue (`dispositions`), and set the issue `closed` with `closed_how: applied`.
- Confirmation (A4) and release: `$SYR confirm`, `$SYR approve` (forms in `cli.md`). The record holds the full revision and the tag; a release is tagged `release-<n>` by the tool after its record.
- A reply that names no revision, scope or rows is no act. Write nothing; ask again.

## Derived, never recorded

Held (a requirement an open issue has in question), proposed, approved, covered, an issue's disposition, a part's current type, kind and ground, a condition for reconsideration occurred, waiting, one decision, consequential or routine, items not done, readings current, units, counts, stage, check results, reverse links (statement to requirements, requirement to issue), what remains. The tool computes them (`status`, `check`, `sel`, `view`, `currency`); `put` refuses a field that would store one.
