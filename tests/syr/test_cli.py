import copy
"""EC-05 (views), EC-06 (refusals), the write path `put`, readings (packets B4, comparison B3), audit, history."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures"))
import build  # noqa: E402
from test_checks_states import clean_ws, find, mutate, new_issue, release, run  # noqa: E402
import store  # noqa: E402
import readings as RD  # noqa: E402
import model as M  # noqa: E402

ENG = HERE.parents[2] / "soc-fpga-engineering"
os.environ.setdefault("SYR_METHODOLOGY_REPO", str(ENG))
W = build.W


ADM = {"admissible": [{"label": "a", "text": "a text", "changes": [{"ref": "R-0a01", "how": "change text"}], "open": False},
                      {"label": "b", "text": build.DEFER, "changes": [{"ref": "R-0a01", "how": "nothing"}], "open": True}],
       "recommended": {"label": "b", "rationale": "r"}}


def jl(*rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


class Refusals(unittest.TestCase):
    """EC-06: every refusal occurs, with a non-zero exit and its reason."""

    def refused(self, p, words):
        self.assertNotEqual(p.returncode, 0, p.stdout)
        self.assertIn(words, p.stderr)

    def test_part_before_confirmation(self):
        ws = clean_ws()
        mutate(ws, lambda X, w: X.__setitem__("approvals", []))
        p = run(ws, "put", "parts", stdin=jl({"statement": "FX-1-6", "words": ["Figure 1 shows the clock."], "type": "information",
                                             "kind": None, "ground": None, "names": [], "reason": "r", "by": W}))
        self.refused(p, "SYR.R9")

    def test_offer_with_issue_not_deferred(self):
        ws = clean_ws()
        mutate(ws, lambda X, w: find(X["issues"], id="I-0004").update(acts=[], status="open"))
        build.git(ws, "tag", "-a", "fx-offer-2", "-m", "x")
        self.refused(release(ws, words="I approve scope all at fx-offer-2.", tag="fx-offer-2"), "I-0004 holds or proposes")

    def test_offer_without_third_reading_at_first_release(self):
        ws = clean_ws()
        (Path(ws) / "syr/records/readings/third-1.jsonl").unlink()
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "no third")
        build.git(ws, "tag", "-a", "fx-offer-3", "-m", "x")
        self.refused(release(ws, words="I approve scope all at fx-offer-3.", tag="fx-offer-3"), "SYR.R49")

    def test_release_words_without_tag_or_scope(self):
        ws = clean_ws()
        self.refused(release(ws, words="Looks good."), "do not name the revision")
        self.refused(release(ws, words="I approve fx-offer.", scope="section:1"), "do not name the scope")

    def test_release_on_missing_tag(self):
        ws = clean_ws()
        self.refused(release(ws, words="I approve all at fx-none.", tag="fx-none"), "no revision fx-none")

    def test_release_accepted_and_written_once(self):
        ws = clean_ws()
        p = release(ws)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("covers 2 requirements", p.stdout)

    def test_confirm_words_without_tag_or_rows(self):
        ws = clean_ws()
        (Path(ws) / "syr/inputs/c2.txt").write_text("I agree with your recommendation.")
        p = run(ws, "confirm", "--tag", "fx-v1", "--input", "c2.txt", "--span", "0:33", "--who", "pa", "--when", "d")
        self.refused(p, "do not name the revision")
        (Path(ws) / "syr/inputs/c3.txt").write_text("Fine for fx-v1.")
        p = run(ws, "confirm", "--tag", "fx-v1", "--input", "c3.txt", "--span", "0:15", "--who", "pa", "--when", "d")
        self.refused(p, "neither the rows nor")
        p = run(ws, "confirm", "--tag", "fx-v1", "--input", "c3.txt", "--span", "0:15", "--who", "pa", "--when", "d",
                "--rows", "REF input")
        self.refused(p, "do not name the rows")
        (Path(ws) / "syr/inputs/c4.txt").write_text("I confirm REF input at fx-v1.")
        p = run(ws, "confirm", "--tag", "fx-v1", "--input", "c4.txt", "--span", "0:29", "--who", "pa", "--when", "d",
                "--rows", "REF input")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_second_submit_of_a_reading(self):
        ws = clean_ws()
        p = run(ws, "reading", "packet", "source", "section:1.1", "--tag", "fx-offer")
        self.assertEqual(p.returncode, 0, p.stderr)
        rid = p.stdout.strip().splitlines()[-1]
        lines = jl({"item": "FX-1.1-1", "required": [], "undecided": []})
        p = run(ws, "reading", "submit", rid, "-", "--instance", "r9", "--model", "sonnet", stdin=lines)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.refused(run(ws, "reading", "submit", rid, "-", "--instance", "r9", "--model", "sonnet", stdin=lines), "written once")

    def test_answer_without_words(self):
        ws = clean_ws()
        self.refused(run(ws, "answer", "I-0001", "--input", "nothing.txt", "--span", "0:4", "--who", "pa", "--when", "d",
                         "--where", "chat"), "no such kept input")
        (Path(ws) / "syr/inputs/a2.txt").write_text("I-0001: chosen.")
        self.refused(run(ws, "answer", "I-0001", "--input", "a2.txt", "--span", "0:99", "--who", "pa", "--when", "d",
                         "--where", "chat"), "outside the kept input")
        self.refused(run(ws, "answer", "I-0001", "--input", "a2.txt", "--span", "0:15", "--who", "pa", "--when", "d",
                         "--where", "chat", "--deferral", ""), "disposes")
        self.refused(run(ws, "answer", "I-0001", "--input", "a2.txt", "--span", "0:15", "--who", "pa", "--when", "d",
                         "--where", "chat", "--deferral", "the review"), "not in the span")
        p = run(ws, "answer", "I-0001", "--input", "a2.txt", "--span", "0:15", "--who", "pa", "--when", "d", "--where", "chat")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(M.answer_words(store.load(ws)["ISS"]["I-0001"]), "I-0001: chosen.")
        self.refused(run(ws, "answer", "I-0001", "--input", "a2.txt", "--span", "0:15", "--who", "pa", "--when", "d",
                         "--where", "chat"), "already holds an answer")

    def test_answer_verbatim_with_a_typo(self):
        ws = clean_ws()
        words = "I-0001: chosen, teh FPGA is ours."
        (Path(ws) / "syr/inputs/a3.txt").write_text(words + "\n")
        p = run(ws, "answer", "I-0001", "--input", "a3.txt", "--span", f"0:{len(words)}", "--who", "pa", "--when", "d", "--where", "c")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(M.answer_words(store.load(ws)["ISS"]["I-0001"]), words)


class Put(unittest.TestCase):
    def test_put_requires_by_and_refuses_derived_state(self):
        ws = clean_ws()
        r = dict(store.load(ws)["REQ"]["R-0a01"])
        r.pop("by")
        p = run(ws, "put", "requirements", stdin=jl(r))
        self.assertIn("`by` with role, instance and model", p.stderr)
        r["by"] = W
        r["held"] = True
        p = run(ws, "put", "requirements", stdin=jl(r))
        self.assertIn("derived state", p.stderr)

    def test_put_sources_keeps_what_list_wrote(self):
        """L3 run, F-2b6e: the writer's A3 fields of a listed source do not erase its `file` and `sha256`."""
        ws = clean_ws()
        before = next(s for s in store.load(ws)["sources"] if s["id"] == "SRC-FX")
        p = run(ws, "put", "sources", stdin=jl({"id": "SRC-FX", "analysed": True, "marks": [], "by": W},
                                               {"id": "SRC-HELD", "analysed": False, "by": W}))
        self.assertEqual(p.returncode, 0, p.stderr)
        after = {s["id"]: s for s in store.load(ws)["sources"]}
        self.assertEqual((after["SRC-FX"]["file"], after["SRC-FX"]["sha256"]), (before["file"], before["sha256"]))
        self.assertEqual(after["SRC-FX"]["marks"], [])
        self.assertNotIn("file", after["SRC-HELD"])

    def test_a_row_is_withdrawn_only_by_an_applied_answer(self):
        """L3 run, F-cf2d; §4.2 rev 4 (G1-13): an answer withdraws a row; the row stays recorded, `withdrawn` with its issue,
        and leaves checks and views. A record of revision 3 (`dropped`) is read as `withdrawn` and flagged by K21."""
        ws = clean_ws()
        (Path(ws) / "syr/inputs/x.txt").write_text("drop it")
        mutate(ws, lambda X, w: X["issues"].append(new_issue(
            "I-0d0d", [{"ref": "context:clock source", "as": "question"}], question="Is the spare row a row?",
            acts=[{"act": "answer", "words": "drop it", "input": "x.txt", "span": [0, 7], "who": "PA", "when": "d", "where": "w"}])))
        row = dict(store.load(ws)["CTX"]["clock source"], status="withdrawn")
        p = run(ws, "put", "context", stdin=jl(row))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("only by applying an answer", p.stderr)
        p = run(ws, "put", "context", "--issue", "I-0d0d", "--activity", "A13", stdin=jl(dict(row, issue="I-0d0d")))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(store.load(ws)["CTX"]["clock source"]["status"], "withdrawn")
        R = store.load(ws)
        self.assertNotIn("clock source", [c["name"] for c in M.live_rows(R)["context"]])
        import checks as C
        self.assertIn(("I-0d0d", "context:clock source withdrawn"), C.run(ws, R)["K01"], "an issue not closed still asks")
        mutate(ws, lambda X, w: find(X["issues"], id="I-0d0d").update(status="closed", closed_how="applied"))
        self.assertEqual([x for x in C.run(ws, store.load(ws))["K01"] if x[0] == "I-0d0d"], [], "a closed issue may name it")
        mutate(ws, lambda X, w: find(X["context"], name="clock source").update(status="dropped"))
        R = store.load(ws)
        self.assertEqual(R["CTX"]["clock source"]["status"], "withdrawn")
        self.assertTrue(any("form of revision 3" in why for _, why in C.run(ws, R)["K21"]))

    def test_put_refuses_words_not_verbatim_and_answers(self):
        ws = clean_ws()
        p = run(ws, "put", "parts", stdin=jl({"statement": "FX-1-6", "words": ["Figure 1 shows a clock."], "type": "information",
                                             "by": W}))
        self.assertIn("not verbatim", p.stderr)
        i = dict(store.load(ws)["ISS"]["I-0001"])
        i["acts"] = [{"act": "answer", "words": "x"}]
        self.assertIn("is written by `answer` only", run(ws, "put", "issues", stdin=jl(i)).stderr)

    def test_put_refuses_requirement_on_unclassified_statement(self):
        ws = clean_ws()
        mutate(ws, lambda X, w: X.__setitem__("parts", [p for p in X["parts"] if p["statement"] != "FX-1-6"]))
        r = {"id": "R-0b01", "text": "The UNIT shall show the clock.", "method": "inspection", "answers": [], "withdrawn": None,
             "citations": [{"statement": "FX-1-6", "words": ["Figure 1 shows the clock."], "role": "from"}], "by": W}
        self.assertIn("not classified", run(ws, "put", "requirements", stdin=jl(r)).stderr)

    def test_put_writes_commits_and_reports(self):
        ws = clean_ws()
        p = run(ws, "put", "parts", stdin=jl({"statement": "FX-1-6", "words": ["Figure 1 shows the clock."], "type": "information",
                                             "kind": None, "ground": None, "names": [], "reason": "caption", "by": W}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("put parts: 1 records", p.stdout)
        self.assertIn("what remains:", p.stdout)
        self.assertIn("[A6] put parts: 1 records", build.git(ws, "log", "-1", "--format=%s"))

    def test_a13_names_the_issue(self):
        ws = clean_ws()
        r = dict(store.load(ws)["REQ"]["R-0a01"])
        self.assertIn("give --issue", run(ws, "put", "requirements", "--activity", "A13", stdin=jl(r)).stderr)
        p = run(ws, "put", "requirements", "--activity", "A13", "--issue", "I-0005", stdin=jl({**r, "answers": ["I-0005"]}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("[A13] apply I-0005", build.git(ws, "log", "-1", "--format=%s"))

    def test_withdrawn_requirement_is_not_rewritten(self):
        ws = clean_ws()
        r = dict(store.load(ws)["REQ"]["R-0a05"])
        r["withdrawn"] = None
        self.assertIn("nobody writes after a withdrawal", run(ws, "put", "requirements", stdin=jl(r)).stderr)

    def test_approved_text_changes_only_by_an_answer(self):
        ws = clean_ws()
        self.assertEqual(release(ws).returncode, 0)
        r = dict(store.load(ws)["REQ"]["R-0a01"])
        r["text"] = "The UNIT shall accept 10 MHz at the REF input."
        self.assertIn("SYR.R51", run(ws, "put", "requirements", stdin=jl(r)).stderr)

    def test_confirmed_row_changes_only_by_an_answer(self):
        ws = clean_ws()
        c = dict(store.load(ws)["CTX"]["REF input"])
        c["far_end"] = "antenna"
        self.assertIn("SYR.R15", run(ws, "put", "context", stdin=jl(c)).stderr)
        c = dict(store.load(ws)["CTX"]["REF input"])
        c["basis"] = c["basis"] + ["FX-1-5"]
        c["added_since_confirmation"] = ["FX-1-5"]
        self.assertEqual(run(ws, "put", "context", stdin=jl(c)).returncode, 0)

    def test_finding_kind(self):
        ws = clean_ws()
        f = {"id": "F-0001", "owner": "Method Engineering", "owner_id": "MF-99", "rule": "SYR.R14", "items": ["FX-1-5"],
             "what": "no field to depend on", "by": W}
        self.assertIn("owner None", run(ws, "put", "finding", stdin=jl({**f, "owner": None})).stderr)
        self.assertIn("derived state", run(ws, "put", "finding", stdin=jl({**f, "items_not_done": True})).stderr)
        self.assertIn("`by` with role", run(ws, "put", "finding", stdin=jl({**f, "by": {"role": "writer"}})).stderr)
        p = run(ws, "put", "finding", stdin=jl(f))
        self.assertEqual(p.returncode, 0, p.stderr)
        s = run(ws, "status")
        self.assertIn("findings on the process (apart, not issues): 1", s.stdout)
        self.assertIn("F-0001", s.stdout)
        self.assertEqual(store.load(ws)["issues"], store.load(ws, "fx-offer")["issues"])


MARK = "ZZMARKZZ"


class ParallelWriters(unittest.TestCase):
    def test_interleaved_writers_give_the_serial_result(self):
        """AE-01 T5 (evaluation A3): two writers on two units, puts interleaved, give the records and checks of the
        serial result; without the lock a put's read-modify-write loses the other writer's rows."""
        import subprocess
        import checks as C
        base = store.load(clean_ws())["parts"]
        unit_a = [dict(p, reason=f"a{i}") for i, p in enumerate(base) if p["statement"].startswith("FX-1-")]
        unit_b = [dict(p, reason=f"b{i}") for i, p in enumerate(base) if p["statement"].startswith("FX-1.1-")]
        # a put of parts replaces every part of the statements it names, so a writer puts a statement's parts together
        # (CA-1 brief, test failure 14: one put per part let the last lock holder decide which part of FX-1.1-2.1 stayed)
        def by_stmt(parts):
            g = {}
            for p in parts:
                g.setdefault(p["statement"], []).append(p)
            return list(g.values())
        ga, gb = by_stmt(unit_a), by_stmt(unit_b)
        rows = [r for pair in zip(ga, gb) for r in pair] + ga[len(gb):] + gb[len(ga):]
        self.assertTrue(unit_a and unit_b)
        self.assertTrue(any(len(g) > 1 for g in rows), "the fixture holds a statement with several parts")
        serial = clean_ws()
        for r in rows:
            self.assertEqual(run(serial, "put", "parts", stdin=jl(*r)).returncode, 0)
        par = clean_ws()
        tool = str(HERE.parents[1] / "tools/syr/syr.py")
        for _ in range(3):
            procs = [subprocess.Popen([sys.executable, tool, "put", "parts"], cwd=par, stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in rows]
            for pr, r in zip(procs, rows):
                pr.stdin.write(jl(*r))
                pr.stdin.close()
            for pr in procs:
                pr.wait()
                err = pr.stderr.read()
                pr.stdout.close()
                pr.stderr.close()
                self.assertEqual(pr.returncode, 0, err)
        key = lambda p: (p["statement"], json.dumps(p["words"]))  # noqa: E731
        Rs, Rp = store.load(serial), store.load(par)
        self.assertEqual(sorted(Rs["parts"], key=key), sorted(Rp["parts"], key=key))
        self.assertEqual(C.run(serial, Rs), C.run(par, Rp))
        self.assertEqual(store.git(par, "status", "--porcelain", "--", store.REC).strip(), "")


class ContextCompare(unittest.TestCase):
    def test_outside_element_side_and_far_end_form(self):
        """L4, F-a351: an outside element without a side is outside; a far end as a name or a list is the same."""
        R = {"context": [{"name": "DCU", "part": "outside", "side": None, "far_end": None},
                         {"name": "Mgmt", "part": "interface", "side": None, "far_end": "Manager SW"},
                         {"name": "Manager SW", "part": "outside"}]}
        rd = {"header": {"kind": "context"}, "results": [
            {"item": "DCU", "part": "outside", "side": "outside", "far_end": None},
            {"item": "Mgmt", "part": "interface", "far_end": ["Manager SW"]},
            {"item": "Manager SW", "part": "outside", "side": "outside"}]}
        self.assertEqual(RD.compare(None, R, rd), [])
        rd["results"][0]["side"] = "inside"
        self.assertEqual([d["difference"] for d in RD.compare(None, R, rd)], ["different side"])


class UnitScope(unittest.TestCase):
    def test_unit_scope_selects_the_unit_units_prints(self):
        """L4, F-4c8d: a unit as `units` prints it is a scope; a chapter split into units is not its whole chapter."""
        R = {"statements": [{"id": f"X-{sec}-{i}", "source": "SRC-X", "section": sec, "place": n * 10 + i}
                            for n, sec in enumerate(["1", "1.1", "1.2"]) for i in range(60)]}
        us = M.units(R)
        self.assertEqual([u["unit"] for u in us], ["1", "1.1", "1.2"])
        self.assertEqual(len(M.scope_stmts(R, "unit:1")), 60)
        self.assertEqual(len(M.scope_stmts(R, "SRC-X 1")), 60)
        self.assertEqual(len(M.scope_stmts(R, "section:1")), 180)
        with self.assertRaises(store.Refused):
            M.scope_stmts(R, "unit:9")


class Packets(unittest.TestCase):
    """B4: a distinct marker in every field the reading is not shown; the packet holds the shown fields and no marker."""

    def marked(self):
        ws = clean_ws()

        def f(X, w):
            for p in X["parts"]:
                p["reason"] = MARK + "-reason"
            find(X["context"], name="REF input")["why_not"] = MARK + "-why_not"
            X["context"].append({"name": "spare", "part": "outside", "basis": ["start:system_of_interest"], "status": "undecided",
                                 "issue": "I-0001", "by": W, "why_not": MARK + "-unconfirmed"})
            for r in X["requirements"]:
                r["method"] = MARK + "-method"
            find(X["issues"], id="I-0001")["question"] = MARK + "-issue-not-closed"
            find(X["issues"], id="I-0001")["analysis"] = MARK + "-analysis left open or deferred"
            find(X["issues"], id="I-0004")["question"] = MARK + "-the-hold"
            X["items"][0]["fact"] = MARK + "-other-reading"
            find(X["context"], name="clock source")["far_end"] = MARK + "-first-draft"
        mutate(ws, f)
        build.git(ws, "tag", "-a", "fx-mark", "-m", "m")
        return ws

    def packet(self, ws, kind, scope):
        p = run(ws, "reading", "packet", kind, scope, "--tag", "fx-mark")
        self.assertEqual(p.returncode, 0, p.stderr)
        rid = p.stdout.strip().splitlines()[-1]
        d = Path(ws) / "syr/packets" / rid
        return rid, d, (d / "packet.json").read_text(), (d / "README.md").read_text()

    def test_each_kind_holds_no_withheld_field(self):
        ws = self.marked()
        every = {"reason", "why_not", "unconfirmed", "method", "issue-not-closed", "analysis", "the-hold", "other-reading", "first-draft"}
        # a confirmed row is shown to the source reader with its confirmed fields; the first draft is withheld from the context reader only
        withheld = {"source": every - {"first-draft"}, "requirement": every, "figure": every, "context": every, "third": every}
        for kind, scope in (("source", "all"), ("requirement", "all"), ("figure", "all"), ("context", "all"), ("third", "ids:R-0a01,FX-1-2.1")):
            with self.subTest(kind=kind):
                rid, d, body, readme = self.packet(ws, kind, scope)
                for m in withheld[kind]:
                    self.assertNotIn(f"{MARK}-{m}", body)
                    self.assertNotIn(f"{MARK}-{m}", readme)
                self.assertIn(f"reading submit {rid} - --instance {rid}-reader --model opus", readme)
                self.assertIn("What is withheld from you", readme)

    def test_shown_fields_are_there(self):
        ws = self.marked()
        _, _, body, readme = self.packet(ws, "source", "all")
        b = json.loads(body)
        self.assertEqual(len(b["statements"]), 11)
        self.assertIn("REF input", [c["name"] for c in b["context"]])
        self.assertTrue(all("parts" not in s for s in b["statements"]))
        self.assertIn("### 7.3 Second readings", readme)
        _, _, body, _ = self.packet(ws, "requirement", "all")
        b = json.loads(body)
        r = find(b["requirements"], id="R-0a03")
        self.assertEqual(r["text"], "Where mode is A, the UNIT shall output at 5 dBm.")
        self.assertIn({"words": ["the UNIT outputs at 5 dBm"], "type": "requirement", "kind": None, "ground": "external need"},
                      r["cited"][0]["parts"])
        self.assertEqual([h["id"] for h in r["cited"][0]["under"]], ["FX-1-1", "FX-1.1-1"])
        self.assertNotIn("method", json.dumps(b))
        ra = run(ws, "reading", "packet", "requirement", "ids:R-0a01", "--tag", "fx-mark")
        self.assertEqual(ra.returncode, 0)

    def test_requirement_packet_shows_the_answers_it_cites(self):
        ws = clean_ws()
        mutate(ws, lambda X, w: find(X["requirements"], id="R-0a01").update(answers=["I-0005"]))
        build.git(ws, "tag", "-a", "fx-ans", "-m", "a")
        p = run(ws, "reading", "packet", "requirement", "ids:R-0a01", "--tag", "fx-ans")
        body = json.loads((Path(ws) / "syr/packets" / p.stdout.strip().splitlines()[-1] / "packet.json").read_text())
        self.assertEqual(body["requirements"][0]["answers"][0]["answer"], "I-0005: the reference is 10 MHz.")

    def test_submit_records_reader_and_packet(self):
        ws = clean_ws()
        rid = run(ws, "reading", "packet", "figure", "all", "--tag", "fx-offer").stdout.strip().splitlines()[-1]
        p = run(ws, "reading", "submit", rid, "-", "--instance", "f9", "--model", "sonnet",
                stdin=jl({"item": "FX-1-F1", "fact": "x", "labels": ["UNIT"], "sure": "yes"}))
        self.assertEqual(p.returncode, 0, p.stderr)
        h = next(rd["header"] for rd in store.load(ws)["readings"] if rd["header"]["reading"] == rid)
        self.assertEqual(h["by"], {"role": "figure-reader", "instance": "f9", "model": "sonnet"})
        self.assertEqual(h["revision"], store.resolve(ws, "fx-offer"))
        self.assertEqual(len(h["packet_sha256"]), 64)
        p = run(ws, "reading", "submit", "figure-77", "-", "--instance", "f9", "--model", "s", stdin=jl({"item": "x"}))
        self.assertIn("no packet", p.stderr)

    def test_figure_reading_listed_facts_read_one_per_line(self):
        """L3 run, figure-1: a line listing a figure's facts under `fact` is read as one line per fact."""
        ws = clean_ws()
        rev = build.git(ws, "rev-parse", "HEAD")
        f = {"fact": "a line joins", "labels": ["clock source", "UNIT"], "relation": "connection", "direction": "in", "sure": "yes"}
        build.reading(ws, "figure-9", "figure", rev, build.W, [{"item": "FX-1-F1", "fact": [f, dict(f, fact="x", sure="unsure: y")]}])
        rd = next(x for x in store.load(ws)["readings"] if x["header"]["reading"] == "figure-9")
        self.assertEqual([(r["item"], r["fact"]) for r in rd["results"]], [("FX-1-F1", "a line joins"), ("FX-1-F1", "x")])
        rid = run(ws, "reading", "packet", "figure", "all", "--tag", "fx-offer").stdout.strip().splitlines()[-1]
        self.assertIn("one line per fact read", (Path(ws) / "syr/packets" / rid / "README.md").read_text())

    def test_figure_compare_reads_only_its_figures(self):
        """L3 run, F-a2d7: a figure reading is compared with the items of its own figures only."""
        R = copy.deepcopy(store.load(clean_ws()))
        R["items"].append(dict(R["items"][0], figure="FX-9-F9", fact="other figure", sure="unsure: z"))
        rd = {"file": "x", "header": {"kind": "figure", "items": ["FX-1-F1"]},
              "results": [{**{k: v for k, v in R["items"][0].items() if k != "figure"}, "item": "FX-1-F1"}]}
        self.assertEqual(RD.compare(None, R, rd), [])

    def test_v2_batch_by_issue_ids(self):
        """L3 run: V2 of 42 blocks is 826 KB; a batch names its issues and keeps V2's order."""
        ws = clean_ws()
        import views as V
        mutate(ws, lambda X, w: X["issues"] + [X["issues"].append(new_issue(f"I-00e{n}", [{"ref": "R-0a01", "as": "question"}]))
                                               for n in range(3)])
        R = store.load(ws)
        alld = [d["issues"][0] for d in V.build(ws, R, "V2", "x")["decisions"]]
        self.assertEqual(len(alld), 4)
        pick = list(reversed(alld[:2]))
        v = V.build(ws, R, "V2", "x", "ids:" + ",".join(pick))
        self.assertEqual([d["issues"][0] for d in v["decisions"]], alld[:2])

    def test_context_reading_names_its_own_rows(self):
        """L3 run: the context reader drafts rows by name (README format); the packet cannot list them in advance."""
        ws = clean_ws()
        rid = run(ws, "reading", "packet", "context", "all", "--tag", "fx-offer").stdout.strip().splitlines()[-1]
        rows = jl({"item": "REF input", "part": "interface", "far_end": "clock source", "entries": [{"what": "10 MHz", "direction": "in"}]},
                  {"item": "clock source", "part": "outside"})
        p = run(ws, "reading", "submit", rid, "-", "--instance", "c9", "--model", "opus",
                stdin=jl({"item": "REF input", "part": "interface"}, {"item": "REF input", "part": "outside"}))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("twice", p.stderr)
        p = run(ws, "reading", "submit", rid, "-", "--instance", "c9", "--model", "opus", stdin=rows)
        self.assertEqual(p.returncode, 0, p.stderr)
        rd = next(x for x in store.load(ws)["readings"] if x["header"]["reading"] == rid)
        self.assertEqual([r["item"] for r in rd["results"]], ["REF input", "clock source"])


class Compare(unittest.TestCase):
    """B3: a known answer for every case of the column "A difference" of §7.3."""

    @classmethod
    def setUpClass(cls):
        cls.ws = clean_ws()

        def f(X, w):
            X["issues"].append({"id": "I-0010", "question": "q", "family": "f", "status": "closed", "closed_how": "applied",
                                "items": [{"ref": "FX-1-5", "words": ["uses an FPGA"], "as": "question"}], "proposes": None,
                                "analysis": "left open or deferred", "answer": build.answer(build.ANSWERS, "I-0005: the reference is 10 MHz.", None),
                                "by": W})
        cls.R = mutate(cls.ws, f)

    def source(self, results):
        rd = {"file": "x", "header": {"reading": "x", "kind": "source"}, "results": results}
        return [(d["item"], d["difference"], d["words"]) for d in RD.compare(self.ws, self.R, rd)]

    def test_reader_only(self):
        self.assertEqual(self.source([{"item": "FX-1-2.2", "required": [{"words": "driven by the clock source"}]}]),
                         [("FX-1-2.2", "required by the reader only", "driven by the clock source")])

    def test_writer_only(self):
        self.assertEqual(self.source([{"item": "FX-1-4", "required": [{"words": "5 dBm"}]}]),
                         [("FX-1-4", "required by the writer only", "Output power")])

    def test_reader_undecided(self):
        self.assertEqual(self.source([{"item": "FX-1-6", "required": [], "undecided": ["shows the clock"]}]),
                         [("FX-1-6", "the reader's undecided", "shows the clock")])

    def test_words_a_closed_issue_has_in_question(self):
        self.assertEqual(self.source([{"item": "FX-1-5", "required": [{"words": "uses an FPGA"}]}]),
                         [("FX-1-5", "words a closed issue has in question", "uses an FPGA")])

    def test_two_cuts_of_the_same_words_are_no_difference(self):
        self.assertEqual(self.source([{"item": "FX-1-2.1", "required": [{"words": "The UNIT shall accept"},
                                                                         {"words": "a 10 MHz reference at the REF input."}]}]), [])

    def test_requirement_reading_findings_and_method(self):
        rd = {"file": "x", "header": {"reading": "x", "kind": "requirement"},
              "results": [{"item": "R-0a01", "findings": [{"what": "lost", "words": "10 MHz"}], "method": "demonstration"},
                          {"item": "R-0a03", "findings": [], "method": "test"}]}
        d = RD.compare(self.ws, self.R, rd)
        self.assertEqual([(x["item"], x["difference"]) for x in d],
                         [("R-0a01", "lost"), ("R-0a01", "method: writer test, reader demonstration")])

    def test_figure_reading_same_item_and_unsure(self):
        rd = {"file": "x", "header": {"reading": "x", "kind": "figure"},
              "results": [{"item": "FX-1-F1", "fact": "a line joins", "labels": ["clock source", "UNIT"], "relation": "connection",
                           "direction": "in", "sure": "yes"}]}
        self.assertEqual(RD.compare(self.ws, self.R, rd), [])
        rd["results"][0]["sure"] = "unsure: no arrow"
        self.assertEqual([x["difference"] for x in RD.compare(self.ws, self.R, rd)], ["unsure in a reading"])
        rd["results"][0]["direction"] = "out"
        self.assertEqual(sorted(x["difference"] for x in RD.compare(self.ws, self.R, rd)), ["one reading only", "one reading only"])

    def test_context_draft(self):
        rows = [{"item": c["name"], "far_end": c.get("far_end"), "side": c.get("side"), "entries": c.get("entries")} for c in self.R["context"]]
        rd = {"file": "x", "header": {"kind": "context"}, "results": rows}
        self.assertEqual(RD.compare(self.ws, self.R, rd), [])
        rows[0] = {**rows[0], "entries": [{"what": "10 MHz", "direction": "in"}, {"what": "reference", "direction": "in"}]}
        self.assertEqual(RD.compare(self.ws, self.R, rd), [], "another cut of one row's entries is none")
        rows[0] = {**rows[0], "far_end": "antenna"}
        rows.append({"item": "power supply"})
        self.assertEqual(sorted(x["difference"] for x in RD.compare(self.ws, self.R, rd)), ["different far_end", "row in one draft only"])


    def test_context_draft_names_through_other_names(self):
        """L3 run: a row of the second draft under a name draft 1 records as the same is the same row; far ends too."""
        R = copy.deepcopy(self.R)
        ref = next(c for c in R["context"] if c["name"] == "REF input")
        ref["other_names"] = [{"name": "REF connector input", "sameness": "FX-1-2.1"}]
        src = next(c for c in R["context"] if c["name"] == "clock source")
        src["other_names"] = [{"name": "reference oscillator", "sameness": "unsure: I-0001"}]
        rows = [{"item": c["name"], "far_end": c.get("far_end"), "side": c.get("side"), "entries": c.get("entries")} for c in R["context"]]
        rows[[r["item"] for r in rows].index("REF input")]["item"] = "REF connector input"
        rd = {"file": "x", "header": {"kind": "context"}, "results": rows}
        self.assertEqual(RD.compare(self.ws, R, rd), [])
        rows[[r["item"] for r in rows].index("REF connector input")]["far_end"] = "reference oscillator"
        self.assertEqual([x["difference"] for x in RD.compare(self.ws, R, rd)], ["different far_end"], "an unsure name is not the same")


class Audit(unittest.TestCase):
    def transcript(self, calls):
        f = tempfile.NamedTemporaryFile("w", suffix=".jsonl", delete=False)
        for name, inp in calls:
            f.write(json.dumps({"message": {"content": [{"type": "tool_use", "name": name, "input": inp}]}}) + "\n")
        f.close()
        return f.name

    def test_reader_outside_its_packet(self):
        ws = clean_ws()
        pk = Path(ws) / "syr/packets/source-1"
        pk.mkdir(parents=True)
        ok = self.transcript([("Read", {"file_path": str(pk / "packet.json")}), ("Read", {"file_path": str(pk / "README.md")}),
                              ("Bash", {"command": "python3 tools/syr/syr.py reading submit source-1 - < /dev/stdin"})])
        p = run(ws, "audit", ok, str(pk), "--role", "reader")
        self.assertEqual(p.returncode, 0, p.stdout)
        self.assertIn("0 breaches", p.stdout)
        bad = self.transcript([("Read", {"file_path": str(pk / "packet.json")}),
                               ("Read", {"file_path": str(Path(ws) / "syr/records/parts.jsonl")}),
                               ("Bash", {"command": f"cat {ws}/syr/records/issues.jsonl"})])
        p = run(ws, "audit-reader", bad, str(pk))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("2 breaches", p.stdout)

    def test_reader_paths_are_real_paths_and_work_is_inside(self):
        """T-12 (T4 on the L3 records, TC-10): slashes in text are no path; the packet's work/ is inside; /tmp is not."""
        ws = clean_ws()
        pk = Path(ws) / "syr/packets/source-1"
        pk.mkdir(parents=True)
        ok = self.transcript([("Bash", {"command": f"mkdir -p {pk}/work && cat > {pk}/work/a.py <<'E'\nx = 'ADC/DAC and T0/R0'\nE"}),
                              ("Write", {"file_path": str(pk / "work" / "result.jsonl")}),
                              ("Bash", {"command": f"cd {ws} && python3 /x/tools/syr/syr.py reading submit source-1 - < {pk}/work/result.jsonl"})])
        p = run(ws, "audit", ok, str(pk), "--role", "reader")
        self.assertIn("0 breaches", p.stdout, p.stdout)
        bad = self.transcript([("Bash", {"command": "mkdir -p /tmp/rr && python3 /tmp/rr/show.py"}),
                               ("Bash", {"command": "cd .. && cat syr/records/parts.jsonl"}),
                               ("Read", {"file_path": str(Path(ws) / "syr/packets/source-2/packet.json")})])
        p = run(ws, "audit", bad, str(pk), "--role", "reader")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("scratch", p.stdout)
        self.assertIn("syr/records/parts.jsonl", p.stdout)
        self.assertIn("source-2", p.stdout)

    def test_writer_script_reading_records_is_no_breach(self):
        """T-12: a script that reads the records is not a write; a script that opens them for writing is."""
        ws = clean_ws()
        ok = self.transcript([("Bash", {"command": "cat > /tmp/g.py <<'E'\nimport json\nrows=[json.loads(l) for l in open('syr/records/parts.jsonl')]\nE\npython3 /tmp/g.py > /tmp/out.txt"})])
        p = run(ws, "audit", ok, "--role", "writer")
        self.assertIn("0 breaches", p.stdout, p.stdout)
        bad = self.transcript([("Bash", {"command": "python3 - <<'E'\nopen('syr/records/parts.jsonl', 'a').write('{}')\nE"})])
        p = run(ws, "audit", bad, "--role", "writer")
        self.assertIn("1 breaches", p.stdout, p.stdout)

    def test_packet_has_a_work_directory(self):
        ws = clean_ws()
        p = run(ws, "reading", "packet", "source", "section:1.1", "--tag", "fx-offer")
        self.assertEqual(p.returncode, 0, p.stderr)
        d = Path(ws) / "syr/packets" / p.stdout.strip().splitlines()[-1]
        self.assertTrue((d / "work").is_dir())
        self.assertIn("`work/`", (d / "README.md").read_text(encoding="utf-8"))

    def test_writer_writes_only_through_the_tool(self):
        ws = clean_ws()
        ok = self.transcript([("Bash", {"command": "python3 syr.py sel name 'REF input'"}),
                              ("Bash", {"command": "python3 syr.py put parts < /tmp/p.jsonl"})])
        p = run(ws, "audit", ok, "--role", "writer")
        self.assertIn("0 breaches; 1 selections", p.stdout)
        bad = self.transcript([("Edit", {"file_path": "syr/records/parts.jsonl"}),
                               ("Bash", {"command": "echo '{}' >> syr/records/issues.jsonl"})])
        p = run(ws, "audit", bad, "--role", "writer")
        self.assertIn("2 breaches", p.stdout)


class ViewsHistoryAndMore(unittest.TestCase):
    """EC-05 on the fixture; check --history (SYR.R39); rules; sample; tag; units; selections."""

    def test_views_state_before_text_and_deterministic(self):
        ws = clean_ws()
        for v in ("V1", "V2", "V3", "V4", "V5", "V6"):
            with self.subTest(view=v):
                a = run(ws, "view", v, "--tag", "fx-offer", "--format", "json")
                b = run(ws, "view", v, "--tag", "fx-offer", "--format", "json")
                self.assertEqual(a.returncode, 0, a.stderr)
                self.assertEqual(a.stdout, b.stdout)
                j = json.loads(a.stdout)
                self.assertEqual(j["revision"], store.resolve(ws, "fx-offer"))  # the full identifier (§9.2, G1-17)
                self.assertEqual(j["methodology"], build.METH)
                self.assertIn("count", j)
        v3 = json.loads(run(ws, "view", "V3", "--tag", "fx-offer", "--format", "json").stdout)
        ids = [r["id"] for s in v3["sections"] for r in s["requirements"]]
        self.assertEqual(sorted(ids), ["R-0a01", "R-0a02", "R-0a03"])  # no proposal among the set (SYR.R27)
        self.assertEqual(v3["count"], 3)
        md = run(ws, "view", "V3", "--tag", "fx-offer").stdout
        self.assertIn("- **held by I-0004** · R-0a02 · The output power", md)  # state before text (SYR.R41)
        v2 = json.loads(run(ws, "view", "V2", "--tag", "fx-offer", "--format", "json").stdout)
        self.assertEqual(v2["count"], 1)  # the deferred issues are listed apart, not put (§9.3 V2)
        self.assertEqual([d["issues"] for d in v2["decisions"]], [["I-0001"]])
        self.assertEqual([x["issue"] for x in v2["apart"]["deferred"]], ["I-0002", "I-0003", "I-0004"])
        self.assertTrue(all(w["resolves"] for d in v2["decisions"] for b in d["blocks"] for w in b["words"]))
        v6 = json.loads(run(ws, "view", "V6", "--tag", "fx-offer", "--format", "json").stdout)
        self.assertEqual(v6["count"], len(v6["items"]))
        self.assertEqual({r["id"] for r in v6["items"]}, {"R-0a01", "R-0a02", "R-0a03", "I-0005"})
        v5 = json.loads(run(ws, "view", "V5", "--tag", "fx-offer", "--format", "json").stdout)
        self.assertEqual(v5["count"], 0)
        self.assertEqual(v5["counts"]["proposed"], 1)
        v1 = json.loads(run(ws, "view", "V1", "--tag", "fx-offer", "--format", "json").stdout)
        self.assertEqual(v1["per_interface"]["REF input"], {"interface characteristics": 1, "external constraints": 0,
                                                            "assumptions": 0, "requirement parts": 1, "reading items": 0,
                                                            "requirements citing them": 1})  # §9.3 V1, by count (G1-03)

    def test_v6_after_a_release(self):
        ws = clean_ws()
        self.assertEqual(release(ws).returncode, 0)
        mutate(ws, lambda X, w: find(X["requirements"], id="R-0a01").update(text="The UNIT shall accept a 10 MHz reference."))
        build.git(ws, "tag", "-a", "fx-later", "-m", "l")
        v6 = json.loads(run(ws, "view", "V6", "--tag", "fx-later", "--format", "json").stdout)
        self.assertEqual(find(v6["items"], id="R-0a01")["change"], "changed in text or method")
        self.assertNotIn("R-0a03", [r["id"] for r in v6["items"]])

    def test_check_history(self):
        ws = clean_ws()
        p = run(ws, "check", "--history")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("0 with no check result computable", p.stdout)
        (Path(ws) / "syr/records/parts.jsonl").write_text("{not json\n")
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "broken")
        p = run(ws, "check", "--history")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("1 with no check result computable", p.stdout)

    def test_rules_per_role(self):
        ws = clean_ws()
        p = run(ws, "rules", "requirement-reader")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("### 6.3 Formulation", p.stdout)
        self.assertIn("### 7.3 Second readings", p.stdout)
        self.assertNotIn("### 5.4 Figures", p.stdout)
        self.assertNotEqual(run(ws, "rules", "judge").returncode, 0)

    def test_sample_is_drawn_by_the_procedure(self):
        ws = clean_ws()
        a = run(ws, "sample", "--seed", "fx-offer", "--req", "2", "--stmt", "3")
        self.assertEqual(a.stdout, run(ws, "sample", "--seed", "fx-offer", "--req", "2", "--stmt", "3").stdout)
        j = json.loads(a.stdout.split("\n", 1)[1])
        self.assertEqual((len(j["requirements"]), len(j["statements"])), (2, 3))

    def test_tag_never_moved(self):
        ws = clean_ws()
        self.assertEqual(run(ws, "tag", "fx-new").returncode, 0)
        self.assertIn("never moved", run(ws, "tag", "fx-new").stderr)

    def test_selections_state_their_count(self):
        ws = clean_ws()
        for args, count in ((("sel", "1", "FX-1-4"), "1 items"), (("sel", "section", "1.1"), "3 items"),
                            (("sel", "name", "REF input"), "3 items"), (("sel", "7"), "0 items"), (("sel", "reverse"), "items"),
                            (("sel", "req", "R-0a03"), "1 items"), (("sel", "issue", "I-0004"), "1 items")):
            with self.subTest(args=args):
                p = run(ws, *args)
                self.assertEqual(p.returncode, 0, p.stderr)
                self.assertIn(count, p.stdout.splitlines()[0])
        p = run(ws, "sel", "name", "UNI")
        self.assertIn("0 items", p.stdout.splitlines()[0])  # whole word or token, never a substring of "UNIT"
        self.assertNotEqual(run(ws, "sel", "9", "x").returncode, 0)

    def test_init_and_list_rerun(self):
        d = Path(tempfile.mkdtemp()) / "w"
        d.mkdir()
        build.git(d, "init", "-q")
        build.git(d, "config", "user.email", "t@t")
        build.git(d, "config", "user.name", "t")
        self.assertEqual(run(d, "init", "--methodology", "9e3275f").returncode, 0)
        self.assertNotEqual(run(d, "init", "--methodology", "9e3275f").returncode, 0)
        src = HERE / "fixtures/doc.html"
        p = run(d, "list", str(src), "--id", "SRC-FX", "--prefix", "FX")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("SRC-FX: 11 statements (1 figures)", p.stdout)
        first = (d / "syr/records/statements.jsonl").read_bytes()
        p = run(d, "list", str(src), "--id", "SRC-FX", "--prefix", "FX")
        self.assertIn("kept 11; Text changed 0", p.stdout)
        self.assertEqual(first, (d / "syr/records/statements.jsonl").read_bytes())
        changed = d / "doc2.html"
        changed.write_text(src.read_text().replace("FPGA to process", "FPGA to handle"))
        p = run(d, "list", str(changed), "--id", "SRC-FX", "--prefix", "FX")
        self.assertIn("Text changed 1", p.stdout)
        self.assertIn("changed FX-1-5", p.stdout)
        bad = d / "bad.html"
        bad.write_text("<ul><li>a<p>b</li></ul>")
        self.assertNotEqual(run(d, "list", str(bad), "--id", "SRC-B").returncode, 0)


if __name__ == "__main__":
    unittest.main()


class Settlement(unittest.TestCase):
    """U11, U12: the settlement of each difference of §7.3 "A difference" is written through `put` by the writer; `check`
    (K23) fails until each difference has its settlement recorded and the records show it, and passes after."""

    def k23(self, ws):
        p = run(ws, "check", "--json")
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads(p.stdout)["K23"]["failures"]

    def put(self, ws, kind, *rows, extra=()):
        p = run(ws, "put", kind, *extra, stdin=jl(*rows))
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_source_reading_settlement(self):
        ws = clean_ws()
        mutate(ws, lambda X, w: X["issues"].append({
            "id": "I-0010", "question": "q", "family": "f", "status": "closed", "closed_how": "nothing in question",
            "items": [{"ref": "FX-1-5", "words": ["uses an FPGA"], "as": "question"}], "proposes": [], "closed_on": ["FX-1-5"],
            "analysis": "left open or deferred", "acts": [], "by": W}))
        rev = build.git(ws, "rev-parse", "HEAD")
        build.reading(ws, "source-2", "source", rev, build.SR, [
            {"item": "FX-1-2.2", "required": [{"words": "driven by the clock source", "entity": "REF input"}], "undecided": []},
            {"item": "FX-1-4", "required": [{"words": "5 dBm"}], "undecided": []},
            {"item": "FX-1-6", "required": [], "undecided": ["shows the clock"]},
            {"item": "FX-1-5", "required": [{"words": "uses an FPGA"}], "undecided": []}])
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "source-2")
        f = self.k23(ws)
        self.assertEqual(sorted((x[0], x[1].split(" — ")[-1]) for x in f), [
            ("FX-1-2.2", "no settlement recorded"), ("FX-1-4", "no settlement recorded"),
            ("FX-1-5", "no settlement recorded"), ("FX-1-6", "no settlement recorded")])
        S = lambda item, diff, settled: {"reading": "source-2", "item": item, "difference": diff, "settled": settled, "by": W}
        self.put(ws, "settlements",
                 S("FX-1-2.2", "required by the reader only: driven by the clock source", "part added"),
                 S("FX-1-4", "required by the writer only: Output power", "writer part kept"),
                 S("FX-1-6", "the reader's undecided: shows the clock", "open part, issue I-0011"),
                 S("FX-1-5", "words a closed issue has in question: uses an FPGA", "by I-0010, lookup"), extra=("--activity", "A7"))
        f = {x[0]: x[1].split(" — ")[-1] for x in self.k23(ws)}
        self.assertEqual(f, {"FX-1-2.2": "no requirement part on these words marked as added by the reading",
                             "FX-1-6": "no `open` part on these words"})
        # reader-only: the requirement part added, marked; the writer's context part on the same words not yet cut
        self.put(ws, "parts", {"statement": "FX-1-2.2", "words": ["The REF input is driven by the clock source."], "type": "context",
                               "kind": "interface characteristic", "names": ["REF input"], "by": W},
                 {"statement": "FX-1-2.2", "words": ["driven by the clock source"], "type": "requirement", "ground": "external need",
                  "names": ["REF input"], "added_by_reading": "source-2", "by": W})
        f = {x[0]: x[1].split(" — ")[-1] for x in self.k23(ws)}
        self.assertEqual(f["FX-1-2.2"], "the writer's part of another type on these words is not cut")
        self.put(ws, "parts", {"statement": "FX-1-2.2", "words": ["The REF input is"], "type": "context",
                               "kind": "interface characteristic", "names": ["REF input"], "by": W},
                 {"statement": "FX-1-2.2", "words": ["driven by the clock source"], "type": "requirement", "ground": "external need",
                  "names": ["REF input"], "added_by_reading": "source-2", "by": W})
        # undecided: an `open` part, then its issue
        self.put(ws, "parts", {"statement": "FX-1-6", "words": ["Figure 1"], "type": "information", "by": W},
                 {"statement": "FX-1-6", "words": ["shows the clock"], "type": "open", "by": W})
        self.assertEqual({x[0]: x[1].split(" — ")[-1] for x in self.k23(ws)},
                         {"FX-1-6": "the `open` part has no issue that is not closed"})
        self.put(ws, "issues", {"id": "I-0011", "question": "What does the figure show of the clock?", "family": "undecided by the reading",
                                "items": [{"ref": "FX-1-6", "words": ["shows the clock"], "as": "question"}], "status": "open",
                                "analysis": "(a) context; (b) left open or deferred. Recommendation: (b).",
                                **ADM, "closed_how": None, "proposes": [], "by": W})
        self.assertEqual(self.k23(ws), [])
        # writer-only words are removed only by an answer
        self.put(ws, "parts", {"statement": "FX-1-4", "words": ["5 dBm"], "type": "requirement", "ground": "external need",
                               "names": ["RF output"], "by": W}, {"statement": "FX-1-4", "words": ["Output power"], "type": "information", "by": W})
        self.assertEqual({x[0]: x[1].split(" — ")[-1] for x in self.k23(ws)},
                         {"FX-1-4": "the writer's requirement part removed without an answer"})

    def test_requirement_reading_settlement(self):
        ws = clean_ws()
        rev = build.git(ws, "rev-parse", "HEAD")
        build.reading(ws, "requirement-2", "requirement", rev, build.QR,
                      [{"item": "R-0a01", "findings": [{"what": "lost", "words": "at the REF input"}], "method": "test"}])
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "requirement-2")
        self.assertEqual(len(self.k23(ws)), 1)
        S = {"reading": "requirement-2", "item": "R-0a01", "difference": "lost: at the REF input", "by": W}
        self.put(ws, "settlements", {**S, "settled": "issue I-0001"}, extra=("--activity", "A9"))
        self.assertIn("I-0001 does not name R-0a01", self.k23(ws)[0][1])
        self.put(ws, "issues", {"id": "I-0012", "question": "Both texts of R-0a01?", "family": "requirement reading",
                                "items": [{"ref": "R-0a01", "as": "question"}], "status": "open",
                                "analysis": "(a) first text; (b) second text; (c) left open or deferred. Recommendation: (c).",
                                **ADM, "closed_how": None, "proposes": [], "by": W})
        self.put(ws, "settlements", {**S, "settled": "issue I-0012"}, extra=("--activity", "A9"))
        self.assertEqual(self.k23(ws), [])


class Release(unittest.TestCase):
    """§11.2: exceptions; an approved requirement held after the release is outside it; closures without an answer in V6."""

    def test_exception_not_covered(self):
        ws = clean_ws()
        p = release(ws, words="I approve scope all at fx-offer, except R-0a03.", extra=("--except", "R-0a03"))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("covers 1 requirements", p.stdout)
        import model as M
        self.assertEqual(set(M.approved(str(ws), store.load(ws))), {"R-0a01"})

    def test_exception_not_in_the_words_refused(self):
        ws = clean_ws()
        self.assertIn("not in the authority's words", release(ws, extra=("--except", "R-0a03")).stderr)

    def test_held_after_release_is_outside_and_listed(self):
        ws = clean_ws()
        self.assertEqual(release(ws).returncode, 0)
        mutate(ws, lambda X, w: X["issues"].append(new_issue("I-000b", [{"ref": "R-0a01", "as": "question"}])))
        import model as M
        self.assertEqual(set(M.approved(str(ws), store.load(ws))), {"R-0a03"})
        build.git(ws, "tag", "-a", "fx-held", "-m", "h")
        v6 = json.loads(run(ws, "view", "V6", "--tag", "fx-held", "--format", "json").stdout)
        self.assertEqual(find(v6["items"], id="R-0a01")["change"], "newly held")

    def test_closures_without_an_answer_in_v6(self):
        ws = clean_ws()
        for how in ("source answers", "same items", "nothing in question"):
            with self.subTest(closed_how=how):
                mutate(ws, lambda X, w: find(X["issues"], id="I-0001").update(status="closed", closed_how=how, closed_on=["FX-1-5"]))
                build.git(ws, "tag", "-a", f"fx-{how.replace(' ', '-')}", "-m", how)
                v6 = json.loads(run(ws, "view", "V6", "--tag", f"fx-{how.replace(' ', '-')}", "--format", "json").stdout)
                x = find(v6["items"], id="I-0001")
                self.assertEqual((x["state"], x["change"], x["rests_on"]), ("closed", f"closed without an answer: {how}", ["FX-1-5"]))
