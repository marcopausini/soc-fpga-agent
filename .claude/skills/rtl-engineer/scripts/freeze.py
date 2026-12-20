#!/usr/bin/env python3
"""Freeze list of a module (PLM §2, §5.3, §6; RTL §4.1 "Frozen inputs"): pl/<module>/freeze.yaml.

Usage: python3 freeze.py <project> <module> add <file>... --by "<who and when approved, or the activity>" [--note ...]
       python3 freeze.py <project> <module> check [--allow-empty]   every frozen file has its recorded hash; an
                                                         empty list fails unless --allow-empty (Prepare before PLM 3,
                                                         whose run makes the first freeze)
       python3 freeze.py <project> <module> list         the frozen files, one per line (read by guard.py)
A file is added again only by the activity that owns it (PLM 3 for a testbench addition); `add` replaces
its entry and keeps the earlier hash in the note. Paths relative to the project.
Exit 0 pass, 2 fail, 1 error.
"""
import argparse
import hashlib
import sys
from pathlib import Path

import yaml

import common as C


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load(pr):
    p = pr.wp("freeze.yaml")
    if p.is_file():
        return C.load_yaml(p)
    return {"format": "freeze/1", "module": pr.module, "entries": []}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("module")
    ap.add_argument("command", choices=["add", "check", "list"])
    ap.add_argument("files", nargs="*")
    ap.add_argument("--by")
    ap.add_argument("--note", default="")
    ap.add_argument("--allow-empty", action="store_true", dest="allow_empty")
    ap.add_argument("--config")
    a = ap.parse_args()

    def go():
        pr = C.Project(a.project, a.module, a.config)
        fl = load(pr)
        errs = C.validate(fl, "freeze")
        if errs:
            print("freeze.yaml: " + "; ".join(errs), file=sys.stderr)
            return C.BROKEN
        if a.command == "list":
            for e in fl["entries"]:
                print(e["file"])
            return 0
        if a.command == "add":
            if not a.by or not a.files:
                print("add needs files and --by", file=sys.stderr)
                return C.BROKEN
            for f in a.files:
                rel = str((pr.root / f).resolve().relative_to(pr.root))
                h = sha(pr.root / rel)
                old = next((e for e in fl["entries"] if e["file"] == rel), None)
                note = a.note + (f"; earlier hash {old['sha256'][:12]}" if old and old["sha256"] != h else "")
                fl["entries"] = [e for e in fl["entries"] if e["file"] != rel]
                fl["entries"].append({"file": rel, "sha256": h, "frozen_at": C.now(), "by": a.by, "note": note.strip("; ")})
                print(f"frozen {rel} {h[:12]}")
            pr.wp("freeze.yaml").write_text(yaml.safe_dump(fl, sort_keys=False))
            return 0
        fails = []
        for e in fl["entries"]:
            p = pr.root / e["file"]
            if not p.is_file():
                fails.append(f"{e['file']}: missing")
            elif sha(p) != e["sha256"]:
                fails.append(f"{e['file']}: hash {sha(p)[:12]}, frozen {e['sha256'][:12]}")
        if not fl["entries"] and not a.allow_empty:
            fails.append("freeze list empty")
        return C.write_result(pr, "frozen", "pass" if not fails else "fail", fails)
    C.main_guard(go)


if __name__ == "__main__":
    main()
