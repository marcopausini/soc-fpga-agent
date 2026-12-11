"""EC-02 (a seeded defect per derivable check) and EC-03 (derived states, coverage, currency, completion) on the fixture."""
import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures"))
sys.path.insert(0, str(HERE.parents[1] / "tools" / "syr"))
import build  # noqa: E402
import checks as C  # noqa: E402
import model as M  # noqa: E402
import readings as RD  # noqa: E402
import store  # noqa: E402
import syr  # noqa: E402

_CLEAN = None


def clean_ws():
    """A fresh copy of the clean fixture (built once per run)."""
    global _CLEAN
    if _CLEAN is None:
        _CLEAN = tempfile.mkdtemp(prefix="syr-clean-")
        build.build(_CLEAN)
    d = tempfile.mkdtemp(prefix="syr-t-")
    shutil.copytree(Path(_CLEAN) / "ws", Path(d) / "ws")
    return Path(d) / "ws"


def mutate(ws, fn, msg="mutant"):
    R = store.load(ws)
    X = {k: copy.deepcopy(R[k]) for k in store.FILES}
    fn(X, ws)
    build.write_all(ws, X)
    build.git(ws, "add", "-A")
    build.git(ws, "commit", "-q", "--allow-empty", "-m", msg)
    return store.load(ws)


def find(rows, **kv):
    return next(r for r in rows if all(r.get(k) == v for k, v in kv.items()))


def failing(ws, R=None, scope=None):
    R = R or store.load(ws)
    return {k for k, v in C.run(ws, R, scope, history_ids=C.history_ids(ws)).items() if v}


# one mutant per derivable check, each named after the check it targets
def m_K01(X, ws): find(X["requirements"], id="R-0a01")["answers"] = ["I-ffff"]
def m_K02(X, ws): find(X["parts"], statement="FX-1-2.2")["words"] = ["The REF input is driven by a clock source."]
def m_K03(X, ws): X["requirements"] = [r for r in X["requirements"] if r["id"] != "R-0a05"]
def m_K04(X, ws):
    p = find(X["parts"], statement="FX-1-2.2")
    p.update(type="requirement", kind=None, ground="external need", names=["REF input"])
def m_K05(X, ws): find(X["requirements"], id="R-0a01")["citations"].append(
    {"statement": "FX-1-2.2", "words": ["The REF input is driven by the clock source."], "role": "from"})
def m_K06(X, ws): find(X["parts"], statement="FX-1-4").update(ground="imposed", names=[])
def m_K07(X, ws): find(X["parts"], statement="FX-1-6").update(type="open")
def m_K08(X, ws): find(X["context"], name="REF input")["far_end"] = None
def m_K09(X, ws):
    find(X["context"], name="RF output")["status"] = "undecided"
    X["issues"].append(new_issue("I-0007", [{"ref": "context:RF output.port", "as": "question"}], question="Which port?"))
def m_K10(X, ws):
    i = copy.deepcopy(find(X["issues"], id="I-0003"))
    i.update(id="I-0008", acts=[], status="open")
    X["issues"].append(i)
def m_K11(X, ws): find(X["requirements"], id="R-0a01")["text"] = "The UNIT shall accept a 10 MHz reference at the ⟨REF input: I-0001⟩."
def m_K12(X, ws): find(X["issues"], id="I-0001")["recommended"]["rationale"] = ""
def m_K13(X, ws): find(X["requirements"], id="R-0a01")["text"] = "The UNIT shall accept a 10 MHz reference at the REF input and shall lock."
def m_K14(X, ws): find(X["requirements"], id="R-0a02")["text"] = "The output power of the UNIT shall be 5 dBm as R-0a03."
def m_K15(X, ws):
    p = Path(ws) / "syr/records/readings/source-1.jsonl"
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    rows[0]["by"]["instance"] = "w1"
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
def m_K16(X, ws): X["names"] = [n for n in X["names"] if n["name"] != "Output power"]
def m_K17(X, ws): X["sources"][0]["superseded_by"] = "SRC-FX2"
def m_K18(X, ws): find(X["issues"], id="I-0002")["acts"][0]["words"] = "I-0002: defer the hardware review."
def m_K19(X, ws): X["approvals"][0]["tag"] = "fx-read"
def m_K20(X, ws): del find(X["issues"], id="I-0001")["admissible"][0]["changes"]  # an answer without what it changes
def m_K21(X, ws): find(X["parts"], statement="FX-1-1")["type"] = "maybe"
def m_K23(X, ws):
    p = Path(ws) / "syr/records/readings/source-1.jsonl"
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    next(r for r in rows if r.get("item") == "FX-1-6")["undecided"] = ["shows the clock"]
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))
def m_K24(X, ws): find(X["issues"], id="I-0005")["dispositions"] = []
def m_K25(X, ws): find(X["issues"], id="I-0002")["acts"][0]["conditions"] = []
def m_K26(X, ws): X["findings"].append({"id": "F-0001", "owner": "Method Engineering", "owner_id": "", "rule": "§5.2",
                                        "what": "w", "items": ["FX-1-5"], "by": build.W})
