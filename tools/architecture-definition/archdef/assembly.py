"""assembly: what the script writes on the model after the calls (ADA.R7, ADA.R51 to ADA.R54, ADA.R59, ADA.R105, ADA.R110,
ADA.R126). Each function takes items (and the tree) and returns changed copies or the additions; none writes a file
(the caller writes through `common.Writer`, ADA.R4). The calls and the stages that call these functions are part 2.
"""
import copy
import re
from pathlib import Path

from archdef.checks import rules as A

LEVEL_ORDER = ("system", "pl", "ps")
ISS_RE = re.compile(r"\bISS-(\d+)\b")


def by_id(items):
    return {i["id"]: i for i in items}


def is_open(i):
    return i.get("kind") == "issue" and i.get("status") not in ("rejected", "superseded") and not i.get("answer")


def apply_answers(items, answers):
    """An issue is open until an answers file holds its answer (ADA.R51). `answers`: {issue number or id: answer text}."""
    out = copy.deepcopy(items)
    for i in out:
        if i.get("kind") == "issue":
            a = answers.get(i.get("iss")) or answers.get(i.get("id"))
            if a and not i.get("answer"):
                i["answer"] = {"text": a}
    return out


def set_held(items):
    """`held` of each item: the draft decisions that its `derives-from` reaches (ADA.R51), written by script."""
    out = copy.deepcopy(items)
    idx = by_id(out)

    def reach(i, seen):
        res = []
        for t in i.get("derives-from") or []:
            if t in seen or t not in idx:
                continue
            x = idx[t]
            if x.get("kind") == "decision" and x.get("status") == "draft":
                res.append(t)
            res += reach(x, seen | {t})
        return res

    for i in out:
        h = sorted(set(reach(i, {i["id"]})))
        if h:
            i["held"] = h
        else:
            i.pop("held", None)
    return out


def issue_level(issue, items, tree):
    """The highest level of the items an issue concerns (ADA.R52): system, then pl, then ps."""
    idx = by_id(items)
    tidx = by_id(A.tree_items(tree))
    lv = {A.level(idx.get(t) or tidx.get(t) or {}) for t in issue.get("concerns") or []}
    return next((x for x in LEVEL_ORDER if x in lv), "system")


def set_issue_levels(items, tree, own_ids):
    """Give each issue this process writes (`own_ids`) the level of the items it concerns; returns copies."""
    out = copy.deepcopy(items)
    for i in out:
        if i["id"] in own_ids and i.get("kind") == "issue":
            i["level"] = issue_level(i, out, tree)
    return out


def next_issue_number(texts):
    """The next free issue number over every issues file text given (the configured issues files, the `syr` agent's files,
    and the same files on the open run branches; the caller reads them; ADA.R54)."""
    n = 0
    for t in texts:
        n = max([n] + [int(m) for m in ISS_RE.findall(t)])
    return n + 1


def issues_list_row(number, question, raised_by, owner="project authority", status="open", answer=""):
    """A row of the issues list of the thread: number, question, raised by (the call or check), owner, status, answer."""
    return f"| ISS-{number} | {question} | {raised_by} | {owner} | {status} | {answer} |"


def allocate_nodes(items):
    """Allocate an inner node of a stated requirement's tree, and the stated requirement, from their leaves where the leaves
    share their targets (ADA.R53); where they differ the node stays allocated through its leaves (rule allocation)."""
    out = copy.deepcopy(items)
    idx = by_id(out)

    def leaves(i):
        kids = [k for k in out if k.get("kind") == "requirement" and i["id"] in (k.get("derives-from") or [])
                and k.get("basis") in ("child", "reworded-child")]
        return [i] if not kids else [leaf for k in kids for leaf in leaves(k)]

    def visit(i):
        kids = [k for k in out if k.get("kind") == "requirement" and i["id"] in (k.get("derives-from") or [])
                and k.get("basis") in ("child", "reworded-child")]
        for k in kids:
            visit(k)
        if kids and not i.get("allocated-to"):
            sets = [tuple(sorted(leaf.get("allocated-to") or [])) for leaf in leaves(i)]
            if sets and sets[0] and all(s == sets[0] for s in sets):
                i["allocated-to"] = list(sets[0])

    for i in out:
        if i.get("kind") == "requirement" and i.get("basis") == "stated":
            visit(i)
    return out


