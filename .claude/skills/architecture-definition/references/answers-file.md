# The answers file of a gate

`architecture/<thread>/answers/<gate>.md` (the default of the configuration's `layout` key `answers`): the driver writes the template, the session fills it. A table `| Row | Answer |`. Rows with an empty answer are ignored.

| Row | Answer |
|---|---|
| a doubt number | an option's key; `keep …`; `status <draft\|rejected\|superseded>`; `ruling: …` or an answer naming an item of a lower level; `ask <party>: …`; any other text is new wording (an amendment call) |
| `consent` | a plain affirmative alone: `y`, `yes`, `approve`, `approved`, `consent` (case ignored, a closing `.` or `!` allowed). It answers each consent-list doubt that has no row of its own with its recommendation |
| `approval` | the approval of the gate's items as a set. Project run: the same plain affirmative tokens, and a row that names a stand-in changes no status. Evaluation mode: only a row naming the stand-in ("stand-in") approves |
| `review time` | free text |

## Refusals, exit 1, nothing applied

- A doubt with no answer, or a row naming no doubt: "the answers file is refused, nothing applied; ask again (ADA.R91): doubts without an answer: …".
- `consent` not a plain affirmative, such as `yes except 4, 7`: the message names the row `consent`; give each excepted doubt its own row and leave `consent` as `yes`.
- `approval` in a project run not an explicit affirmative, such as `not yet`: the message names the row `approval`; leave the row empty until the authority approves.
- No doubts file ("run `archdef gate <G>` first"), no answers file, the levels' lock held (ADA.R120).

Where a doubt is approved by consent, its recommendation is applied; the ledger `ledgers/applied-<gate>.yaml` has one row per answer.
