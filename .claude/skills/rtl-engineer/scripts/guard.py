#!/usr/bin/env python3
"""Activity marker and PreToolUse guard of the rtl-engineer skill (PLM §6, D-14; RTL §1).

  python3 guard.py start <project> <module> <activity>   write <project>/.rtl-engineer/activity.json
  python3 guard.py stop <project>                         remove it (and the copy in the starting directory)
  python3 guard.py hook                                   PreToolUse hook (JSON on stdin); the hook command in the skill's
                                                          frontmatter finds .rtl-engineer/guard from the working directory
                                                          upwards and runs it; with no marker it allows everything (the skill
                                                          folder is not known to a hook command)

While the marker says activity `plm-3` (unit testbench), every tool call that names a path under
pl/<module>/rtl/ or under a path of the module's `deny` list in pl/config.yaml is denied: the testbench
session is kept from every RTL file. While it says `rtl-1`, `rtl-2` or `rtl-3`, a write to a frozen file
(freeze list) or to the testbench is denied: the session writing the RTL does not write its evidence.
No marker: the hook allows everything. The marker is found from the session's working directory upwards.
"""
import json
import os
import re
import sys
from pathlib import Path

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}


def find_marker(start):
    p = Path(start).resolve()
    for d in [p] + list(p.parents):
        m = d / ".rtl-engineer" / "activity.json"
        if m.is_file():
            return d, json.loads(m.read_text())
    return None, None


def paths_in(tool, inp):
    """Every string of the tool input that may name a path; for Bash the whole command."""
    out = []
    for k in ("file_path", "path", "notebook_path", "pattern", "glob", "command"):
        v = inp.get(k)
        if isinstance(v, str):
            out.append(v)
    for e in inp.get("edits") or []:
        if isinstance(e, dict) and isinstance(e.get("file_path"), str):
            out.append(e["file_path"])
    return out


def denied(root, marker, tool, inp):
    act, module = marker.get("activity"), marker.get("module")
    texts = paths_in(tool, inp)
    if act == "plm-3":
        deny = [str(Path(root) / "pl" / module / "rtl")] + [str((Path(root) / d).resolve()) if not os.path.isabs(d) else d
                                                           for d in marker.get("deny", [])]
        rel = [f"pl/{module}/rtl"] + [d for d in marker.get("deny", []) if not os.path.isabs(d)]
        for t in texts:
            for d in deny + rel:
                if d and d in t:
                    return f"PLM activity 3 is kept from every RTL file (D-14): {d}"
    if act in ("rtl-1", "rtl-2", "rtl-3") and tool in WRITE_TOOLS:
        frozen = set(marker.get("frozen", []))
        tb = marker.get("tb_dir")
        for t in texts:
            tp = str(Path(t).resolve()) if t else t
            for f in frozen:
                if tp == str((Path(root) / f).resolve()):
                    return f"{f} is frozen (freeze list); a change returns to its activity"
            if tb and tp.startswith(str((Path(root) / tb).resolve()) + os.sep):
                return "the testbench is frozen evidence; only PLM activity 3 changes it"
    if act in ("rtl-1", "rtl-2", "rtl-3") and tool == "Bash":
        cmd = inp.get("command", "")
        for f in marker.get("frozen", []):
            if re.search(rf"(>|\btee\b|\bsed\s+-i|\bmv\b|\bcp\b|\brm\b)[^|;&]*{re.escape(f)}", cmd):
                return f"{f} is frozen (freeze list)"
    return None


def hook():
    try:
        ev = json.load(sys.stdin)
    except Exception:
        return 0
    root, marker = find_marker(ev.get("cwd") or os.getcwd())
    if not marker:
        return 0
    why = denied(marker.get("root") or root, marker, ev.get("tool_name", ""), ev.get("tool_input") or {})
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": why}}))
    return 0


def start(project, module, activity):
    sys.path.insert(0, str(Path(__file__).parent))
    import common as C
    pr = C.Project(project, module)
    frozen = []
    fz = pr.wp("freeze.yaml")
    if fz.is_file():
        frozen = [e["file"] for e in (C.load_yaml(fz) or {}).get("entries", [])]
    cwd = Path(os.getcwd()).resolve()
    outside = cwd != pr.root and pr.root not in cwd.parents
    m = {"activity": activity, "module": module, "root": str(pr.root), "also": str(cwd) if outside else None,
         "since": C.now(), "deny": pr.mcfg.get("deny", []),
         "frozen": frozen, "tb_dir": pr.mcfg.get("tb_dir", f"pl/{module}/tb")}
    for base in [pr.root] + ([cwd] if outside else []):
        d = base / ".rtl-engineer"
        d.mkdir(exist_ok=True)
        (d / "activity.json").write_text(json.dumps(m, indent=1) + "\n")
        g = d / "guard"
        g.write_text(f'#!/bin/sh\nexec python3 "{Path(__file__).resolve()}" hook\n')
        g.chmod(0o755)
    gi = pr.root / ".git" / "info" / "exclude"
    if gi.parent.is_dir() and ".rtl-engineer/" not in (gi.read_text() if gi.exists() else ""):
        with gi.open("a") as fh:
            fh.write("\n.rtl-engineer/\n")
    print(f"activity {activity} of {module} marked; guard active")
    return 0


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "hook":
        sys.exit(hook())
    if len(sys.argv) == 5 and sys.argv[1] == "start":
        sys.exit(start(*sys.argv[2:5]))
    if len(sys.argv) == 3 and sys.argv[1] == "stop":
        p = Path(sys.argv[2]) / ".rtl-engineer" / "activity.json"
        dirs = [p.parent]
        if p.exists():
            also = json.loads(p.read_text()).get("also")
            dirs += [Path(also) / ".rtl-engineer"] if also else []
        for d in dirs:
            for n in ("activity.json", "guard"):
                if (d / n).exists():
                    (d / n).unlink()
        print("marker removed")
        sys.exit(0)
    print(__doc__, file=sys.stderr)
    sys.exit(1)


if __name__ == "__main__":
    main()
