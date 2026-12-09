"""The clean fixture workspace: a few statements, one figure, context rows, requirements, issues in each status, readings.

build(dir) writes it as a git repository and returns its path. The records are written with the store directly (this is
fixture construction, not the tool's write path); the tool's write path is exercised by the tests.
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[3] / "tools" / "syr"
sys.path.insert(0, str(TOOLS))
import listing  # noqa: E402
import store  # noqa: E402

HERE = Path(__file__).resolve().parent
W = {"role": "writer", "instance": "w1", "model": "opus"}
W2 = {"role": "context-reader", "instance": "c2", "model": "sonnet"}
FR = {"role": "figure-reader", "instance": "f2", "model": "sonnet"}
SR = {"role": "source-reader", "instance": "r1", "model": "sonnet"}
QR = {"role": "requirement-reader", "instance": "q1", "model": "sonnet"}
TR = {"role": "third-reader", "instance": "t1", "model": "fable"}
DEFER = "left open or deferred"

CONFIRM_WORDS = "I confirm all rows shown at fx-v1."
ANSWERS = ("I-0002: defer until the hardware review.\n"
           "I-0004: defer until the hardware review.\n"
           "I-0003: defer until the next issue of the source.\n"
           "I-0005: the reference is 10 MHz.\n")


def git(ws, *a):
    return subprocess.run(["git", *a], cwd=ws, check=True, capture_output=True, text=True).stdout.strip()


def span(text, words):
    i = text.index(words)
    return [i, i + len(words)]


def answer(words_all, issue_line, deferral, inp="answers-1.txt"):
    s = span(words_all, issue_line)
    return {"words": issue_line, "input": inp, "span": s, "who": "project authority", "when": "2026-12-09",
            "where": "chat", "deferral": deferral}


def records():
    """The records after A1 to A13 (everything but approvals and readings)."""
    a = ANSWERS
    R = {}
    R["start"] = [
        {"field": "methodology", "revision": "9e3275f", "repo": "../soc-fpga-engineering", "path": "system-requirements-analysis/process.md"},
        {"field": "system_of_interest", "words": "the UNIT", "who": "project authority", "when": "2026-12-01", "where": "chat"},
        {"field": "name_of_system", "words": "UNIT", "who": "project authority", "when": "2026-12-01", "where": "chat"},
    ]
    R["context"] = [
        {"name": "REF input", "part": "interface", "port": "REF connector", "far_end": "clock source",
         "entries": [{"what": "10 MHz reference", "direction": "in"}], "basis": ["FX-1-2.1", "FX-1-2.2"], "status": "confirmed", "by": W},
        {"name": "clock source", "part": "outside", "basis": ["FX-1-2.2"], "status": "confirmed", "by": W},
        {"name": "RF output", "part": "interface", "port": "RF port", "far_end": "antenna",
         "entries": [{"what": "output power", "direction": "out"}], "basis": ["start:system_of_interest", "FX-1-4"],
         "status": "confirmed", "by": W},
        {"name": "antenna", "part": "outside", "basis": ["start:system_of_interest"], "status": "confirmed", "by": W},
    ]
    R["conditions"] = [{"dimension": "mode", "alternatives": ["A", "B"], "wordings": {}, "defined_by": ["FX-1.1-2.1"],
                        "set_by": "configuration", "status": "confirmed", "by": W}]
    R["topics"] = [{"topic": 1, "name": "Power", "tailored": "applies", "found": ["FX-1-4"], "by": W}]
    R["names"] = [{"name": "UNIT", "by": W}, {"name": "Output power", "by": W}]
    R["items"] = [{"figure": "FX-1-F1", "fact": "a line joins clock source and UNIT", "labels": ["clock source", "UNIT"],
                   "relation": "connection", "direction": "in", "basis": "line from x=20 to x=90", "sure": "yes",
                   "readings": "same in both", "against_body": {"same": ["FX-1-2.2"]}, "type": "context", "by": W}]
    P = []

    def part(sid, words, type_, kind=None, ground=None, names=(), reason="r"):
        P.append({"statement": sid, "words": [words], "type": type_, "kind": kind, "ground": ground, "names": list(names),
                  "reason": reason, "by": W})
    part("FX-1-1", "1. System", "information", reason="heading")
    part("FX-1-2.1", "The UNIT shall accept a 10 MHz reference at the REF input.", "requirement", ground="external need",
         names=["REF input"])
    part("FX-1-2.2", "The REF input is driven by the clock source.", "context", kind="interface condition", names=["REF input"])
    part("FX-1-3", "Parameter | Value", "information")
    part("FX-1-4", "Output power | 5 dBm", "requirement", ground="external need", names=["RF output"])
    part("FX-1-5", "The UNIT uses an FPGA to process data.", "open")
    part("FX-1-F1", "UNIT ; clock source", "information")
    part("FX-1-6", "Figure 1 shows the clock.", "information")
    part("FX-1.1-1", "1.1 Modes", "information")
    part("FX-1.1-2.1", "the UNIT outputs at 5 dBm", "requirement", ground="external need", names=["RF output"])
    part("FX-1.1-2.1", "In mode A", "context")
    part("FX-1.1-2.2", "The power is expected to be low.", "open")
    R["parts"] = P
    R["requirements"] = [
        {"id": "R-0a01", "text": "The UNIT shall accept a 10 MHz reference at the REF input.", "method": "test", "answers": [],
         "citations": [{"statement": "FX-1-2.1", "words": ["The UNIT shall accept a 10 MHz reference at the REF input."], "role": "from"}],
         "withdrawn": None, "by": W},
        {"id": "R-0a02", "text": "The output power of the UNIT shall be 5 dBm.", "method": "test", "answers": [],
         "citations": [{"statement": "FX-1-4", "words": ["Output power | 5 dBm"], "role": "from"}], "withdrawn": None, "by": W},
        {"id": "R-0a03", "text": "Where mode is A, the UNIT shall output at 5 dBm.", "method": "test", "answers": [],
         "citations": [{"statement": "FX-1.1-2.1", "words": ["the UNIT outputs at 5 dBm"], "role": "from"},
                       {"statement": "FX-1.1-2.1", "words": ["In mode A"], "role": "with"}], "withdrawn": None, "by": W},
        {"id": "R-0a04", "text": "Where mode is B, the UNIT shall output at ⟨value: I-0003⟩.", "method": "test", "answers": [],
         "citations": [{"statement": "FX-1.1-2.1", "words": ["the UNIT outputs at 5 dBm"], "role": "with"}], "withdrawn": None, "by": W},
        {"id": "R-0a05", "text": "In mode A the UNIT shall output 5 dBm.", "method": "test", "answers": [],
         "citations": [{"statement": "FX-1.1-2.1", "words": ["the UNIT outputs at 5 dBm"], "role": "from"}],
         "withdrawn": {"reason": "merged into", "successors": ["R-0a03"]}, "by": W},
    ]
    R["issues"] = [
        {"id": "I-0001", "question": "Is the FPGA given or chosen?", "family": "given or chosen", "who_can_answer": "HW lead",
         "items": [{"ref": "FX-1-5", "words": ["The UNIT uses an FPGA to process data."], "as": "question"}],
         "status": "open", "analysis": f"Agent's analysis. (a) given; (b) chosen; (c) {DEFER}. Recommendation: (c).",
         "answer": None, "closed_how": None, "proposes": None, "by": W},
        {"id": "I-0002", "question": "What power is 'expected to be low'?", "family": "hedge", "who_can_answer": "HW lead",
         "items": [{"ref": "FX-1.1-2.2", "words": ["The power is expected to be low."], "as": "question"}],
         "status": "answered", "analysis": f"(a) a value; (b) {DEFER}. Recommendation: (b).",
         "answer": answer(a, "I-0002: defer until the hardware review.", "the hardware review"), "closed_how": None, "proposes": None, "by": W},
        {"id": "I-0003", "question": "What is the output power in mode B?", "family": "coverage per condition: mode",
         "who_can_answer": "HW lead", "items": [{"ref": "R-0a04", "as": "question"}, {"ref": "condition:mode", "as": "rests"}],
         "status": "answered", "analysis": f"(a) accept the candidate with a value; (b) {DEFER}. Recommendation: (b).",
         "answer": answer(a, "I-0003: defer until the next issue of the source.", "the next issue of the source"),
         "closed_how": None, "proposes": {"requirement": "R-0a04", "basis": "gap"}, "by": W},
        {"id": "I-0004", "question": "Is 5 dBm at the port or at the antenna?", "family": "reach of output power",
         "who_can_answer": "HW lead", "items": [{"ref": "FX-1-4", "words": ["5 dBm"], "as": "question"}],
         "status": "answered", "analysis": f"(a) port; (b) antenna; (c) {DEFER}. Recommendation: (a).",
         "answer": answer(a, "I-0004: defer until the hardware review.", "the hardware review"), "closed_how": None, "proposes": None, "by": W},
        {"id": "I-0005", "question": "Which reference frequency?", "family": "reference", "who_can_answer": "HW lead",
         "items": [{"ref": "FX-1-2.1", "words": ["10 MHz"], "as": "question"}], "status": "closed",
         "analysis": f"(a) 10 MHz; (b) {DEFER}. Recommendation: (a).",
         "answer": answer(a, "I-0005: the reference is 10 MHz.", None), "closed_how": "applied", "proposes": None, "by": W},
    ]
    R["settlements"] = []
    R["findings"] = []
    R["approvals"] = []
    return R


def write_all(ws, R):
    for k in store.FILES:
        if k in R:
            store.write(ws, k, R[k])


def build(root, name="ws"):
    ws = Path(root) / name
    (ws / "sources").mkdir(parents=True)
    (ws / "syr" / "inputs").mkdir(parents=True)
    (ws / "syr" / "records" / "readings").mkdir(parents=True)
    shutil.copy(HERE / "doc.html", ws / "sources" / "doc.html")
    (ws / "syr" / ".gitignore").write_text("packets/\n")
    git(ws, "init", "-q")
    git(ws, "config", "user.email", "t@t")
    git(ws, "config", "user.name", "t")
    raw = (ws / "sources" / "doc.html").read_bytes()
    stmts = listing.list_source(raw, "SRC-FX", "FX")
    R = records()
    R["statements"] = stmts
    R["sources"] = [{"id": "SRC-FX", "file": "sources/doc.html", "sha256": store.sha256(raw), "analysed": True, "by": W}]
    (ws / "syr" / "inputs" / "confirm.txt").write_text(CONFIRM_WORDS + "\n")
    (ws / "syr" / "inputs" / "answers-1.txt").write_text(ANSWERS)
    # A3 drafted, tagged V1, confirmed
    parts, reqs, issues = R["parts"], R["requirements"], R["issues"]
    R["parts"], R["requirements"], R["issues"] = [], [], []
    write_all(ws, R)
    git(ws, "add", "-A")
    git(ws, "commit", "-q", "-m", "[A3] fixture: listed and drafted")
    git(ws, "tag", "-a", "fx-v1", "-m", "fx-v1")
    R["approvals"] = [{"kind": "confirmation", "revision": "fx-v1", "commit": git(ws, "rev-parse", "fx-v1^{commit}"),
                       "scope": "stated part, marks, condition list, topic list", "names": "all shown at the revision",
                       "except": [], "input": "confirm.txt", "span": span(CONFIRM_WORDS + "\n", CONFIRM_WORDS),
                       "words": CONFIRM_WORDS, "who": "project authority", "when": "2026-12-02", "where": "chat", "shown": "V1"}]
    R["parts"], R["requirements"], R["issues"] = parts, reqs, issues
    write_all(ws, R)
    git(ws, "add", "-A")
    git(ws, "commit", "-q", "-m", "[A6] fixture: classified, written, issues")
    rev = git(ws, "rev-parse", "HEAD")
    git(ws, "tag", "-a", "fx-read", "-m", "fx-read")
    reading(ws, "context-1", "context", rev, W2, [{"item": c["name"], "part": c["part"], "side": c.get("side"), "far_end": c.get("far_end"),
                                                   "entries": c.get("entries")} for c in R["context"]])
    reading(ws, "figure-1", "figure", rev, FR, [{"item": "FX-1-F1", "fact": "a line joins clock source and UNIT",
                                                 "labels": ["clock source", "UNIT"], "relation": "connection", "direction": "in", "sure": "yes"}])
    src = []
    for sid in dict.fromkeys(p["statement"] for p in R["parts"]):
        src.append({"item": sid, "required": [{"words": w, "entity": "x"} for p in R["parts"] if p["statement"] == sid
                                              and p["type"] == "requirement" for w in p["words"]], "undecided": []})
    reading(ws, "source-1", "source", rev, SR, src)
    reading(ws, "requirement-1", "requirement", rev, QR,
            [{"item": r["id"], "findings": [], "method": r["method"]} for r in R["requirements"] if not r["withdrawn"]])
    reading(ws, "third-1", "third", rev, TR, [{"item": "R-0a01", "findings": []}, {"item": "FX-1-2.1", "findings": []}],
            items=["R-0a01", "R-0a02", "R-0a03", "FX-1-2.1"])
    reading(ws, "a10-1", "a10", rev, W, [{"item": n} for n in a10_names(R)])
    git(ws, "add", "-A")
    git(ws, "commit", "-q", "-m", "[A7] fixture: readings")
    git(ws, "tag", "-a", "fx-offer", "-m", "fx-offer")
    return ws


def a10_names(R):
    """The A10 list: context rows, condition rows and the agent's names (process.md §6.4)."""
    return [c["name"] for c in R["context"]] + [c["dimension"] for c in R["conditions"]] + [n["name"] for n in R["names"]]


def reading(ws, rid, kind, rev, by, rows, items=None):
    header = {"reading": rid, "kind": kind, "scope": "all", "tag": "fx-read", "revision": rev, "packet_sha256": "0" * 64,
              "by": by, "items": items or [r["item"] for r in rows]}
    p = Path(ws) / "syr" / "records" / "readings" / f"{rid}.jsonl"
    p.write_text("".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in [header] + rows))
