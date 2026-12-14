"""`syr areas --build <k>` (specification §3.6): the stages, the call, its checks and corrective call, the issues of
SYRA.R186, the doubts, the gate page and its questions, the bounds and the resume, on the made-up project as a new
project, with recorded made-up replies (backend `fake`, no model call).

Test cases: TC-145 (stage `sections`), TC-146 (stage `facts`), TC-106 (SYRA.R152: the request's content), TC-147,
TC-148, TC-149, TC-153, TC-168 (stage `facts`), TC-139 (`syr areas` runs with the `areas` path missing), TC-137 for
iteration 0 (SYRA.R98: the files of `areas/compare/<k>/` and the inputs byte-identical), TC-140 for iteration 0 (one
commit for the run, holding its four files)."""
import json

from conftest import make_project
from i4_support import (FIX, USAGE, areas, compare, fake, load, new_project, reply, run_dir, snapshot,
                        usage_entries)
from syr.common import sha256_file


def sections_rows(project, k=1):
    text = (run_dir(project, k) / "inputs" / "sections.md").read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.startswith("| ") and not line.startswith("| Section")]
    return {r.split(" | ")[0][2:]: [c.strip() for c in r.strip("|").split(" | ")] for r in rows}, text


def test_tc_145_stage_sections(project, tmp_path):
    """TC-145 (SYRA.R151, stage `sections`): one row per section in document order, passage counts, rows in and citing
    each section by kind, the stub flagged, the codes of `code_pattern` counted (computed by hand from the fixture
    source; the dry run makes no call)."""
    new_project(project)
    assert areas(project, tmp_path / "out", 1, (), (), "--dry-run") == 0
    rows, text = sections_rows(project)
    assert list(rows) == ["0", "1", "1.1", "1.2", "2", "2.1", "2.2", "3", "3.1", "3.2", "3.3", "4", "4.1", "4.2"]
    head = [c.strip() for c in next(x for x in text.splitlines() if x.startswith("| Section")).strip("|").split(" | ")]
    assert head == ["Section", "Heading", "Passages", "requirement in", "requirement cites", "parameter in",
                    "parameter cites", "open-issue in", "open-issue cites", "Stub", "Codes"]
    # section: passages, requirement in/cites, parameter in/cites, open-issue in/cites, stub, codes
    want = {"0": ["2", "0", "0", "0", "0", "0", "0", "no", "—"],
            "1": ["1", "0", "1", "0", "0", "0", "0", "no", "GEN 1"],
            "1.2": ["2", "0", "1", "0", "0", "0", "0", "yes", "DBG 1"],
            "2.1": ["5", "0", "3", "0", "1", "0", "1", "no", "IF 3"],  # DUT-IF-06 cites 2.1a: counted for 2.1
            "2.2": ["4", "0", "3", "0", "1", "0", "1", "no", "IF 3"],  # the withdrawn DUT-IF-07 counted
            "3.1": ["5", "0", "1", "3", "0", "0", "0", "no", "GEN 1"],
            "3.2": ["10", "8", "0", "0", "0", "0", "1", "no", "—"],
            "3.3": ["9", "0", "0", "0", "0", "7", "0", "no", "—"],
            "4.1": ["3", "0", "2", "0", "1", "0", "0", "no", "IF 1, PWR 1"],
            "4.2": ["4", "0", "0", "0", "0", "0", "0", "no", "—"]}
    for s, w in want.items():
        assert rows[s][2:] == w, s
    assert rows["0"][1] == "—" and rows["2.1"][1] == "2.1 Host link"
    summary = (run_dir(project) / "summary.md").read_text(encoding="utf-8")
    assert "cited section 2.1a is no section of the source; counted for section 2.1" in summary


