"""Issues files (specification §2.4): rows located by the configured header names; the status of a number
(SYRA.R70, SYRA-05); the next free number (SYRA.R221); rows appended (SYRA.R221, SYRA.R186) and answers written
(SYRA.R46); the passages, sections and areas that rows of open issues name (SYRA.R216, SYRA.R186, for SYRA.R217).

Every file is read and written through the store. The file new issues go to is also read on the configured base
branch, as SYRA.R183 reads it (SYRA.R221): its numbers count for the next free number.

A row names a passage, a section or an area in the form `ref(kind, value)` writes: `` `passage <id>` ``,
`` `section <n>` ``, `` `area <id>` ``, in backticks, so that a question's own words are never read as such a name.

Provenance: `issues.py` at tag `wi-019-final`; reads and writes through the store, the base branch, the run's
issues file of iteration 0 (SYRA.R162), the names in backticks.
"""
import re

from syr.common import collapse

DEFAULT_COLS = {"id": "ID", "question": "Question or finding", "raised_by": "Raised by", "kind": "Kind",
                "owner": "Owner", "status": "Status", "answer": "Answer"}
ORDER = ("id", "question", "raised_by", "kind", "owner", "status", "answer")

# Kind of an issue and its default owner: `system-requirements-analysis/process.md` §1.1 (SYR-28).
KIND_OWNER = {
    "stub": "source authority",
    "finding": "source authority",
    "contradiction": "project authority",
    "boundary": "project authority",
    "placement": "project authority",
    "tool": "requirements engineer",
    "driver-gap": "software team",
    "tbd-device": "source authority",
    "tbd-value": "bench",
    "architecture": "project authority",
    "microarchitecture": "PL team",
    "verification": "verification team",
    "legacy": "project authority",
}
OWNERS = ("project authority", "source authority", "software team", "PL team", "verification team", "bench",
          "requirements engineer")


def owners_of(text):
    """The owners an Owner cell names: one owner, or several, each with its parts (`bench (a, c); software team
    (b)`), separated by `;`."""
    return [re.sub(r"\s*\([^)]*\)\s*$", "", part).strip() for part in (text or "").split(";") if part.strip()]
REF = re.compile(r"`(passage|section|area) ([^`\s]+)`")


def ref(kind, value):
    """The name of a passage, a section or an area in a row (SYRA.R216, SYRA.R186)."""
    assert kind in ("passage", "section", "area")
    return f"`{kind} {value}`"


def split_cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def cell(text):
    return collapse(text).replace("|", "\\|")


def table_line(cells):
    """A table row, each cell escaped; an empty cell written `| |`."""
    return "|" + "|".join(f" {cell(c)} " if cell(c) else " " for c in cells) + "|"


def is_rule(cells):
    return bool(cells) and any(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c)


class IssueFile:
    """One issues file: a Markdown table whose header holds the configured name of the identifier column."""

    def __init__(self, rel, text, conf, number_re):
        self.rel, self.conf, self.number_re = rel, conf, number_re
        self.cols = {**DEFAULT_COLS, **(conf.get("columns") or {})}
        self.lines = text.splitlines() if text else []
        self.rows, self.header, self.header_line, self.last_line = [], None, None, None
        self._parse()

    def _parse(self):
        header = None
        for i, line in enumerate(self.lines):
            if not line.lstrip().startswith("|"):
                header = None
                continue
            cells = split_cells(line)
            if header is None:
                header = cells
                if self.cols["id"] in cells and self.header is None:
                    self.header, self.header_line, self.last_line = cells, i, i
                continue
            if is_rule(cells):
                if header == self.header:
                    self.last_line = i
                continue
            if header != self.header:
                continue
            row = dict(zip(header, cells))
            num = row.get(self.cols["id"], "")
            if not self.number_re.fullmatch(num):
                continue
            self.last_line = i
            self.rows.append({"id": num, "line": i, "row": row, "text": " ".join(cells),
                              "status": row.get(self.cols["status"], "").strip().lower(),
                              "question": row.get(self.cols["question"], ""),
                              "answer": row.get(self.cols["answer"], ""),
                              "raised_by": row.get(self.cols["raised_by"], ""),
                              "owner": row.get(self.cols["owner"], ""),
                              "kind": row.get(self.cols["kind"], "")})

    def get(self, num):
        return next((r for r in self.rows if r["id"] == num), None)

    def cites(self, row, cite_res):
        """Section numbers that the citation column (configured `cite`, a pattern of its header) of a row names."""
        pat = self.conf.get("cite")
        if not pat:
            return []
        text = " ".join(v for h, v in row["row"].items() if re.search(pat, h, re.I))
        return cites(text, cite_res)


