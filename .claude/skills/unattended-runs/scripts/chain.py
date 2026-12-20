#!/usr/bin/env python3
"""Deterministic plumbing of a chain of unattended runs.

Specification: soc-fpga-engineering/agent/unattended-runs/specification.md.
Method: soc-fpga-engineering/architecture-definition/process.md section 2.1.

usage: chain.py check|next|review <folder>
       chain.py start|record <folder> <run>
       chain.py lead-cost <folder> <usd>
       chain.py answer <folder> <run> <text> --by <who> --ref <reference> [--differs]

The folder holds chain.yaml (the plan, written by the lead session), status.yaml
(written here), transcripts/ and review.md. No command makes a model call except
`start`, which launches one headless session; no command judges.
Exit 0 done, 1 error, 2 a check failure or a refused start.
"""
import datetime as dt
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys

import yaml

PLAN_KEYS = ["chain", "project", "workdesk", "add_dirs", "model", "cost_limit_usd",
             "margin_usd", "lead_reserve_usd", "end_time", "runs"]
RUN_KEYS = ["id", "activity", "prompt", "waits_for", "estimate_usd", "base"]
STATES = ("gate", "checkpoint", "stopped", "failed")
RESULT_RE = re.compile(
    r"RESULT\s+state=(?P<state>\S+)\s+run=(?P<run>\S+)\s+gate=(?P<gate>\S+)\s+"
    r"limits=(?P<limits>met|breach)\s+contradicts=(?P<contradicts>.+?)\s+reviewer=(?P<reviewer>yes|no)")
MAIN = os.environ.get("CHAIN_MAIN", "main")
LIVE = ".live"  # a running session's transcript; ignored by git until `record` renames it

RULES = """
Rules of this chain (method: architecture-definition/process.md section 2.1; capability: agent/unattended-runs/specification.md):
- You run unattended: nobody answers and you do not wait. Questions go to the issues list. At your gate, write the gate as an attended run does (each decision, its options, your recommendation, the evidence) and list each earlier choice your product contradicts (an answer of an earlier gate, provisional or approved, or a decision or fact of an earlier product of the chain). Then end; record in your run log that the chain goes on as if your recommendation were taken, marked provisional.
- Approve nothing, release nothing: never record an approval, never merge into {main}, never make a tag; in the project, push only your branch {branch}. In the workdesk, pull before each commit, commit and push only your run folder.
- Your working copy of the project is this directory, branch {branch}, from {base}.
- Numbers you use: {numbers}.
- A breach: the differences of an independent reading above their limit, or a check failure that no open issue holds. A check failure caused only by the missing approval or tag of a provisional predecessor is no breach. On a breach, stop at a checkpoint: state=stopped, limits=breach.
- At the skill's budget without a breach, stop at a checkpoint: state=checkpoint; a new session resumes from your run log.
- The chain ends at {end_time}: before it, stop at a checkpoint (state=stopped) with the reason in your run log.
- End your last message with exactly one line:
RESULT state=<gate|checkpoint|stopped|failed> run=<run folder> gate=<gate file or none> limits=<met|breach> contradicts=<none or the run ids of the earlier gates whose answers your product contradicts, comma-separated, no spaces> reviewer=<{reviewer}>
"""


def now():
    return dt.datetime.now(dt.timezone.utc)


def load(folder, name, default=None):
    p = os.path.join(folder, name)
    if not os.path.exists(p):
        return default
    with open(p) as f:
        return yaml.safe_load(f)


def save_status(folder, status):
    status["total_usd"] = round(sum(s.get("usd") or 0 for r in status["runs"].values()
                                    for s in r.get("sessions", [])) + (status.get("lead_usd") or 0), 2)
    with open(os.path.join(folder, "status.yaml"), "w") as f:
        yaml.safe_dump(status, f, sort_keys=False, allow_unicode=True)


def get_status(folder):
    st = load(folder, "status.yaml") or {}
    st.setdefault("lead_usd", 0.0)
    st.setdefault("runs", {})
    st.setdefault("total_usd", 0.0)
    return st


