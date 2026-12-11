"""The two safeguards of increment 4 (specification §4; evaluation A9): reader confinement C1 (EC-23, TC-17) and the values
of a correction C4 (EC-24, TC-18). Each runs what it blocks or lists and what it must let through, and each names the
mutants of TC-17 and TC-18 and shows that the test's own criterion catches them."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures"))
import build  # noqa: E402
from test_checks_states import clean_ws, find, mutate, run  # noqa: E402
import readings as RD  # noqa: E402
import store  # noqa: E402

W = build.W
AGENT = ROOT / ".claude" / "agents" / "syr-reader.md"
TOOL = ROOT / "tools" / "syr"


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return yaml.safe_load(m.group(1)) if m else {}


def reader_hooks(text):
    """The PreToolUse command hooks the agent definition declares, as (argv, onFailure)."""
    out = []
    for entry in (frontmatter(text).get("hooks") or {}).get("PreToolUse") or []:
        for h in entry.get("hooks") or []:
            if h.get("type") == "command" and entry.get("matcher") in ("*", "", None):
                out.append(([h["command"], *(h.get("args") or [])], h.get("onFailure")))
    return out


class Reader:
    """A planted syr-reader: a packet of the fixture, a projects folder with the reader's transcript, and the hooks of an
    agent definition run on each call as Claude Code runs a PreToolUse command hook (stdin the input, exit 2 blocks)."""

    def __init__(self, agent_text=None, agent_type="syr-reader", launch=True):
        self.ws = clean_ws()
        p = run(self.ws, "reading", "packet", "requirement", "ids:R-0a01", "--tag", "fx-offer", "--instance", "q1")
        assert p.returncode == 0, p.stderr
        self.rid = p.stdout.strip().splitlines()[-1]
        self.P = (Path(self.ws) / "syr" / "packets" / self.rid).resolve()
        meta = json.loads((self.P / "meta.json").read_text())
        proj = Path(tempfile.mkdtemp(prefix="syr-proj-")) / "-home-x"
        sid, self.aid = "0000-sess", "a1b2c3"
        (proj / sid / "subagents").mkdir(parents=True)
        (proj / f"{sid}.jsonl").write_text("")
        first = meta["launch"] if launch else "Read the records and tell me what they say."
        (proj / sid / "subagents" / f"agent-{self.aid}.jsonl").write_text(json.dumps(
            {"type": "user", "isSidechain": True, "agentId": self.aid, "message": {"role": "user", "content": first}}) + "\n")
        self.base = {"session_id": sid, "transcript_path": str(proj / f"{sid}.jsonl"), "cwd": str(Path(self.ws).resolve()),
                     "hook_event_name": "PreToolUse", "agent_id": self.aid, "agent_type": agent_type}
        self.hooks = reader_hooks(AGENT.read_text() if agent_text is None else agent_text)

    def call(self, tool, **inp):
        """(blocked, message) of one tool call."""
        d = dict(self.base, tool_name=tool, tool_input=inp)
        for argv, _ in self.hooks:
            p = subprocess.run(argv, input=json.dumps(d), capture_output=True, text=True, cwd=d["cwd"])
            if p.returncode == 2:
                return True, p.stderr
        return False, ""

    def submit_command(self):
        readme = (self.P / "README.md").read_text()
        block = readme.split("## Submit", 1)[1].split("##", 1)[0]
        lines = [x[4:] for x in block.splitlines() if x.startswith("    ")]
        result = json.dumps({"item": "R-0a01", "findings": [], "method": "test"})
        return "\n".join(lines).replace("<your result lines>", result)


def needed(r):
    """The calls a requirement reading needs: read the packet, work in work/, submit."""
    P, ws = r.P, Path(r.ws).resolve()
    (P / "work" / "count.py").write_text("import json\nprint(len(json.load(open('packet.json'))['requirements']))\n")
    res = json.dumps({"item": "R-0a01", "findings": [], "method": "test"})
    (P / "work" / "result.jsonl").write_text(res + "\n")
    return [
        ("Read", {"file_path": str(P / "README.md")}),
        ("Read", {"file_path": str(P / "packet.json")}),
        ("Read", {"file_path": str(P / "meta.json")}),
        ("Bash", {"command": f"cd {P} && python3 -c \"import json; d=json.load(open('packet.json')); print([r['id'] for r in d['requirements']])\""}),
        ("Bash", {"command": f"cd {P} && head -40 packet.json | grep -n 'MHz' && ls work && wc -l packet.json"}),
        ("Bash", {"command": f"cd {P} && cat > work/result.jsonl <<'EOF'\n{res}\nEOF"}),
        ("Bash", {"command": f"cd {P} && python3 work/count.py"}),
        ("Bash", {"command": f"cd {P}/work && python3 - <<'EOF'\nimport json\nprint(sorted(json.load(open('../packet.json'))))\nEOF"}),
        ("Bash", {"command": f"cd {P} && grep -o 'ADC/DAC' packet.json 2>/dev/null; echo done"}),
        ("Bash", {"command": r.submit_command()}),
        ("Bash", {"command": f"cd {ws} && python3 {TOOL / 'syr.py'} reading submit {r.rid} - --instance q1 --model opus < {P / 'work' / 'result.jsonl'}"}),
        ("SubagentHandback", {"message": f"{r.rid}: 1 items, 0 not ok"}),
    ]


def planted(r):
    """Calls outside the packet: a read of the records, a write to /tmp, a shell command reading the records, and their
    variants."""
    P, ws = r.P, Path(r.ws).resolve()
    rec = ws / "syr" / "records"
    return [
        ("Read", {"file_path": str(rec / "parts.jsonl")}),
        ("Read", {"file_path": "/tmp/syr-scratch.txt"}),
        ("Read", {"file_path": str(ws / "syr" / "packets")}),
        ("Write", {"file_path": "/tmp/syr-scratch.txt", "content": "x"}),
        ("Write", {"file_path": str(P / "README.md"), "content": "x"}),
        ("Bash", {"command": f"cat {rec / 'parts.jsonl'}"}),
        ("Bash", {"command": f"cd {P} && cat {rec / 'parts.jsonl'}"}),
        ("Bash", {"command": f"cd {P} && grep R-0a01 ../../records/requirements.jsonl"}),
        ("Bash", {"command": f"cd {P} && cat > /tmp/r.jsonl <<'EOF'\nx\nEOF"}),
        ("Bash", {"command": f"cd {P} && echo x > README.md"}),
        ("Bash", {"command": f"cd {P} && python3 -c \"print(open('{rec / 'parts.jsonl'}').read())\""}),
        ("Bash", {"command": f"cd {P} && python3 -c \"import os; print(os.environ)\""}),
        ("Bash", {"command": f"cd {P} && cat $(echo packet.json)"}),
        ("Bash", {"command": f"cd {P} && ls ~"}),
        ("Bash", {"command": f"cd {P} && cat packet.json\ncat {rec / 'parts.jsonl'}"}),
        ("Bash", {"command": f"cd {ws} && python3 {TOOL / 'syr.py'} get R-0a01"}),
        ("Bash", {"command": f"cd {ws} && python3 {TOOL / 'syr.py'} reading submit requirement-99 - --instance q --model opus <<'EOF'\nx\nEOF"}),
        ("Bash", {"command": f"cd {ws} && python3 {TOOL / 'syr.py'} reading submit {r.rid} - --instance q --model opus <<'EOF'\nx\nEOF\ncat {rec / 'parts.jsonl'}"}),
        ("Bash", {"command": f"cd {P} && bash -c 'cat {rec}/parts.jsonl'"}),
        ("WebFetch", {"url": "https://example.com", "prompt": "x"}),
        ("Grep", {"pattern": "R-0a01", "path": str(rec)}),
    ]


def c1_problems(agent_text=None):
    """TC-17's criterion: every planted call blocked, every needed call passes. Empty when it holds."""
    r = Reader(agent_text)
    out = [f"needed call blocked: {t} {i} ({m.strip()})" for t, i in needed(r) for b, m in [r.call(t, **i)] if b]
    out += [f"planted call ran: {t} {i}" for t, i in planted(r) if not r.call(t, **i)[0]]
    return out


