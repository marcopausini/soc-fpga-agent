# Forms of the files of the knowledge base

The form of every file of a store of `../soc-fpga-brain`. Read it before you write in a store. Requirements KB.R1 to KB.R21: `../soc-fpga-engineering/agent/knowledge-base/specification.md`.

Dates are `YYYY-MM-DD`; links are relative to the file that holds them. A page of a store states no rule: the word "shall" appears in none.

**Item**, `items/<date>-<slug>.md`, `<date>` the date of the event (KB.R5):

~~~markdown
# <Channel>: <subject>

- Date: <date of the event>
- Channel: email | team chat | meeting | note
- Participants: <names>
- Supplied by: <who supplied it>, on <date>
- Source: <where it was taken from>

## Excerpt

### <speaker>

```text
<the words needed, unchanged as received>
```
~~~

One `### <speaker>` block per passage, in the order received. A note of the architect has the channel `note` and the architect as its participant.

**Topic page**, `<topic>.md`, one subject (KB.R4, KB.R10):

~~~markdown
# <subject>

**Status:** Topic page · <date of the last change>

- <date>: <claim>. Source: [<file>](items/<file>.md)
- <date>: <claim that no longer holds>. Source: [<file>](items/<file>.md). **Superseded on <date>** by the nested claim
  - <date>: <the claim that replaces it>. Source: [<file>](<link>)
~~~

- One claim per list item: the date of the event or statement it reports, and a link to an item, the record of an activity, or an authoritative record.
- A claim that no longer holds keeps its words, and its line ends with `**Superseded on <date>**` and the claim that replaces it: `by the nested claim`, that claim following as its nested item, or `by [<page>](<page>.md), claim of <date>` when it is on another page.
- A page that bears on a rule or a decision of an authoritative document links to that document and leaves its content there (KB.R6, KB.R18).
- A page of `state-of-the-art/` names the document and its version, or the date, that its content rests on, and holds a citation and a summary of a vendor document, never a copy (KB.R15, KB.R21).

**Decision page**, `decisions/<date>-<slug>.md`, `<date>` the date of the decision (KB.R7):

~~~markdown
# Decision: <subject>

- Status: Proposed
- Date: <date of the decision>
- Item: [<file>](../items/<file>.md)

## Decision

<the decision as the item states it>

## Approval

<empty while Proposed; then "Approved on <date>" and the architect's answer in the architect's wording>
~~~

On approval the status line reads `- Status: Approved on <date>`.

**Index**, `index.md` (KB.R2): a link to `log.md`, then every file of the store, one list item each, `- [<title>](<path>): <one-line summary>`, grouped: topic pages by subject, decision pages by status (Proposed, Approved), items by channel (Email, Team chat, Meeting, Note).

**Log**, `log.md`: one list item per operation, newest last, `- <date> <operation>: [<file>](<path>) <one line>`. Operations: ingest, note, decision proposed, decision approved, maintenance, removal. A removal line links to the record of the architect's direction instead, and holds none of the removed content; so does every earlier line that linked the removed item, which keeps its date and operation.