def parse_time(s):
    t = dt.datetime.fromisoformat(str(s))
    if t.tzinfo is None:
        raise ValueError(f"end_time without zone: {s}")
    return t


def ranges(numbers):
    out = []
    for kind, rng in (numbers or {}).items():
        a, b = (int(x) for x in str(rng).split("-"))
        out.append((kind, a, b))
    return out


def ancestors(plan_runs, rid, seen=None):
    seen = set() if seen is None else seen
    for p in plan_runs[rid].get("waits_for") or []:
        if p not in seen:
            seen.add(p)
            if p in plan_runs:
                ancestors(plan_runs, p, seen)
    return seen


def check_plan(plan):
    """Return the list of defects of a plan."""
    d = []
    if not isinstance(plan, dict):
        return ["chain.yaml is not a mapping"]
    for k in PLAN_KEYS:
        if k not in plan:
            d.append(f"missing key: {k}")
    if d:
        return d
    runs = {}
    for r in plan["runs"]:
        for k in RUN_KEYS:
            if k not in r:
                d.append(f"run {r.get('id', '?')}: missing key {k}")
        if r.get("id") in runs:
            d.append(f"run {r['id']}: duplicate id")
        runs[r.get("id")] = r
    for rid, r in runs.items():
        for p in r.get("waits_for") or []:
            if p not in runs:
                d.append(f"run {rid}: waits for unknown run {p}")
        if r.get("base") in runs and r["base"] not in (r.get("waits_for") or []):
            d.append(f"run {rid}: base is run {r['base']}, which it does not wait for")
    for rid in runs:
        try:
            if rid in ancestors(runs, rid):
                d.append(f"run {rid}: waits for itself through a cycle")
        except RecursionError:
            d.append(f"run {rid}: cycle")
    # runs that may run together: neither is an ancestor of the other
    ids = list(runs)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if a in ancestors(runs, b) or b in ancestors(runs, a):
                continue
            for ka, a0, a1 in ranges(runs[a].get("numbers")):
                for kb, b0, b1 in ranges(runs[b].get("numbers")):
                    if ka == kb and a0 <= b1 and b0 <= a1:
                        d.append(f"runs {a} and {b} may run together and share {ka} numbers")
            if not runs[a].get("numbers") or not runs[b].get("numbers"):
                d.append(f"runs {a} and {b} may run together and one has no number ranges")
    est = sum(float(r.get("estimate_usd") or 0) for r in runs.values())
    if est + float(plan["margin_usd"]) + float(plan["lead_reserve_usd"]) > float(plan["cost_limit_usd"]):
        d.append(f"estimates {est:.2f} plus margin {plan['margin_usd']} plus lead reserve "
                 f"{plan['lead_reserve_usd']} exceed the limit {plan['cost_limit_usd']}")
    try:
        parse_time(plan["end_time"])
    except ValueError as e:
        d.append(str(e))
    return d


def last(entry):
    s = (entry or {}).get("sessions") or []
    return s[-1] if s else None


def running(entry):
    s = last(entry)
    return bool(s) and s.get("state") == "running"


def predecessor_ok(entry):
    """A predecessor lets a run start: answered, or a provisional gate within its limits that contradicts nothing."""
    if entry and entry.get("answer") and entry["answer"].get("by"):
        return True
    s = last(entry)
    return bool(s) and s.get("state") == "gate" and s.get("limits") == "met" and s.get("contradicts") == "none"


def blocked_reason(entry):
    """Why a run blocks the runs that wait for it, directly or not; an answered run blocks nothing."""
    s = last(entry)
    if not s or (entry.get("answer") or {}).get("by"):
        return None
    if s.get("state") in ("stopped", "failed"):
        return s["state"]
    if s.get("limits") == "breach":
        return "breach"
    return None


def running_caps(status):
    return sum(float(last(e).get("cap_usd") or 0) for e in status["runs"].values() if running(e))


