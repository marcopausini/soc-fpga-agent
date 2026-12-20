#!/usr/bin/env python3
"""Run record of one activity (PLM §3, D-13): tokens counted with cache reads, turns, wall-clock time and
human interventions from the session transcript, beside the figures of the module's check results.

Usage: python3 run_record.py <transcript.jsonl|auto> --activity <plm-1..rtl-3> [--project P --module M]
                             [--budget] [--out <run folder>/record.yaml]
`auto`: the newest transcript of the working directory under ~/.claude/projects/.
Human interventions: each message of a person to the run after its start prompt (tool results and
system reminders are not); gate approvals are counted apart by the caller.
--budget prints the use against the activity's budget (exit 3 when a measure is above it).
"""
import argparse
import datetime as dt
import json
import os
import sys
from pathlib import Path

import yaml

BUDGETS = {  # estimates (EPC.R5): tokens with cache reads, assistant turns, wall-clock minutes
    "plm-1": {"tokens": 8_000_000, "turns": 120, "minutes": 60},
    "plm-2": {"tokens": 16_000_000, "turns": 220, "minutes": 120},
    "plm-3": {"tokens": 12_000_000, "turns": 180, "minutes": 120},
    "rtl-1": {"tokens": 20_000_000, "turns": 300, "minutes": 180},
    "rtl-2": {"tokens": 12_000_000, "turns": 160, "minutes": 150},
    "rtl-3": {"tokens": 10_000_000, "turns": 160, "minutes": 120},
}


def auto_transcript(cwd):
    mangled = str(Path(cwd).resolve()).replace("/", "-").replace(".", "-").replace("_", "-")
    d = Path.home() / ".claude" / "projects" / mangled
    files = sorted(d.glob("*.jsonl"), key=lambda p: p.stat().st_mtime) if d.is_dir() else []
    if not files:
        raise SystemExit(f"no transcript under {d}")
    return files[-1]


def usage(path):
    seen, tok, turns, people, times = set(), {"input": 0, "output": 0, "cache_creation": 0, "cache_read": 0}, 0, 0, []
    first_user = True
    for line in Path(path).read_text().splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts = e.get("timestamp")
        if ts:
            times.append(dt.datetime.fromisoformat(ts.replace("Z", "+00:00")))
        if e.get("type") == "result" and isinstance(e.get("usage"), dict):
            continue
        msg = e.get("message") or {}
        if e.get("type") == "assistant":
            mid = msg.get("id") or e.get("uuid")
            u = msg.get("usage") or {}
            if mid in seen or not u:
                continue
            seen.add(mid)
            turns += 1
            tok["input"] += u.get("input_tokens", 0)
            tok["output"] += u.get("output_tokens", 0)
            tok["cache_creation"] += u.get("cache_creation_input_tokens", 0)
            tok["cache_read"] += u.get("cache_read_input_tokens", 0)
        elif e.get("type") == "user" and not e.get("isMeta") and not e.get("isSidechain"):
            c = msg.get("content")
            is_person = isinstance(c, str) or (isinstance(c, list) and any(isinstance(x, dict) and x.get("type") == "text" for x in c)
                                               and not any(isinstance(x, dict) and x.get("type") == "tool_result" for x in c))
            if is_person:
                text = c if isinstance(c, str) else " ".join(x.get("text", "") for x in c if isinstance(x, dict))
                if text.lstrip().startswith("<system-reminder>") or text.lstrip().startswith("<command-"):
                    continue
                if first_user:
                    first_user = False
                else:
                    people += 1
    total = sum(tok.values())
    wall = (max(times) - min(times)).total_seconds() / 60 if times else 0
    return {"tokens": {**tok, "total_with_cache_reads": total}, "turns": turns, "wall_clock_min": round(wall, 1),
            "human_interventions": people, "start": min(times).isoformat() if times else None,
            "end": max(times).isoformat() if times else None}


def figures(project, module):
    d = Path(project) / "pl" / module / "checks"
    out = {}
    for n in ("readiness", "uarch", "tb", "rtl-check", "impl", "variants", "mutants"):
        p = d / f"{n}.json"
        if p.exists():
            r = json.loads(p.read_text())
            out[n] = {"verdict": r["verdict"], "failures": len(r["failures"])}
            if n == "impl":
                f = r.get("figures") or {}
                s, rt = f.get("synth") or {}, f.get("routed") or {}
                out[n].update({k: s.get(k) for k in ("lut", "ff", "dsp", "bram")})
                out[n]["wns_synth_ns"] = s.get("wns_ns")
                out[n]["wns_routed_ns"] = rt.get("wns_ns")
                out[n]["wns_at_target_ns"] = f.get("wns_at_target_ns")
            if n == "mutants":
                out[n]["kill_rate_pct"] = r.get("kill_rate_pct")
            if n == "rtl-check":
                out[n]["lint_findings"] = sum(1 for x in r["failures"] if x.startswith("lint:"))
                out[n]["simulation"] = (r.get("checks") or {}).get("simulation")
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("transcript")
    ap.add_argument("--activity", required=True, choices=sorted(BUDGETS))
    ap.add_argument("--project")
    ap.add_argument("--module")
    ap.add_argument("--budget", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    t = auto_transcript(os.getcwd()) if a.transcript == "auto" else Path(a.transcript)
    u = usage(t)
    rec = {"activity": a.activity, "transcript": t.name, **u, "budget": BUDGETS[a.activity]}
    if a.project and a.module:
        rec["results"] = figures(a.project, a.module)
    if a.budget:
        b = BUDGETS[a.activity]
        over = [k for k, v in (("tokens", u["tokens"]["total_with_cache_reads"]), ("turns", u["turns"]), ("minutes", u["wall_clock_min"])) if v > b[k]]
        rec["over_budget"] = over
    txt = yaml.safe_dump(rec, sort_keys=False)
    if a.out:
        Path(a.out).write_text(txt)
    print(txt)
    sys.exit(3 if a.budget and rec["over_budget"] else 0)


if __name__ == "__main__":
    main()
