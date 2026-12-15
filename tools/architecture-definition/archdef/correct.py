"""The `check` stage of a level: the checks, one corrective call per failing rule, the holds (ADA.R57 to ADA.R61).

  check_stage(level, mg)   runs the checks of ADA.R55 on the model; for each rule that fails (not held), one corrective
                           call carrying the failing items, the check's messages, the text of the rule and the inputs
                           of the stage (ADA.R57); its reply merged, a change of kind or type kept out with an issue
                           (ADA.R58); the checks again; each rule still failing held by one issue of subtype gap that
                           states the check (`check: [rule]`) and concerns the failing items, an existing hold issue
                           of the rule pruned to the items that fail it now (ADA.R59); `check/failures.yaml` by rule and
                           holding cause, placed pieces apart (ADA.R61).
"""
import re

from archdef.assembly import IssueNumbers
from archdef.calls import Call, reply_schema
from archdef.checks import run as CR
from archdef.common import PKG, dump_yaml
from archdef.layout import Layout


# Reading (REUSE.md): the checks of the products of the PL level (its `spec.yaml` and the views of its clocks and
# modes) are not run at the `check` stage of the system level, where those products cannot yet have content; the
# `check` stage of the PL and PS levels and `archdef check` run them.
NOT_AT = {"system": {"spec-schema", "spec-trace", "specification-marks", "empty-view"}}


def inputs(level):
    from archdef.cli import check_inputs
    return check_inputs(level.store.project, level.cfg, level.store.out)


def run_checks(level):
    from archdef.checks.run import RULES
    skip = NOT_AT.get(level.level, set())
    return CR.run(inputs(level), only={r for r in RULES if r not in skip} if skip else None)


def placed(m, iid):
    it = m.by.get(iid) or {}
    return any(isinstance(s, dict) and s.get("role") == "placed" for s in it.get("source") or [])


def rule_text(rule):
    """The text of a rule (AD §8 "Fails when"), from `prompts/rules.md` (ADA.R57)."""
    text = (PKG / "prompts/rules.md").read_text(encoding="utf-8")
    m = re.search(rf"(?m)^## {re.escape(rule)}\n\n(.*?)\n", text)
    return m.group(1) if m else rule


HOLD = "The check {rule} fails on these items after its corrective call."
# ADA.R57, ADA.R59 (CA-14): a failure on an item of another level, held at once at the level of its items
AT_ONCE = ("The check {rule} fails on these items of the {lv} level; held at once by the {by} level, which makes no "
           "corrective call on them (ADA.R57, ADA.R59), and lifted when the {lv} level starts.")
AT_ONCE_RE = re.compile(r"^The check (\S+) fails on these items of the (\w+) level; held at once")


def hold_issues(mg):
    """{rule: issue} of the hold issues of ADA.R59 written by this process after a corrective call."""
    out = {}
    for doc in mg.levels.values():
        for it in doc["items"]:
            if it.get("kind") == "issue" and len(it.get("check") or []) == 1 and \
                    str(it.get("text", "")).startswith("The check ") and not AT_ONCE_RE.match(str(it.get("text"))):
                out[it["check"][0]] = it
    return out


def at_once_holds(mg):
    """{(rule, level of its items): issue} of the holds at once of ADA.R59 (CA-14)."""
    out = {}
    for doc in mg.levels.values():
        for it in doc["items"]:
            mm = AT_ONCE_RE.match(str(it.get("text", ""))) if it.get("kind") == "issue" else None
            if mm:
                out[(mm.group(1), mm.group(2))] = it
    return out


def lift_at_once(mg, level):
    """ADA.R59 (CA-14): the holds at once on items of `level` lifted when that level starts (superseded), so that its
    own corrective call reaches what still fails. -> the number lifted."""
    n = 0
    for (_, lv), h in at_once_holds(mg).items():
        if lv == level and h.get("status") not in ("superseded", "rejected"):
            h["status"] = "superseded"
            n += 1
    return n