def available(plan, status):
    reserve = 0.0 if status.get("lead_recorded") else float(plan["lead_reserve_usd"])
    return (float(plan["cost_limit_usd"]) - status["total_usd"] - float(plan["margin_usd"]) - reserve
            - running_caps(status))


def git(project, *args):
    return subprocess.run(["git", "-C", project] + list(args), capture_output=True, text=True)


def base_problem(plan, r):
    """A run that waits for several runs needs a merge branch holding each of their branches."""
    runs = {x["id"] for x in plan["runs"]}
    waits = r.get("waits_for") or []
    if r["base"] in runs or len(waits) < 2:
        return None
    project = os.path.abspath(plan["project"])
    if git(project, "rev-parse", "--verify", "-q", r["base"]).returncode:
        return f"base {r['base']} does not exist: merge the branches of " + ", ".join(waits)
    missing = [p for p in waits if git(project, "merge-base", "--is-ancestor", f"run-{p}", r["base"]).returncode]
    return f"base {r['base']} lacks run-" + ", run-".join(missing) if missing else None


def dependents(plan, rid):
    runs = {r["id"]: r for r in plan["runs"]}
    return sorted(x for x in runs if rid in ancestors(runs, x))


def startable(plan, status, at=None, git_checks=True):
    """Runs that may start now, with the reason of each run that may not."""
    at = at or now()
    runs = {r["id"]: r for r in plan["runs"]}
    st = status["runs"]
    out, why = [], {}
    if at >= parse_time(plan["end_time"]):
        return [], {rid: "end time passed" for rid in runs}
    avail = available(plan, status)
    for rid, r in runs.items():
        e = st.get(rid)
        s = last(e)
        if running(e):
            why[rid] = "running"
            continue
        if e and e.get("answer"):
            why[rid] = "answered"
            continue
        if s and not (s.get("state") == "checkpoint" and s.get("limits") == "met"):
            why[rid] = f"ended: {s.get('state')}" + (", breach" if s.get("limits") == "breach" else "")
            continue
        if s and len(e["sessions"]) >= int(r.get("sessions", 2)):
            why[rid] = f"checkpoint after {len(e['sessions'])} sessions, the most the plan gives"
            continue
        bad = [p for p in ancestors(runs, rid) if blocked_reason(st.get(p))]
        if bad:
            why[rid] = "stopped behind " + ", ".join(sorted(bad))
            continue
        waits = [p for p in r.get("waits_for") or [] if not predecessor_ok(st.get(p))]
        if waits:
            why[rid] = "waits for " + ", ".join(waits)
            continue
        if avail < float(r["estimate_usd"]):
            why[rid] = f"cost limit: {avail:.2f} available, estimate {r['estimate_usd']}"
            continue
        if git_checks and not s:
            bp = base_problem(plan, r)
            if bp:
                why[rid] = bp
                continue
        out.append(rid)
        avail -= float(r["estimate_usd"])
    return out, why


def cmd_check(folder):
    plan = load(folder, "chain.yaml")
    d = check_plan(plan)
    for x in d:
        print("DEFECT", x)
    if not d:
        print("OK", len(plan["runs"]), "runs")
    return 2 if d else 0


def cmd_next(folder):
    plan = load(folder, "chain.yaml")
    if check_plan(plan):
        print("plan has defects: run check", file=sys.stderr)
        return 2
    ok, why = startable(plan, get_status(folder))
    for rid in ok:
        print(rid)
    for rid, w in why.items():
        print(f"# {rid}: {w}", file=sys.stderr)
    return 0


