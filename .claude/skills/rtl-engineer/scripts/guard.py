#!/usr/bin/env python3
"""Activity marker and PreToolUse guard of the rtl-engineer skill (PLM §6, D-14; RTL §1).

  python3 guard.py start <project> <module> <activity>   write <project>/.rtl-engineer/activity.json
  python3 guard.py stop <project>                         remove it (and the copy in the starting directory)
  python3 guard.py install <project>                      add the hook to <project>/.claude/settings.local.json, so that it
                                                          runs in every later session there, the skill invoked or not (the
                                                          frontmatter hook runs only when the skill is invoked through the
                                                          Skill tool, and a session reads its hooks when it starts)
  python3 guard.py hook                                   PreToolUse hook (JSON on stdin); the hook command in the skill's
                                                          frontmatter finds .rtl-engineer/guard from the working directory
                                                          upwards and runs it; with no marker it allows everything (the skill
                                                          folder is not known to a hook command)

While the marker says activity `plm-3` (unit testbench), every tool call that names a path under
pl/<module>/rtl/ or under a path of the module's `deny` list in pl/config.yaml is denied: the testbench
session is kept from every RTL file, also a search (Grep, Glob, a recursive grep, find or ls in Bash) over a
folder that holds them, such as pl/ or the project root. While it says `rtl-1`, `rtl-2` or `rtl-3`, a write to a
frozen file (freeze list), to the testbench or to pl/<module>/checks/ is denied: the session writing the RTL does
not write its evidence (the check scripts write checks/; a read-only copy of a frozen file is allowed).
No marker: the hook allows everything. The marker is found from the session's working directory upwards.
"""
import json
import os
import re
import sys
from pathlib import Path

WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
HOOK_CMD = ("sh -c 'd=$PWD; while [ \"$d\" != / ]; do g=\"$d/.rtl-engineer/guard\"; if [ -x \"$g\" ]; then exec \"$g\"; fi; "
            "d=$(dirname \"$d\"); done; exit 0'")
# a recursive search: the command word at the start of a segment (not inside an option such as --find-x)
SEARCH_RE = re.compile(r"(^|[|;&(]|\s&&|\s\|\|)\s*(\S*/)?((e|f)?grep\b[^|;&]*\s(-\w*[rR]\w*|--recursive|--dereference-recursive)\b"
                       r"|git\s+grep\b|rg\b|ag\b|find\b|tree\b|du\b|ls\b[^|;&]*\s(-\w*R|--recursive))")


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
        rtl_abs = str((Path(root) / "pl" / module / "rtl").resolve())
        if tool in ("Grep", "Glob"):
            base = os.path.expanduser(os.path.expandvars(inp.get("path") or marker.get("cwd") or os.getcwd()))
            b = str(Path(base).resolve() if os.path.isabs(base) else (Path(marker.get("cwd") or os.getcwd()) / base).resolve())
            pat = os.path.expanduser(os.path.expandvars(str(inp.get("pattern") or inp.get("glob") or "")))
            if tool == "Glob" and os.path.isabs(pat):  # an absolute pattern: its folder before the first wildcard
                b = str(Path(re.split(r"[*?\[{]", pat)[0] or "/").resolve()) if re.search(r"[*?\[{]", pat) else str(Path(pat).resolve())
            if rtl_abs.startswith(b.rstrip(os.sep) + os.sep) or rtl_abs == b.rstrip(os.sep):
                return f"PLM activity 3 is kept from every RTL file (D-14): a search over {b} reaches pl/{module}/rtl; search the testbench's folders only"
        if tool == "Bash" and SEARCH_RE.search(inp.get("command", "")):
            cmd = inp.get("command", "")
            cwd = Path(marker.get("cwd") or os.getcwd()).resolve()
            words = [os.path.expanduser(os.path.expandvars(w.strip("'\""))) for w in re.split(r"[\s|;&]+", cmd) if w and not w.startswith("-")]
            dirs = [w for w in words if ("/" in w or w in (".", "..", "~") or (cwd / w).is_dir())]
            tools_ = {"grep", "egrep", "fgrep", "rg", "ag", "find", "tree", "du", "ls", "git"}
            if not [w for w in dirs if Path(w).name not in tools_] or re.search(r"\b(rg|ag|git\s+grep)\b", cmd):
                dirs.append(".")  # no folder named, or a tool that searches its working folder by default
            for w in dirs:
                if w != "." and "/" not in w and not (cwd / w).is_dir():
                    continue
                p = Path(w) if os.path.isabs(w) else cwd / w
                try:
                    pp = str(p.resolve())
                except OSError:
                    continue
                if (w == "." or p.is_dir()) and rtl_abs.startswith(pp.rstrip(os.sep) + os.sep):
                    return f"PLM activity 3 is kept from every RTL file (D-14): a recursive search over {pp} reaches pl/{module}/rtl"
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
            if tp and tp.startswith(str((Path(root) / "pl" / module / "checks").resolve()) + os.sep):
                return "pl/<m>/checks/ holds the check scripts' results; only the scripts write it"
    if act in ("rtl-1", "rtl-2", "rtl-3") and tool == "Bash":
        cmd = inp.get("command", "")
        targets = marker.get("frozen", []) + [f"pl/{module}/checks", marker.get("tb_dir") or f"pl/{module}/tb"]
        for seg in re.split(r"[|;&]+", cmd):
            for f in targets:
                if f not in seg:
                    continue
                # a write: a writing command anywhere in the segment, or cp whose target (last word, or -t) names it
                if re.search(r"(>|\b(tee|mv|rm|touch|truncate|rsync|dd|ln|install|chmod|patch|unzip|tar)\b|\bsed\s+-i|\bcp\b[^|;&]*\s(-t|--target-directory)\b)", seg) \
                        or re.search(rf"\bcp\b[^|;&]*\s\S*{re.escape(f)}\S*\s*$", seg):
                    return f"{f}: frozen, testbench or a check result; the RTL session does not write it"
    return None


