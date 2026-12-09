"""Records of a SYR workspace: JSON Lines under syr/records/, in git (H7). Loading at any revision."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

REC = "syr/records"
FILES = ["start", "sources", "statements", "context", "conditions", "topics", "names", "items", "parts",
         "requirements", "issues", "settlements", "approvals", "findings"]


class Refused(Exception):
    pass


def git(ws, *args, check=True):
    p = subprocess.run(["git", *args], cwd=ws, capture_output=True, text=True)
    if check and p.returncode:
        raise Refused(f"git {' '.join(args)}: {p.stderr.strip()}")
    return p.stdout


def head(ws):
    return git(ws, "rev-parse", "HEAD", check=False).strip() or None


def resolve(ws, rev):
    out = git(ws, "rev-parse", "--verify", "-q", f"{rev}^{{commit}}", check=False).strip()
    if not out:
        raise Refused(f"no revision {rev}")
    return out


def _parse(text, where):
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        if line.strip():
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise Refused(f"{where}:{n}: not JSON ({e})")
    return out


def read_file(ws, rel, rev=None):
    if rev is None:
        p = Path(ws) / rel
        return p.read_text(encoding="utf-8") if p.is_file() else ""
    # a file absent at the revision is empty; any other failure to read it is refused, never read as empty records
    # (CA-1: a failed call is never a disposition, an unavailable check is not a pass)
    e = subprocess.run(["git", "cat-file", "-e", f"{rev}:{rel}"], cwd=ws, capture_output=True, text=True)
    if e.returncode:
        t = subprocess.run(["git", "cat-file", "-t", f"{rev}^{{commit}}"], cwd=ws, capture_output=True, text=True)
        if t.returncode or t.stdout.strip() != "commit":
            raise Refused(f"cannot read {rel} at {rev}: no such revision")
        return ""
    p = subprocess.run(["git", "show", f"{rev}:{rel}"], cwd=ws, capture_output=True, text=True)
    if p.returncode:
        raise Refused(f"cannot read {rel} at {rev}: {p.stderr.strip()}")
    return p.stdout


def list_readings(ws, rev=None):
    if rev is None:
        d = Path(ws) / REC / "readings"
        return sorted(f.name for f in d.glob("*.jsonl")) if d.is_dir() else []
    out = git(ws, "ls-tree", "--name-only", f"{rev}:{REC}/readings", check=False)
    return sorted(x for x in out.split() if x.endswith(".jsonl"))


def load(ws, rev=None):
    """All records at a revision (None: the working tree) as {file: [records]} plus indexes."""
    R = {f: _parse(read_file(ws, f"{REC}/{f}.jsonl", rev), f"{f}.jsonl") for f in FILES}
    R["readings"] = []
    for name in list_readings(ws, rev):
        rows = _parse(read_file(ws, f"{REC}/readings/{name}", rev), name)
        if rows:
            R["readings"].append({"file": name, "header": rows[0], "results": _flat(rows[0], rows[1:])})
    R["rev"] = rev
    index(R)
    return R


def index(R):
    R["S"] = {s["id"]: s for s in R["statements"]}
    R["REQ"] = {r["id"]: r for r in R["requirements"]}
    R["ISS"] = {i["id"]: i for i in R["issues"]}
    R["CTX"] = {c["name"]: c for c in R["context"]}
    R["COND"] = {c["dimension"]: c for c in R["conditions"]}
    R["PARTS"] = {}
    for p in R["parts"]:
        R["PARTS"].setdefault(p["statement"], []).append(p)
    return R


def dump(rows):
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)


def write(ws, name, rows):
    p = Path(ws) / REC / f"{name}.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dump(rows), encoding="utf-8")


def commit(ws, message, paths=(REC,)):
    git(ws, "add", "--", *paths)
    if git(ws, "status", "--porcelain", "--", *paths).strip():
        git(ws, "commit", "-q", "-m", message)
    return head(ws)


def sha256(b):
    return hashlib.sha256(b).hexdigest()


# ---- words and names

def words_of(x):
    w = x.get("words") if isinstance(x, dict) else x
    if w is None:
        return []
    return [w] if isinstance(w, str) else list(w)


def stmt_text(s):
    return s.get("text", "") if s else ""


def found(s, w):
    """A quoted word string is found verbatim in its statement (its Text, a cell, or a figure label)."""
    if not s or not w:
        return False
    return w in s.get("text", "") or any(w in c for c in s.get("cells") or []) or any(w in l for l in s.get("labels") or [])


def spans(s, ws_):
    """Character spans of the words in the statement's Text (first occurrence each)."""
    t = stmt_text(s)
    out = []
    for w in ws_:
        i = t.find(w)
        if i >= 0:
            out.append((i, i + len(w)))
    return out


def overlaps(s, a, b):
    """Two word lists of one statement share characters; an empty list stands for the whole statement."""
    if not a or not b:
        return True
    A, B = spans(s, a), spans(s, b)
    if not A or not B:
        return any(x in y or y in x for x in a for y in b)
    return any(x0 < y1 and y0 < x1 for x0, x1 in A for y0, y1 in B)


def name_re(name):
    """Whole word or token, never a substring: 'CI' does not match 'PCIe', 'RF' does not match 'RFX-8440A'."""
    return re.compile(r"(?<![\w])(?<![\w]-)" + re.escape(name) + r"(?![\w])(?!-[\w])")


def holds_name(text, name):
    return bool(name and name_re(name).search(text or ""))


MARKER = re.compile(r"⟨[^⟩]*?:\s*(I-[0-9a-f]{4})\s*⟩")


def _flat(header, results):
    """A figure reading is one fact per line; a line that lists a figure's facts under `fact` (as written in the L3 run,
    reading figure-1) is read as one line per listed fact. The file is never rewritten."""
    if header.get("kind") != "figure":
        return results
    out = []
    for x in results:
        if isinstance(x.get("fact"), list) and all(isinstance(f, dict) for f in x["fact"]):
            out.extend({**f, "item": x.get("item")} for f in x["fact"])
        else:
            out.append(x)
    return out