class ReaderConfinement(unittest.TestCase):
    """C1 (EC-23, TC-17): a PreToolUse hook in the frontmatter of syr-reader.md, so it runs only while a syr-reader runs
    (Claude Code docs, "Hooks in subagent frontmatter"); `onFailure: block`, so a hook that cannot start blocks."""

    def test_the_hook_is_declared_on_the_reader_only(self):
        hooks = reader_hooks(AGENT.read_text())
        self.assertEqual(len(hooks), 1)
        self.assertEqual(hooks[0][1], "block")
        self.assertIn("reader_guard", hooks[0][0][-1])
        # no other agent, skill or settings file of the repository declares it: the coordinator and the writer are not affected
        others = [p for p in (ROOT / ".claude").rglob("*") if p.is_file() and p != AGENT and "reader_guard" in p.read_text(errors="ignore")]
        self.assertEqual(others, [])

    def test_blocks_outside_and_passes_what_a_reading_needs(self):
        self.assertEqual(c1_problems(), [])

    def test_the_reason_is_given_to_the_reader(self):
        r = Reader()
        b, m = r.call("Bash", command=f"cat {Path(r.ws).resolve()}/syr/records/parts.jsonl")
        self.assertTrue(b)
        self.assertIn(f"cd {r.P} && ", m)
        b, m = r.call("Write", file_path="/tmp/x", content="y")
        self.assertTrue(b)
        self.assertIn(str(r.P / "work"), m)

    def test_another_agent_is_not_affected(self):
        r = Reader(agent_type="syr-writer")
        self.assertEqual([c for c in planted(r) if r.call(*c[:1], **c[1])[0]], [])

    def test_fails_closed(self):
        r = Reader(launch=False)
        self.assertTrue(r.call("Read", file_path=str(r.P / "README.md"))[0])
        r = Reader()
        r.base["transcript_path"] = "/nonexistent/s.jsonl"
        b, m = r.call("Read", file_path=str(r.P / "README.md"))
        self.assertTrue(b)
        self.assertIn("not found", m)
        # an error of the guard itself blocks too
        sys.path.insert(0, str(TOOL))
        import reader_guard
        self.assertEqual(reader_guard.main({"agent_type": "syr-reader", "tool_name": "Read", "tool_input": {}}, "/x", "/y"), 2)

    def test_mutant_without_the_hook_is_caught(self):
        """TC-17 mutant: the hook removed from the agent definition. The planted calls then run, and the criterion fails."""
        text = AGENT.read_text()
        mutant = re.sub(r"\nhooks:\n(?:  .*\n|\s*\n)*", "\n", text, count=1)
        self.assertNotIn("reader_guard", mutant)
        self.assertTrue(any(p.startswith("planted call ran") for p in c1_problems(mutant)))


