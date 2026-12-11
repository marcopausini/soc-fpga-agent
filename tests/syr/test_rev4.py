"""Revision 4 of process.md (gate G1, rules G1-01 to G1-44): the record shape, the refusals, the acts of the authority, the
derived current type, the comparison, currency on three occasions, views and kept pages, departures, and the writer's
context bound. Each test names the rule it covers; a test of a check or refusal also runs the case it must let through."""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures"))
import build  # noqa: E402
from test_checks_states import clean_ws, find, mutate, new_issue, release, run  # noqa: E402
import checks as C  # noqa: E402
import model as M  # noqa: E402
import readings as RD  # noqa: E402
import store  # noqa: E402
import views as V  # noqa: E402

W = build.W
CONTEXT = HERE.parents[1] / "tools" / "session" / "context.py"


def jl(*rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def kept(ws, name, text):
    p = Path(ws) / "syr" / "inputs" / name
    p.write_text(text)
    return f"0:{len(text)}"


def fails(ws, k, R=None):
    R = R or store.load(ws)
    return C.run(ws, R)[k]


class RecordShape(unittest.TestCase):
    """G1-03, G1-13, G1-18, G1-20: a record of revision 3 is read in the shape of revision 4 and flagged by K21 until
    migrated (migrate_rev4.py); the derived disposition is that of the last act."""

    def test_legacy_issue_read_as_acts(self):
        ws = clean_ws()
        p = Path(ws) / "syr/records/issues.jsonl"
        rows = [json.loads(x) for x in p.read_text().splitlines()]
        i = next(r for r in rows if r["id"] == "I-0002")
        a = i.pop("acts")[0]
        i["answer"] = {k: a[k] for k in ("words", "input", "span", "who", "when", "where")} | {"deferral": "the hardware review"}
        i["status"] = "answered"
        p.write_text(jl(*rows))
        R = store.load(ws)
        x = R["ISS"]["I-0002"]
        self.assertEqual((x["status"], M.disposition(x), M.last_act(x)["disposing"]), ("open", "deferred", "the hardware review"))
        self.assertEqual(M.last_act(x)["conditions"], [{"kind": "authority states", "words": "the hardware review"}])
        k21 = [why for item, why in fails(ws, "K21", R) if item == "I-0002"]
        self.assertTrue(any("field `answer`" in w for w in k21) and any("status 'answered'" in w for w in k21), k21)

    def test_legacy_kind_renamed(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["parts"], statement="FX-1-2.2").update(kind="interface condition"))
        self.assertEqual(R["PARTS"]["FX-1-2.2"][0]["kind"], "interface characteristic")
        self.assertIn(("FX-1-2.2", "parts: kind 'interface condition': a record in the form of revision 3, not migrated (migrate_rev4.py)"),
                      fails(ws, "K21", R))

    def test_an_act_without_a_kept_input_is_listed_not_a_crash(self):
        """Replay of trial 2 at revision 4: a legacy answer without `input` made K18 raise; it is a failure of K18."""
        self.assertEqual(C.span_failure(".", {"words": "x", "input": None}), "no kept input named")

    def test_disposition_is_the_last_act(self):
        i = {"status": "open", "acts": [{"act": "deferral"}, {"act": "answer"}]}
        self.assertEqual((M.disposition(i), M.answer_waits(i)), ("answered", True))
        i["acts"].append({"act": "forwarding"})
        self.assertEqual((M.disposition(i), M.answer_of(i), M.answer_waits(i)), ("forwarded", None, False))


