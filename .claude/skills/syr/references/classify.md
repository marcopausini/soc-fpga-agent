# Classifying a statement (step 2)

## The ordered test

First yes wins. A "shall" in a source decides nothing.

| # | Type | Test | Goes to |
|---|---|---|---|
| 1 | information | States nothing about the system or its use: heading, table header, definition, reference, history, figure caption that only names the figure. | nowhere; kept so that every row is accounted for |
| 2 | context | About the environment, the users or the use of the system, not a property of the system: what another unit does, an assumption, an operating scenario, a stakeholder goal. | the system context |
| 3 | verification | How something is shown to be met: test set-up, procedure, pass criterion. | system verification |
| 4 | decision | A structure or mechanism inside the boundary, chosen and not shown to be imposed from outside: architecture and design detail alike. | architecture and design |
| 5 | requirement | A verifiable property of the system seen at its boundary, an external interface, or a choice imposed from outside the project. | requirement writing |
| — | open | The test cannot decide, or deciding needs something the sources do not say. Always with an issue. | the issue's owner |

## The Reason cell

- The words of the statement that decided the type, in double quotes; a few words, not the sentence.
- When an earlier or later test was close: `close: <type>`, with the words that pull that way.
- Mixed row (a table row, or a sentence, that still holds parts of several types): all the types in the order of the text, comma-separated in the Type cell, each with its quoted words in the Reason: `requirement "…"; context "…"`.
- A statement that repeats another: `restates <ID>`.
- A statement an issue touches: the issue ID.
- A type the project authority ruled: `ruled: <what was ruled> (<issue>, project authority, <date>)`.
- No `|` in a reason. Information rows need no reason.

## Cases the runs settled

Examples, from the two SFU runs; the pattern is what carries over.

| Pattern | Type | Example and why |
|---|---|---|
| A value the source marks as fixed system-wide (an assumption code, "not chosen by the SFU") | requirement | "19.6608 Gbps per lane", "fixed BPMS-system-wide": imposed from outside |
| A named part or device | open, unless a statement or the project authority says mandated or chosen | The card was ruled given: the card is the system of interest, so its ports and devices are imposed |
| What a neighbouring unit does or sends | context; `close: requirement` when it fixes the timing or format of an interface | "The DCU sends only the pending map": context |
| A mechanism named with an internal block | decision | "Each OBG lane writes arriving bin frames into its own elastic buffer" |
| The need of an internal block stated as a "must" | decision; `close: requirement` | "before the Channel Selector can correctly correlate bins" |
| What the operator or the neighbour sees of a mechanism | requirement | "No pre-configuration or commissioning calibration is needed" |
| Interface data format, check rules on interface data, flags and status sent out | requirement | "One one-byte entry per OB", "sets Flags bit 8, CMT_ALARM" |
| An internal numbering that is the only way the source gives a boundary property | requirement, by ruling | The channel → slot rule and the slot frequency range: the frequency of a channel is seen outside. Raise the issue; do not rule it yourself |
| A limit on a group of systems | context when the system of interest is one unit | "Maximum 3 SFUs per polarisation": ruled "does not affect us" |
| A row of the source's own open-issues or history tables | information, unless it states a value found nowhere else: then an issue | |
| An internal mechanism whose output is seen outside | requirement | The internal 1PPS counter tick (SFU-11.3-3.1): what it times is seen on the links. The mechanism row above holds only while nothing of it shows at the boundary |
| A debug tap, test point or injection point, even when named by internal blocks | requirement | SFU-15.2-7, SFU-15.8-4: the tap is an access the user of the card has |
| A row of an overview table that restates a whole section | the type of the section's statements; cited together with them | SFU-15-5 to SFU-15-17; a difference between row and section is an issue |
| A row of a parameters index | information, "parameters index row"; an issue where a value differs or is found nowhere else | SFU-18.10.3-5 |
| A "shall" in the source's requirement table on what the text types decision | decision for that part, following the text | SFU-SIG-01 (filter-bank architecture, native bandwidth), SFU-IF-01 (DUC ×4) |
| The physical arrangement of a given card (connector order, positions) | requirement | SFU-10.3-2.2: follows the ruling that the card's ports are imposed |
| A stub or "pending" section | information, with an issue for the source authority | |

Not settled yet, each with an open issue of the SFU run: a condition set by a host outside the boundary that the system must still meet (operating temperature of the chassis); an "expected accuracy" column; a board that is neither the system nor a host. Until ruled, type by the test, give the close type, and raise or extend the issue.

When a case is not here and the test does not decide: `open` and an issue. A ruling becomes a new row of this table through the architect, not during a run.