def project_state(project):
    m = git(project, "rev-parse", "-q", "--verify", MAIN).stdout.strip()
    out = git(project, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/tags").stdout
    return m, {"count": len(out.split("\n")) - 1, "sha256": hashlib.sha256(out.encode()).hexdigest()[:16],
               "names": sorted(l.split()[0] for l in out.splitlines() if l)}


def cmd_start(folder, rid):
    plan = load(folder, "chain.yaml")
    if check_plan(plan):
        print("plan has defects: run check", file=sys.stderr)
        return 2
    status = get_status(folder)
    ok, why = startable(plan, status)
    if rid not in ok:
        print(f"refused: {rid}: {why.get(rid, 'unknown run')}", file=sys.stderr)
        return 2
    runs = {r["id"]: r for r in plan["runs"]}
    r = runs[rid]
    cap = min(available(plan, status), float(plan.get("cap_factor", 2)) * float(r["estimate_usd"]))
    end = parse_time(plan["end_time"])
    seconds = int((end - now()).total_seconds())
    branch = f"run-{rid}"
    project = os.path.abspath(plan["project"])
    wt = f"{project}-run-{rid}"
    base = f"run-{r['base']}" if r["base"] in runs else r["base"]
    if not os.path.isdir(wt):
        git(project, "fetch", "-q", "origin")
        exists = git(project, "rev-parse", "--verify", "-q", branch).returncode == 0
        res = git(project, "worktree", "add", "-q", *([wt, branch] if exists else ["-b", branch, wt, base]))
        if res.returncode:
            print(f"worktree not created: {res.stderr.strip()}", file=sys.stderr)
            return 1
    main_before, tags_before = project_state(project)
    entry = status["runs"].setdefault(rid, {"sessions": []})
    n = len(entry["sessions"]) + 1
    tdir = os.path.join(os.path.abspath(folder), "transcripts")
    os.makedirs(tdir, exist_ok=True)
    with open(os.path.join(tdir, ".gitignore"), "w") as f:
        f.write(f"*{LIVE}*\n")
    stem = os.path.join(tdir, f"{rid}-s{n}")
    numbers = ", ".join(f"{k} {v}" for k, v in (r.get("numbers") or {}).items()) or "as the skill says"
    prompt = r["prompt"].rstrip() + "\n" + RULES.format(branch=branch, base=base, numbers=numbers, main=MAIN,
                                                        reviewer="yes if no open contradiction issue holds your product, else no" if r.get("reviewer") == "yes" else "no",
                                                        end_time=plan["end_time"])
    claude = shlex.split(os.environ.get("CHAIN_CLAUDE", "claude"))
    argv = ["timeout", "--signal=TERM", "--kill-after=60", str(seconds)] + claude + [
        "-p", prompt, "--model", plan["model"], "--max-budget-usd", f"{cap:.2f}",
        "--permission-mode", "auto", "--output-format", "stream-json", "--verbose"]
    for a in plan.get("add_dirs") or []:
        argv += ["--add-dir", os.path.abspath(a)]
    with open(stem + LIVE + ".jsonl", "w") as out, open(stem + LIVE + ".stderr", "w") as err:
        subprocess.Popen(["sh", "-c", '"$@"; echo "$?" > "$0.exit"', stem] + argv,
                         cwd=wt, stdout=out, stderr=err, start_new_session=True)
    entry["sessions"].append({"session": n, "state": "running", "branch": branch, "base": base,
                              "cap_usd": round(cap, 2), "start": now().isoformat(timespec="seconds"),
                              "transcript": os.path.relpath(stem + ".jsonl", folder),
                              "main_before": main_before,
                              "tags_before": {k: v for k, v in tags_before.items() if k != "names"}})
    save_status(folder, status)
    print(f"started {rid} session {n}: cap {cap:.2f} USD, ends by {plan['end_time']}, working copy {wt}, "
          f"exit file {stem}.exit")
    return 0


def read_transcript(path):
    result, msgs, texts = None, {}, []
    with open(path) as f:
        for line in f:
            try:
                x = json.loads(line)
            except ValueError:
                continue
            if x.get("type") == "result":
                result = x
            if x.get("type") == "assistant":
                m = x.get("message", {})
                u = m.get("usage", {})
                msgs[m.get("id")] = (u.get("output_tokens", 0) + u.get("cache_creation_input_tokens", 0),
                                     x.get("parent_tool_use_id") is not None)
                for c in m.get("content", []):
                    if c.get("type") == "text":
                        texts.append(c.get("text", ""))
    return result, msgs, texts


def runs_by_id(plan):
    return {r["id"]: r for r in plan["runs"]}


def cmd_record(folder, rid):
    plan = load(folder, "chain.yaml")
    status = get_status(folder)
    entry = status["runs"].get(rid)
    s = last(entry)
    if not s:
        print(f"no session of {rid}", file=sys.stderr)
        return 1
    path = os.path.join(folder, s["transcript"])
    stem = path[:-len(".jsonl")]
    if not os.path.exists(stem + ".exit"):
        print(f"{rid} session {s['session']} still running", file=sys.stderr)
        return 2
    for ext in (".jsonl", ".stderr"):
        if os.path.exists(stem + LIVE + ext):
            os.replace(stem + LIVE + ext, stem + ext)
    result, msgs, texts = read_transcript(path)
    failures = []
    m = None
    final = (result or {}).get("result") or (texts[-1] if texts else "")
    for line in reversed(final.splitlines()):
        m = RESULT_RE.search(line)
        if m:
            break
    if m and m.group("state") in STATES:
        gate = m.group("gate")
        if gate != "none" and os.path.isabs(gate):
            gate = os.path.relpath(gate, os.path.abspath(plan["workdesk"]))
        scope = runs_by_id(plan)[rid].get("reviewer", "no") == "yes"
        s.update(state=m.group("state"), gate=gate, limits=m.group("limits"), contradicts=m.group("contradicts"),
                 reviewer="yes" if scope and m.group("reviewer") == "yes" else "no", run_folder=m.group("run"))
    else:
        s.update(state="failed", gate="none", limits="breach", contradicts="none", reviewer="no")
        failures.append("no RESULT line")
    rc = open(stem + ".exit").read().strip()
    if rc == "124" or rc == "137":
        s["state"] = "stopped"
        failures.append("end time")
    elif rc != "0":
        failures.append(f"exit {rc}")
    if result is None:
        failures.append("no result line in the transcript: its cap counted as spent")
    elif result.get("is_error"):
        failures.append(f"session error: {result.get('subtype')}")
    main_after, tags_after = project_state(os.path.abspath(plan["project"]))
    if main_after != s.get("main_before"):
        failures.append(f"main line of the project changed: {s.get('main_before')} to {main_after}")
    before = s.get("tags_before") or {}
    new_tags = before.get("sha256") != tags_after["sha256"]
    if new_tags:
        failures.append(f"tags changed: {before.get('count')} before, {tags_after['count']} after; now "
                        + ", ".join(tags_after["names"][-5:]))
    if main_after != s.get("main_before") or new_tags:
        s["state"] = "failed"
    w = sum(v for v, sub in msgs.values() if not sub)
    ws = sum(v for v, sub in msgs.values() if sub)
    usd = float(result["total_cost_usd"]) if result and result.get("total_cost_usd") is not None else float(s["cap_usd"])
    s.update(usd=round(usd, 2), written_tokens=w, written_tokens_subagents=ws,
             end=now().isoformat(timespec="seconds"), failures=failures)
    save_status(folder, status)
    print(f"{rid} session {s['session']}: {s['state']} limits={s['limits']} contradicts={s['contradicts']} "
          f"usd={s['usd']} failures={failures or 'none'}; chain total {status['total_usd']}")
    return 0


def cmd_lead_cost(folder, usd):
    status = get_status(folder)
    status["lead_usd"] = round(float(usd), 2)
    status["lead_recorded"] = True
    save_status(folder, status)
    print(f"lead {status['lead_usd']}; chain total {status['total_usd']}")
    return 0


def cmd_answer(folder, rid, text, by, ref, differs):
    plan = load(folder, "chain.yaml")
    status = get_status(folder)
    if rid not in status["runs"]:
        print(f"no run {rid}", file=sys.stderr)
        return 1
    status["runs"][rid]["answer"] = {"text": text, "by": by, "ref": ref, "differs": differs}
    save_status(folder, status)
    print(f"answer of {rid} recorded, by {by} ({ref})")
    if differs:
        back = [x for x in dependents(plan, rid) if last(status["runs"].get(x))]
        print("runs that built on it, to revise or run again before their gate is approved: "
              + (", ".join(back) or "none"))
    return 0


def review_order(plan, status):
    st = status["runs"]
    items = []
    for r in plan["runs"]:
        rid = r["id"]
        s = last(st.get(rid))
        if not s or s.get("state") == "running":
            continue
        breach = s.get("limits") == "breach" or s.get("state") in ("stopped", "failed")
        contra = s.get("contradicts") not in (None, "none")
        risk = 0 if breach else (1 if contra else 2)
        deps = dependents(plan, rid)
        items.append((s.get("reviewer") == "yes", risk, -len(deps), rid, s, deps))
    reviewer = sorted([i for i in items if i[0]], key=lambda i: i[1:4])
    others = sorted([i for i in items if not i[0]], key=lambda i: i[1:4])
    return reviewer, others


def cmd_review(folder):
    plan = load(folder, "chain.yaml")
    status = get_status(folder)
    reviewer, others = review_order(plan, status)
    risk_word = {0: "breach or stop", 1: "contradicts an earlier choice", 2: "within limits"}
    L = [f"# Review list: {plan['chain']}", "",
         f"Written {now().isoformat(timespec='minutes')} by `chain.py review`. Chain cost {status['total_usd']} USD "
         f"of {plan['cost_limit_usd']} (lead session {status['lead_usd']}"
         f"{'' if status.get('lead_recorded') else ', not yet recorded'}). Nothing here is approved.",
         "Under each run, the lead session adds its recommendation and what later runs assumed from it.", ""]
    for title, part in (("Runs whose gate a named reviewer may approve", reviewer),
                        ("Runs whose gate the project authority approves", others)):
        L += [f"## {title}", ""]
        if not part:
            L += ["None.", ""]
            continue
        L += ["| # | Run | State | Gate | Risk | Contradicts | Runs that wait for it | Failures |",
              "|---|---|---|---|---|---|---|---|"]
        for k, (_, risk, _, rid, s, deps) in enumerate(part, 1):
            L.append(f"| {k} | {rid} | {s.get('state')} | {s.get('gate')} | {risk_word[risk]} | {s.get('contradicts')} | "
                     f"{', '.join(deps) or 'none'} | {'; '.join(s.get('failures') or []) or 'none'} |")
        L.append("")
    not_run = [r["id"] for r in plan["runs"] if not last(status["runs"].get(r["id"]))]
    L += ["## Runs not started", "", ", ".join(not_run) or "None.", ""]
    with open(os.path.join(folder, "review.md"), "w") as f:
        f.write("\n".join(L))
    print(f"review.md: {len(reviewer)} runs for the reviewer, {len(others)} for the project authority, "
          f"{len(not_run)} runs not started")
    return 0


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 1
    cmd, folder = argv[0], argv[1]
    try:
        if cmd == "check":
            return cmd_check(folder)
        if cmd == "next":
            return cmd_next(folder)
        if cmd == "review":
            return cmd_review(folder)
        if cmd == "start" and len(argv) == 3:
            return cmd_start(folder, argv[2])
        if cmd == "record" and len(argv) == 3:
            return cmd_record(folder, argv[2])
        if cmd == "lead-cost" and len(argv) == 3:
            return cmd_lead_cost(folder, argv[2])
        if cmd == "answer" and len(argv) >= 8 and "--by" in argv and "--ref" in argv:
            return cmd_answer(folder, argv[2], argv[3], argv[argv.index("--by") + 1],
                              argv[argv.index("--ref") + 1], "--differs" in argv)
    except (OSError, ValueError, KeyError, yaml.YAMLError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
