#!/usr/bin/env python3
"""Raise an issue on the project's issues list (PLM §3: every open question, with its kind and owner).

Usage: python3 issue.py <project> <module> --id ISS-n --kind <kind> [--owner <owner>] --raised-by "<run, activity>" --text "<question>"
The issues file and the owners come from pl/config.yaml `issues`: `owners_from` names a YAML file with
`issues.owners`, either a map kind -> owner or, as the SYR configuration holds it, role -> holder; with the second
form `issues.kinds` of pl/config.yaml maps each kind to its default owner role (SYR process §1.1). The default
owner is the kind's; another owner (a role, or its holder) only where that one cannot answer. The number must be free and, when the
configuration names a `range` (e.g. 1040-1049), within it. Appends one row in the column order of the file.
Exit 0 written, 2 refused, 1 error.
"""
import argparse
import re
import sys

import common as C


def owners(pr):
    src = pr.cfg["issues"].get("owners_from")
    if not src:
        return {}
    data = C.load_yaml(pr.root / src) or {}
    return ((data.get("issues") or {}).get("owners")) or {}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    ap.add_argument("module")
    ap.add_argument("--id", required=True)
    ap.add_argument("--kind", required=True)
    ap.add_argument("--owner")
    ap.add_argument("--raised-by", required=True, dest="raised_by")
    ap.add_argument("--text", required=True)
    ap.add_argument("--range", dest="rng")
    ap.add_argument("--config")
    a = ap.parse_args()

    def go():
        pr = C.Project(a.project, a.module, a.config)
        path = pr.root / pr.cfg["issues"]["file"]
        txt = path.read_text()
        if not re.fullmatch(r"ISS-\d+", a.id):
            print(f"refused: {a.id} is not ISS-<n>", file=sys.stderr)
            return C.FAIL
        if re.search(rf"^\|\s*{re.escape(a.id)}\s*\|", txt, re.M):
            print(f"refused: {a.id} already on the list", file=sys.stderr)
            return C.FAIL
        rng = a.rng or pr.cfg["issues"].get("range")
        if rng:
            lo, hi = (int(x) for x in rng.split("-"))
            if not lo <= int(a.id[4:]) <= hi:
                print(f"refused: {a.id} outside the run's range {rng}", file=sys.stderr)
                return C.FAIL
        own = owners(pr)
        kinds = pr.cfg["issues"].get("kinds") or {}
        if kinds or (own and a.kind not in own and a.owner):
            # owners_from maps role -> holder: the kind's default owner from issues.kinds, any role or holder by --owner
            roles = set(own) | {str(v) for v in own.values()}
            if kinds and a.kind not in kinds:
                print(f"refused: kind {a.kind} not among issues.kinds {sorted(kinds)}", file=sys.stderr)
                return C.FAIL
            owner = a.owner or kinds.get(a.kind)
            if not owner:
                print("refused: no owner (give --owner)", file=sys.stderr)
                return C.FAIL
            if own and owner not in roles:
                print(f"refused: owner {owner} is neither a role nor a holder of issues.owners", file=sys.stderr)
                return C.FAIL
        else:
            if own and a.kind not in own:
                print(f"refused: kind {a.kind} not among {sorted(own)} (a role -> holder map needs issues.kinds or --owner)", file=sys.stderr)
                return C.FAIL
            owner = a.owner or own.get(a.kind)
            if not owner:
                print("refused: no owner (give --owner)", file=sys.stderr)
                return C.FAIL
            if own and owner not in set(own.values()):
                print(f"refused: owner {owner} is not a role of issues.owners", file=sys.stderr)
                return C.FAIL
        header = next((l for l in txt.splitlines() if l.startswith("| ID") or l.startswith("|ID")), None)
        cols = [c.strip().lower() for c in header.strip("|").split("|")] if header else []
        vals = {"id": a.id, "question": a.text.replace("|", "/"), "raised": a.raised_by, "kind": a.kind,
                "owner": owner, "status": "open", "answer": ""}
        if cols and not any("kind" in c for c in cols):
            vals["question"] = f"[kind: {a.kind}] " + vals["question"]
        row = []
        for c in cols or ["id", "question", "raised", "kind", "owner", "status", "answer"]:
            key = next((k for k in vals if c.startswith(k) or k in c), None)
            row.append(vals.get(key, "") if key else "")
        line = "| " + " | ".join(row) + " |"
        path.write_text(txt.rstrip("\n") + "\n" + line + "\n")
        print(f"raised {a.id} ({a.kind}, owner {owner}) in {pr.cfg['issues']['file']}")
        return 0
    C.main_guard(go)


if __name__ == "__main__":
    main()