def allocate_requirement(item, targets, tree, interaction=False):
    """The `allocated-to` of one requirement (ADA.R105): an obligation that is the interaction of the PL and the PS goes to
    their PS-PL interface, not to the two elements; any other requirement that bears on several elements goes to each of
    them. Returns the list of targets."""
    if interaction:
        by = {i["id"]: i for i in A.tree_items(tree)}
        roots = A.ps_pl_roots(tree)
        pair = set(targets)
        for i in A.tree_items(tree):
            if i.get("kind") == "interface" and A.is_ps_pl(i, by, roots) and pair <= set(i.get("ends") or []):
                return [i["id"]]
        for i in A.tree_items(tree):
            if i.get("kind") == "interface" and A.is_ps_pl(i, by, roots) and set(i.get("ends") or []) == pair:
                return [i["id"]]
    return sorted(dict.fromkeys(targets))


def set_basis(items):
    """`basis` of each requirement at level pl or ps (ADA.R110, P-5): `placed` while a candidate (an item with an anchor to
    the existing design, role placed) has no `derives-from` to an upstream item, `derived` once it has, keeping its anchor;
    `derived` for a requirement new at the level. An upstream item is one of another level, or a decision."""
    out = copy.deepcopy(items)
    idx = by_id(out)
    for i in out:
        if i.get("kind") != "requirement" or A.level(i) not in ("pl", "ps"):
            continue
        placed_anchor = any(isinstance(a, dict) and a.get("role") == "placed" for a in i.get("source") or [])
        up = [t for t in i.get("derives-from") or [] if t in idx and (A.level(idx[t]) != A.level(i) or idx[t].get("kind") == "decision")]
        i["basis"] = "placed" if placed_anchor and not up else "derived"
    return out


def hold_failures(items, failing, next_number, raised_by="archdef check"):
    """One issue of subtype gap per failing rule that states the check and concerns the failing items; each such issue is
    pruned to the items that fail the rule now, and dropped when none does (ADA.R59). `failing`: {rule: [item ids]};
    `next_number()` gives a free issue number. Returns new items (copies)."""
    out = [copy.deepcopy(i) for i in items]
    have = {i["check"]: i for i in out if i.get("kind") == "issue" and i.get("check") and i.get("cause") == "check"}
    for rule, ids in failing.items():
        ids = sorted(set(ids))
        if not ids:
            continue
        if rule in have:
            have[rule]["concerns"] = ids
        else:
            n = next_number()
            out.append({"id": f"HOLD-{rule}", "kind": "issue", "subtype": "gap", "iss": f"ISS-{n}", "check": rule,
                        "cause": "check", "text": f"The check {rule} fails on these items ({raised_by}).", "concerns": ids})
    keep = []
    for i in out:
        if i.get("kind") == "issue" and i.get("check") and i.get("cause") == "check":
            i["concerns"] = [t for t in i.get("concerns") or [] if t in set(failing.get(i["check"], []))]
            if not i["concerns"]:
                continue
        keep.append(i)
    return keep


def instance_elements(modules, ids, pl_parent):
    """The type element and one instance element per instance for each module the configuration `thread` names (ADA.R126,
    P-6 d): each with its name and role, instance elements linked `instance-of` to the type element. `modules`:
    [{key, name, instances: [{name, role}]}]; `ids`: archdef.ids.Ids; the order of writing is sorted by key and instance name,
    so the draw is the same for the same seed. Returns the product-tree items to add."""
    out = []
    for m in sorted(modules, key=lambda m: m["key"]):
        tid = ids.get(f"type/{m['key']}")
        out.append({"id": tid, "kind": "element", "name": m.get("name") or m["key"], "level": "pl", "key": m["key"],
                    "origin": "developed", "parent": pl_parent, "owner": "PLA", "status": "draft"})
        for x in sorted(m.get("instances") or [], key=lambda x: x["name"]):
            out.append({"id": ids.get(f"instance/{m['key']}/{x['name']}"), "kind": "element",
                        "name": f"{m.get('name') or m['key']}, {x['name']}", "level": "pl",
                        "key": f"{m['key']}_{x['name'].lower()}", "origin": "developed", "parent": pl_parent,
                        "owner": "PLA", "instance-of": tid, "role": x.get("role") or x["name"], "status": "draft"})
    return out
