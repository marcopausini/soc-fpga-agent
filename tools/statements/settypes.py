#!/usr/bin/env python3
"""settypes: write the Type and Reason of statements into a chapter table (SYR step 2).

Usage: settypes.py <chapter.md> <classes.tsv>

classes.tsv: one line per statement, <ID><TAB><type><TAB><reason>; the reason may be empty and holds no "|" and no escape
(a quote is written as it is, never as \\").
Only the Type and Reason cells of the IDs given change; ID and Text are never touched. Refuses, writing nothing,
when an ID is not in the table or a line is malformed. Prints the IDs of the table that still have no type.
"""
import re
import sys
from pathlib import Path


def main(argv):
    if len(argv) != 3:
        print(__doc__)
        return 2
    path, tsv = Path(argv[1]), Path(argv[2])
    classes = {}
    for n, line in enumerate(tsv.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) == 2:
            parts.append("")
        if len(parts) != 3 or "|" in parts[1] + parts[2] or not parts[1].strip():
            print(f"refused: {tsv}:{n}: expected ID<TAB>type<TAB>reason, without '|'")
            return 1
        if '\\"' in parts[2]:
            print(f"refused: {tsv}:{n}: escaped quote in the reason; write quotes as they are, nothing is escaped")
            return 1
        classes[parts[0].strip()] = (parts[1].strip(), parts[2].strip())
    out, seen, missing = [], set(), []
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = re.split(r"(?<!\\)\|", line)
        if len(cells) == 6 and re.match(r"[A-Z]+-[\w.]+-\d", cells[1].strip()):
            sid = cells[1].strip()
            if sid in classes:
                seen.add(sid)
                line = f"|{cells[1]}|{cells[2]}| {classes[sid][0]} | {classes[sid][1]} |"
            elif not cells[3].strip():
                missing.append(sid)
        out.append(line)
    unknown = sorted(set(classes) - seen)
    if unknown:
        print("refused: not in the table: " + ", ".join(unknown))
        return 1
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{path.name}: {len(seen)} written; {len(missing)} without type" + (": " + ", ".join(missing[:8]) + (" …" if len(missing) > 8 else "") if missing else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
