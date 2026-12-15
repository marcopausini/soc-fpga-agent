"""ADA.R104 and `archdef answers G1-proposals` (interface agreement with the `syr` agent P4, D-7, D-9 to D-13) against
a fake `syr` command that follows the agreement: the questions files in syr's form, the G1 file's line forms and hash
lines, "already applied" first (exit 0, an INFO line), a refusal with exit 1 and nothing written, the statuses written
to syr's graph files, a proposal answered `issue` kept `draft` with an issue in syr's issues list."""
import hashlib
import re
import sys

import pytest
import yaml

from archdef.cli import main
from archdef.common import load_yaml
from archdef.forms import schema_errors
from test_ade18_gate import configure, review
from test_ade5_6_7_12_levels import fresh, run_system  # noqa: F401  (fixture)

TH = "architecture/widget"

FAKE_SYR = r'''
import hashlib, pathlib, re, sys, yaml
a = sys.argv[1:]
assert a[:3] == ["answers", "proposals", "--file"], a
root = pathlib.Path(".")
out = pathlib.Path(sys.argv[0]).parent / "syr-calls.log"
with open(out, "a") as f:
    f.write(" ".join(a) + "\n")
g1 = root / a[3] if (root / a[3]).is_file() else pathlib.Path(OUT) / a[3]
data = g1.read_bytes(); sha = hashlib.sha256(data).hexdigest(); text = data.decode()
rv = root / "syr/review"
hashes = dict(re.findall(r"^(\S+) sha256:\s*(\S+)\s*$", text, re.M))
def qsha(s):
    return hashlib.sha256((rv / f"proposals-{s}.yaml").read_bytes()).hexdigest()
def rec(s):
    p = rv / f"proposals-{s}.applied.yaml"
    return yaml.safe_load(p.read_text()) if p.is_file() else {}
if hashes and all(rec(s).get("g1_sha256") == sha and rec(s).get("questions_sha256") == qsha(s) for s in hashes):
    print(f"INFO the G1 file {g1} (SHA-256 {sha}) is already applied: nothing written, nothing committed (SYRA.R233)")
    sys.exit(0)
errs, choice, every = [], {}, False
for ln in text.splitlines():
    s = ln.strip()
    if not s or s.startswith("#") or re.fullmatch(r"\S+ sha256:\s*\S+", s):
        continue
    if s == "all: recommendation":
        every = True; continue
    m = re.fullmatch(r"(\S+) Q(\d+)([a-z]+)", s)
    if not m:
        errs.append(f"`{s}` is none of the lines"); continue
    choice[(m.group(1), f"Q{int(m.group(2))}")] = m.group(3)
for s, h in hashes.items():
    if h.lower() != qsha(s)[:12]:
        errs.append(f"the hash line of section {s} differs")
qs = {s: yaml.safe_load((rv / f"proposals-{s}.yaml").read_text()) for s in hashes}
for s, d in qs.items():
    for q in d["questions"]:
        if (s, q["id"]) not in choice:
            if every:
                choice[(s, q["id"])] = "y" if q["id"] == "Q0" else q["recommendation"]
            else:
                errs.append(f"{s} {q['id']} is left unanswered")
if errs:
    print("G1 file refused, nothing written (SYRA.R231): " + "; ".join(errs), file=sys.stderr); sys.exit(1)
gp = root / "syr/out/graph/area-link.yaml"
g = yaml.safe_load(gp.read_text())
st = {p["id"]: p for p in g["proposals"]}
iss = root / "syr/issues.md"
for s, d in qs.items():
    q0 = choice[(s, "Q0")]
    for q in d["questions"]:
        if q["id"] == "Q0":
            continue
        pid, c = q["items"][0], choice[(s, q["id"])]
        if c == "b":
            st[pid]["status"] = "rejected"
        elif c == "c":
            n = max(int(x) for x in re.findall(r"ISS-(\d+)", iss.read_text())) + 1
            iss.write_text(iss.read_text() + f"| ISS-{n} | {q['doubt']} `request {q['requests'][0]}` | proposals-{s} {q['id']} | project authority | open | |\n")
        elif q0 == "y":
            st[pid]["status"] = "approved"
    (rv / f"proposals-{s}.applied.yaml").write_text(yaml.safe_dump({"g1_sha256": sha, "q0": q0, "questions_sha256": qsha(s)}))
gp.write_text(yaml.safe_dump(g, sort_keys=False))
print("applied")
'''


