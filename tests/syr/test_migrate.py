"""migrate_rev4.py on a fixture written in the form of revision 3: the M changes of the gate record §2 make the records pass
the checks of form (K18, K21, K24, K25, K27); the J candidates are listed with their consequences; a dry run writes nothing."""
import json
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures"))
sys.path.insert(0, str(HERE.parents[1] / "tools" / "syr"))
import build  # noqa: E402
from test_checks_states import clean_ws, run  # noqa: E402
import checks as C  # noqa: E402
import migrate_rev4 as MIG  # noqa: E402
import store  # noqa: E402

TOOL = HERE.parents[1] / "tools" / "syr" / "migrate_rev4.py"


def rev3(ws):
    """Write the clean fixture's records back in the form of revision 3, as the suspended run made them, and commit."""
    rec = Path(ws) / "syr" / "records"

    def rows(f):
        return [json.loads(x) for x in (rec / f"{f}.jsonl").read_text().splitlines() if x.strip()]

    def put(f, rs):
        (rec / f"{f}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rs))
    start = rows("start")
    next(x for x in start if x["field"] == "methodology")["revision"] = "9e3275f"
    put("start", start)
    parts = rows("parts")
    for p in parts:
        if p.get("kind") == "interface characteristic":
            p["kind"] = "interface condition"
        if p["statement"] == "FX-1-2.2":
            p["reason"] = "the row's far end, as FX-1-2.1 names the REF input"
    put("parts", parts)
    ap = rows("approvals")
    for a in ap:
        a["revision"] = a.pop("tag")
        a["where"] = "reply to V1 at fx-v1"
    put("approvals", ap)
    ctx = rows("context")
    ctx.append({"name": "spare", "part": "outside", "basis": ["start:system_of_interest"], "status": "dropped", "by": build.W})
    put("context", ctx)
    iss = rows("issues")
    for i in iss:
        acts = i.pop("acts")
        for k in ("admissible", "recommended"):
            i.pop(k, None)
        i.pop("dispositions", None)
        i["proposes"] = i["proposes"][0] if i["proposes"] else None
        if acts:
            a = acts[-1]
            i["answer"] = {k: a[k] for k in ("words", "input", "span", "who", "when", "where")}
            i["answer"]["deferral"] = a.get("disposing")
            i["answer"]["where"] = "reply to V2 at fx-read"
            i["status"] = "answered" if a.get("disposing") else i["status"]
        else:
            i["answer"] = None
    iss.append({"id": "I-0006", "question": "Is the spare a row?", "family": "row", "who_can_answer": "PA", "status": "closed",
                "closed_how": "applied", "items": [{"ref": "context:spare", "as": "question"}], "proposes": None,
                "analysis": "(a) drop it; (b) left open or deferred. Recommendation: (a).",
                "answer": dict(iss[4]["answer"]), "by": build.W})
    put("issues", iss)
    put("findings", [{"id": "F-0001", "rule": "SYR.R14", "items": ["FX-1-5"], "items_not_done": ["FX-1-5"], "what": "w",
                      "by": build.W}])
    build.git(ws, "add", "-A")
    build.git(ws, "commit", "-q", "-m", "rev 3 records")


class Migration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ws = clean_ws()
        rev3(cls.ws)

    def mig(self, *a):
        return subprocess.run([sys.executable, str(TOOL), str(self.ws), *a], capture_output=True, text=True)

    def test_selection_counts(self):
        R, READ = MIG.load(self.ws)
        sel = MIG.Sel(str(self.ws), R, READ)
        per_row, files = MIG.counts(sel.run())
        self.assertEqual(per_row["G1-03"], {"parts": (1, 0)})           # one part of kind `interface condition`
        self.assertEqual(per_row["G1-01"], {"parts": (0, 1)})           # its reason names FX-1-2.1; the kind makes it J
        self.assertEqual(per_row["G1-13"], {"context": (1, 0), "topics": (1, 0)})
        self.assertEqual(per_row["G1-18"], {"issues": (3, 0)})          # three deferrals
        self.assertEqual(per_row["G1-06"], {"issues": (1, 0)})          # I-0005: a part in question, closed by an answer
        self.assertEqual(per_row["G1-17"], {"approvals": (1, 0), "issues": (5, 0), "start": (1, 0)})
        self.assertEqual(per_row["G1-24"], {"issues": (6, 0)})
        self.assertEqual(per_row["G1-20"], {"findings": (0, 1)})

    def test_dry_run_writes_nothing(self):
        before = build.git(self.ws, "status", "--porcelain")
        p = self.mig()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("| G1-03 ≠ | parts | 1 | 0 | 160 | 155 |", p.stdout)
        self.assertEqual(build.git(self.ws, "status", "--porcelain"), before)

    def test_write_makes_the_records_pass_the_checks_of_form(self):
        ws = clean_ws()
        rev3(ws)
        R0 = store.load(ws)
        F0 = C.run(ws, R0)
        self.assertTrue(F0["K21"] and F0["K24"] and F0["K27"])
        rep = Path(ws).parent / "report.json"
        p = subprocess.run([sys.executable, str(TOOL), str(ws), "--write", "--report", str(rep)], capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        R = store.load(ws)
        F = C.run(ws, R)
        self.assertEqual([x for x in F["K21"] if "items_not_done" not in x[1]], [])  # the finding's field is J (G1-20)
        for k in ("K18", "K24", "K25", "K27"):
            self.assertEqual(F[k], [], k)
        self.assertEqual(R["legacy"], [("findings", "F-0001", "field `items_not_done` (derived under revision 4)")])
        i2 = R["ISS"]["I-0002"]
        self.assertEqual((i2["status"], i2["acts"][0]["act"], i2["acts"][0]["disposing"]), ("open", "deferral", "the hardware review"))
        self.assertEqual(i2["acts"][0]["where"], "reply to V2 at " + store.resolve(ws, "fx-read"))
        self.assertEqual([x["label"] for x in i2["admissible"] if x["open"]], ["b"])
        # G1-24, increment 4: nothing follows "Recommendation: (a)." in I-0006: the rationale is the answer's own text
        self.assertEqual(R["ISS"]["I-0006"]["recommended"], {"label": "a", "rationale": "drop it"})
        self.assertFalse([x for x in F["K12"] if "I-0006" in x[0] and "rationale" in x[1]])
        self.assertIn("Empty rationales after the migration: 0", p.stdout)
        self.assertEqual(R["CTX"]["spare"]["status"], "withdrawn")
        self.assertEqual(R["CTX"]["spare"]["issue"], "I-0006")
        self.assertEqual(R["PARTS"]["FX-1-2.2"][0]["rests_on"], ["FX-1-2.1"])
        self.assertEqual(R["ISS"]["I-0005"]["dispositions"], [{"ref": "FX-1-2.1", "words": ["10 MHz"], "disposition": "stands"}])
        self.assertEqual(R["topics"][0]["tailoring"]["words"], build.CONFIRM_WORDS)
        self.assertEqual(R["approvals"][0]["tag"], "fx-v1")
        j = json.loads(rep.read_text())["judged"]
        self.assertIn("FX-1-2.2", " ".join(j["rows"]["G1-01"]["parts"]))
        self.assertEqual(j["rows"]["G1-20"]["findings"], ["F-0001"])
        p = subprocess.run([sys.executable, str(TOOL), str(ws), "--write"], capture_output=True, text=True)
        self.assertIn("changes not committed", p.stderr)

    def test_parse_analysis(self):
        a = MIG.parse_analysis("Admissible answers. (a) Inside; (b) Outside. (c) left open or deferred: stays. "
                               "Recommendation: (b). Because the words say so.")
        self.assertEqual([(x["label"], x["open"]) for x in a["admissible"]], [("a", False), ("b", False), ("c", True)])
        self.assertEqual(a["admissible"][0]["text"], "Inside")
        self.assertEqual(a["recommended"], {"label": "b", "rationale": "Because the words say so."})
        self.assertIsNone(MIG.parse_analysis("Admissible answers: a correction, or left open or deferred.")["open"])
        self.assertEqual(MIG.parse_analysis("(a) x. (b) left open or deferred. No recommendation beyond (b): none decides.")
                         ["recommended"]["label"], "b")
        self.assertEqual(a["rationale_from"], "after")

    def test_rationale_in_the_recommended_answer(self):
        """G1-24 (increment 4): 76 analyses of the L4 run end "Recommendation: (a)." with their reason in the text of (a);
        the rationale is that text, verbatim, never empty."""
        a = MIG.parse_analysis('Admissible answers. (a) Outside: the row stays. Follows "externally-supplied" in SFU-15.10-8. '
                               "(b) Inside. (c) left open or deferred: stays. Recommendation: (a).")
        self.assertEqual(a["recommended"], {"label": "a", "rationale": 'Outside: the row stays. Follows "externally-supplied" in SFU-15.10-8.'})
        self.assertEqual(a["rationale_from"], "answer")
        self.assertTrue(MIG.BASIS.search(a["recommended"]["rationale"]))
        b = MIG.parse_analysis("(a) `in`: images are sent. (b) left open or deferred. Recommendation: (a).")
        self.assertEqual(b["recommended"]["rationale"], "`in`: images are sent.")
        self.assertFalse(MIG.BASIS.search(b["recommended"]["rationale"]))


if __name__ == "__main__":
    unittest.main()
