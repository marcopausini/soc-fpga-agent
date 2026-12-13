"""Issues files (specification §2.4): rows located by the configured header names, the status of a number
(SYRA.R70, decision SYRA-05), the next free number (SYRA.R25), rows appended and answers written (SYRA.R46)."""
import re

from syr.common import collapse

PASSAGE_REF = re.compile(r"\bpassage (\d+) of chapter ([0-9A-Z][0-9A-Z.]*)")
ROW_REF = re.compile(r"\brow `([^`]+)`")
DEFAULT_COLS = {"id": "ID", "question": "Question or finding", "raised_by": "Raised by", "owner": "Owner",
                "status": "Status", "answer": "Answer"}


def split_cells(line):
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]
    return [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s)]


def cell(text):
    return collapse(text).replace("|", "\\|")


def is_rule(cells):
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", c) for c in cells if c) and any(cells)


class IssueFile:
    """One issues file: a Markdown table whose header holds the configured name of the identifier column."""

    def __init__(self, path, conf, number_re):
        self.path, self.conf, self.number_re = path, conf, number_re
        self.cols = {**{k: v for k, v in DEFAULT_COLS.items() if k in ("id", "status")}, **conf.get("columns", {})}
        self.lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        self.rows, self.header, self.header_line, self.last_line = [], None, None, None
        self._parse()

    def _parse(self):
        header = None
        for i, line in enumerate(self.lines):
            if not line.lstrip().startswith("|"):
                if header is not None and self.header is not None and self.last_line is not None:
                    pass
                header = None
                continue
            cells = split_cells(line)
            if header is None:
                header = cells
                if self.cols["id"] in cells and self.header is None:
                    self.header, self.header_line, self.last_line = cells, i, i
                continue
            if is_rule(cells):
                if header is self.header or header == self.header:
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
                              "question": row.get(self.cols.get("question", ""), ""),
                              "answer": row.get(self.cols.get("answer", ""), "")})

    def get(self, num):
        return next((r for r in self.rows if r["id"] == num), None)

    def cites(self, row, cite_res):
        pat = self.conf.get("cite_column")
        if not pat:
            return []
        text = " ".join(v for h, v in row["row"].items() if re.search(pat, h, re.I))
        return cites(text, cite_res)


def cites(text, cite_res):
    """Section numbers named in text, in order of appearance, without repeats."""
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
    """All issues files of the configuration, read from the workspace."""

    def __init__(self, cfg, ws):
        self.cfg, self.ws = cfg, ws
        conf = cfg["issues"]
        self.number_re = re.compile(conf["number_pattern"].strip("^$"))
        self.files = [IssueFile(ws.read(f["path"]), f, self.number_re) for f in conf["files"]]
        self.new_index = [f["path"] for f in conf["files"]].index(conf["new"])
        self.created = set()  # numbers new in this run

    @property
    def new_file(self):
        return self.files[self.new_index]

    def known(self, num):
        return any(f.get(num) for f in self.files)

    def status(self, num):
        """SYRA.R70: the row of the file new issues go to governs; else the first other file with a row."""
        r = self.new_file.get(num)
        if r:
            return r["status"]
        for f in self.files:
            r = f.get(num)
            if r:
                return r["status"]
        return None

    def is_open(self, num):
        """SYRA-05: open while its number is `open` in the issues files, or new in the run (no row yet)."""
        if not num or num in self.created:
            return True
        s = self.status(num)
        return s is None or s == "open"

    def value(self, num):
        m = self.number_re.fullmatch(str(num or ""))
        return int(m.group(1)) if m and m.groups() else None

    def format(self, n):
        fmt = self.cfg["issues"].get("number_format")
        if fmt:
            return fmt.format(n=n)
        pat = self.cfg["issues"]["number_pattern"].strip("^$")
        out = re.sub(r"\((?!\?)[^)]*\)", str(n), pat, count=1)
        return re.sub(r"\\(.)", r"\1", out)

    def next_free(self):
        nums = [self.value(r["id"]) for f in self.files for r in f.rows]
        nums += [self.value(x) for x in self.created]
        return max([n for n in nums if n is not None] or [0]) + 1

    def open_refs(self):
        """(passages, rows) named by the rows of open issues (SYRA.R33): {(n, chapter): issue}, {row id: issue}."""
        ps, rs = {}, {}
        for f in self.files:
            for r in f.rows:
                if not self.is_open(r["id"]):
                    continue
                for m in PASSAGE_REF.finditer(r["text"]):
                    ps.setdefault((int(m.group(1)), m.group(2)), r["id"])
                for m in ROW_REF.finditer(r["text"]):
                    rs.setdefault(m.group(1), r["id"])
        return ps, rs

    def all_rows(self):
        return [(f, r) for f in self.files for r in f.rows]

    # writes (to the file new issues go to)
    def _new_cols(self):
        c = {**DEFAULT_COLS, **self.new_file.conf.get("columns", {})}
        return [c[k] for k in ("id", "question", "raised_by", "owner", "status", "answer")]

    def _rewrite(self, lines):
        path = self.ws.write(self.cfg["issues"]["new"], copy=True)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.files[self.new_index] = IssueFile(path, self.new_file.conf, self.number_re)

    def append(self, num, question, raised_by, owner=None, status="open", answer=""):
        """SYRA.R25: a row with the call or check that raised it, the default owner and status `open`."""
        f = self.new_file
        lines = list(f.lines)
        header = f.header or self._new_cols()
        vals = {"id": num, "question": question, "raised_by": raised_by, "owner": owner or self.cfg["issues"]["owner"],
                "status": status, "answer": answer}
        c = {**DEFAULT_COLS, **f.conf.get("columns", {})}
        by_head = {c[k]: v for k, v in vals.items()}
        line = "| " + " | ".join(cell(by_head.get(h, "")) for h in header) + " |"
        if f.header is None:
            lines += ["", "| " + " | ".join(header) + " |", "|" + "---|" * len(header), line]
        else:
            lines.insert(f.last_line + 1, line)
        self._rewrite(lines)
        self.created.add(num)

    def new_issue(self, question, raised_by):
        num = self.format(self.next_free())
        self.append(num, question, raised_by)
        return num

    def close(self, num, answer, question=None):
        """SYRA.R46: the answer verbatim, status `closed`, in the file new issues go to; a number with a row only
        in another file gets a row there first, with its number and question."""
        f = self.new_file
        if not f.get(num):
            src = next(((g, r) for g in self.files for r in g.rows if r["id"] == num), None)
            other = src[1] if src else None
            raised_col = {**DEFAULT_COLS, **src[0].conf.get("columns", {})}["raised_by"] if src else None
            self.append(num, question or (other or {}).get("question") or "", (other or {}).get("row", {}).get(raised_col, ""),
                        status="open")
            self.created.discard(num)
            f = self.new_file
        r = f.get(num)
        c = {**DEFAULT_COLS, **f.conf.get("columns", {})}
        row = dict(r["row"])
        row[c["status"]] = "closed"
        row[c["answer"]] = answer
        lines = list(f.lines)
        lines[r["line"]] = "| " + " | ".join(cell(row.get(h, "")) for h in f.header) + " |"
        self._rewrite(lines)