class PutRefusals(unittest.TestCase):
    """The refusals of `put` set by the trace (wi010-rev4-trace.md §1) and §3.1, §8.2, §8.3."""

    def test_part_not_retyped_by_an_answer(self):
        """G1-07: a part's type, kind and ground are never rewritten by an answer; the disposition records the change."""
        ws = clean_ws()
        part = {"statement": "FX-1-2.1", "words": ["The UNIT shall accept a 10 MHz reference at the REF input."],
                "type": "context", "kind": "interface characteristic", "names": ["REF input"], "by": W}
        p = run(ws, "put", "parts", "--issue", "I-0005", "--activity", "A13", stdin=jl(part))
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("never rewritten by an answer", p.stderr)
        p = run(ws, "put", "parts", stdin=jl(part))  # the writer's own reclassification at A6 is no answer
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_disposition_gives_the_current_type(self):
        """G1-06, G1-07: the disposition is written when applying the issue's answer; the current type is derived from it and
        the part as recorded is unchanged."""
        ws = clean_ws()
        i = dict(store.load(ws)["ISS"]["I-0005"])
        i["dispositions"] = [{"ref": "FX-1-2.1", "words": ["10 MHz"], "disposition": "changed", "type": "context",
                              "kind": "interface characteristic", "names": ["REF input"]}]
        p = run(ws, "put", "issues", stdin=jl(i))
        self.assertIn("give --issue I-0005", p.stderr)
        p = run(ws, "put", "issues", "--issue", "I-0005", "--activity", "A13", stdin=jl(i))
        self.assertEqual(p.returncode, 0, p.stderr)
        R = store.load(ws)
        self.assertEqual([x["type"] for x in R["PARTS"]["FX-1-2.1"]], ["requirement"])
        piece = next(x for x in M.cur(R, "FX-1-2.1") if x.get("disposed_by") == "I-0005")
        self.assertEqual((piece["words"], piece["type"], piece["kind"], piece["recorded"]["type"]),
                         (["10 MHz"], "context", "interface characteristic", "requirement"))

    def test_rejected_part_is_covered(self):
        """G1-06, G1-08: coverage admits a requirement part an answer rejected (K04); without the disposition it fails."""
        ws = clean_ws()
        words = "The UNIT shall accept a 10 MHz reference at the REF input."

        def f(X, w, disp):
            find(X["requirements"], id="R-0a01").update(withdrawn={"reason": "rejected by an answer", "successors": []})
            i = find(X["issues"], id="I-0005")
            i["items"] = [{"ref": "FX-1-2.1", "words": [words], "as": "question"}]
            i["dispositions"] = [{"ref": "FX-1-2.1", "words": [words], "disposition": disp}]
        R = mutate(ws, lambda X, w: f(X, w, "rejected"))
        self.assertEqual([x for x in fails(ws, "K04", R) if x[0] == "FX-1-2.1"], [])
        R = mutate(ws, lambda X, w: f(X, w, "stands"))
        self.assertEqual([x[0] for x in fails(ws, "K04", R)], ["FX-1-2.1"])

    def test_closed_without_an_answer_only_with_no_act(self):
        """G1-22: an issue with an act recorded is closed only by applying its answer."""
        ws = clean_ws()
        i = dict(store.load(ws)["ISS"]["I-0002"], status="closed", closed_how="nothing in question", closed_on=["FX-1.1-2.2"])
        self.assertIn("closed only by applying its answer", run(ws, "put", "issues", stdin=jl(i)).stderr)
        i = dict(store.load(ws)["ISS"]["I-0001"], status="closed", closed_how="source answers", closed_on=["FX-1-4"])
        self.assertEqual(run(ws, "put", "issues", stdin=jl(i)).returncode, 0)

    def test_no_new_items_after_an_act(self):
        """G1-23, §8.2: an issue the authority acted on takes no new items."""
        ws = clean_ws()
        i = copy.deepcopy(store.load(ws)["ISS"]["I-0002"])
        i["items"].append({"ref": "R-0a03", "as": "question"})
        self.assertIn("takes no new items", run(ws, "put", "issues", stdin=jl(i)).stderr)
        i = copy.deepcopy(store.load(ws)["ISS"]["I-0001"])
        i["items"].append({"ref": "R-0a03", "as": "rests"})
        self.assertEqual(run(ws, "put", "issues", stdin=jl(i)).returncode, 0)

    def test_acts_are_written_by_answer_only(self):
        ws = clean_ws()
        i = copy.deepcopy(store.load(ws)["ISS"]["I-0002"])
        i["acts"][0]["words"] = "I-0002: defer."
        self.assertIn("is written by `answer` only", run(ws, "put", "issues", stdin=jl(i)).stderr)
        i = copy.deepcopy(store.load(ws)["ISS"]["I-0002"])
        i.pop("acts")
        self.assertEqual(run(ws, "put", "issues", stdin=jl(i)).returncode, 0)  # a put without acts keeps them
        self.assertEqual(M.disposition(store.load(ws)["ISS"]["I-0002"]), "deferred")


class InputVerb(unittest.TestCase):
    """G1-02, §6.3 step 4 (K13): a requirement on an input takes the verb of a cited statement, else "accept"."""

    def test_input_requirement_verb(self):
        ws = clean_ws()
        self.assertEqual(fails(ws, "K13"), [])
        R = mutate(ws, lambda X, w: find(X["requirements"], id="R-0a01").update(
            text="The UNIT shall take a 10 MHz reference at the REF input."))
        self.assertEqual([x[0] for x in fails(ws, "K13", R)], ["R-0a01"])
        R = mutate(ws, lambda X, w: find(X["requirements"], id="R-0a02").update(text="The output power of the UNIT shall be 5 dBm."))
        self.assertEqual([x[0] for x in fails(ws, "K13", R)], ["R-0a01"])  # an output row: the rule does not reach it