def test_tc_146_tc_168_stage_facts(project, tmp_path):
    """TC-146 (stage `facts`): the external items, the interface with its ends and note, the developed elements with
    parent, quotes and note; no other item. TC-168 (SYRA.R204): the draft element in no line of `facts.md`, its count
    listed as information."""
    new_project(project)
    assert areas(project, tmp_path / "out", 1, (), (), "--dry-run") == 0
    text = (run_dir(project) / "inputs" / "facts.md").read_text(encoding="utf-8")
    items = [line for line in text.splitlines() if line.startswith("- [")]
    assert items == [
        "- [EXTHST] Host controller",
        "- [EXTPSU] Power supply",
        "- [IFHOST] Host link: ends [SYSDUT] DUT and [EXTHST] Host controller. Note: Serial link at board level.",
        '- [DEVCTL] Control logic; parent [SYSDUT] DUT; function: "The clock divider P_CLKDIV sets the link rate."; '
        "note: Holds the registers of the host link.",
        '- [DEVPWR] Power monitor; parent [SYSDUT] DUT; function: "The supply voltage shall stay above P_VMIN."']
    assert "DRAFTE" not in text and "Port switch" not in text
    summary = (run_dir(project) / "summary.md").read_text(encoding="utf-8")
    assert "1 items of the product-tree file are not approved: not read for the call (SYRA.R204)" in summary


def test_tc_106_request_and_tc_139_runs(project, tmp_path):
    """TC-106, SYRA.R152: the request holds only the fixed part (the task prompt; the system prompt passed apart),
    `sections.md` and `facts.md`. TC-139 (SYRA.R102): with the `areas` path missing, `syr areas` runs, the path
    listed as information. A good reply: the four files written, `call.areas` and `areas.*` pass, no corrective call."""
    new_project(project)
    out = tmp_path / "out"
    assert areas(project, out, 1, [reply("reply-good.yaml")]) == 0
    req = (run_dir(project) / "calls" / "areas.request.md").read_text(encoding="utf-8")
    task = (FIX.parents[3] / "tools/syr/syr/prompts/areas.md").read_text(encoding="utf-8").rstrip()
    assert req.startswith(task)
    assert req.count("<input name=") == 2
    assert '<input name="sections.md">' in req and '<input name="facts.md">' in req
    assert req.index("sections.md\">") < req.index("facts.md\">")
    e = usage_entries(project)
    assert [x["name"] for x in e] == ["areas"] and e[0]["kind"] == "areas" and e[0]["backend"] == "fake"
    assert e[0]["sha256"]["system"] == sha256_file(FIX.parents[3] / "tools/syr/syr/prompts/system-areas.md")
    assert set(e[0]["sha256"]["inputs"]) == {"sections.md", "facts.md"}
    c = compare(out)
    assert sorted(p.name for p in c.iterdir()) == ["gate.md", "issues.md", "proposal.yaml", "questions.yaml"]
    prop = load(c / "proposal.yaml")
    assert set(prop) == {"areas", "sections"} and list(prop["sections"])[:3] == ["0", "1", "1.1"]
    assert "No failure." in (c / "gate.md").read_text(encoding="utf-8")
    summary = (run_dir(project) / "summary.md").read_text(encoding="utf-8")
    assert "field `areas`: path syr/areas/new-areas.yaml does not exist (information, SYRA.R102)" in summary
    assert "0 failures, 0 held" in summary and str(out / "syr/areas/compare/1/gate.md") in summary
    assert not (project.root / "syr/areas/compare").exists()  # under --out only


def test_section_numbers_kept_as_written(project, tmp_path):
    """A section key of the reply is read as written: `2.10` stays `2.10` and is not taken as `2.1` (the recorded
    block read with every key a string)."""
    new_project(project)
    text = (FIX / "reply-good.yaml").read_text(encoding="utf-8").replace("  '2.1': {area: link}\n", "  2.10: {area: link}\n")
    out = tmp_path / "out"
    assert project.syr("areas", "--build", 1, out=out,
                       backends=fake([{"text": "```yaml\n" + text.split("\n", 2)[2] + "```\n"}],
                                     [{"sections": {"2.1": {"area": "link"}}}])) == 0
    fails = (run_dir(project) / "inputs" / "areas-corrective.failures.yaml").read_text(encoding="utf-8")
    assert "section 2.1 of sections.md missing" in fails and "section 2.10 is not a section of sections.md" in fails