def m_K27(X, ws): X["start"][0]["revision"] = "6860ab8"
def m_K28(X, ws):
    p = Path(ws) / "syr/records/readings/source-1.jsonl"
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    rows[0]["occasion"] = {"kind": "verification failed"}
    p.write_text("".join(json.dumps(r) + "\n" for r in rows))


def new_issue(iid, items, status="open", question="q", **kw):
    """An issue in the form of revision 4 with no act: admissible answers, one marked open, the recommendation (§8.1)."""
    i = {"id": iid, "question": question, "family": "f", "who_can_answer": "HW lead", "items": items, "status": status,
         "analysis": "the agent's analysis",
         "admissible": [{"label": "a", "text": "a value", "changes": [{"ref": items[0]["ref"], "how": "nothing"}], "open": False},
                        {"label": "b", "text": build.DEFER, "changes": [{"ref": items[0]["ref"], "how": "nothing"}], "open": True}],
         "recommended": {"label": "b", "rationale": "r"}, "acts": [], "closed_how": None, "proposes": [], "by": build.W}
    i.update(kw)
    return i


def m_K22(X, ws):
    p = Path(ws) / "sources/doc.html"
    p.write_text(p.read_text().replace("FPGA to process", "FPGA to handle"))


class EC02Checks(unittest.TestCase):
    def test_clean_fixture_passes_every_check(self):
        ws = clean_ws()
        self.assertEqual(failing(ws), set())

    def test_every_check_has_a_mutant(self):
        self.assertEqual(sorted(C.CHECKS), sorted(k[2:] for k in globals() if k.startswith("m_K")))

    def test_each_mutant_fails_its_check(self):
        for k in sorted(C.CHECKS):
            with self.subTest(check=k):
                ws = clean_ws()
                R = mutate(ws, globals()["m_" + k], f"mutant {k}")
                f = failing(ws, R)
                self.assertIn(k, f)
                self.assertEqual(f, {k}, f"mutant {k} also fails {f - {k}}")