class FormClauses(unittest.TestCase):
    """G1-04 (K10), G1-15 (K08), G1-16 (no tag on a declined offer), G1-18 and G1-32 (V5 counts by disposition)."""

    def test_proposal_with_its_derivation(self):
        ws = clean_ws()
        self.assertEqual(fails(ws, "K10"), [])
        R = mutate(ws, lambda X, w: find(X["issues"], id="I-0003")["proposes"][0].pop("derivation"))
        self.assertEqual([why for _, why in fails(ws, "K10", R)], ["proposal of I-0003 without its derivation (§6.5)"])

    def test_drafted_name(self):
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["context"], name="clock source").update(name="clock generator"))
        self.assertTrue(any(x[0] == "clock generator" for x in fails(ws, "K08", R)))
        R = mutate(ws, lambda X, w: find(X["context"], name="clock generator").update(drafted=True))
        self.assertFalse(any(x[0] == "clock generator" for x in fails(ws, "K08", R)))
        self.assertIn("clock generator", V.build(ws, R, "V1", "x")["drafted"])

    def test_declined_offer_leaves_no_tag(self):
        ws = clean_ws()
        mutate(ws, lambda X, w: find(X["issues"], id="I-0004").update(acts=[], status="open"))
        build.git(ws, "tag", "-a", "fx-offer-2", "-m", "x")
        self.assertNotEqual(release(ws, words="I approve scope all at fx-offer-2.", tag="fx-offer-2").returncode, 0)
        self.assertEqual(build.git(ws, "tag", "-l", "release-*"), "")

    def test_v5_issues_by_disposition(self):
        ws = clean_ws()
        c = V.build(ws, store.load(ws), "V5", "x")["counts"]
        self.assertEqual((c["issues_by_disposition"], c["issues_by_resolution"]),
                         ({"none": 1, "answered": 1, "deferred": 3, "forwarded": 0}, {"open": 4, "closed": 1}))


class Acts(unittest.TestCase):
    """G1-18, G1-19, G1-26, G1-29, G1-33: the `answer` verb records an answer, a deferral or a forwarding, on one issue or a
    named set, verbatim, and as §11 names its scope."""

    def answer(self, ws, iid, words, *extra, inp="a.txt"):
        span = kept(ws, inp, words)
        return run(ws, "answer", iid, "--input", inp, "--span", span, "--who", "PA", "--when", "2026-12-12", "--where", "chat", *extra)

    def test_deferral_with_conditions(self):
        ws = clean_ws()
        p = self.answer(ws, "I-0001", "I-0001: defer until the HW document arrives.", "--deferral", "the HW document arrives",
                        "--condition", "document received:SRC-HW")
        self.assertEqual(p.returncode, 0, p.stderr)
        i = store.load(ws)["ISS"]["I-0001"]
        self.assertEqual((i["status"], M.disposition(i)), ("open", "deferred"))
        self.assertEqual(M.last_act(i)["conditions"], [{"kind": "authority states", "words": "the HW document arrives"},
                                                       {"kind": "document received", "ref": "SRC-HW"}])
        self.assertEqual(fails(ws, "K25"), [])
        R = mutate(ws, lambda X, w: X["sources"].append({"id": "SRC-HW", "file": "sources/hw.pdf", "analysed": False, "by": W}))
        self.assertEqual(M.reconsider(R, R["ISS"]["I-0001"]), [{"kind": "document received", "ref": "SRC-HW"}])
        R = mutate(ws, lambda X, w: find(X["issues"], id="I-0001")["acts"][0].update(conditions=[]))
        self.assertTrue(fails(ws, "K25", R))
        p = self.answer(ws, "I-0002", "I-0002: defer.", "--deferral", "the review")
        self.assertIn("not in the span", p.stderr)

    def test_forwarding_conditions_by_rule(self):
        """§8.3: a forwarding's conditions are the author's answer or a new source version."""
        ws = clean_ws()
        p = self.answer(ws, "I-0001", "I-0001: forward it to the source author.", "--forwarding", "the source author")
        self.assertEqual(p.returncode, 0, p.stderr)
        i = store.load(ws)["ISS"]["I-0001"]
        self.assertEqual(M.disposition(i), "forwarded")
        self.assertIn({"kind": "source version", "ref": "SRC-FX"}, M.last_act(i)["conditions"])

    def test_as_recommended_reaches_only_routine_decisions(self):
        """G1-29, G1-33: "as recommended" never reaches a decision that could change the set, unless the words name it."""
        ws = clean_ws()
        mutate(ws, lambda X, w: X["issues"].append(new_issue("I-00c1", [{"ref": "R-0a01", "as": "question"}], admissible=[
            {"label": "a", "text": "reword", "changes": [{"ref": "R-0a01", "how": "change text"}], "open": False},
            {"label": "b", "text": build.DEFER, "changes": [{"ref": "R-0a01", "how": "nothing"}], "open": True}],
            recommended={"label": "a", "rationale": "r"})))
        p = self.answer(ws, "I-0001,I-00c1", "All as recommended.")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("do not name I-00c1", p.stderr)
        p = self.answer(ws, "I-0001", "As recommended.", inp="b.txt")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(M.answer_of(store.load(ws)["ISS"]["I-0001"])["chosen"], "c")
        p = self.answer(ws, "I-00c1", "As recommended.", inp="c.txt")
        self.assertIn("do not name I-00c1", p.stderr)
        p = self.answer(ws, "I-00c1", "I-00c1 as recommended.", inp="d.txt")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_act_taken_from_an_earlier_act(self):
        """G1-26: an act taken from an earlier act records that act's words, who, when and where, and the issue it was given on;
        K25 finds its words there."""
        ws = clean_ws()
        i5 = M.last_act(store.load(ws)["ISS"]["I-0005"])
        p = run(ws, "answer", "I-0001", "--input", i5["input"], "--span", f"{i5['span'][0] + 8}:{i5['span'][1]}", "--from", "I-0005")
        self.assertEqual(p.returncode, 0, p.stderr)
        a = M.last_act(store.load(ws)["ISS"]["I-0001"])
        self.assertEqual((a["from"], a["who"], a["when"], a["words"]), ("I-0005", "project authority", "2026-12-09", "the reference is 10 MHz."))
        self.assertEqual(fails(ws, "K25"), [])
        R = mutate(ws, lambda X, w: find(X["issues"], id="I-0001")["acts"][0].update(when="2026-12-12"))
        self.assertTrue(any("I-0001" == x[0] for x in fails(ws, "K25", R)))

    def test_departure_recorded_verbatim(self):
        """G1-36, §11.6 (finding F-3: a record kind of the tool): a direction to relax a check is recorded, not followed."""
        ws = clean_ws()
        words = "Skip the source reading for chapter 1."
        span = kept(ws, "dep.txt", words)
        p = run(ws, "departure", "--input", "dep.txt", "--span", span, "--who", "PA", "--when", "d", "--where", "chat",
                "--rule", "§7.3 source reading", "--followed", "no")
        self.assertEqual(p.returncode, 0, p.stderr)
        R = store.load(ws)
        self.assertEqual((R["departures"][0]["followed"], R["departures"][0]["words"]), (False, words))
        self.assertEqual(fails(ws, "K18", R), [])
        R = mutate(ws, lambda X, w: X["departures"][0].update(words="Skip it."))
        self.assertEqual([x[0] for x in fails(ws, "K18", R)], ["D-1"])