@pytest.fixture
def g1p(fresh, tmp_path):
    out = tmp_path / "out"
    assert run_system(fresh, out) == 0
    configure(fresh, tmp_path)
    fake = tmp_path / "syr_fake.py"
    fake.write_text(f"OUT = {str(out)!r}\n" + FAKE_SYR)
    p = fresh / "architecture/config.yaml"
    c = yaml.safe_load(p.read_text())
    c["syr"]["command"] = [sys.executable, str(fake)]
    p.write_text(yaml.safe_dump(c, sort_keys=False))
    req = {u: load_yaml(out / TH / f"requests/{u}.yaml")["requests"][0]["id"] for u in ("2", "3", "4")}
    form = load_yaml(fresh / TH / "inputs/requirements.yaml")
    row = next(r["id"] for a in form["areas"] for r in a["rows"])
    review(fresh, "2", [{"id": req["2"], "need": "n", "passages": ["P"], "answer": {"proposals": ["PRPAAB"]}}],
           proposals=("PRPAAB",))
    review(fresh, "3", [{"id": req["3"], "need": "n", "passages": ["P"], "answer": {"proposals": ["PRPAAC"]}}],
           proposals=("PRPAAC",))
    review(fresh, "4", [{"id": req["4"], "need": "n", "passages": ["P"],
                         "answer": {"covered_by": {"id": row, "sid": "4.1"}}}], proposals=())
    return {"out": out, "project": fresh, "req": req, "row": row, "tmp": tmp_path}


def g1_file(g, lines):
    sha = {u: hashlib.sha256((g["project"] / f"syr/review/proposals-{u}.yaml").read_bytes()).hexdigest()[:12]
           for u in ("2", "3", "4")}
    text = "# G1 proposals\n\n" + "".join(f"{u} sha256: {sha[u]}\n" for u in sha) + "\n".join(lines) + "\n"
    (g["out"] / TH / "answers").mkdir(parents=True, exist_ok=True)
    (g["out"] / TH / "answers/g1-proposals.md").write_text(text)


def run(g):
    return main(["answers", "G1-proposals", "--project", str(g["project"]), "--out", str(g["out"])])


def issue_of(g, rid):
    return next(i for i in load_yaml(g["out"] / "syr/graph/widget-system.yaml")["items"] if i.get("request") == rid)


def test_ada_r104_per_request_from_syrs_statuses(g1p, capsys):
    g = g1p
    sysg = g["out"] / "syr/graph/widget-system.yaml"
    d = load_yaml(sysg)
    d.setdefault("allocated", []).append({"id": "PRPAAA", "allocated-to": ["PLFABR"]})
    sysg.write_text(yaml.safe_dump(d, sort_keys=False))
    g1_file(g, ["2 Q1a", "2 Q0y", "3 Q1c", "3 Q0y", "4 Q0y"])
    assert run(g) == 0
    a2, a3, a4 = (issue_of(g, g["req"][u]) for u in ("2", "3", "4"))
    assert a2["answer"]["text"] == "Answered at G1: proposals PRPAAB approved."          # all approved: released
    assert a4["answer"]["text"] == f"Answered at G1: covered by the live stated row {g['row']}."
    assert "answer" not in a3 and a3["syr_issue"] and "(syr issue ISS-" in a3["text"]    # `issue`: left open
    led = load_yaml(g["out"] / TH / "ledgers/applied-g1-proposals.yaml")
    assert not schema_errors(led, "applied") and len(led["rows"]) == 3
    # already applied (D-9): exit 0, ADA.R104 again from the recorded statuses, the same result
    assert run(g) == 0
    assert "already applied" in capsys.readouterr().out
    assert issue_of(g, g["req"]["2"])["answer"]["text"] == a2["answer"]["text"]