def hook():
    try:
        ev = json.load(sys.stdin)
    except Exception:
        return 0
    root, marker = find_marker(ev.get("cwd") or os.getcwd())
    if not marker:
        return 0
    marker = dict(marker, cwd=ev.get("cwd") or marker.get("cwd") or os.getcwd())
    why = denied(marker.get("root") or root, marker, ev.get("tool_name", ""), ev.get("tool_input") or {})
    if why:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                                 "permissionDecisionReason": why}}))
    return 0


def install(project):
    p = Path(project).resolve() / ".claude" / "settings.local.json"
    p.parent.mkdir(exist_ok=True)
    s = json.loads(p.read_text()) if p.is_file() else {}
    pre = s.setdefault("hooks", {}).setdefault("PreToolUse", [])
    if not any(h.get("command") == HOOK_CMD for e in pre for h in e.get("hooks", [])):
        pre.append({"matcher": "Read|Edit|Write|MultiEdit|NotebookEdit|Grep|Glob|Bash", "hooks": [{"type": "command", "command": HOOK_CMD}]})
    p.write_text(json.dumps(s, indent=2) + "\n")
    print(f"guard hook in {p}: active in sessions started after now")
    return 0


def installed(root):
    for n in ("settings.local.json", "settings.json"):
        p = Path(root) / ".claude" / n
        if p.is_file() and HOOK_CMD in p.read_text().replace('\\"', '"'):
            return True
    return False


def start(project, module, activity):
    sys.path.insert(0, str(Path(__file__).parent))
    import common as C
    try:
        pr = C.Project(project, module)
    except C.Broken:
        if activity != "plm-1":
            raise
        # PLM 1 writes pl/config.yaml in its step 1: the marker is set before it, with nothing frozen yet
        pr = None
    if pr is None:
        root = Path(project).resolve()
        m = {"activity": activity, "module": module, "root": str(root), "also": None, "since": C.now(), "deny": [],
             "frozen": [], "tb_dir": f"pl/{module}/tb", "cwd": os.getcwd()}
        write_marker(root, None, m)
        print(f"activity {activity} of {module} marked (no pl/config.yaml yet); guard active")
        return 0
    frozen = []
    fz = pr.wp("freeze.yaml")
    if fz.is_file():
        frozen = [e["file"] for e in (C.load_yaml(fz) or {}).get("entries", [])]
    cwd = Path(os.getcwd()).resolve()
    outside = cwd != pr.root and pr.root not in cwd.parents
    m = {"activity": activity, "module": module, "root": str(pr.root), "also": str(cwd) if outside else None,
         "since": C.now(), "deny": pr.mcfg.get("deny", []),
         "frozen": frozen, "tb_dir": pr.mcfg.get("tb_dir", f"pl/{module}/tb"), "cwd": str(cwd)}
    write_marker(pr.root, cwd if outside else None, m)
    print(f"activity {activity} of {module} marked; guard active"
          + ("; probe it now, before any other read: a Read of pl/<m>/rtl/x.sv must be refused as kept from every RTL file; any other result: stop" if activity == "plm-3" else "")
          + ("" if installed(pr.root) else "; hook not in the project's settings: it runs only if the skill was invoked "
             "through the Skill tool (probe it, plm-3: a Read of pl/<m>/rtl/ must be denied)"))
    return 0


def write_marker(root, also, m):
    for base in [root] + ([also] if also else []):
        d = base / ".rtl-engineer"
        d.mkdir(exist_ok=True)
        (d / "activity.json").write_text(json.dumps(m, indent=1) + "\n")
        g = d / "guard"
        g.write_text(f'#!/bin/sh\nexec python3 "{Path(__file__).resolve()}" hook\n')
        g.chmod(0o755)
    gi = Path(root) / ".git" / "info" / "exclude"
    if gi.parent.is_dir() and ".rtl-engineer/" not in (gi.read_text() if gi.exists() else ""):
        with gi.open("a") as fh:
            fh.write("\n.rtl-engineer/\n")


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "hook":
        sys.exit(hook())
    if len(sys.argv) == 3 and sys.argv[1] == "install":
        sys.exit(install(sys.argv[2]))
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