class Offer(unittest.TestCase):
    """G1-16, G1-20, G1-23: the offer and the release tag."""

    def test_release_tag_after_the_act(self):
        ws = clean_ws()
        p = release(ws)
        self.assertEqual(p.returncode, 0, p.stderr)
        R = store.load(ws)
        a = next(x for x in R["approvals"] if x["kind"] == "release")
        self.assertEqual(a["revision"], store.resolve(ws, "fx-offer"))
        self.assertEqual(store.resolve(ws, "release-1"), a["revision"])
        self.assertEqual(fails(ws, "K27", R), [])
        build.git(ws, "tag", "-f", "-a", "release-1", "-m", "moved", "HEAD")
        self.assertTrue(any("release tag" in why for _, why in fails(ws, "K27")))

    def test_settled_finding_releases_its_items(self):
        ws = clean_ws()
        f = {"id": "F-0001", "owner": "Method Engineering", "owner_id": "MF-99", "rule": "§5.2", "items": ["FX-1-5"],
             "what": "w", "by": W}
        R = mutate(ws, lambda X, w: X["findings"].append(dict(f)))
        self.assertEqual(M.items_not_done(R), {"FX-1-5": ["F-0001"]})
        head = build.git(ws, "rev-parse", "HEAD")
        R = mutate(ws, lambda X, w: X["findings"][0].update(settled_by={"revision": head, "record": "me-findings.md MF-99"}))
        self.assertEqual(M.items_not_done(R), {})
        self.assertEqual(fails(ws, "K26", R), [])


