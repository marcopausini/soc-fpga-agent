# syr CLI: what each verb gives

Contents: [Reading the records](#reading-the-records) · [Writing](#writing) · [Readings](#readings) · [Checks](#checks)

Run from the workspace root: `$SYR <verb> ...`. Read-only verbs never change anything. Every write is one commit. Every selection prints a count line first (`selection <verb> ...: N records`). The audit lists those lines as the selections a writer used (SYR.R38). A refusal exits non-zero with its reason. Report it as it is; never work around it.

## Reading the records

| Need | Command |
|---|---|
| Units and their statements | `$SYR units`; `$SYR get statements --scope unit:11.3 --fields id,text` |
| One statement with its parts and what it stands under | `$SYR sel stmt SFU-6.1-3` |
| A unit's statements with parts | `$SYR sel section 6.1` |
| Any kind, filtered | `$SYR get <kind> [--where F=V]... [--scope S] [--fields a,b] [--by]`. Output is JSON Lines; `by` is left out unless `--by` is given |
| Search the whole listing (§8.2 "searched", sameness, a name, a quantity) | `$SYR find '<regex>' [--scope S]`: id, classified or not, and the matching text (text, cells, caption or figure labels), case ignored |
| One requirement or issue with what links to it | `$SYR sel req R-xxxx`; `$SYR sel issue I-xxxx` |
| Statements and requirements naming a name | `$SYR sel name '<name>'` |
| What remains, scoped | `$SYR status --scope unit:<n>`; `$SYR check --scope unit:<n> [--all]` |
| What each check states | `$SYR check --list`, and the table below |
| Methodology sections | `$SYR rules writer --sections 5.2,5.3` prints those sections of `process.md` at the pinned revision; `$SYR rules writer` prints all twelve of the writer's sections |
| New identifiers | `$SYR new-id I --n 3` (also `R`, `F`): never used in the records or their history, never drawn before in this clone |
| Claim a unit or act when several lead sessions run | `$SYR claim unit:11.3 --instance <session>`; `--release`; `claim --list` |

**`get` details:**
- Kinds: `statements`, `start`, `sources`, `context`, `conditions`, `topics`, `names`, `items`, `parts`, `requirements`, `issues`, `settlements`, `findings`, `approvals`, `readings`.
- `parts`, `requirements` and `statements` need `--scope` or `--where`, because a whole kind is not a selection.
- `--where` takes three forms:
  - `F=V`: equal. A list field matches when it holds an element equal to `V`, or a dict element with a value equal to `V`.
  - `F^=V`: begins with.
  - `F~=V`: contains, case ignored, over the field as JSON.
- Ids match exactly with `=`: `--where id=R-0a0` finds nothing, `--where id^=R-0a0` finds all five.
- Scopes: `all`, `unit:<n>` or `'<source> <n>'` (a unit as `units` prints it), `section:<n>[,<n>]` (a section with its subsections), `ids:<id>[,<id>]`, `name:<name>`. Any other scope is refused.
- For a scope, `parts` gives the parts of its statements; other kinds give the records that name one of its statements.

Examples:
- `get issues --where status=open --fields id,family,question`
- `get issues --where items~=SFU-6.1-14 --fields id,question`
- `get context --fields name,part,status,far_end`
- `get parts --scope unit:6.1`
- `get requirements --scope unit:6.1`
- `get readings --where reading=source-1 --fields reading,kind,revision,items`

## Writing

`$SYR put <kind> [--activity A<n>] [--issue I-xxxx] [--message <text>] [--merge] <<'EOF' ... EOF`, one JSON object per line. Forms and one example per kind: `records.md`.

- A record whose key exists is replaced whole. `--merge` changes only the fields you give, on the keyed kinds (sources, context, conditions, topics, names, requirements, issues, findings): `{"id":"I-xxxx","remark":"...","by":W}`. The merged record is validated as a whole `put` would be.
- `put parts` replaces every part of every statement it names. Give all the parts of a statement in one put.
- Nothing is written if one record fails. `put` refuses:
  - a field the kind does not hold; a record without `by` (role, instance, model), except `start`; a keyed record without its key;
  - parts before V1 is confirmed;
  - words not verbatim in the statement (its text, a cell or a figure label); a part without words;
  - a type outside `information, context, verification, decision, requirement, open`;
  - a `requirement` part without the ground `external need | imposed | ruled` (null only when in question); a ground on another type;
  - a `context` part without the kind `interface condition | assumption`;
  - items of a figure that is not a figure statement, or labels not in it;
  - a requirement id not `R-` and four hex digits; a method outside `test, demonstration, inspection, analysis`; a citation role other than `from | with`;
  - cited words not verbatim; a `from` citation of an unclassified statement;
  - `answers` naming an issue without a recorded answer; a write after withdrawal; a change of an approved text without `--issue`;
  - an issue id not `I-` and four hex digits; writing `answer` or setting `answered` (only `answer` does);
  - `closed` without `closed_how` of `applied, source answers, same items, nothing in question`; `applied` without an answer;
  - new items on an answered issue; an item `as` other than `question | rests`; item words not verbatim;
  - a confirmed context or condition row changed (except `basis, other_names, added_since_confirmation, by, defined_by, why_not`) or dropped without `--issue` naming an answer that has it in question;
  - a finding id not `F-` and four hex digits.
- After each `put` the tool prints the failing checks. They are the work left, not an error.

## Readings

- `$SYR tag <name>` names the revision a reader reads. A tag is never moved.
- `$SYR reading packet <kind> <scope> --tag <tag> --instance <reader-id> --model <model>`. Kinds: `source`, `requirement`, `figure`, `context`, `third`. The tool prints the packet directory, a `launch:` line with the exact prompt, and the reading id last.
  - Start one fresh `syr-reader` with exactly that prompt and nothing else.
  - The audit compares the reader's first prompt with it, and a different prompt is a breach.
- `$SYR reading packet <kind> --reread <reading-id> --tag <tag>` builds the re-reading of a correction. Its scope is the items of that reading settled `corrected`, computed by the tool; give no scope yourself.
- `$SYR reading compare <reading-id>` lists the differences to settle by §7.3.
  - The differences are computed against the revision the reader read, as K23 counts them, so a later `put` does not hide one.
  - Each difference shows `settled_by_K23` and `settle_form`, the settlement K23 accepts. Record each settlement with `put settlements` (`reading`, `item`, `difference`, `settled`).

What K23 accepts per difference:

| Difference | Settlement K23 accepts |
|---|---|
| required by the reader only | a `requirement` part on the words with `added_by_reading`; the writer's part of another type on them cut |
| required by the writer only | the writer's `requirement` part kept, or removed only on a recorded answer to an issue holding the words in question |
| the reader's undecided | an `open` part on the words and an issue not closed holding them `as: question` |
| words a closed issue has in question | a settlement record |
| unsure in a reading; one reading only (figures) | the figure item recorded `unsure` |
| a context row in one draft only, or different | an issue with the row in question (`ref` `context:<name>`); for a row of the second draft only, an issue quoting its name |
| a requirement or third reading finding (not on the method) | `settled` beginning `corrected` (the text corrected once, then read again by `--reread`), or beginning `issue I-xxxx` where that issue names the requirement in its items |
| a method finding; any other | a settlement record for the reading, item and difference |

&nbsp;

A settlement is matched to its difference by `reading`, `item` and the beginning of `difference`. Copy `difference` from `compare`. The latest settlement of a difference stands.

## Checks

`$SYR check [--scope S] [--all] [--rev <rev>] [--history]`. A whole-source check waits on the whole source: at a unit it reports items of other units and acts not yet done (A10 for K16, use of rows for K14). A check that cannot be computed is refused, never reported as passing.

| Check | States | Reach |
|---|---|---|
| K01 | every cited identifier exists and is not withdrawn unless the citing item is | whole source |
| K02 | every quoted word string is found verbatim in its statement | per scope |
| K03 | no identifier is given twice, and none ever given is missing | whole source |
| K04 | coverage (§3.4): every requirement part reached or in question; every live requirement resolves, cites an answer or is proposed | per scope |
| K05 | every `from` citation lies in a requirement part or names a usable reading item typed requirement | per scope |
| K06 | every requirement part has a ground or is in question; every ground names an existing row or element, an evidence or an answered issue | per scope |
| K07 | every `open` part, `undecided` field, `not stated` field and unconfirmed-name sameness is in question in an issue not closed | whole source |
| K08 | `external need` names an interface row or outside element; `interface condition` an interface row; interface rows have far end and directions; row names found in what the row cites | whole source |
| K09 | no requirement that is not held depends on an `undecided` field | per scope |
| K10 | a proposal has no `from` citation; none proposed twice; a live requirement no issue proposes has a `from` citation or an answer | per scope |
| K11 | every marker names an issue not closed that has the requirement in question; every `figure only` requirement is in question or cites an answer | per scope |
| K12 | every item a V2 block names is shown in it with its content | whole source |
| K13 | form of a requirement (§6.3) | per scope |
| K14 | no live requirement names another; every interface and condition row is used, says why not, or is rested on by an issue asking about its use | whole source |
| K15 | no second or third reading of an item is by its writer; no third reading by an earlier reader | per scope |
| K16 | every requirement and requirement part lies in the selection of a name of the A10 list | whole source |
| K17 | every statement of a superseded source version is accounted for; approved content differing from the live one is listed | whole source |
| K18 | every answer, deferral and approval is a span of a kept input, verbatim | whole source |
| K19 | every tag an approval or reading names exists and has not moved | whole source |
| K20 | an issue names its items by identifier and lists its admissible answers with `left open or deferred` | per scope |
| K21 | form of the records: fields and values in range | whole source |
| K22 | SYR.R16, SYR.R17: the listing of every analysed source | whole source |
| K23 | every difference of a reading is settled by the rule of §7.3 and its settlement recorded | per scope |

&nbsp;
