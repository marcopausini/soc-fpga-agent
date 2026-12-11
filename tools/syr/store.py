"""Records of a SYR workspace: JSON Lines under syr/records/, in git (H7). Loading at any revision."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

REC = "syr/records"
FILES = ["start", "sources", "statements", "context", "conditions", "topics", "names", "items", "parts",
         "requirements", "issues", "settlements", "approvals", "findings", "departures"]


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


def natural(name):
    """requirement-9 before requirement-10 (pair run gap: the latest reading chosen by ordering ids as strings)."""
    return [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", name)]


def list_readings(ws, rev=None):
    if rev is None:
        d = Path(ws) / REC / "readings"
        return sorted((f.name for f in d.glob("*.jsonl")), key=natural) if d.is_dir() else []
    out = git(ws, "ls-tree", "--name-only", f"{rev}:{REC}/readings", check=False)
    return sorted((x for x in out.split() if x.endswith(".jsonl")), key=natural)


def load(ws, rev=None):
    """All records at a revision (None: the working tree) as {file: [records]} plus indexes."""
    R = {f: _parse(read_file(ws, f"{REC}/{f}.jsonl", rev), f"{f}.jsonl") for f in FILES}
    R["readings"] = []
    for name in list_readings(ws, rev):
        rows = _parse(read_file(ws, f"{REC}/readings/{name}", rev), name)
        if rows:
            R["readings"].append({"file": name, "header": rows[0], "results": _flat(rows[0], rows[1:])})
    R["rev"] = rev
    R["legacy"] = normalise(R)
    index(R)
    return R


# ---- records of revision 3 read in the form of revision 4 (process.md@6860ab8)
#
# One normaliser, used by every load and by migrate_rev4: the shapes that changed without any reading (a field renamed, a
# term of the specification renamed, a value moved into a list). Records on disk keep their form until migrate_rev4 writes
# them; K21 lists each record still in the form of revision 3 (R["legacy"]), so the tool reads old revisions (currency,
# approvals, K23 at the revision read, check --history) and a migrated revision alike.

KIND_RENAMED = {"interface condition": "interface characteristic"}  # G1-03, process.md §5.3


def act_of_answer(a):
    """A revision-3 `answer` field as the act of revision 4 (G1-18): a deferral is an act of its own, not an answer."""
    act = {k: a.get(k) for k in ("words", "input", "span", "who", "when", "where")}
    if a.get("deferral"):
        act["act"] = "deferral"
        act["disposing"] = a["deferral"]
        # §8.3: the disposing process or event is one of the conditions for reconsideration; its words are the authority's
        act["conditions"] = [{"kind": "authority states", "words": a["deferral"]}]
    else:
        act["act"] = "answer"
    return act


def normalise(R):
    legacy = []
    for p in R.get("parts") or []:
        if p.get("kind") in KIND_RENAMED:
            legacy.append(("parts", p.get("statement"), f"kind {p['kind']!r}"))
            p["kind"] = KIND_RENAMED[p["kind"]]
    for it in R.get("items") or []:
        if it.get("kind") in KIND_RENAMED:
            legacy.append(("items", f"{it.get('figure')} {it.get('fact')}", f"kind {it['kind']!r}"))
            it["kind"] = KIND_RENAMED[it["kind"]]
    for c in (R.get("context") or []) + (R.get("conditions") or []):
        if c.get("status") == "dropped":
            legacy.append(("context" if "name" in c else "conditions", c.get("name") or c.get("dimension"), "status 'dropped'"))
            c["status"] = "withdrawn"
    for i in R.get("issues") or []:
        if "answer" in i:
            a = i.pop("answer")
            if a:
                legacy.append(("issues", i.get("id"), "field `answer`"))
                i.setdefault("acts", []).append(act_of_answer(a))
            elif "acts" not in i:
                i["acts"] = []
        if i.get("status") == "answered":
            legacy.append(("issues", i.get("id"), "status 'answered'"))
            i["status"] = "open"
        if isinstance(i.get("proposes"), dict):
            i["proposes"] = [i["proposes"]]
        elif i.get("proposes") is None and "proposes" in i:
            i["proposes"] = []
    for f in R.get("findings") or []:
        if "items_not_done" in f:
            legacy.append(("findings", f.get("id"), "field `items_not_done` (derived under revision 4)"))
    return legacy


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

class Placed(str):
    """Quoted words with their place in the statement's Text (`at`: [start, end]): a word of the Text at its place, never
    the same string found elsewhere in it (process.md §7.3, G1-42; the pair runs' gap "a part's words have no position")."""
    at = None


def words_of(x):
    w = x.get("words") if isinstance(x, dict) else x
    if w is None:
        return []
    ws_ = [w] if isinstance(w, str) else list(w)
    at = x.get("at") if isinstance(x, dict) else None
    if at:
        out = []
        for k, w1 in enumerate(ws_):
            p = Placed(w1)
            if k < len(at) and at[k]:
                p.at = tuple(at[k])
            out.append(p)
        return out
    return ws_


def stmt_text(s):
    return s.get("text", "") if s else ""


def found(s, w):
    """A quoted word string is found verbatim in its statement (its Text, a cell, or a figure label); words given with
    their place are found at that place of the Text."""
    if not s or not w:
        return False
    at = getattr(w, "at", None)
    if at:
        a, b = at
        return 0 <= a < b <= len(s.get("text", "")) and s["text"][a:b] == w
    return w in s.get("text", "") or any(w in c for c in s.get("cells") or []) or any(w in l for l in s.get("labels") or [])


def spans(s, ws_):
    """Character spans of the words in the statement's Text: at their place where given, else the first occurrence."""
    t = stmt_text(s)
    out = []
    for w in ws_:
        at = getattr(w, "at", None)
        if at and t[at[0]:at[1]] == w:
            out.append(tuple(at))
            continue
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