class Comparison(unittest.TestCase):
    """G1-42, G1-09, G1-41: the unit of comparison and the settlement forms of §7.3."""

    def source_diffs(self, text, writer, reader, undecided=()):
        R = copy.deepcopy(store.load(clean_ws()))
        s = R["S"]["FX-1-5"]
        s["text"] = text
        R["PARTS"]["FX-1-5"] = [{"statement": "FX-1-5", "words": w, "type": t} for t, w in writer]
        R.pop("_CUR", None)
        rd = {"file": "s.jsonl", "header": {"kind": "source", "items": ["FX-1-5"]},
              "results": [{"item": "FX-1-5", "required": [{"words": w} for w in reader], "undecided": list(undecided)}]}
        return [(d["difference"], d["words"]) for d in RD.compare(None, R, rd)]

    def test_punctuation_and_separators_are_no_difference(self):
        self.assertEqual(self.source_diffs("Output power | 5 dBm.", [("requirement", ["Output power | 5 dBm."])],
                                           ["Output power", "5 dBm"]), [])

    def test_a_lone_connective_is_no_difference(self):
        t = "The UNIT shall lock and shall report."
        self.assertEqual(self.source_diffs(t, [("requirement", [t])], ["The UNIT shall lock", "shall report"]), [])
        self.assertEqual(self.source_diffs(t, [("requirement", [t])], ["The UNIT shall lock"]),
                         [("required by the writer only", "and shall report")])

    def test_words_at_their_place(self):
        """A word that occurs twice is compared at the place the reader gives (`at`)."""
        t = "Gain 5 dB at input; loss 5 dB at output."
        i = t.rindex("5 dB")
        self.assertEqual(self.source_diffs(t, [("requirement", ["loss 5 dB at output"])], ["loss"]),
                         [("required by the writer only", "5 dB at output")])
        R = copy.deepcopy(store.load(clean_ws()))
        s = dict(R["S"]["FX-1-5"], text=t)
        w = store.Placed("5 dB")
        w.at = [i, i + 4]
        self.assertEqual(RD._place(t, w), i)
        self.assertEqual(RD._place(t, "5 dB"), t.index("5 dB"))
        self.assertEqual(store.words_of({"words": ["5 dB"], "at": [[i, i + 4]]})[0].at, (i, i + 4))

    def test_reader_only_on_a_part_resting_on_an_unshown_statement(self):
        """G1-09: the words become an `open` part in question in an issue that names the statement the part rests on."""
        R = copy.deepcopy(store.load(clean_ws()))
        p = R["PARTS"]["FX-1-2.2"][0]
        p["rests_on"] = ["FX-1-4"]
        rd = {"file": "s.jsonl", "header": {"kind": "source", "items": ["FX-1-2.2"]}, "results": []}
        d = {"item": "FX-1-2.2", "difference": "required by the reader only", "words": "driven by the clock source"}
        rec = [{"settled": "open part"}]
        self.assertIn("rests on FX-1-4", C._settled_mechanically(R, d, rec, rd))
        p["rests_on"] = []
        R.pop("_CUR", None)
        self.assertIn("marked as added by the reading", C._settled_mechanically(R, d, rec, rd))

    def test_part_not_carried_is_settled_by_coverage(self):
        """G1-41: never by a correction of the requirement read; by an issue naming the part or another requirement."""
        R = copy.deepcopy(store.load(clean_ws()))
        rd = {"file": "q.jsonl", "header": {"kind": "requirement", "items": ["R-0a03"]}, "results": []}
        d = {"item": "R-0a03", "difference": "part not carried", "words": "In mode A"}
        self.assertIn("not by a correction", C._settled_mechanically(R, d, [{"settled": "corrected"}], rd))
        i = new_issue("I-00f1", [{"ref": "R-0a03", "as": "question"}])
        R["issues"].append(i)
        R["ISS"]["I-00f1"] = i
        self.assertIsNone(C._settled_mechanically(R, d, [{"settled": "issue I-00f1"}], rd))
        self.assertIn("is not an issue not closed naming the part",
                      C._settled_mechanically(R, d, [{"settled": "issue I-0005"}], rd))

    def test_a_reread_takes_no_second_correction(self):
        """§7.3: a finding on corrected text is an issue offering both texts."""
        R = copy.deepcopy(store.load(clean_ws()))
        d = {"item": "R-0a01", "difference": "lost"}
        rd = {"file": "q.jsonl", "header": {"kind": "requirement", "reread": "R-0a01"}, "results": []}
        self.assertIn("not by a second correction", C._settled_mechanically(R, d, [{"settled": "corrected"}], rd))
        rd["header"]["reread"] = None
        self.assertIsNone(C._settled_mechanically(R, d, [{"settled": "corrected"}], rd))

    def test_a_settlement_settles_one_difference(self):
        """Pair run a3-4 (F-317b): a settlement naming only the kind no longer settles every difference of that kind; it is
        matched by the difference's name or by its kind and words."""
        R = copy.deepcopy(store.load(clean_ws()))
        rd = {"file": "q.jsonl", "header": {"kind": "requirement", "reading": "q"}, "results": []}
        d = {"item": "R-0a01", "difference": "lost (2 of 2)", "words": "REF input"}
        st = lambda diff: [{"reading": "q", "item": "R-0a01", "difference": diff, "settled": "corrected"}]
        self.assertIn("no settlement recorded", C.difference_failure(R, rd, d, st("lost: 10 MHz")))
        self.assertIsNone(C.difference_failure(R, rd, d, st("lost: REF input")))
        self.assertIsNone(C.difference_failure(R, rd, d, st("lost (2 of 2)")))

    def test_two_findings_of_one_kind_are_two_differences(self):
        R = copy.deepcopy(store.load(clean_ws()))
        rd = {"file": "q.jsonl", "header": {"kind": "requirement"},
              "results": [{"item": "R-0a01", "findings": [{"what": "lost"}, {"what": "lost"}]}]}
        self.assertEqual([d["difference"] for d in RD.compare(None, R, rd)], ["lost (1 of 2)", "lost (2 of 2)"])