def item_level(m, iid, msgs, level):
    """The level an item of a failure belongs to (ADA.R57): a graph item's level; a product-tree element's, except the
    `methods` of a PL module, which the PS level writes (ADA.R44). None for an item the model does not hold."""
    from archdef.tree import level as tree_level
    it = m.by.get(iid)
    if it is not None:
        return it.get("level") or "system"
    t = m.tree.get(iid)
    if t is None:
        return None
    lv = tree_level(t)
    if lv == "pl" and level == "ps" and any(re.search(r"\bmethods?\b", str(x)) for x in msgs):
        return "ps"
    return lv


def split_own(level, m, items, msgs):
    """-> (the failing items of the level, {other level: its failing items}) (ADA.R57, CA-14)."""
    own, other = [], {}
    for i in items:
        lv = item_level(m, i, [x for j, x in msgs if j == i], level.level)
        if lv in (None, level.level):
            own.append(i)
        else:
            other.setdefault(lv, []).append(i)
    return own, other


def prune(mg, res):
    """ADA.R59: each hold issue pruned to the items that fail its rule now; one whose items all pass superseded."""
    for (rule, _), h in at_once_holds(mg).items():
        if h.get("status") in ("superseded", "rejected"):
            continue
        keep = sorted(set(h.get("concerns") or []) & set(res.get("every", {}).get(rule) or []))
        if keep:
            h["concerns"] = keep
        else:
            h["status"] = "superseded"
    for rule, h in hold_issues(mg).items():
        if h.get("status") in ("superseded", "rejected"):
            continue
        now = set(res.get("every", {}).get(rule) or [])
        keep = sorted(set(h.get("concerns") or []) & now)
        if keep:
            h["concerns"] = keep
        else:
            h["status"] = "superseded"


def failures(level, res, m):
    """ADA.R61: failures by rule and by the holding issue's cause, placed pieces apart; information cases counted."""
    issues = {str(i.get("iss") or i.get("id")): i for i in m.items if i.get("kind") == "issue"}

    def cause(label):
        i = issues.get(label) or {}
        if AT_ONCE_RE.match(str(i.get("text", ""))):
            return "held at once for the level of its items"
        if str(i.get("text", "")).startswith("The check "):
            return "hold after corrective call"
        if i.get("request"):
            return "open request"
        return i.get("cause") or i.get("subtype") or "issue"
    out = {"rules": {}}
    for rule in sorted(set(res["fail"]) | set(res["held"])):
        fails, hs = res["fail"].get(rule) or [], res["held"].get(rule) or []
        if not fails and not hs:
            continue
        r = {"written": {"failing": [], "held": {}}, "placed": {"failing": [], "held": {}}}
        items = res["items"].get(rule) or []
        for n, msg in enumerate(fails):
            iid = items[n] if n < len(items) else None
            r["placed" if iid and placed(m, iid) else "written"]["failing"].append(msg)
        hitems = (res.get("held_items") or {}).get(rule) or []
        for n, (msg, by) in enumerate(hs):
            # CA-10: the item the checker names, not one read from the message (a `schema` message names the file)
            iid = hitems[n] if n < len(hitems) and hitems[n] else None
            if iid is None:
                mm = re.match(r"([A-Z2-9]{6})", str(msg))
                iid = mm.group(1) if mm else None
            part = "placed" if iid and placed(m, iid) else "written"
            for b in by:
                r[part]["held"].setdefault(cause(b), []).append(f"{msg} ({b})")
        out["rules"][rule] = {k: v for k, v in r.items() if v["failing"] or v["held"]}
    out["information"] = {k: len(v) for k, v in res["info"].items()}
    return out


