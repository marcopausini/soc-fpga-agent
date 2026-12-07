#!/usr/bin/env python3
"""compare: candidates for the SYR Compare step, from the statement tables.

Usage: compare.py <statements-dir> <out-dir> --tables <chapter>   (the chapter that holds the requirement tables)

Writes two files, deterministic, never edited by hand:
  values.md  for each table row of the chapter that cites body sections (a cell with "§"): the values of the row
             (numbers of two digits or more, decimals, hex) that occur in no statement of the cited sections,
             and where else in the body they occur. A candidate to read, not a finding.
  names.md   for each parameter-like name (CAPS_WITH_UNDERSCORE, CAPS-WITH-HYPHEN, PREFIX-*) the statements that hold it,
             by chapter. Hyphenated names bring some that are not parameters (DL-UL); the reader skips them.
The tool finds where to look. Whether two statements contradict each other is judged by the reader.
"""
import re
import sys
from pathlib import Path

ROW = re.compile(r"^\| ([A-Z]+-[\w.]+-\d+(?:\.\d+)?) \| (.*) \| [^|]* \| [^|]* \|$")
NUM = re.compile(r"(?<![\w.§#-])(0x[0-9A-Fa-f]+|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+\.\d+|\d{2,})(?![\w]|\.\d)")
NAME = re.compile(r"\b[A-Z0-9][A-Z0-9]+(?:_[A-Z0-9]+)+\b")
HYPHEN = re.compile(r"(?<![-\w])[A-Z0-9]{2,}(?:-[A-Z0-9]{2,})+(?:-\*)?(?![-\w*])")
NOT_NAME = re.compile(r"[A-Z]*\d+[A-Z]?")  # a part that is a number or an identifier tail: 32, S15, 8440A
SEC = re.compile(r"§\s?(\d+(?:\.\d+)*)")


def load(d):
    rows = []
    for f in sorted(Path(d).glob("*.md")):
        for line in f.read_text(encoding="utf-8").splitlines():
            m = ROW.match(line)
            if m:
                rows.append((m.group(1), re.sub(r"\\(.)", r"\1", m.group(2))))
    return rows


def names_of(text):
    """Underscore names, and hyphenated all-caps names whose every part holds letters (EPOCH-STATUS, 1PPS-OFFSET,
    SFU-BG-*); identifiers and part numbers (SFU-SIG-02, OI-S15, CRC-32) are left out."""
    found = set(NAME.findall(text))
    for m in HYPHEN.finditer(text):
        parts = m.group(0).removesuffix("-*").split("-")
        if not any(NOT_NAME.fullmatch(part) for part in parts):
            found.add(m.group(0))
    return found


def section(sid):
    return sid.split("-")[1]


def values(text):
    text = SEC.sub(" ", re.sub(r"\b[A-Z]{2,}-[A-Z0-9]+-\d+\w?\b|\bOI-\w+\b|\bv\d+\.\d+\b|\d{4}-\d{2}-\d{2}", " ", text))
    return sorted({m.group(1).replace(",", "") for m in NUM.finditer(text)})


def main(argv):
    if len(argv) != 5 or argv[3] != "--tables":
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    rows, out, chap = load(argv[1]), Path(argv[2]), argv[4]
    body = [(i, t) for i, t in rows if section(i).split(".")[0] != chap]
    norm = {i: t.replace(",", "") for i, t in body}
    out.mkdir(parents=True, exist_ok=True)
    lines = ["# Compare: values of the requirement tables against the sections they cite", "",
             "Written by `compare.py`. Candidates to read, not findings.", "",
             "| Table row | Starts | Cited | Values not in the cited sections | Found elsewhere in the body |", "|---|---|---|---|---|"]
    n = k = 0
    for i, t in rows:
        if section(i).split(".")[0] != chap or " | " not in t:
            continue
        cells = t.split(" | ")
        cited = sorted({s for c in cells[1:] for s in SEC.findall(c) if s.split(".")[0] != chap},
                       key=lambda s: [int(x) for x in s.split(".")])
        if not cited:
            continue
        n += 1
        scope = [j for j, _ in body if any(section(j) == s or section(j).startswith(s + ".") for s in cited)]
        missing, where = [], []
        for v in values(t):
            pat = re.compile(r"(?<![\w.])" + re.escape(v) + r"(?![\w]|\.\d)")
            if not any(pat.search(norm[j]) for j in scope):
                missing.append(v)
                hits = [j for j, _ in body if pat.search(norm[j])]
                where.append(f"{v}: {', '.join(hits[:4]) or 'nowhere'}{' …' if len(hits) > 4 else ''}")
        if missing:
            k += 1
            lines.append(f"| {i} | {cells[0][:40]} | {', '.join('§' + s for s in cited)} | {', '.join(missing)} | {'; '.join(where)} |")
    (out / "values.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    names = {}
    for i, t in rows:
        for nm in names_of(t):
            names.setdefault(nm, []).append(i)
    lines = ["# Compare: parameter names and the statements that hold them", "", "Written by `compare.py`.", "",
             "| Name | Statements | Chapters |", "|---|---|---|"]
    for nm in sorted(names):
        ch = sorted({section(i).split(".")[0] for i in names[nm]}, key=lambda c: int(c) if c.isdigit() else 0)
        lines.append(f"| {nm} | {', '.join(names[nm])} | {', '.join(ch)} |")
    (out / "names.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{n} table rows with cited sections, {k} with values not found there; {len(names)} names")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