class Currency(unittest.TestCase):
    """G1-40, G1-42, G1-43: currency on the three occasions of §7.3."""

    def third_with_standing_finding(self, ws, recurs):
        rev = build.git(ws, "rev-parse", "HEAD")
        build.reading(ws, "third-2", "third", rev, {"role": "third-reader", "instance": "t9", "model": "opus"},
                      [{"item": "FX-1.1-2.1", "findings": [{"what": "typed", "kinds": ["typed against normative meaning"]}]}])
        st = {"reading": "third-2", "item": "FX-1.1-2.1", "difference": "typed", "settled": "corrected", "recurs": recurs, "by": W}
        if recurs:
            st.update(cause="a heading's mode read as context", selector="section:1.1", reading_kind="source")
        R = mutate(ws, lambda X, w: X["settlements"].append(st))
        return {(c["kind"], c["item"]): c for c in RD.currency(ws, R)}

    def test_new_evidence_ends_the_readings_its_selector_names(self):
        ws = clean_ws()
        cur = self.third_with_standing_finding(ws, True)
        self.assertFalse(cur[("source", "FX-1.1-2.1")]["current"])
        self.assertTrue(any("new evidence" in x for x in cur[("source", "FX-1.1-2.2")]["inputs_changed"]))
        self.assertTrue(cur[("source", "FX-1-4")]["current"])
        self.assertEqual(fails(ws, "K28"), [])

    def test_a_cause_that_cannot_recur_ends_nothing(self):
        ws = clean_ws()
        cur = self.third_with_standing_finding(ws, False)
        self.assertTrue(cur[("source", "FX-1.1-2.2")]["current"])

    def test_a_reading_made_after_the_evidence_is_current(self):
        ws = clean_ws()
        self.third_with_standing_finding(ws, True)
        rev = build.git(ws, "rev-parse", "HEAD")
        build.reading(ws, "source-2", "source", rev, build.SR, [{"item": "FX-1.1-2.2", "required": [], "undecided": []}])
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "read again")
        cur = {(c["kind"], c["item"]): c for c in RD.currency(ws, store.load(ws))}
        self.assertTrue(cur[("source", "FX-1.1-2.2")]["current"])

    def test_standing_finding_records_recurrence(self):
        """G1-37 (K28): a finding that stands records whether its cause can recur."""
        ws = clean_ws()
        self.third_with_standing_finding(ws, False)
        R = mutate(ws, lambda X, w: X["settlements"][-1].pop("recurs"))
        self.assertTrue(any("whether its cause can recur" in why for _, why in fails(ws, "K28", R)))

    def test_source_reading_not_ended_by_a_part_naming_a_row(self):
        """Pair run a1-1 gap 5 (F-0309), G1-42: a settlement adding a part that names an unchanged row leaves the source
        reading current."""
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["parts"], statement="FX-1-6").update(names=["RF output"]))
        cur = {(c["kind"], c["item"]): c for c in RD.currency(ws, R)}
        self.assertTrue(cur[("source", "FX-1-6")]["current"], cur[("source", "FX-1-6")])
        R = mutate(ws, lambda X, w: find(X["context"], name="RF output").update(port="SMA"))
        cur = {(c["kind"], c["item"]): c for c in RD.currency(ws, R)}
        self.assertFalse(cur[("source", "FX-1-6")]["current"])

    def test_a_reworded_statement_a_type_rests_on(self):
        """G1-43, G1-01: a reworded statement that a part's type rests on ends the source reading of that part's statement;
        recording `rests_on` alone (the migration) does not."""
        ws = clean_ws()
        R = mutate(ws, lambda X, w: find(X["parts"], statement="FX-1-6").update(rests_on=["FX-1-4"]))
        cur = {(c["kind"], c["item"]): c for c in RD.currency(ws, R)}
        self.assertTrue(cur[("source", "FX-1-6")]["current"])
        R = mutate(ws, lambda X, w: find(X["statements"], id="FX-1-4").update(text="Output power | 6 dBm"))
        cur = {(c["kind"], c["item"]): c for c in RD.currency(ws, R)}
        self.assertEqual(cur[("source", "FX-1-6")]["inputs_changed"], ["rests_on"])

    def test_latest_reading_by_natural_order(self):
        """Pair run a3-4: requirement-10 is later than requirement-9."""
        ws = clean_ws()
        rev = build.git(ws, "rev-parse", "HEAD")
        for n in (9, 10):
            build.reading(ws, f"requirement-{n}", "requirement", rev, build.QR,
                          [{"item": "R-0a01", "findings": [], "method": "test"}])
        build.git(ws, "add", "-A")
        build.git(ws, "commit", "-q", "-m", "two")
        cur = {(c["kind"], c["item"]): c for c in RD.currency(ws, store.load(ws))}
        self.assertEqual(cur[("requirement", "R-0a01")]["reading"], "requirement-10.jsonl")


