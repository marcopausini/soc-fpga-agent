<!-- syr prompt: codebook, version 1 -->
# The obligation test (codebook)

## Criteria 1 and 2

1. An obligation is a statement whose subject is the system of interest, one of its outputs, interfaces or configuration items, and that says what the system does, holds, provides or must not do, under a stated condition or with a stated value. Persistence, power-on defaults and the apply rule of a configuration item are obligations.
2. Not an obligation: what another unit does; why something exists; a reference to another document; a fact of a signal that the system does not produce. A statement of the requirement cell of a stated row is covered by that row, whatever its form, a sentence without "shall" included.

## Clarification of criterion 1

A statement whose subject is a part of the system of interest (one of its hardware or software parts) is an obligation of the system: mark it for what the system does, and write the part named in the `note`, as a design allocation for the system architecture.

## Criteria 3 and 4

3. Each obligation is covered (by which stated row; coverage is judged against every live stated row of the source, not only the rows of the unit), text only (a proposal is expected), or in conflict with a stated row or with another passage (a finding is expected, with both quotes).
4. Each stated row is checked for each expected finding: packed (several obligations in one statement), ambiguous, TBD or TBR, a condition or value the text adds.

## Examples

Made up for this codebook; none comes from the source you analyse.

| Passage | Obligation? | Mark | Reason |
|---|---|---|---|
| A stated row: "… and shall copy the received frame to both outputs" | Yes | Covered by that row | A "shall" sentence of a stated row |
| A parameter table: "Stored in non-volatile memory" for a configuration item | Yes | Covered by the row that states the storage of every configuration item | Persistence of a configuration item |
| A stated row: "The output channel is set at installation, stored in non-volatile memory." | Yes | Covered by that row | A sentence of the row's requirement cell, without "shall" |
| A passage gives a power-on default of 0, a parameter table gives 255 for the same item | Yes | In conflict with the row and the table | Two values of one default |
| "The host computes the correction from the reported values." | No | — | What another unit does |
| "The correction is needed because the reference drifts with temperature." | No | — | Why something exists |