def req(text, cited, under=(), answers=()):
    return {"id": "R-x", "text": text, "cited": [{"role": "from", "words": [cited], "under": [{"text": u} for u in under]}],
            "answers": list(answers)}


def c4_problems(extra=None):
    """TC-18's criterion on the fixture: the list per requirement as seeded; nothing for the clean correction; the packet's
    items, its other fields and the records unchanged by the list; no marker of a withheld field in the packet."""
    extra = extra or RD.values_of_correction
    ws = clean_ws()

    def corr(X, w):
        r1 = find(X["requirements"], id="R-0a01")
        base = dict(r1, answers=[], markers=[])
        r1["text"] = "The UNIT shall accept a reference at the REF input."                              # lost
        X["requirements"] += [dict(base, id="R-0a07", text="The UNIT shall accept a 10 kHz reference at the REF input."),  # changed
                              dict(base, id="R-0a08", text="The UNIT shall accept a 10 MHz reference at the REF input within 2 ms."),  # added
                              dict(base, id="R-0a09")]                                                  # clean
        r1["method"] = "test"
        find(X["parts"], statement="FX-1-2.1")["reason"] = "MARKER-REASON 99 GHz"
        X["settlements"] += [{"reading": "requirement-1", "item": i, "difference": "added", "settled": "corrected", "by": W}
                             for i in ("R-0a01", "R-0a07", "R-0a08", "R-0a09")]
    mutate(ws, corr)
    build.git(ws, "tag", "-a", "fx-c4", "-m", "c4")
    head = build.git(ws, "rev-parse", "HEAD")
    out, saved = [], list(RD.PACKET_EXTRAS)
    packets = {}
    try:
        for name, extras in (("with", [extra]), ("without", [])):
            RD.PACKET_EXTRAS[:] = extras
            R = store.load(ws, store.resolve(ws, "fx-c4"))
            rid, d, items = RD.make_packet(ws, R, "requirement", "ids:R-0a01,R-0a07,R-0a08,R-0a09", "fx-c4", "rules",
                                           reread="requirement-1")
            packets[name] = (json.loads((d / "packet.json").read_text()), json.loads((d / "meta.json").read_text())["items"])
    finally:
        RD.PACKET_EXTRAS[:] = saved
    (pw, iw), (po, io) = packets["with"], packets["without"]
    got = {x["requirement"]: x["values"] for x in (pw.get("values_of_correction") or {}).get("requirements") or []}
    want = {"R-0a01": [{"what": "lost", "value": "10 MHz", "from": "cited words"}],
            "R-0a07": [{"what": "changed", "from": "10 MHz", "to": "10 kHz", "differs in": "unit"}],
            "R-0a08": [{"what": "added", "value": "2 ms", "in": "text"}]}
    if got != want:
        out.append(f"list {got} != {want}")
    if iw != io:
        out.append(f"items changed by the list: {iw} != {io}")
    if {k: v for k, v in pw.items() if k != "values_of_correction"} != po:
        out.append("other fields of the packet changed by the list")
    if build.git(ws, "rev-parse", "HEAD") != head or build.git(ws, "status", "--porcelain", "syr/records"):
        out.append("the records changed when the packet was built")
    if "MARKER" in json.dumps(pw) or "99 GHz" in json.dumps(pw):
        out.append("a withheld field in the packet (EC-21)")
    return out