class Packets(unittest.TestCase):
    """G1-40, G1-41: a reading made again records its occasion and is by a reader new to its items (K28); `unread:` scopes the
    requirements with no reading yet (a requirement a correction wrote has a first reading of its own)."""

    def test_occasion_recorded_and_reader_new(self):
        ws = clean_ws()
        sha = store.resolve(ws, "fx-offer")
        p = run(ws, "reading", "packet", "requirement", "ids:R-0a01", "--rev", sha, "--instance", "q1", "--model", "opus",
                "--occasion", "verification failed:third-1/R-0a01")
        self.assertEqual(p.returncode, 0, p.stderr)
        rid = p.stdout.strip().splitlines()[-1]
        p = run(ws, "reading", "submit", rid, "-", "--instance", "q1", "--model", "opus",
                stdin=jl({"item": "R-0a01", "findings": [], "method": "test"}))
        self.assertEqual(p.returncode, 0, p.stderr)
        R = store.load(ws)
        h = next(x for x in R["readings"] if x["header"]["reading"] == rid)["header"]
        self.assertEqual((h["occasion"], h["revision"]), ({"kind": "verification failed", "ref": "third-1/R-0a01"}, sha))
        self.assertTrue(any("who read these items before" in why for _, why in fails(ws, "K28", R)))
        self.assertIn("--occasion", run(ws, "reading", "packet", "requirement", "all", "--rev", sha, "--occasion", "new evidence").stderr)

    def test_reread_recorded_in_the_reading(self):
        """Pair run a3-3 gap 5: a reading built with --reread records it (K23 then refuses a second correction)."""
        ws = clean_ws()
        mutate(ws, lambda X, w: X["settlements"].append({"reading": "requirement-1", "item": "R-0a01", "difference": "lost",
                                                         "settled": "corrected", "by": W}))
        build.git(ws, "tag", "-a", "fx-corr", "-m", "c")
        p = run(ws, "reading", "packet", "requirement", "--reread", "requirement-1", "--tag", "fx-corr", "--instance", "q7")
        self.assertEqual(p.returncode, 0, p.stderr)
        rid = p.stdout.strip().splitlines()[-1]
        run(ws, "reading", "submit", rid, "-", "--instance", "q7", "--model", "opus",
            stdin=jl({"item": "R-0a01", "findings": [], "method": "test"}))
        h = next(x for x in store.load(ws)["readings"] if x["header"]["reading"] == rid)["header"]
        self.assertEqual(h["reread"], "requirement-1")

    def test_unread_scope(self):
        ws = clean_ws()
        p = run(ws, "reading", "packet", "requirement", "unread:all", "--tag", "fx-offer")
        self.assertIn("lacks a requirement reading", p.stderr)
        mutate(ws, lambda X, w: X["requirements"].append(dict(find(X["requirements"], id="R-0a02"), id="R-0a06")))
        build.git(ws, "tag", "-a", "fx-new", "-m", "n")
        p = run(ws, "reading", "packet", "requirement", "unread:all", "--tag", "fx-new")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("packet ", p.stdout)
        self.assertIn(": 1 items", p.stdout)


class Views(unittest.TestCase):
    """G1-12, G1-17: pages for the authority without record syntax, stating revision, generator and methodology; a kept
    page built again identically (K27)."""

    def test_pages_without_record_syntax(self):
        ws = clean_ws()
        for v in ("V1", "V2", "V3", "V4", "V5", "V6"):
            with self.subTest(view=v):
                md = run(ws, "view", v, "--tag", "fx-offer").stdout
                self.assertTrue(V.HEAD_RE.search(md), md[:300])
                self.assertNotIn('{"', md)
                self.assertNotIn('": ', md)

    def test_kept_page_built_again(self):
        ws = clean_ws()
        gen = V.generator
        V.generator = lambda: "a" * 40
        try:
            sha = store.resolve(ws, "fx-offer")
            page = V.render(V.build(ws, store.load(ws, sha), "V3", sha), "md")
            p = Path(ws) / "syr/views/v3.md"
            p.parent.mkdir(parents=True)
            p.write_text(page)
            self.assertEqual(V.kept_page_failures(ws), [])
            p.write_text(page.replace("R-0a01", "R-0a09"))
            self.assertEqual(V.kept_page_failures(ws), [("syr/views/v3.md", "built again from its revision by its generator, the page differs")])
            p.write_text(page.replace(sha, sha[:12] + "0" * 28))
            self.assertIn("not in the kept history", V.kept_page_failures(ws)[0][1])
        finally:
            V.generator = gen

    def test_get_at_a_revision_keeps_by_on_request(self):
        """Pair run a3-2, a3-4: `get --rev`; `get --by` keeps `by` so that a put again does not re-stamp it."""
        ws = clean_ws()
        p = run(ws, "get", "issues", "--rev", "fx-v1")
        self.assertIn("0 records", p.stderr + p.stdout)
        p = run(ws, "get", "parts", "--by", "--where", "statement=FX-1-6")
        self.assertIn('"by"', p.stdout)