def test_tc_147_corrective_and_r186(project, tmp_path, capsys):
    """TC-147 (SYRA.R153, SYRA.R154, SYRA.R186, SYRA.R162): a proposal with an area of empty basis; a corrective reply
    that fixes it and changes another section: one corrective call carrying the area with its sections, the message
    and the rule, the other section's change rejected. Then one that leaves it failing: a row `area spare` in the
    run's `issues.md`, raised by the check, with the default owner and `open`, and its question; the project's issues
    file unchanged; `syr check areas --file` on the proposal reports the finding `HELD`."""
    new_project(project)
    out = tmp_path / "out"
    assert areas(project, out, 1, [reply("reply-gate.yaml")], [reply("corrective-basis-fixed.yaml")]) == 0
    e = usage_entries(project)
    assert [(x["name"], x["kind"]) for x in e] == [("areas", "areas"), ("areas-corrective", "areas-corrective")]
    f = load(run_dir(project) / "inputs" / "areas-corrective.failures.yaml")
    assert f["failures"] == [{"key": "area spare",
                              "item": {"area": {"id": "spare", "name": "Spare", "subject": "What the power chapter introduces.",
                                                "basis": []}, "sections": {"4": {"area": "spare"}}},
                              "checks": [{"check": "areas.basis", "message": "area 'spare': empty basis"}]}]
    assert f["rules"] == ["areas.basis: Every area has a basis, each identifier an item of the product tree."]
    req = (run_dir(project) / "calls" / "areas-corrective.request.md").read_text(encoding="utf-8")
    assert "areas corrective task" in req and req.count("<input name=") == 3  # failures, sections.md, facts.md
    prop = load(compare(out) / "proposal.yaml")
    assert next(a for a in prop["areas"] if a["id"] == "spare")["basis"] == ["EXTPSU"]
    assert prop["sections"]["1.1"] == {"area": "link"}  # the change of a section not carried: rejected
    summary = (run_dir(project) / "summary.md").read_text(encoding="utf-8")
    assert "a change of section 1.1, which the corrective call does not carry, rejected (SYRA.R154)" in summary
    assert "ISS-" not in (compare(out) / "issues.md").read_text(encoding="utf-8")

    # the corrective reply leaves the failure: an issue of the run (SYRA.R186)
    p2 = make_project(tmp_path / "second")
    new_project(p2)
    out2 = tmp_path / "out2"
    before = p2.read("syr/issues.md")
    assert areas(p2, out2, 1, [reply("reply-gate.yaml")], [reply("corrective-basis-left.yaml")]) == 0
    iss = (compare(out2) / "issues.md").read_text(encoding="utf-8")
    row = next(x for x in iss.splitlines() if x.startswith("| ISS-"))
    cells = [c.strip() for c in row.strip("|").split("|")]
    assert cells[0] == "ISS-13"  # next free over the issues files and the run (under --out no base branch is read)
    assert "`area spare`" in cells[1] and "areas.basis" in cells[1]
    assert cells[2:5] == ["syr areas --build 1; check areas.basis", "project authority", "open"]
    qs = load(compare(out2) / "questions.yaml")["questions"]
    q = next(x for x in qs if x.get("issue") == "ISS-13")
    assert q["category"] == "check" and q["areas"] == ["spare"] and q["recommendation"] == "a"
    assert q["options"][0]["effect"] == "issue" and q["reason"] == "areas.basis: area 'spare': empty basis"
    assert p2.read("syr/issues.md") == before and not (out2 / "syr/issues.md").exists()
    gate = (compare(out2) / "gate.md").read_text(encoding="utf-8")
    assert "- HELD areas.basis: area 'spare': empty basis (ISS-13)" in gate
    # SYRA.R102 names `syr areas`, `syr answers functional-area-gate` and `syr config --check` only: `syr check areas`
    # needs the configured `areas` path, given back here (an unclear point of the report of I4)
    p2.edit_config(lambda c: c.update(areas="syr/areas/areas.yaml"))
    capsys.readouterr()
    assert p2.syr("check", "areas", "--file", compare(out2) / "proposal.yaml", out=out2) == 0
    assert "HELD areas.basis: area 'spare': empty basis (ISS-13)" in capsys.readouterr().out