class EC03States(unittest.TestCase):
    """One fixture per rule of §3.3, §3.4, per currency trigger of §7.3 and per completion level of §10, with its answer."""

    @classmethod
    def setUpClass(cls):
        cls.ws = clean_ws()
        cls.R = store.load(cls.ws)

    def held_after(self, issue_items, status="open"):
        ws = clean_ws()

        def f(X, ws):
            X["issues"].append(new_issue("I-0009", issue_items, status,
                                         **({"closed_how": "nothing in question"} if status == "closed" else {})))
        R = mutate(ws, f)
        return {r for r, iids in M.held(R).items() if "I-0009" in iids}

    def test_held_by_requirement_in_question(self):
        self.assertEqual(self.held_after([{"ref": "R-0a01", "as": "question"}]), {"R-0a01"})

    def test_held_by_cited_words(self):
        self.assertEqual(self.held_after([{"ref": "FX-1.1-2.1", "words": ["5 dBm"], "as": "question"}]), {"R-0a03", "R-0a04"})

    def test_held_by_words_a_with_citation_cites(self):
        self.assertEqual(self.held_after([{"ref": "FX-1.1-2.1", "words": ["In mode A"], "as": "question"}]), {"R-0a03"})

    def test_not_held_by_an_uncited_statement(self):
        self.assertEqual(self.held_after([{"ref": "FX-1-2.2", "words": ["clock source"], "as": "question"}]), set())

    def test_held_by_context_row(self):
        self.assertEqual(self.held_after([{"ref": "context:REF input", "as": "question"}]), {"R-0a01"})

    def test_stated_port_in_question_holds_none(self):
        self.assertEqual(self.held_after([{"ref": "context:REF input.port", "as": "question"}]), set())

    def test_not_stated_port_and_far_end_hold_none(self):
        ws = clean_ws()

        def f(X, w):
            find(X["context"], name="REF input").update(port="not stated", far_end="not stated")
            X["issues"].append(new_issue("I-0009", [{"ref": "context:REF input.port", "as": "question"},
                                                    {"ref": "context:REF input.far_end", "as": "question"}],
                                         question="Which port and far end?"))
        R = mutate(ws, f)
        self.assertNotIn("I-0009", [i for v in M.held(R).values() for i in v])
        self.assertEqual(C.run(ws, R)["K07"], [])  # each `not stated` field carries its issue

    def test_held_by_entry_direction(self):
        self.assertEqual(self.held_after([{"ref": "context:REF input.entries", "as": "question"}]), {"R-0a01"})

    def test_candidate_state(self):
        import views as V
        H, P, A = M.held(self.R), M.proposed(self.R), M.approved(self.ws, self.R)
        st = {r["id"]: V.state_of(self.R, r, H, P, A) for r in self.R["requirements"]}
        self.assertEqual(st, {"R-0a01": "candidate", "R-0a02": "held by I-0004", "R-0a03": "candidate", "R-0a04": "proposed",
                              "R-0a05": "withdrawn (merged into; successors R-0a03)"})

    def test_held_by_condition_row(self):
        self.assertEqual(self.held_after([{"ref": "condition:mode", "as": "question"}]), {"R-0a03", "R-0a04"})

    def test_rested_on_holds_none(self):
        self.assertEqual(self.held_after([{"ref": "R-0a01", "as": "rests"}]), set())

    def test_closed_issue_holds_none(self):
        self.assertEqual(self.held_after([{"ref": "R-0a01", "as": "question"}], status="closed"), set())

    def test_deferred_issue_still_holds(self):
        self.assertEqual(M.held(self.R).get("R-0a02"), ["I-0004"])

    def test_heading_counts_as_cited_with(self):
        self.assertEqual(self.held_after([{"ref": "FX-1.1-1", "as": "question"}]), {"R-0a03", "R-0a04"})

    def test_name_match_is_whole_word(self):
        self.assertFalse(store.holds_name("PCIe slot", "CI"))
        self.assertFalse(store.holds_name("RFX-8440A card", "RFX"))
        self.assertTrue(store.holds_name("the CI port", "CI"))
        self.assertTrue(store.holds_name("(REF input)", "REF input"))

    def test_proposed_and_set(self):
        self.assertEqual(M.proposed(self.R), {"R-0a04"})
        self.assertEqual({r["id"] for r in M.the_set(self.R)}, {"R-0a01", "R-0a02", "R-0a03"})

    def test_coverage_requirement_part_reached_or_in_question(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["requirements"], id="R-0a01").update(withdrawn={"reason": "rejected by an answer", "successors": []}))
        self.assertIn(("FX-1-2.1", "requirement part not reached: 'The UNIT shall accept a 10 MHz reference at the RE'"), C.run(ws, R)["K04"])

    def test_coverage_live_requirement_with_only_an_answer(self):
        ws = clean_ws()

        def f(X, w):
            r = find(X["requirements"], id="R-0a01")
            r["citations"] = []
            r["answers"] = ["I-0005"]
        R = mutate(ws, f)
        self.assertEqual([x for x in C.run(ws, R)["K04"] if x[0] == "R-0a01"], [])

    def test_approved_by_release_and_lost_on_change(self):
        ws = clean_ws()
        p = release(ws)
        self.assertEqual(p.returncode, 0, p.stderr)
        R = store.load(ws)
        A = M.approved(ws, R)
        self.assertEqual(set(A), {"R-0a01", "R-0a03"})  # R-0a02 is held by a deferred issue: not covered
        R2 = mutate(ws, lambda X, w: find(X["requirements"], id="R-0a01").update(text="The UNIT shall accept a 10 MHz reference."))
        self.assertEqual(set(M.approved(ws, R2)), {"R-0a03"})

    # currency triggers (§7.3 table)
    def currency_after(self, fn):
        ws = clean_ws()
        R = mutate(ws, fn)
        return {(c["kind"], c["item"]) for c in RD.currency(ws, R) if not c["current"]}

    def test_currency_clean(self):
        self.assertEqual({(c["kind"], c["item"]) for c in RD.currency(self.ws, self.R) if not c["current"]}, set())

    def test_source_reading_statement_changed(self):
        self.assertIn(("source", "FX-1-5"), self.currency_after(
            lambda X, w: find(X["statements"], id="FX-1-5").update(text="The UNIT uses an FPGA.")))

    def test_currency_names_the_input_that_changed(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["statements"], id="FX-1.1-1").update(text="1.1 Operating modes"))
        c = next(c for c in RD.currency(ws, R) if c["item"] == "FX-1.1-2.1" and c["kind"] == "source")
        self.assertEqual(c["inputs_changed"], ["under"])
        p = run(ws, "currency")
        self.assertIn("source FX-1.1-2.1 (source-1.jsonl): changed under", p.stdout)

    def test_source_reading_heading_changed(self):
        nc = self.currency_after(lambda X, w: find(X["statements"], id="FX-1.1-1").update(text="1.1 Operating modes"))
        self.assertIn(("source", "FX-1.1-2.1"), nc)

    def test_source_reading_start_condition_changed(self):
        nc = self.currency_after(lambda X, w: X["start"][1].update(words="the UNIT and its chassis"))
        self.assertIn(("source", "FX-1-1"), nc)

    def test_source_reading_context_row_changed(self):
        nc = self.currency_after(lambda X, w: find(X["context"], name="REF input").update(port="SMA"))
        self.assertIn(("source", "FX-1-2.1"), nc)
        self.assertNotIn(("source", "FX-1-5"), nc)

    def test_source_reading_not_ended_by_parts(self):
        nc = self.currency_after(lambda X, w: find(X["parts"], statement="FX-1-6").update(reason="other"))
        self.assertNotIn(("source", "FX-1-6"), nc)

    def test_requirement_reading_text_changed(self):
        self.assertIn(("requirement", "R-0a01"), self.currency_after(
            lambda X, w: find(X["requirements"], id="R-0a01").update(text="The UNIT shall accept 10 MHz at the REF input.")))

    def test_requirement_reading_cited_answer_changed(self):
        def f(X, w):
            find(X["requirements"], id="R-0a01")["answers"] = ["I-0005"]
        self.assertIn(("requirement", "R-0a01"), self.currency_after(f))

    def test_requirement_reading_cited_part_changed(self):
        self.assertIn(("requirement", "R-0a03"), self.currency_after(
            lambda X, w: find(X["parts"], statement="FX-1.1-2.1", type="requirement").update(ground="imposed", names=["FX-1-4"])))

    def test_requirement_reading_condition_row_changed(self):
        self.assertIn(("requirement", "R-0a03"), self.currency_after(
            lambda X, w: X["conditions"][0].update(alternatives=["A", "B", "C"])))

    def test_requirement_reading_not_ended_by_method(self):
        self.assertNotIn(("requirement", "R-0a01"), self.currency_after(
            lambda X, w: find(X["requirements"], id="R-0a01").update(method="demonstration")))

    def test_withdrawn_requirement_needs_no_reading(self):
        nc = self.currency_after(lambda X, w: find(X["requirements"], id="R-0a01").update(
            withdrawn={"reason": "rejected by an answer", "successors": []}, text="x"))
        self.assertNotIn(("requirement", "R-0a01"), nc)

    def test_figure_reading_figure_statement_changed(self):
        self.assertIn(("figure", "FX-1-F1"), self.currency_after(
            lambda X, w: find(X["statements"], id="FX-1-F1")["labels"].append("antenna")))

    def test_context_draft_source_version_changed(self):
        self.assertIn(("context", "REF input"), self.currency_after(lambda X, w: X["sources"][0].update(sha256="0" * 64)))

    def test_context_draft_not_ended_by_writer_fields_or_a_held_source(self):
        """L3 run: marks on the analysed source and a record of a source kept for reference leave the context draft current."""
        stale = self.currency_after(lambda X, w: (X["sources"][0].update(marks=[]),
                                                  X["sources"].append({"id": "SRC-HELD", "analysed": False, "by": build.W})))
        self.assertNotIn(("context", "REF input"), stale)

    def test_a10_selection_changed(self):
        ws = clean_ws()
        rev = build.git(ws, "rev-parse", "HEAD")
        build.reading(ws, "a10-2", "a10", rev, build.W, [{"item": "Output power"}])
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "a10")
        R = mutate(ws, lambda X, w: find(X["requirements"], id="R-0a01").update(text="The UNIT shall accept an Output power reference."))
        self.assertIn(("a10", "Output power"), {(c["kind"], c["item"]) for c in RD.currency(ws, R) if not c["current"]})

    def test_a_later_reading_supersedes(self):
        ws = clean_ws()
        mutate(ws, lambda X, w: find(X["statements"], id="FX-1-5").update(text="The UNIT uses an FPGA."))
        rev = build.git(ws, "rev-parse", "HEAD")
        build.reading(ws, "source-2", "source", rev, build.SR, [{"item": "FX-1-5", "required": [], "undecided": []}])
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "reread")
        self.assertNotIn(("source", "FX-1-5"), {(c["kind"], c["item"]) for c in RD.currency(ws, store.load(ws)) if not c["current"]})

    # completion (§10)
    def test_offer_holds_on_the_clean_fixture(self):
        R = store.load(self.ws, store.resolve(self.ws, "fx-offer"))
        self.assertEqual(syr.offer_blockers(str(self.ws), R, "all", None), [])

    def test_offer_blocked_by_a10_missing(self):
        ws = clean_ws()
        (Path(ws) / "syr/records/readings/a10-1.jsonl").unlink()
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "no A10")
        R = store.load(ws)
        self.assertEqual([w for w in syr.offer_blockers(str(ws), R, "all", None) if "A10" in w],
                         ["A10 not done over the whole source: 7 names not read (REF input, clock source, RF output, antenna, mode)"])

    def test_offer_blocked_by_a10_not_current(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["parts"], statement="FX-1-4").update(words=["5 dBm"]))
        self.assertIn("A10 not current over the whole source: 1 names (Output power)",
                      syr.offer_blockers(str(ws), R, "all", None))

    def test_offer_blocked_by_statement_not_classified(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: X.__setitem__("parts", [p for p in X["parts"] if p["statement"] != "FX-1-6"]))
        self.assertTrue(any("not classified" in w for w in syr.offer_blockers(str(ws), R, "all", None)))

    def test_offer_blocked_by_answer_not_applied(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["issues"], id="I-0005").update(status="open", closed_how=None))
        self.assertTrue(any("waits to be applied" in w for w in syr.offer_blockers(str(ws), R, "all", None)))

    def test_offer_blocked_by_reading_not_current(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["requirements"], id="R-0a01").update(text="The UNIT shall accept a 10 MHz reference at REF input."))
        self.assertTrue(any("not current" in w for w in syr.offer_blockers(str(ws), R, "all", None)))

    def test_offer_blocked_by_issue_without_deferral(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: X["issues"].append(new_issue("I-000a", [{"ref": "R-0a01", "as": "question"}])))
        self.assertTrue(any("I-000a" in w for w in syr.offer_blockers(str(ws), R, "all", None)))

    def test_finding_with_items_not_done_blocks(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: X["findings"].append({"id": "F-0001", "owner": "Method Engineering", "owner_id": "MF-99",
                                                          "rule": "SYR.R14", "items": ["FX-1-5"],
                                                          "what": "rule could not be applied", "by": build.W}))
        self.assertTrue(any("F-0001" in w for w in syr.offer_blockers(str(ws), R, "all", None)))

    def test_units_cut(self):
        R = {"statements": [{"id": f"S-{s}-{n}", "source": "X", "section": s, "place": i}
                            for i, (s, n) in enumerate([("1", k) for k in range(5)] + [("2", k) for k in range(60)]
                                                       + [("2.1", k) for k in range(60)])]}
        us = M.units(R, 100)
        self.assertEqual([(u["unit"], u["statements"]) for u in us], [("1", 5), ("2", 60), ("2.1", 60)])


def release(ws, words="I approve scope all at fx-offer.", scope="all", tag="fx-offer", extra=()):
    p = Path(ws) / "syr/inputs/release.txt"
    p.write_text(words)
    return run(ws, "approve", "--tag", tag, "--scope", scope, "--input", "release.txt", "--span", f"0:{len(words)}",
               "--who", "project authority", "--when", "2026-12-09", "--where", "chat", *extra)


def run(ws, *args, stdin=None):
    return subprocess.run([sys.executable, str(HERE.parents[1] / "tools/syr/syr.py"), *args], cwd=ws, input=stdin,
                          capture_output=True, text=True)


if __name__ == "__main__":
    unittest.main()
