"""`syr answers functional-area-gate --build <k>` (specification §3.6: SYRA.R187, SYRA.R220, SYRA.R175, with SYRA.R179,
SYRA.R180, SYRA.R149, SYRA.R162), on runs of `syr areas` made with recorded made-up replies (no model call).

Test cases: TC-150, TC-151, TC-139 (`syr answers functional-area-gate` runs with the `areas` path missing)."""
import json

from conftest import make_project
from i4_support import FAG, NEW_AREAS, answer, areas, compare, fake, load, new_project, reply, snapshot
from syr.review import answers_state

GATE_ANSWERS = """# answers of the functional-area gate, build 1
Q1a
Q6a Q7a Q8a
Q9: Keep 2.2 in ports until the port chapter is read.
Q2c
Q5b
time: 12
Q0n
"""


def gate_run(project, out):
    """The run of TC-149: four doubts (Q1 to Q4), the issue ISS-13 of SYRA.R186 on area spare (Q5), four questions of
    the call (Q6 rename, Q7 merge, Q8 split, Q9 map)."""
    new_project(project)
    assert areas(project, out, 1, [reply("reply-gate.yaml")], [reply("corrective-basis-left.yaml")]) == 0


def answers_dir(project, k=1):
    return project.calls / "answers" / FAG / str(k)


def rows_of(text):
    return [[c.strip() for c in x.strip().strip("|").split("|")] for x in text.splitlines() if x.startswith("| ISS-")]


def test_tc_150_effects_on_the_copy(project, tmp_path):
    """TC-150: one file with a map to `none` with a note, a rename, a merge, a split with its sections, a ruling, an
    `issue`, an answer to a question of SYRA.R186, questions left unanswered and `Q0n`: applied to the copy by script,
    no call logged; the run's proposal unchanged; the `issue` row and a row per unanswered question numbered, raised
    by the gate's question, with the default owner and `open`, naming `section <n>` and `area <id>`; the ruling and the
    answer to the issue in the answers run folder only, the project's issues and rulings files unchanged; `areas.*` on
    the copy, reading the run's `issues.md`; with `Q0n` nothing more written. Then the same file again, a file naming
    `Q99` and one with two answers to `Q1`: refused, no file changed."""
    out = tmp_path / "out"
    gate_run(project, out)
    prop_before = (compare(out) / "proposal.yaml").read_bytes()
    assert answer(project, out, 1, GATE_ANSWERS) == 0
    d = answers_dir(project)
    assert not (d / "calls").exists()  # no call
    assert (compare(out) / "proposal.yaml").read_bytes() == prop_before
    cp = load(d / "proposal.yaml")
    assert [(a["id"], a["name"], a["basis"]) for a in cp["areas"]] == [
        ("link", "Host interface", ["IFHOST", "EXTHST", "DEVCTL"]),  # renamed (Q6a); ports merged into it (Q7a)
        ("supply", "Supply", ["DEVPWR"]),
        ("monitor", "Supply monitor", ["DEVPWR"]),  # split from supply (Q8a)
        ("spare", "Spare", [])]
    assert cp["areas"][2]["subject"] == "The supply and its monitor."
    s = cp["sections"]
    assert s["0"] == {"area": "none", "note": "front matter"}  # Q1a
    assert s["2.2"] == {"area": "link"} and s["4.1"] == {"area": "monitor"} and s["1.2"] == {"area": "link"}
    rows = rows_of((compare(out) / "issues.md").read_text(encoding="utf-8"))
    assert [r[0] for r in rows] == ["ISS-13", "ISS-14", "ISS-15", "ISS-16"]
    assert rows[1][1].endswith("`section 1.2` `area link`") and rows[1][2:5] == [f"{FAG} build 1 Q2", "project authority", "open"]
    assert rows[2][1].endswith("`section 3.1` `area supply`") and rows[2][2] == f"{FAG} build 1 Q3"
    assert rows[3][1].endswith("`area supply`") and rows[3][2] == f"{FAG} build 1 Q4"
    rec = json.loads((d / "run.json").read_text(encoding="utf-8"))["applied"][0]
    assert rec["q0"] == "n" and rec["time"] == 12 and rec["unanswered"] == ["Q3", "Q4"]
    assert rec["rows"] == {"Q2": "ISS-14", "Q3": "ISS-15", "Q4": "ISS-16"}
    assert [(r["question"], r["sections"], r["areas"], r["answer"]) for r in rec["rulings"]] == [
        ("Q9", ["2.2"], ["ports", "link"], "Keep 2.2 in ports until the port chapter is read.")]
    assert rec["issue_answers"] == [{"issue": "ISS-13", "question": "Q5",
                                     "answer": "Accept the proposal as it stands; ISS-13 is answered"}]
    assert "written" not in rec and not (out / NEW_AREAS).exists() and not (project.root / NEW_AREAS).exists()
    assert not (out / "syr/issues.md").exists() and not (out / "syr/rulings.yaml").exists()
    summary = (d / "summary.md").read_text(encoding="utf-8")
    assert "HELD areas.basis: area 'spare': empty basis (ISS-13)" in summary  # areas.* on the copy, the run's issues read
    # refused files: nothing changed
    before = snapshot(out), snapshot(project.root), (d / "run.json").read_bytes()
    assert project.syr("answers", FAG, "--build", 1, out=out) == 1  # the same file again (SYRA.R149)
    for bad in ("Q99a\nQ0n\n", "Q1a\nQ1b\nQ0n\n"):
        assert answer(project, out, 1, bad) == 1
        after = snapshot(out)
        after.pop(f"syr/answers/{FAG}.md")
        b = dict(before[0])
        b.pop(f"syr/answers/{FAG}.md")
        assert after == b and snapshot(project.root) == before[1]
    assert json.loads((d / "run.json").read_text())["applied"] == json.loads(before[2])["applied"]
    assert answers_state(project.calls) == (set(), {})  # the items gates' state reads no answers of iteration 0