def test_tc_148_doubts(project, tmp_path):
    """TC-148 (SYRA.R156): section 0 given an area; the chapter header given one; the stub given one; a section of the
    table chapter given one; a narrative section with no row given one; an area with one basis identifier: doubts
    `general-matter`, `general-matter`, `stub`, `table-section`, none, `single-basis`, one per section and area, each
    with its recommendation and the reason of its kind."""
    new_project(project)
    out = tmp_path / "out"
    r = reply("reply-gate.yaml")
    r["sections"]["3"] = {"area": "supply"}  # the chapter header of chapter 3
    r["areas"][3]["basis"] = ["EXTPSU", "SYSDUT"]  # no failure here
    assert areas(project, out, 1, [r]) == 0
    qs = load(compare(out) / "questions.yaml")["questions"]
    doubts = [(q["category"], q.get("sections"), q.get("areas"), q["options"][int(ord(q["recommendation"]) - 97)]["effect"],
               q["reason"], q["source"]) for q in qs if q["category"] not in ("call", "check", "approval")]
    gm = "Method §2: front matter and a chapter header get none with a note"
    assert doubts == [
        ("general-matter", ["0"], ["link"], "map 0 none front matter", gm, "script"),
        ("stub", ["1.2"], ["link"], "map 1.2 none stub", "Method §2: a stub gets none with a note (finding M10)", "script"),
        ("general-matter", ["3"], ["supply"], "map 3 none chapter header", gm, "script"),
        ("table-section", ["3.1"], ["supply"], "map 3.1 none table section",
         "Method §2: a table chapter gets none with a note (finding M10)", "script"),
        ("single-basis", None, ["supply"], "keep",
         "Method §5 asks for an area based in the system context and product tree, which one element meets; the "
         "call's result, marked as such", "script")]
    assert not any("4.2" in (q.get("sections") or []) for q in qs if q["category"] != "call")  # the narrative section


