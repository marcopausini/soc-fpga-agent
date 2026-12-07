# Writing the requirements of a slice (step 5)

## File

`syr/requirements/<nn>-<subject>.md`, `<nn>` the chapter number:

```markdown
# <PROJECT> system requirements: <subject> (source §<a> to §<b>)

**Status:** Candidate, written by the agent; not reviewed by the project authority.
**Source:** `sources/<file>`, statements `<first>` to `<last>` of [../statements/<nn>.md](../statements/<nn>.md).

| ID | Requirement | From | Author row | Note |
|---|---|---|---|---|
```

The Status line is updated after a review: what was answered, whether the file was approved, when and where.

## Columns

| Column | Rule |
|---|---|
| ID | `<PREFIX>-REQ-<nnn>`, in the order of the source; numbering continues across the files of a project. |
| Requirement | One verifiable property, as "The \<system\> shall …", with the name the source uses for the system. Values, names, units and terms are those of the statements cited: nothing added, rounded, converted or completed. Where the source gives a value per variant, keep its order and say so once above the table. |
| From | The statements of type requirement it comes from. Statements that restate each other give one requirement that cites them all. From a mixed row, only the requirement part is used. |
| Author row | The row of the source's own requirement tables that states the same property, with its author identifier and statement ID (`SFU-PRF-01 (SFU-18.4-4)`), or "—". Search the rows that cite the sections of the slice. Naming a row here accounts for it: the row gives no requirement of its own. |
| Note | `held: <issue> (<what>)` when an open issue touches the requirement; a difference between the statements cited that is not a contradiction ("up to 5,760" against "5,760"); what is left to another slice. |

## Rules

- A requirement is complete from its From statements alone. When it needs a statement of another type, cite that statement in [brackets] and raise an issue: either the type is wrong or the requirement is. The project authority rules.
- A statement that says a requirement is absent or withdrawn gives a row that says so, so that the withdrawal is traced.
- Split when the parts can pass or fail separately; keep together what is one rule (a list of check rules, a format).
- A requirement touched by an open issue is written with the words of its From statements and held; it is not reworded to dodge the issue.
- A row of the source's requirement tables whose properties are already written is not written again: it is named in the Author row of those requirements. Only the part the text does not state gives a requirement, noted `table only` and held by an issue for the source authority.
- An approved file is not edited; what a later slice would add to it (an author row, a hold) is said in the issue or in the later file.
- A contradiction or a gap met while writing is an issue.

## Coverage

End the file with a Coverage section holding the output line of `coverage.py` and the date. Every statement of the slice whose type holds "requirement" is cited in a From cell of the file, or named in an Author row cell of any file of `syr/requirements/`, or the tool exits 1. The tool counts citations; reading each requirement against its statements is the writer's and the reviewer's work.

## Example rows

From the SFU run:

```markdown
| SFU-REQ-004 | The Aurora line rate shall be 19.6608 Gbps per lane, 78.6432 Gbps aggregate ingress per SFU. | SFU-6.1-5 | SFU-PRF-01 (SFU-18.4-4) | |
| SFU-REQ-014 | The SFU shall map every channel independently of its neighbours: any channel from any of the 4 lanes can go to any free SC. | SFU-6.3-2.4, SFU-6.3-11.1 | SFU-SIG-05 (SFU-18.1-7) | |
| SFU-REQ-016 | The occupied band shall be centred on 3,000 MHz: F.B A spans … | SFU-6.3-13.2, SFU-6.3-21, SFU-6.3-22, SFU-6.3-25.2 | — | held: ISS-16 (FPGA spans) |
```
