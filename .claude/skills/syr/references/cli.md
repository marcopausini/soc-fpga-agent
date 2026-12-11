# syr CLI: what each verb gives

Contents: [Reading the records](#reading-the-records) · [Writing](#writing) · [Acts of the authority](#acts-of-the-authority) · [Readings](#readings) · [Views](#views) · [Checks](#checks)

Run from the workspace root: `$SYR <verb> ...`. Read-only verbs never change anything. Every write is one commit. Every selection prints a count line first (`selection <verb> ...: N records`). The audit lists those lines as the selections a writer used (SYR.R38). A refusal exits non-zero with its reason. Report it as it is; never work around it.

## Reading the records

| Need | Command |
|---|---|
| Units and their statements | `$SYR units`; `$SYR get statements --scope unit:11.3 --fields id,text` |
| One statement with its parts and what it stands under | `$SYR sel stmt SFU-6.1-3` |
| A unit's statements with parts | `$SYR sel section 6.1` |
| Any kind, filtered | `$SYR get <kind> [--where F=V]... [--scope S] [--fields a,b] [--by] [--rev <rev>]`. Output is JSON Lines; `by` is left out unless `--by` is given (give it when you get a record to put it again, so its stamp is kept); `--rev` reads the records at an earlier revision (a requirement's text when it was read) |
| Search the whole listing (§8.2 "searched", sameness, a name, a quantity) | `$SYR find '<regex>' [--scope S]`: id, classified or not, and the matching text (text, cells, caption or figure labels), case ignored |
| One requirement or issue with what links to it | `$SYR sel req R-xxxx`; `$SYR sel issue I-xxxx` |
| Statements and requirements naming a name | `$SYR sel name '<name>'` |
| What remains, scoped | `$SYR status --scope unit:<n>`; `$SYR check --scope unit:<n> [--all]` |
| Readings not current, and why | `$SYR currency`: per reading item, the input that changed, or the occasion (verification failed, new evidence) with the reading or finding reference that occasioned it |
| What each check states | `$SYR check --list`, and the table below |
| Methodology sections | `$SYR rules writer --sections 5.2,5.3` prints those sections of `process.md` at the pinned revision; `$SYR rules writer` prints all twelve of the writer's sections |
| New identifiers | `$SYR new-id I --n 3` (also `R`, `F`): never used in the records or their history, never drawn before in this clone |
| Claim a unit or act when several lead sessions run | `$SYR claim unit:11.3 --instance <session>`; `--release`; `claim --list` |

**`get` details:**
- Kinds: `statements`, `start`, `sources`, `context`, `conditions`, `topics`, `names`, `items`, `parts`, `requirements`, `issues`, `settlements`, `findings`, `approvals`, `departures`, `readings`.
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
  - a `context` part without the kind `interface characteristic | external constraint | assumption`; `rests_on` naming the part's own statement or none; `at` not giving where each words stand in the Text;
  - with `--issue` (applying an answer): a part whose type, kind or ground differs from the part recorded on the same words (§3.1, H5): record its disposition in the issue instead;
  - items of a figure that is not a figure statement, or labels not in it;
  - a requirement id not `R-` and four hex digits; a method outside `test, demonstration, inspection, analysis`; a citation role other than `from | with`;
  - cited words not verbatim; a `from` citation of an unclassified statement;
  - `answers` naming an issue without a recorded answer; a write after withdrawal; a change of an approved text without `--issue`;
  - an issue id not `I-` and four hex digits; `acts` other than those recorded (only `answer` writes an act; a put without `acts` keeps them); a status other than `open | closed`;
  - `closed` without `closed_how` of `applied, source answers, same items, nothing in question`; `applied` without an answer; a closure without an answer on an issue with an act recorded, or without `closed_on`;
  - new items on an issue with an act recorded (raise a new issue of the family); an item `as` other than `question | rests`; item words not verbatim;
  - `dispositions` (`{ref, words, disposition: stands | rejected | changed, type, kind, names}`) without an answer, of an item not in question, or without `--issue` naming this issue;
  - admissible answers without labels of their own, a change not `{ref, how}` with `how` of the closed list, a recommendation naming no admissible answer; a proposal not `{requirement, basis implication | gap, derivation}`; `follows` or `same_decision` not naming an issue with its map;
  - a row status outside `draft | confirmed | undecided | withdrawn`; a row `withdrawn` without `--issue` naming an answer that has it in question, or without that issue in `issue`;
  - a confirmed context or condition row changed (except `basis, other_names, added_since_confirmation, by, defined_by, why_not`) without such an `--issue`;
  - a finding id not `F-` and four hex digits; a finding without `owner` (`Method Engineering | Agent Engineering`) or `items`; `items_not_done` (derived);
  - a topic's `tailoring` that is not a span of a kept input with who, when, where.
- After each `put` the tool prints the failing checks. They are the work left, not an error.

## Acts of the authority

- `$SYR answer <I-x[,I-y...]> --input <file> --span s:e --who --when --where [--chosen <label>] [--deferral "<disposing>" | --forwarding "<to whom>"] [--condition <kind>:<ref or words>]... [--from <issue or approval revision>]`
  - One act per issue; an issue holding an answer takes no other. A deferral or forwarding leaves the issue `open`; its disposing words are inside the span and are its first condition. A forwarding adds the author's answer and a new version of each analysed source. Condition kinds: `document received`, `source version`, `answer`, `statement classified`, `authority states`, `taken up again`.
  - Several issues: the words name each; "as recommended" reaches only an issue the words do not name whose decision is routine and could change neither the requirements nor the context (§8.4), and records the recommended label as `chosen`.
  - `--from`: an act taken from an earlier act's words; the span must lie inside an act recorded on that issue, or inside that approval's words; who, when and where are the earlier act's.
- `$SYR departure --input --span --who --when --where --rule "<rule>" --followed yes|no`: a direction that departs from the specification; one to relax or skip a reading or a check is recorded `--followed no` and not followed (§11.6).
- `$SYR confirm (--rev <revision> | --tag <tag>) --input --span --who --when [--where] [--rows "<a,b>"] [--except "<x>"] [--shown V1]`: the words name the revision (its full identifier, a unique prefix of it, or the tag), and either each row in `--rows` or "all … shown". The record holds the full revision and the tag.
- `$SYR approve (--rev | --tag) --scope <all|section:<n>|ids:<a,b>|name:<x>|row:<x>|condition:<x>> --input --span --who --when [--where] [--except ids] [--shown] [--read-beyond <text>]`: refused while the offer checks fail (open checks, answers not applied, an issue holding or proposing an item of the scope neither deferred nor forwarded, a finding reference not settled naming an item of the scope, readings not current, an item without its second reading, statements unclassified, the third reading of a first release). After the record is committed, the tool tags the approved revision `release-<n>`.

## Readings

- `$SYR tag <name>` names the revision a reader reads. A tag is never moved.
- `$SYR reading packet <kind> <scope> (--tag <tag> | --rev <revision>) --instance <reader-id> --model <model> [--occasion <o>]`. Kinds: `source`, `requirement`, `figure`, `context`, `third`. The tool prints the packet directory, a `launch:` line with the exact prompt, and the reading id last.
  - Start one fresh `syr-reader` with exactly that prompt and nothing else.
  - The audit compares the reader's first prompt with it, and a different prompt is a breach.
  - A hook of the `syr-reader` definition confines the reader to its packet (C1): a read outside the packet, a write outside its `work/`, a shell command that does not begin `cd <packet> && `, and any submit other than the one its README gives are blocked before they run, with the reason. The hook finds the packet from the launch text, so a reader started with another prompt is blocked on every call. It runs only while a `syr-reader` runs; it needs the folder that holds the agent definition trusted (workspace trust), and a session that has not trusted it runs the reader without the hook. The audit stays.
- `$SYR reading packet <kind> --reread <reading-id> --tag <tag>` builds the re-reading of a correction. Its scope is the items of that reading settled `corrected`, computed by the tool; give no scope yourself. A finding on the corrected text is settled by an issue offering both texts, never by a second correction.
  - Its packet holds `values_of_correction` (C4): per corrected requirement, the values (a number with its unit) of the cited words the text lost, the values of the text found neither in the cited words, the headings they stand under nor a cited answer (added), and a lost and an added value with the same number or alone in their unit (changed). Computed from the fields shown; a candidate for the reader, which records no item read, passes nothing and settles nothing.
- Scope `unread:<scope>`: the items of the scope with no reading of this kind yet (a requirement a correction wrote, a split-out requirement).
- `--occasion 'verification failed:<reading>/<item>'`, `'new evidence:<reading>/<item>'` or `'new evidence:<finding>'`: a reading made again on the second or third occasion of §7.3; the reader must be new to the items (K28).
- Source reading results may give `at` (where the words stand in the Text) per required or undecided words; a third reading's findings give `kinds` (the kinds of §11.3).
- `$SYR reading compare <reading-id>` lists the differences to settle by §7.3.
  - The differences are computed against the revision the reader read, as K23 counts them, so a later `put` does not hide one.
  - Each difference shows `settled_by_K23` and `settle_form`, the settlement K23 accepts. Record each settlement with `put settlements` (`reading`, `item`, `difference`, `settled`).

What K23 accepts per difference:

| Difference | Settlement K23 accepts |
|---|---|
| required by the reader only | a `requirement` part on the words with `added_by_reading`; the writer's part of another type on them cut. Where the writer's part rests on a statement the reader was not shown (`rests_on`): an `open` part on the words, in question in an issue not closed that also names that statement |
| required by the writer only | the writer's `requirement` part kept, or removed only on a recorded answer to an issue holding the words in question |
| the reader's undecided | an `open` part on the words and an issue not closed holding them `as: question` |
| words a closed issue has in question | a settlement record |
| unsure in a reading; one reading only (figures) | the figure item recorded `unsure` |
| a context row in one draft only, or different | an issue with the row in question (`ref` `context:<name>`); for a row of the second draft only, an issue quoting its name |
| a requirement reading's `part not carried` | by coverage: carried by another live requirement's `from` citation or in question in an issue not closed (lookup, no further record); else `settled` beginning `requirement R-xxxx` (a requirement of its own citing the words `from`) or `issue I-xxxx` (an issue not closed naming the part); never `corrected` |
| a requirement or third reading finding (not on the method) | `settled` beginning `corrected` (the text corrected once, then read again by `--reread`; in the re-reading, never), or beginning `issue I-xxxx` where that issue names the requirement in its items |
| a method finding; any other | a settlement record for the reading, item and difference |

&nbsp;

A settlement is matched to its difference by `reading`, `item` and the beginning of `difference`. Copy `difference` from `compare`: two findings of one kind on an item are two differences, `<what> (1 of 2)` and `<what> (2 of 2)`. The latest settlement of a difference stands. The settlement of a third reading's finding that stands also gives `recurs` (true or false) and, where true, `cause`, `selector` (a scope) and `reading_kind` (`source` or `requirement`): the readings its selector names are then not current (new evidence).

Words are compared at their place in the Text; punctuation, the separators the listing puts between cells and labels, and a lone `and`, `or` or `as well as` between words both readings require are no difference.

## Views

`$SYR view <V1..V6> (--tag | --rev) [--scope S] [--format md|json] [--request <ref,...>] [--keep <name>] [--costs <file>]`. The Markdown page states the full revision, the tool's revision and the revision of `process.md`, and holds no record syntax; `json` is the data for a receiver. `--request` gives the items a page names, with their content. `--keep` writes the page the authority acts on to `syr/views/<name>.md` and commits it; K27 builds it again. `--costs` adds to V5 each reading's cost in tokens and time from Agent Engineering's records (no record of the project holds a cost).

## Checks

`$SYR check [--scope S] [--all] [--rev <rev>] [--history]`. A whole-source check waits on the whole source: at a unit it reports items of other units and acts not yet done (A10 for K16, use of rows for K14). A check that cannot be computed is refused, never reported as passing.

| Check | States | Reach |
|---|---|---|
| K01 | every cited identifier exists and is not withdrawn unless the citing item is | whole source |
| K02 | every quoted word string is found verbatim in its statement | per scope |
| K03 | no identifier is given twice, and none ever given is missing | whole source |
| K04 | coverage (§3.4): every part whose current type is requirement reached, in question or `rejected`; every live requirement resolves, cites an answer or is proposed | per scope |
| K05 | every `from` citation lies in a part or names a usable reading item whose current type is requirement | per scope |
| K06 | every requirement part has a ground or is in question; every ground names an existing row or element, an evidence or an answered issue | per scope |
| K07 | every `open` part, `undecided` field, `not stated` field and unconfirmed-name sameness is in question in an issue not closed | whole source |
| K08 | `external need` names an interface row or outside element; `interface characteristic` an interface row; interface rows have far end and directions; row names found in what the row cites or marked `drafted` | whole source |
| K09 | no requirement that is not held depends on an `undecided` field | per scope |
| K10 | a proposal has no `from` citation, has a `with` citation that resolves and its derivation; none proposed twice; a live requirement no issue proposes has a `from` citation or an answer | per scope |
| K11 | every marker names an issue not closed that has the requirement in question; every `figure only` requirement is in question or cites an answer | per scope |
| K12 | every V2 block shows its question, the words it turns on with where each stands, the acts it rests on, its admissible answers with the open one marked and the recommendation with its rationale; every item it names resolves; every issue not closed is put or listed apart; the issues of one decision correspond one to one | whole source |
| K13 | form of a requirement (§6.3) | per scope |
| K14 | no live requirement names another; every interface and condition row is used, says why not, or is rested on by an issue asking about its use | whole source |
| K15 | no second or third reading of an item is by its writer; no third reading by an earlier reader | per scope |
| K16 | every requirement and requirement part lies in the selection of a name of the A10 list | whole source |
| K17 | every statement of a superseded source version is accounted for; approved content differing from the live one is listed | whole source |
| K18 | every answer, deferral and approval is a span of a kept input, verbatim | whole source |
| K19 | every tag an approval names exists and names the approval's revision | whole source |
| K20 | an issue names its items by identifier; its admissible answers are listed, each with what it changes, one marked as leaving it open or deferring it, the recommendation named | per scope |
| K21 | form of the records: fields and values in range; a record in the form of revision 3 is listed until migrated | whole source |
| K22 | SYR.R16, SYR.R17: the listing of every analysed source | whole source |
| K23 | every difference of a reading is settled by the rule of §7.3 and its settlement recorded | per scope |
| K24 | every part and reading item in question in an issue closed by an answer has its disposition there; an issue is closed without an answer only with no act recorded, in a case of §8.3 and naming what it rests on | whole source |
| K25 | every deferral or forwarding records its disposing process or event and a condition for reconsideration the records can show; every act taken from an earlier act names the issue or record it was given on, and its words are found there | whole source |
| K26 | every finding reference names its owner, the owner's identifier and the items it affects; settled only by its owner's record naming a full revision | whole source |
| K27 | every revision identifier a record or a kept page names is full and resolves; a kept page is built again identically, or listed where its generator cannot run; a release tag names its approval's revision | whole source |
| K28 | every finding of a third reading records its kinds; every one that stands records whether its cause can recur, and its cause and selector where it can; every reading made again on a failed verification or new evidence records its occasion and is by a reader new to its items | whole source |

&nbsp;