def test_tc_149_gate_page(project, tmp_path):
    """TC-149 (SYRA.R157, SYRA.R158): the parts of `gate.md` in order; one `Q<k>` per doubt and question with options,
    effects, recommendation and reason; the question of TC-147 recommending `issue` with the check's message; the
    call's marked as the call's; `category` on each; `Q0` with `y` and `n`; the review-time field."""
    new_project(project)
    out = tmp_path / "out"
    assert areas(project, out, 1, [reply("reply-gate.yaml")], [reply("corrective-basis-left.yaml")]) == 0
    qs = load(compare(out) / "questions.yaml")["questions"]
    assert [q["id"] for q in qs] == [f"Q{i}" for i in range(1, 10)] + ["Q0"]
    assert [q["category"] for q in qs] == ["general-matter", "stub", "table-section", "single-basis", "check",
                                           "call", "call", "call", "call", "approval"]
    for q in qs[:-1]:
        assert q["options"] and all({"letter", "text", "effect"} <= set(o) for o in q["options"])
        assert q["recommendation"] in [o["letter"] for o in q["options"]] and q["reason"] and q["source"]
    assert qs[4]["recommendation"] == "a" and qs[4]["options"][0]["effect"] == "issue" and qs[4]["source"] == "script"
    assert [q["source"] for q in qs[5:9]] == ["call"] * 4 and qs[5]["recommendation"] == "a"
    assert qs[5]["options"][0]["effect"] == "rename link Host interface" and qs[5]["reason"] == "The host is its subject."
    assert [o["letter"] for o in qs[-1]["options"]] == ["y", "n"]
    from syr.forms import schema_errors
    assert schema_errors({"questions": qs}, "questions") == []
    gate = (compare(out) / "gate.md").read_text(encoding="utf-8")
    parts = ["## 1. What the checks hold", "## 2. Counts", "## 3. Doubts", "## 4. Questions of the checks (SYRA.R186)",
             "## 5. Questions of the call", "## 6. Areas", "## 7. Section map by area",
             "## 8. Approval of the list and the map", "## 9. Review time"]
    pos = [gate.index(p) for p in parts]
    assert pos == sorted(pos)
    assert "- Areas: 4" in gate and "- Sections of area `link`: 5" in gate and "- Sections with `none`: 4" in gate
    assert "- Recommendation: `a`, written by the script: areas.basis: area 'spare': empty basis" in gate
    assert "- Recommendation: `a`, written by the call: The host is its subject." in gate
    assert "### Q0 (approval)" in gate and "(effect `approve`)" in gate and "time: ___ minutes" in gate
    assert "Basis: [IFHOST] Host link, [EXTHST] Host controller." in gate
    sec = gate[gate.index("## 7."):gate.index("## 8.")]
    assert "### `ports` Serial ports\n\n- 2.2 Serial ports\n" in sec and "- 0 (before the first heading)" in sec


def test_tc_153_bounds_failures_resume_dry_run(project, tmp_path):
    """TC-153 (SYRA.R13 to SYRA.R15, SYRA.R190, SYRA.R29 to SYRA.R31 for `syr areas`)."""
    new_project(project)
    good = reply("reply-good.yaml")
    big = {"input_tokens": 40000, "output_tokens": 0}

    def one(name, backends, *extra):
        p = make_project(tmp_path / name)
        new_project(p)
        code = p.syr("areas", "--build", 1, *extra, out=tmp_path / f"{name}-out", backends=backends)
        return p, code

    from syr.adapter import Backends
    # an `areas` reply over bounds.call.areas: exit 3 before the next call; stop report and summary written
    p, code = one("callbound", Backends("fake", {"areas": {"replies": [{"yaml": good, "usage": big}]}}))
    assert code == 3 and (run_dir(p) / "stop.md").is_file() and (run_dir(p) / "summary.md").is_file()
    assert "bounds.call.areas" in (run_dir(p) / "stop.md").read_text(encoding="utf-8")
    # resumed with the bound raised: the recorded reply taken, no call issued
    p.edit_config(lambda c: c["bounds"]["call"].update(areas=100000))
    assert p.syr("areas", "--build", 1, out=tmp_path / "callbound-out", backends=Backends("fake", {})) == 0
    assert [x["name"] for x in usage_entries(p)] == ["areas"]
    # --from areas: the later files moved to <date>/, the call issued again
    assert p.syr("areas", "--build", 1, "--from", "areas", out=tmp_path / "callbound-out",
                 backends=fake([good])) == 0
    dated = [d for d in run_dir(p).iterdir() if d.is_dir() and d.name[:2] == "20"]
    assert dated and (dated[0] / "calls" / "areas.yaml").is_file() and (dated[0] / "calls" / "areas.request.md").is_file()
    assert [x["name"] for x in usage_entries(p)] == ["areas", "areas"]
    # --dry-run: the request and sizes.json written, no call logged
    assert p.syr("areas", "--build", 1, "--dry-run", out=tmp_path / "callbound-out", backends=Backends("fake", {})) == 0
    sizes = json.loads((run_dir(p) / "dry-run" / "sizes.json").read_text(encoding="utf-8"))
    assert list(sizes) == ["areas"] and sizes["areas"]["output_tokens"]["value"] == 2500
    assert (run_dir(p) / "dry-run" / "areas.request.md").is_file() and len(usage_entries(p)) == 2

    # a corrective reply over bounds.call.areas-corrective: exit 3
    bad = reply("reply-gate.yaml")
    p, code = one("corrbound", Backends("fake", {"areas": {"replies": [{"yaml": bad, "usage": USAGE}]},
                                                 "areas-corrective": {"replies": [{"yaml": reply("corrective-basis-left.yaml"),
                                                                                   "usage": {"input_tokens": 25000}}]}}))
    assert code == 3 and "bounds.call.areas-corrective" in (run_dir(p) / "stop.md").read_text(encoding="utf-8")
    assert not (tmp_path / "corrbound-out" / "syr/areas/compare/1/proposal.yaml").exists()  # the stopped event wrote nothing

    # a log at bounds.run.areas: the next call refused, no process started, exit 3
    p = make_project(tmp_path / "runbound")
    new_project(p)
    log = run_dir(p) / "calls" / "usage.jsonl"
    log.parent.mkdir(parents=True)
    log.write_text(json.dumps({"name": "earlier", "summed": 50000}) + "\n")
    b = fake([good])
    assert p.syr("areas", "--build", 1, out=tmp_path / "runbound-out", backends=b) == 3
    assert b.fake_used == {} and "SYRA.R13" in (run_dir(p) / "stop.md").read_text(encoding="utf-8")

    # a reply failing its schema, then a good one: one repeat, the run goes on
    p, code = one("schema", fake([{"areas": "none", "sections": {}}, good]))
    assert code == 0 and [x["attempt"] for x in usage_entries(p)] == [1, 2]
    assert usage_entries(p)[0]["outcome"].startswith("failed: reply schema")

    # a reply with an unclosed fence: exit 4, no repeat, the reply kept
    p, code = one("cut", fake([{"text": "```yaml\nareas: []\n"}, good]))
    assert code == 4 and len(usage_entries(p)) == 1
    assert (run_dir(p) / "calls" / "areas.reply.md").read_text(encoding="utf-8").startswith("```yaml")


