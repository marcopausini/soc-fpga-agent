---
name: knowledge-base
description: Look up, cite and keep the SoC-FPGA knowledge base `../soc-fpga-brain` - what the emails, team chats and meetings of a project said, project decisions that no deliverable holds, the reasoning behind a choice, and SoC-FPGA state of the art. Use whenever a task needs knowledge that its sources and work products do not hold, before asking the architect or answering that the sources do not say; when the architect supplies an email, a chat excerpt, meeting notes or a note to keep; when an activity ends with notes its work products do not hold; and when asked to check, clean up or remove content of the knowledge base. Not for source documents (pdf-sources) and not for a project's work products.
---

# Knowledge base

The knowledge base is the private repository `../soc-fpga-brain` (path from the root of any repository of the workspace). Its **stores**: `state-of-the-art/`, and one folder per project: `ls ../soc-fpga-brain`, named in the layout line of its `AGENTS.md`. Each store holds `index.md`, `log.md`, topic pages of dated claims; a project folder also `items/` (emails, team-chat excerpts, meeting notes, notes of the architect, each kept as received) and `decisions/` (decision pages). A topic page is a map: you cite the item, the decision page or the authoritative record it points to. Specification: `../soc-fpga-engineering/agent/knowledge-base/specification.md` (KB.R1 to KB.R21). Form of every file: `../soc-fpga-brain/AGENTS.md`, section "Form of the files"; read it before you write in a store.

Read the working tree only. A session that answers project questions never reads, checks out or searches the branch `evaluation` of `soc-fpga-brain`.

## Retrieve

1. The project's sources and work products come first. When the task needs knowledge they do not hold, open the knowledge base before asking the architect (KB.R1).
2. Read the store's `index.md`. Open only the pages it names for the topic (KB.R2, KB.R3). Where the index does not settle it, search the store: `grep -rniE '<terms>' ../soc-fpga-brain/<store>`.
3. Open the item or record that each claim you use cites, and answer from it. Cite that item (path, date, speaker), the decision page, or the authoritative document the page links to; never a topic page (KB.R20). A claim marked `Superseded` gives way to the claim that replaces it (KB.R10). A claim that disagrees with an authoritative document gives way to the document; report the contradiction to the architect (KB.R13).
4. Nothing found: say so, and ask the architect. Keep the answer as an item with the channel `note` (Ingest).

Done when every fact of the answer cites an item, a decision page or an authoritative record, or the answer says that the knowledge base does not hold it.

## Ingest an item

For an item the architect supplies: an email, a team-chat excerpt, meeting notes or a recap, a note of the architect.

1. Write `items/<date>-<slug>.md`: the header, and the excerpt needed, the words unchanged as received, with each speaker (KB.R5).
2. Triage:
   - nothing new: the item is logged only;
   - new understanding: a dated claim citing the item on the page of each topic it changes, a new page only for a topic no page covers (KB.R4);
   - a decision: a decision page with the status Proposed (Decisions);
   - a contradiction with a claim or an authoritative document: report it to the architect, and mark the earlier claim superseded only on the architect's answer (KB.R13, KB.R10).
3. Add the item and every new page to `index.md`, and one line to `log.md`.

## Decisions

1. Write the decision page with the status Proposed, its date and its item, and propose the decision to the architect: the decision, the item, the page (KB.R12, KB.R7).
2. Until the architect approves it, the decision is used as proposed only (GOV.R4). On the approval: status `Approved on <date>`, the architect's answer in the architect's wording, the page's line moved to Approved in `index.md`, a `decision approved` line in `log.md`.

## Record the notes of an activity

When an activity ends, the notes it produced that its work products do not hold go to the store as dated claims citing the activity's record (KB.R17). A note that belongs to a work product goes to the work product (KB.R6). A note the architect gives is an item with the channel `note`, and its claims cite that item. Then `index.md` and `log.md`.

## Maintain

When an activity closes, or the architect asks:

1. Run `python3 ../aeo-agent/.claude/skills/aeo-checkup/scripts/checkup.py --wiki ../soc-fpga-brain/<store>`: the index lists every page of the folder, every claim is dated and sourced, no page holds "shall". It reads neither `items/` nor `decisions/`.
2. Read the rest: every item and decision page has its line in `index.md` and every line of the index its file (no orphan); every item has the header fields; every decision page its status, date and item; no page restates a rule or a decision of an authoritative document, and every page that bears on one links to it (KB.R4 to KB.R6, KB.R18).
3. Mark superseded a claim that a later claim of the store replaces; report every contradiction to the architect (KB.R10, KB.R13).
4. Fix what the checks find. Add a `maintenance` line to `log.md` that links each page it changed, or `index.md` when it changed none; then run the check of step 1 again.

## Remove an item

On the architect's direction only (KB.R11):

1. Find what cites it: `grep -rln '<item file name>' ../soc-fpga-brain/<store>`.
2. Keep the architect's direction as an item with the channel `note` (Ingest). Delete the item file and every claim derived from it. A claim that a deleted claim superseded keeps its `Superseded` mark: tell the architect. A decision page that comes from the item: name it to the architect, who decides whether it goes too.
3. Delete its line from `index.md`. In `log.md`, add a `removal` line that links to the note item of the architect's direction and holds none of the removed content; earlier lines that link the item keep their date and operation, their link and words replaced by `removed:` and the same link to that note item.
4. Report the copies that remain: the commits that hold the item (`git -C ../soc-fpga-brain log --exclude='*evaluation' --branches --remotes --format='%h %ad %s' --date=short -- <store>/items/<file>`), the branch `evaluation` as a possible copy (named, not read), the other work trees (`git -C ../soc-fpga-brain worktree list`) and clones, and the host (`git -C ../soc-fpga-brain branch -r --contains <commit>`). A purge of the history is the architect's decision (GOV.R19).

## Keep

The content of the knowledge base is committed to `soc-fpga-brain` only (KB.R9). The first push of third parties' words is presented to the architect before it is taken (GOV.R19).