def cites(text, cite_res):
    """Section numbers named in a text by the `cite_patterns`, in order of appearance, without repeats."""
    found = []
    for rx in cite_res:
        for m in rx.finditer(text):
            found.append((m.start(), m.group(1)))
    out = []
    for _, s in sorted(found):
        if s not in out:
            out.append(s)
    return out


class IssueBook:
    """Every issues file of the configuration, read through the store; `extra` names further issues files of the
    project tree read as issues files (the run's `issues.md` of iteration 0, SYRA.R162), with the default columns."""

    def __init__(self, store, extra=()):
        self.store, self.cfg = store, store.cfg
        conf = self.cfg["issues"]
        self.number_re = re.compile(conf["number_pattern"].strip("^$"))
        self.confs = list(conf["files"]) + [{"path": p, "columns": {}} for p in extra]
        self.files = [self._read(c) for c in self.confs]
        self.new_index = [c["path"] for c in self.confs].index(conf["new"])
        b = store.read_base(conf["new"]) if store.cfg else None
        self.base = IssueFile(f"{self.cfg['git']['base']}:{conf['new']}", b.decode("utf-8") if b else "",
                              self.confs[self.new_index], self.number_re)
        self.created = []  # numbers new in this process, in order

    def _read(self, c):
        return IssueFile(c["path"], self.store.read_text(c["path"], default=""), c, self.number_re)

    @property
    def new_file(self):
        return self.files[self.new_index]

    def file(self, rel):
        return next(f for f in self.files if f.rel == rel)

    # ------------------------------------------------------------ status (SYRA.R70, SYRA-05)
    def known(self, num):
        """True when a number has a row in an issues file or in the file new issues go to on the base branch."""
        return bool(num) and (any(f.get(num) for f in self.files) or bool(self.base.get(num)))

    def status(self, num):
        """SYRA.R70: the row of the file new issues go to governs; else the first other file with a row; else the
        base branch's row."""
        r = self.new_file.get(num)
        if r:
            return r["status"]
        for f in self.files:
            r = f.get(num)
            if r:
                return r["status"]
        r = self.base.get(num)
        return r["status"] if r else None

    def is_open(self, num):
        """SYRA-05: open while its number has status `open` in the issues files, or new in the run."""
        if num in self.created:
            return True
        return self.status(num) == "open"

    def rows(self):
        """[(file, row)] of every issues file."""
        return [(f, r) for f in self.files for r in f.rows]

    def named(self):
        """{(kind, value): number} of the passages, sections and areas that rows of open issues name (SYRA.R216,
        SYRA.R186), for the holding of SYRA.R217; the first open number per name."""
        out = {}
        for f, r in self.rows():
            if not self.is_open(r["id"]):
                continue
            for m in REF.finditer(r["text"]):
                out.setdefault((m.group(1), m.group(2)), r["id"])
        return out

    # ------------------------------------------------------------ numbering (SYRA.R221)
    def value(self, num):
        m = self.number_re.fullmatch(str(num or ""))
        return int(m.group(1)) if m else None

    def format(self, n):
        """The number `n` written in the configured pattern, its group 1 replaced by `n`."""
        pat = self.cfg["issues"]["number_pattern"].strip("^$")
        out = re.sub(r"\((?!\?)[^)]*\)", str(n), pat, count=1)
        return re.sub(r"\\(.)", r"\1", out)

    def next_free(self):
        nums = [self.value(r["id"]) for _, r in self.rows()] + [self.value(r["id"]) for r in self.base.rows]
        nums += [self.value(x) for x in self.created]
        return max([n for n in nums if n is not None] or [0]) + 1

    def number_for(self, iss, question, raised_by, owner=None, kind=None):
        """SYRA.R221: an issue item's number. An item of an earlier issue (a number an issues file holds) keeps it;
        an item without a number, or with a number of no issues file, gets the next free number and its row is
        appended (raised by, default owner, `open`)."""
        if iss and self.known(iss):
            return iss
        return self.new_issue(question, raised_by, owner, kind)

    def new_issue(self, question, raised_by, owner=None, kind=None):
        num = self.format(self.next_free())
        self.append(num, question, raised_by, owner, kind=kind)
        return num

    # ------------------------------------------------------------ writes (the file new issues go to)
    def _write_new(self, lines):
        rel = self.cfg["issues"]["new"]
        self.store.write_text(rel, "\n".join(lines) + "\n")
        self.files[self.new_index] = self._read(self.confs[self.new_index])

    def default_owner(self, kind=None):
        """The owner of a new issue: the default owner of its kind (SYR-28), else the configured default."""
        return KIND_OWNER.get(kind or "") or self.cfg["issues"]["owner"]

    def append(self, num, question, raised_by, owner=None, status="open", answer="", to=None, kind=None):
        """Append a row to the file new issues go to, or to the issues file `to` of the project tree (the run's
        `issues.md` of iteration 0, SYRA.R186), created with the columns of §2.4 where it does not exist. The owner
        given, else the default owner of the kind (SYR-28); the kind is written where the file has a Kind column."""
        rel = to or self.cfg["issues"]["new"]
        f = self.file(rel) if to else self.new_file
        lines = list(f.lines)
        header = f.header or [DEFAULT_COLS[k] for k in ORDER]
        c = f.cols
        vals = {"id": num, "question": question, "raised_by": raised_by, "kind": kind or "",
                "owner": owner or self.default_owner(kind), "status": status, "answer": answer}
        by_head = {c[k]: v for k, v in vals.items()}
        line = table_line([by_head.get(h, "") for h in header])
        if f.header is None:
            lines += ([""] if lines else []) + ["| " + " | ".join(header) + " |", "|" + "---|" * len(header), line]
        else:
            lines.insert(f.last_line + 1, line)
        self.store.write_text(rel, "\n".join(lines) + "\n")
        i = [x.rel for x in self.files].index(rel)
        self.files[i] = self._read(self.confs[i])
        if num not in self.created:
            self.created.append(num)
        return num

    def close(self, num, answer, question=None):
        """SYRA.R46: status `closed` and the answer verbatim on the number's row of the file new issues go to; a
        number with a row only in another file (or on the base branch) gets a row there first, with its number,
        question, raiser (the other row's raiser, else the file that holds it, §2.4), kind and owner (SYR-28)."""
        f = self.new_file
        if not f.get(num):
            src = next(((g, r) for g, r in self.rows() if r["id"] == num), None) or \
                (lambda r: (self.base, r) if r else None)(self.base.get(num))
            other = src[1] if src else {}
            raised = other.get("raised_by") or (src[0].rel if src else "")  # §2.4: or the earlier file that raised it
            self.append(num, question or other.get("question") or "", raised, owner=other.get("owner") or None,
                        status="open", kind=other.get("kind") or None)
            self.created.remove(num)
            f = self.new_file
        r = f.get(num)
        row = dict(r["row"])
        row[f.cols["status"]] = "closed"
        row[f.cols["answer"]] = answer
        lines = list(f.lines)
        lines[r["line"]] = table_line([row.get(h, "") for h in f.header])
        self._write_new(lines)