def test_r98_byte_identical(tmp_path):
    """SYRA.R98 (TC-137 for iteration 0): the same run twice, in two copies: the four files of `areas/compare/<k>/`
    and the call inputs byte-identical."""
    got = []
    for name in ("a", "b"):
        p = make_project(tmp_path / name)
        new_project(p)
        assert areas(p, tmp_path / f"{name}-out", 1, [reply("reply-gate.yaml")], [reply("corrective-basis-left.yaml")]) == 0
        files = snapshot(compare(tmp_path / f"{name}-out"))
        files.update({f"inputs/{k}": v for k, v in snapshot(run_dir(p) / "inputs").items()})
        got.append(files)
    assert got[0] == got[1] and len(got[0]) == 4 + 3


def test_project_run_one_commit(project):
    """A project run of `syr areas` (SYRA.R213, SYRA.R165): one commit for the run, holding only its four files, with
    the trailer."""
    new_project(project)
    head = project.head()
    assert project.syr("areas", "--build", 2, backends=fake([reply("reply-good.yaml")])) == 0
    log = project.git("log", "--format=%H", f"{head}..HEAD").split()
    assert len(log) == 1
    files = project.git("show", "--name-only", "--format=", "HEAD").split()
    assert sorted(files) == sorted(f"syr/areas/compare/2/{n}" for n in ("gate.md", "issues.md", "proposal.yaml", "questions.yaml"))
    body = project.git("log", "-1", "--format=%B")
    assert body.startswith("syr areas: areas build 2") and "Syr-Run-Folder:" in body and "Syr-Tokens: 1000" in body
    assert "Syr-Model: areas=claude-opus-5-5" in body