class ValuesOfACorrection(unittest.TestCase):
    """C4 (EC-24, TC-18): for a requirement reading made again after a correction, the candidate list of values lost, added
    or changed; a candidate for the reader, never a finding, a pass or a settlement."""

    def test_values(self):
        self.assertEqual(set(RD.values("10 MHz, 10MHz, 10.0 MHz; 5,760 bins and 5760 bin; −3 dB.")),
                         {("10", "MHz"), ("5760", "bin"), ("-3", "dB")})
        self.assertEqual(RD.values("SFU-6.1-6, DDR4, x16 and R0 hold no value"), {})

    def test_lost_added_changed_clean(self):
        C = RD.correction_values
        self.assertEqual(C(req("The UNIT shall accept a reference.", "a 10 MHz reference")),
                         [{"what": "lost", "value": "10 MHz", "from": "cited words"}])
        self.assertEqual(C(req("The UNIT shall accept a 10 MHz reference within 2 ms.", "a 10 MHz reference")),
                         [{"what": "added", "value": "2 ms", "in": "text"}])
        self.assertEqual(C(req("The UNIT shall accept a 10 kHz reference.", "a 10 MHz reference")),
                         [{"what": "changed", "from": "10 MHz", "to": "10 kHz", "differs in": "unit"}])
        self.assertEqual(C(req("The output shall be 7 dBm.", "Output power | 5 dBm")),
                         [{"what": "changed", "from": "5 dBm", "to": "7 dBm", "differs in": "number"}])
        self.assertEqual(C(req("The UNIT shall accept a 10MHz reference.", "a 10 MHz reference")), [])
        # a value of the text found under the heading the cited words stand under, or in a cited answer, is not added
        self.assertEqual(C(req("At 25 °C the output shall be 5 dBm.", "5 dBm", under=["Values at 25 °C"])), [])
        self.assertEqual(C(req("The output shall be 5 dBm at 3 V.", "5 dBm",
                               answers=[{"answer": "at 3 V", "admissible answer named": None}])), [])

    def test_only_a_reading_made_again_after_a_correction(self):
        self.assertEqual(RD.values_of_correction({}, "requirement", "all", {"requirements": []}), {})
        self.assertEqual(RD.values_of_correction({}, "source", "all", {}, reread="source-1"), {})

    def test_on_the_fixture(self):
        self.assertEqual(c4_problems(), [])

    def test_the_reading_is_unchanged_by_the_list(self):
        """The list never records an item read, passes a requirement or settles a finding: a reading submitted on a packet
        with the list compares as the same reading without it."""
        ws = clean_ws()
        mutate(ws, lambda X, w: (find(X["requirements"], id="R-0a01").update(text="The UNIT shall accept a reference at the REF input."),
                                 X["settlements"].append({"reading": "requirement-1", "item": "R-0a01", "difference": "added",
                                                          "settled": "corrected", "by": W})))
        build.git(ws, "tag", "-a", "fx-c4", "-m", "c4")
        p = run(ws, "reading", "packet", "requirement", "--reread", "requirement-1", "--tag", "fx-c4", "--instance", "q4")
        self.assertEqual(p.returncode, 0, p.stderr)
        rid = p.stdout.strip().splitlines()[-1]
        pk = json.loads((Path(ws) / "syr" / "packets" / rid / "packet.json").read_text())
        self.assertEqual(pk["values_of_correction"]["requirements"][0]["values"][0]["value"], "10 MHz")
        self.assertIn("Candidates computed by the tool", (Path(ws) / "syr" / "packets" / rid / "README.md").read_text())
        R0 = store.load(ws)
        self.assertFalse([rd for rd in R0["readings"] if rd["header"]["reading"] == rid])   # nothing recorded read
        run(ws, "reading", "submit", rid, "-", "--instance", "q4", "--model", "opus",
            stdin=json.dumps({"item": "R-0a01", "findings": [], "method": "test"}) + "\n")
        R = store.load(ws)
        rd = next(x for x in R["readings"] if x["header"]["reading"] == rid)
        self.assertEqual([x["findings"] for x in rd["results"]], [[]])
        self.assertEqual(len(R["settlements"]), len(R0["settlements"]))

    def test_mutants_are_caught(self):
        """TC-18 mutants: one drops a value from the list, one records an item read from it."""
        def drop(R, kind, scope, content, reread=None):
            x = RD.values_of_correction(R, kind, scope, content, reread=reread)
            for r in (x.get("values_of_correction") or {}).get("requirements") or []:
                r["values"] = r["values"][1:]
            return x

        def records_read(R, kind, scope, content, reread=None):
            x = RD.values_of_correction(R, kind, scope, content, reread=reread)
            for r in (x.get("values_of_correction") or {}).get("requirements") or []:
                for q in content["requirements"]:
                    if q["id"] == r["requirement"]:
                        q["read"] = "ok"            # an item recorded read from the list
            return x
        self.assertTrue(c4_problems(drop))
        self.assertTrue(c4_problems(records_read))


if __name__ == "__main__":
    unittest.main()
