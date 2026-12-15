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
from archdef.calls import Call
from archdef.checks import run as CR
from archdef.common import PKG, dump_yaml


def inputs(level):
    from archdef.cli import check_inputs
    return check_inputs(level.store.project, level.cfg, level.store.out)


def placed(m, iid):
    it = m.by.get(iid) or {}
    return any(isinstance(s, dict) and s.get("role") == "placed" for s in it.get("source") or [])


def check_stage(level, mg):
    res = CR.run(inputs(level))
    failing = CR.failing_rules(res)
    from archdef.levels import forms_text, task_text
    task, kinds = task_text("corrective")
    calls = []
    for rule in failing:
        items = sorted({i for i in res["items"][rule] if i})
        body = dump_yaml({"rule": rule, "messages": res["fail"][rule], "items": items})

        def render(_w, body=body):
            return task + "\n" + forms_text(kinds), [("failures.yaml", body)]
        calls.append(Call(name=f"{level.level}-corrective-{rule}", kind="corrective", level=level.level,
                          stage="check", system=PKG / "prompts/system.md", render=render))
    replies = level.iss.issue_all(calls) if calls else {}
    for c in calls:
        mg.merge(c.name, replies.get(c.name), "check")
    nums = IssueNumbers(level.store.project, level.cfg, branch_texts=[] if not level.project_run else None)
    for msg in mg.refused:
        iss = nums.raise_issue(level.store, msg, f"archdef run {level.level} (check)")
        mg.levels[level.level]["items"].append({"id": mg.ident("refused", msg[:40]), "kind": "issue",
                                                "subtype": "gap", "iss": iss, "text": msg,
                                                "concerns": re.findall(r"\b[A-Z2-9]{6}\b", msg)[:1]})
    mg.refused = []
    mg.write()
    res = CR.run(inputs(level))
    holds = {}
    for doc in mg.levels.values():
        for it in doc["items"]:
            if it.get("kind") == "issue" and len(it.get("check") or []) == 1 and \
                    str(it.get("text", "")).startswith("The check "):
                holds[it["check"][0]] = it
    for rule in set(CR.failing_rules(res)) | set(holds):
        now_failing = sorted({i for i in (res["items"].get(rule) or []) if i})
        h = holds.get(rule)
        if h is not None:
            h["concerns"] = sorted(set(h["concerns"]) & (set(now_failing) | set(h["concerns"]))) if not now_failing \
                else sorted(set(now_failing) | (set(h["concerns"]) & set(now_failing)))
            if not now_failing:
                h["status"] = "superseded"
            continue
        if now_failing:
            q = f"The check {rule} fails on these items after its corrective call."
            iss = nums.raise_issue(level.store, q, f"archdef run {level.level} (check {rule})")
            mg.levels[level.level]["items"].append({"id": mg.ident("hold", rule), "kind": "issue", "subtype": "gap",
                                                    "iss": iss, "text": q, "concerns": now_failing,
                                                    "check": [rule]})
    mg.write()
    res = CR.run(inputs(level))
    m = level.paths.model()
    out = {"rules": {}}
    for rule, hs in res["held"].items():
        if res["fail"].get(rule) or hs:
            out["rules"][rule] = {"failing": res["fail"].get(rule) or [],
                                  "held": [{"message": msg, "by": by} for msg, by in hs]}
    out["placed"] = sorted({i for r in res["items"].values() for i in r if i and placed(m, i)})
    out["information"] = {k: len(v) for k, v in res["info"].items()}
    level.store.write(f"architecture/{level.cfg.thread}/check/failures.yaml", dump_yaml(out))
    return {"corrective calls": len(calls), "failing after": CR.failing_rules(res)}
