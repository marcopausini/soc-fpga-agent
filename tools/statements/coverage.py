#!/usr/bin/env python3
"""coverage: check a requirements file against the statements it comes from (SYR step 5).

Usage: coverage.py <statements-dir> <requirements.md> --sections <s1,s2,...>   (the sections of the slice, e.g. 6,6.1,6.2,6.3)

Reports, and exits 1 on any of the first three:
  - statements of the slice whose type holds "requirement" and that are cited neither in a From cell of the file
    nor in an Author row cell of any requirements file in the same folder (a row of the source's own requirement
    tables is accounted for by the requirements that name it as their author row);
  - statement IDs cited in a From cell that are not in the statement tables;
  - cited statements whose type does not hold "requirement", unless cited in [brackets];
  - counts: requirements, requirements without an author row ("—"), requirements held by an issue.
It counts citations. Whether a requirement says what its statements say is judged by the reader.
"""
import re
import sys
from pathlib import Path

ROW = re.compile(r"^\| ([A-Z]+-[\w.]+-\d+(?:\.\d+)?) \| .* \| ([^|]*) \| [^|]* \|$")
SID = re.compile(r"(\[?)([A-Z]+-\d[\d.]*-\d+(?:\.\d+)?)(\]?)")


def main(argv):
    if len(argv) != 5 or argv[3] != "--sections":
        print(__doc__)
        return 2
    sections = set(argv[4].split(","))
    types = {}
    for f in sorted(Path(argv[1]).glob("*.md")):
        for line in f.read_text(encoding="utf-8").splitlines():
            m = ROW.match(line)
            if m:
                types[m.group(1)] = m.group(2).strip()
    need = {s for s, t in types.items() if s.split("-")[1] in sections and "requirement" in t}
    cited, unknown, wrong, n, noauthor, held = set(), [], [], 0, 0, 0
    for line in Path(argv[2]).read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)]
        if len(cells) != 7 or not re.match(r"[A-Z]+-REQ-\d+$", cells[1]):
            continue
        n += 1
        noauthor += cells[4] == "—"
        held += "held:" in cells[5]
        for lb, sid, rb in SID.findall(cells[3]):
            cited.add(sid)
            if sid not in types:
                unknown.append(f"{cells[1]}: {sid}")
            elif "requirement" not in types[sid] and not (lb and rb):
                wrong.append(f"{cells[1]}: {sid} ({types[sid] or 'no type'})")
    authored = set()
    for f in sorted(Path(argv[2]).resolve().parent.glob("*.md")):
        for line in f.read_text(encoding="utf-8").splitlines():
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", line)]
            if len(cells) == 7 and re.match(r"[A-Z]+-REQ-\d+$", cells[1]):
                authored |= {sid for _, sid, _ in SID.findall(cells[4])}
    by_author = (need - cited) & authored
    uncovered = sorted(need - cited - authored)
    for label, items in (("not cited", uncovered), ("unknown statement", unknown), ("not a requirement statement", wrong)):
        for i in items:
            print(f"{label}: {i}")
    print(f"{n} requirements; {len(need) - len(uncovered)} of {len(need)} requirement statements cited"
          + (f" ({len(by_author)} as author row)" if by_author else "") + f"; {noauthor} without author row; {held} held")
    return 1 if uncovered or unknown or wrong else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