def check_stage(level, mg):
    if lift_at_once(mg, level.level):          # ADA.R59 (CA-14): its holds at once lifted before its own checks
        mg.write()
    res = run_checks(level)
    failing = CR.failing_rules(res)
    from archdef.levels import forms_text, task_text
    task, kinds = task_text("corrective")
    m = level.paths.model()
    calls = []
    for rule in failing:
        items = sorted({i for i in res["items"][rule] if i})
        if not items:               # CA-9, finding 16: a rule on no item (a product rule) has nothing a call can
            continue                # correct; it is held at once below, by the issue of ADA.R59
        msgs = list(zip(res["items"][rule], res["fail"][rule]))
        items, _ = split_own(level, m, items, msgs)        # ADA.R57 (CA-14): the level's own items only
        if not items:
            continue

        def render(w, rule=rule, items=items, msgs=msgs):
            part = list(w) if w else items       # a cut reply splits the call by its failing items (ADA.R24)
            body = dump_yaml({"rule": rule, "text": rule_text(rule), "items": part,
                              "messages": [x for i, x in msgs if not i or i in part]})
            ins = [x for x in level.inputs_of({"items": part}, m, part) if x[0] != "unit.yaml"]
            return task + "\n" + forms_text(kinds), [("failures.yaml", body)] + ins
        calls.append(Call(reply_schema=reply_schema("corrective"), name=f"{level.level}-corrective-{rule}",
                          kind="corrective", level=level.level, stage="check", system=PKG / "prompts/system.md",
                          render=render, work=items if len(items) > 1 else [None]))
    replies = level.iss.issue_all(calls) if calls else {}
    for c in calls:
        mg.merge(c.name, replies.get(c.name), "check")
    nums = IssueNumbers(level.store.project, level.cfg, branch_texts=[] if not level.project_run else None, out=level.store.out)
    for msg in mg.refused:                                               # ADA.R58: the change kept out, an issue
        iss = nums.raise_issue(level.store, msg, f"archdef run {level.level} (check)")
        mg.levels[level.level]["items"].append({"id": mg.ident("refused", msg[:40]), "kind": "issue",
                                                "subtype": "gap", "iss": iss, "text": msg,
                                                "concerns": re.findall(r"\b[A-Z2-9]{6}\b", msg)[:1]})
    mg.refused = []
    mg.write()
    res = run_checks(level)
    prune(mg, res)
    holds = hold_issues(mg)
    m = level.paths.model()
    at_once = at_once_holds(mg)
    for rule in CR.failing_rules(res):
        every = sorted({i for i in (res["items"].get(rule) or []) if i})
        now_failing, other = split_own(level, m, every, list(zip(res["items"].get(rule) or [],
                                                                 res["fail"].get(rule) or [])))
        for lv, its in sorted(other.items()):          # ADA.R59 (CA-14): held at once at the level of the items
            # a system item at the PL or PS level: in the file of the level that raised it (ADA.R52)
            dest = lv if level.level == "system" or lv != "system" else level.level
            if level.level in ("pl", "ps") and dest != level.level:
                mg.also_write.add(dest)
            h = at_once.get((rule, lv))
            if h is not None and h.get("status") not in ("superseded", "rejected"):
                h["concerns"] = sorted(set(h.get("concerns") or []) | set(its))
                continue
            q = AT_ONCE.format(rule=rule, lv=lv, by=level.level)
            iss = nums.raise_issue(level.store, q, f"archdef run {level.level} (check {rule})")
            mg.levels[dest]["items"].append({"id": mg.ident("hold", f"{rule}/{lv}/{iss}"), "kind": "issue",
                                             "subtype": "gap", "iss": iss, "text": q, "concerns": sorted(its),
                                             "check": [rule]})
        if every and not now_failing:
            continue
        h = holds.get(rule)
        if h is not None and h.get("status") not in ("superseded", "rejected"):
            h["concerns"] = sorted(set(h.get("concerns") or []) | set(now_failing))
            continue
        if not now_failing:                     # failures of generated files: the issue concerns the thread's PL
            now_failing = [level.cfg["thread"].get("pl")] if level.cfg["thread"].get("pl") else []
        q = HOLD.format(rule=rule)
        iss = nums.raise_issue(level.store, q, f"archdef run {level.level} (check {rule})")
        mg.levels[level.level]["items"].append({"id": mg.ident("hold", f"{rule}/{iss}"), "kind": "issue",
                                                "subtype": "gap", "iss": iss, "text": q, "concerns": now_failing,
                                                "check": [rule]})
    mg.write()
    res = run_checks(level)
    out = failures(level, res, level.paths.model())
    level.store.write(Layout(level.cfg).failures(), dump_yaml(out))
    for k, n in out["information"].items():
        if n:
            level.echo(f"information: {k}: {n}")
    return {"corrective calls": len(calls), "failing after": CR.failing_rules(res), "information": out["information"]}