def good_with_stub():
    r = reply("reply-good.yaml")
    r["sections"]["1.2"] = {"area": "link"}  # the stub given an area: doubt Q1
    return r


def test_tc_151_approval(project, tmp_path, capsys):
    """TC-151 (SYRA.R220, SYRA.R175): the gate of a build answered `Q0n` with a ruling: nothing written but the run
    folder, the ruling kept there; then `Q0y` with no file at the `areas` path and checks passing: the file equal to the
    checked copy, the run's issue rows appended to the file new issues go to, its rulings and the ruling of the `n` run
    to `rulings.yaml`, the three in `run.json`. Then the gate of another build answered `Q0y`, the file now there; then
    `Q0y` on a copy with an unheld failure and no file: exit 1 and nothing written, twice."""
    new_project(project)
    out = tmp_path / "out"
    assert areas(project, out, 1, [good_with_stub()]) == 0
    qs = load(compare(out) / "questions.yaml")["questions"]
    assert [q["category"] for q in qs] == ["stub", "call", "call", "approval"]
    before = snapshot(out)
    assert answer(project, out, 1, "Q1b Q3b\nQ2: Keep 1.1 in link for now.\nQ0n\n") == 0
    after = snapshot(out)
    after.pop(f"syr/answers/{FAG}.md")
    assert after == before  # nothing written but the run folder
    rec = json.loads((answers_dir(project) / "run.json").read_text())["applied"][0]
    assert rec["rulings"][0]["answer"] == "Keep 1.1 in link for now."

    assert answer(project, out, 1, "Q1c Q3b\nQ2: Map 1.1 later.\ntime: 5\nQ0y\n") == 0
    d = answers_dir(project)
    assert (out / NEW_AREAS).read_bytes() == (d / "proposal.yaml").read_bytes()
    assert not (project.root / NEW_AREAS).exists()
    issues = (out / "syr/issues.md").read_text(encoding="utf-8")
    assert "| ISS-12 |" in issues  # the project's file copied first (SYRA.R218)
    row = rows_of(issues)[-1]
    assert row[0] == "ISS-13" and row[1].endswith("`section 1.2` `area link`") and row[4] == "open"
    rul = load(out / "syr/rulings.yaml")["rulings"]
    assert [(r["id"], r["gate"], r["question"], r["sections"], r["areas"], r["answer"]) for r in rul] == [
        ("R1", FAG, "Q2", ["1.1"], ["link"], "Keep 1.1 in link for now."),
        ("R2", FAG, "Q2", ["1.1"], ["link"], "Map 1.1 later.")]
    rec = json.loads((d / "run.json").read_text())["applied"][1]
    assert rec["q0"] == "y" and rec["written"] == {"areas": NEW_AREAS, "issues": ["ISS-13"], "rulings": ["R1", "R2"]}

    # another build answered Q0y while the file exists: exit 1, nothing written
    assert areas(project, out, 2, [reply("reply-good.yaml")]) == 0
    snap = snapshot(out)
    assert answer(project, out, 2, "Q1b Q2b Q0y\n") == 1
    now = snapshot(out)
    assert {k: v for k, v in now.items() if "answers/" not in k} == {k: v for k, v in snap.items() if "answers/" not in k}
    assert "applied" not in json.loads((answers_dir(project, 2) / "run.json").read_text())

    # Q0y on a copy with an unheld failure (area renamed after a discipline) and no file: exit 1, nothing written
    p = make_project(tmp_path / "third")
    new_project(p)
    out3 = tmp_path / "out3"
    assert areas(p, out3, 1, [reply("reply-good.yaml")]) == 0
    snap = snapshot(out3)
    capsys.readouterr()
    assert answer(p, out3, 1, "Q1b Q2a\nQ0y\n") == 1  # Q1 answered: no open row naming `area link` holds the failure
    now = snapshot(out3)
    assert {k: v for k, v in now.items() if "answers/" not in k} == {k: v for k, v in snap.items() if "answers/" not in k}
    assert not (out3 / NEW_AREAS).exists()
    assert "areas.* on the copy reports a failure that no open issue holds (SYRA.R175)" in capsys.readouterr().err
    stop = (answers_dir(p) / "stop.md").read_text(encoding="utf-8")
    assert "FAIL areas.name: area 'link': name 'Firmware' is the discipline word 'firmware'" in stop


def test_project_run_answers_commit(project, tmp_path):
    """A project run (SYRA.R213): the answers file applied in the commit of its event, with the rows it writes."""
    new_project(project)
    assert project.syr("areas", "--build", 1, backends=fake([good_with_stub()])) == 0
    head = project.head()
    project.write(f"syr/answers/{FAG}.md", "Q1c Q2b Q3b\nQ0n\n")
    assert project.syr("answers", FAG, "--build", 1) == 0
    files = project.git("show", "--name-only", "--format=", "HEAD").split()
    assert project.git("rev-list", "--count", f"{head}..HEAD").strip() == "1"
    assert sorted(files) == sorted([f"syr/answers/{FAG}.md", "syr/areas/compare/1/issues.md"])