@pytest.mark.parametrize("cover,released", [("PRPAAB", True), ("PRPAAC", False), ("PRPZZZ", False), ("ROW", False)])
def test_covered_by_an_approved_proposal_releases_the_request(g1p, cover, released):
    """ADA.R104: `covered_by` names a live stated row or an approved proposal; any other id leaves the request open.
    D-15 (2), (6): `{id, sid}`, `sid: null` for a proposal, read as a proposal (a stated row named so is not one)."""
    g = g1p
    cover = g["row"] if cover == "ROW" else cover
    review(g["project"], "4", [{"id": g["req"]["4"], "need": "n", "passages": ["P"],
                                "answer": {"covered_by": {"id": cover, "sid": None}}}], proposals=())
    g1_file(g, ["2 Q1a", "2 Q0y", "3 Q1b", "3 Q0y", "4 Q0y"])           # PRPAAB approved, PRPAAC rejected
    assert run(g) == 0
    a4 = issue_of(g, g["req"]["4"])
    if released:
        assert a4["answer"]["text"] == f"Answered at G1: covered by the approved proposal {cover}."
    else:
        assert "answer" not in a4


def test_a_rejected_proposal_loses_its_allocation(g1p):
    g = g1p
    sysg = g["out"] / "syr/graph/widget-system.yaml"
    d = load_yaml(sysg)
    d.setdefault("allocated", []).append({"id": "PRPAAB", "allocated-to": ["PLFABR"]})
    sysg.write_text(yaml.safe_dump(d, sort_keys=False))
    g1_file(g, ["2 Q1b", "all: recommendation"])
    assert run(g) == 0
    assert not any(x["id"] == "PRPAAB" for x in load_yaml(sysg).get("allocated") or [])
    assert "answer" not in issue_of(g, g["req"]["2"])                                      # no proposal approved


def test_unanswered_questions_refused_before_syr(g1p, capsys):
    g1_file(g1p, ["2 Q1a"])
    assert run(g1p) == 1
    err = capsys.readouterr().err
    assert "left unanswered" in err and "2 Q0" in err and not (g1p["tmp"] / "syr-calls.log").exists()


def test_syrs_refusal_is_exit_1_and_nothing_applied(g1p, capsys):
    g = g1p
    g1_file(g, ["all: recommendation"])
    (g["project"] / "syr/review/proposals-2.yaml").write_text(
        (g["project"] / "syr/review/proposals-2.yaml").read_text() + "# changed after the page\n")  # hash differs
    before = (g["out"] / "syr/graph/widget-system.yaml").read_bytes()
    assert run(g) == 1
    assert "syr refused the G1 proposals file" in capsys.readouterr().err
    assert (g["out"] / "syr/graph/widget-system.yaml").read_bytes() == before
    assert not (g["out"] / TH / "ledgers/applied-g1-proposals.yaml").exists()


@pytest.mark.parametrize("lines,msg", [
    (["2 Q1 a"], "no agreed form"),
    (["9 Q1a"], "no unit of a request file"),
    (["2 Q0: approve them", "all: recommendation"], "Q0 takes only y or n"),
])
def test_archdef_refuses_its_own_part_before_syr(g1p, capsys, lines, msg):
    g1_file(g1p, lines)
    assert run(g1p) == 1
    assert msg in capsys.readouterr().err
    assert not (g1p["tmp"] / "syr-calls.log").exists()                                       # syr never called


def test_no_hash_line_refused_before_syr(g1p, capsys):
    (g1p["out"] / TH / "answers").mkdir(parents=True, exist_ok=True)
    (g1p["out"] / TH / "answers/g1-proposals.md").write_text("2 Q1a\n")
    assert run(g1p) == 1
    assert "sha256" in capsys.readouterr().err and not (g1p["tmp"] / "syr-calls.log").exists()


def test_the_lock_held_refuses_before_syr(g1p, capsys):
    import fcntl
    g1_file(g1p, ["all: recommendation"])
    lp = g1p["tmp"] / "calls/widget-levels.lock"
    lp.parent.mkdir(parents=True, exist_ok=True)
    with open(lp, "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert run(g1p) == 1
    assert "ADA.R120" in capsys.readouterr().err and not (g1p["tmp"] / "syr-calls.log").exists()