class Decisions(unittest.TestCase):
    """G1-27 to G1-31: waiting, one decision for several issues, consequential before routine, the issues listed apart (V2,
    K12)."""

    def test_waiting_one_decision_and_order(self):
        ws = clean_ws()

        def f(X, w):
            X["issues"].append(new_issue("I-00a1", [{"ref": "R-0a01", "as": "question"}], admissible=[
                {"label": "a", "text": "reword", "changes": [{"ref": "R-0a01", "how": "change text"}], "open": False},
                {"label": "b", "text": build.DEFER, "changes": [{"ref": "R-0a01", "how": "nothing"}], "open": True}],
                recommended={"label": "a", "rationale": "r"}))
            X["issues"].append(new_issue("I-00a2", [{"ref": "R-0a03", "as": "question"}],
                                         follows={"issue": "I-00a1", "map": {"a": "a", "b": None}}))
            X["issues"].append(new_issue("I-00a3", [{"ref": "R-0a03", "as": "rests"}],
                                         same_decision=[{"issue": "I-0001", "map": {"a": "a", "b": "c"}}]))
        R = mutate(ws, f)
        self.assertEqual(M.waits_for(R, R["ISS"]["I-00a2"]), "I-00a1")
        v2 = V.build(ws, R, "V2", "x")
        self.assertEqual([(d["class"], d["issues"]) for d in v2["decisions"]][0], ("consequential", ["I-00a1"]))
        self.assertEqual([x["issue"] for x in v2["apart"]["waiting"]], ["I-00a2"])
        self.assertIn(["I-0001", "I-00a3"], [d["issues"] for d in v2["decisions"]])
        k12 = [why for _, why in fails(ws, "K12", R)]
        self.assertTrue(any("do not correspond one to one" in w for w in k12), k12)  # I-0001 has three answers, I-00a3 two
        R = mutate(ws, lambda X, w: find(X["issues"], id="I-00a3").update(same_decision=[{"issue": "I-0001", "map": {
            "a": "a", "b": "c"}}], admissible=[
            {"label": "a", "text": "x", "changes": [{"ref": "R-0a03", "how": "nothing"}], "open": False},
            {"label": "b", "text": build.DEFER, "changes": [{"ref": "R-0a03", "how": "nothing"}], "open": True}]) or
            find(X["issues"], id="I-0001").update(admissible=find(X["issues"], id="I-0001")["admissible"][::2]))
        self.assertEqual(fails(ws, "K12", R), [])


class ContextBound(unittest.TestCase):
    """CA-6 applied to the writer (brief): context.py reads the writer subagent's own transcript, found by its token, and
    never another context."""

    def setUp(self):
        self.d = Path(tempfile.mkdtemp(prefix="ctx-"))
        self.sid = "11111111-2222-3333-4444-555555555555"
        proj = self.d / "-proj"
        sub = proj / self.sid / "subagents"
        sub.mkdir(parents=True)
        self.write(proj / f"{self.sid}.jsonl", "lead prompt", 5000, side=False)
        self.write(sub / "agent-a.jsonl", "syr-writer unit 6.1 token W-6.1-1", 260000)
        self.write(sub / "agent-b.jsonl", [{"type": "text", "text": "syr-writer unit 7 token W-7-1"}], 1000)

    def write(self, path, prompt, n, side=True):
        rows = [{"type": "user", "isSidechain": side, "message": {"role": "user", "content": prompt}},
                {"type": "assistant", "isSidechain": side,
                 "message": {"usage": {"input_tokens": 2, "cache_read_input_tokens": n - 2, "cache_creation_input_tokens": 0}}}]
        path.write_text(jl(*rows))

    def ctx(self, *args, sid=True):
        env = dict(os.environ)
        env.pop("CLAUDE_CODE_SESSION_ID", None)
        if sid:
            env["CLAUDE_CODE_SESSION_ID"] = self.sid
        return subprocess.run([sys.executable, str(CONTEXT), "--projects", str(self.d), *args], env=env,
                              capture_output=True, text=True)

    def test_writer_transcript_by_token(self):
        p = self.ctx("--agent", "W-6.1-1")
        self.assertEqual((p.returncode, p.stdout.strip()), (3, "context 260000 tokens; bound 250000: end"))
        p = self.ctx("--agent", "W-7-1")
        self.assertEqual((p.returncode, p.stdout.split(";")[0]), (0, "context 1000 tokens"))

    def test_unknown_token_never_reads_the_session(self):
        p = self.ctx("--agent", "W-9-1")
        self.assertEqual(p.returncode, 2)
        self.assertIn("unknown", p.stdout)
        p = self.ctx()
        self.assertEqual((p.returncode, p.stdout.split(";")[0]), (0, "context 5000 tokens"))

    def test_token_in_two_transcripts_or_no_session(self):
        self.write(self.d / "-proj" / self.sid / "subagents" / "agent-c.jsonl", "again W-6.1-1", 10)
        self.assertEqual(self.ctx("--agent", "W-6.1-1").returncode, 2)
        self.assertEqual(self.ctx("--agent", "W-7-1", sid=False).returncode, 2)


if __name__ == "__main__":
    unittest.main()
