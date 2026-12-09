"""AE-01 CA-1: the tool interface an agent uses without reading the code (review R4, CA-1), and the rule that a failed or
missing call is never a disposition (review §9 "adopt")."""
import json
import os
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE / "fixtures"))
import build  # noqa: E402
from test_checks_states import clean_ws, find, mutate, run  # noqa: E402
import store  # noqa: E402
import readings as RD  # noqa: E402

ENG = HERE.parents[2] / "soc-fpga-engineering"
os.environ.setdefault("SYR_METHODOLOGY_REPO", str(ENG))
W = build.W


def jl(*rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def lines(p):
    return p.stdout.strip().splitlines()


class Get(unittest.TestCase):
    def test_whole_kind_refused_where_selections_exist(self):
        ws = clean_ws()
        for kind in ("parts", "requirements", "statements"):
            p = run(ws, "get", kind)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("SYR.R38", p.stderr)
        self.assertEqual(run(ws, "get", "issues").returncode, 0)

    def test_named_selection_with_count_and_exact_id(self):
        ws = clean_ws()
        p = run(ws, "get", "requirements", "--where", "id=R-0a0")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(lines(p), ["selection get requirements --where id=R-0a0: 0 records"])
        p = run(ws, "get", "requirements", "--where", "id^=R-0a0", "--fields", "id")
        self.assertEqual(lines(p)[0], "selection get requirements --where id^=R-0a0: 5 records")
        p = run(ws, "get", "requirements", "--where", "id=R-0a01", "--fields", "id,text")
        self.assertEqual(len(lines(p)), 2)
        self.assertEqual(json.loads(lines(p)[1])["id"], "R-0a01")

    def test_scope_and_list_fields(self):
        ws = clean_ws()
        p = run(ws, "get", "parts", "--scope", "section:1.1")
        self.assertEqual(p.returncode, 0, p.stderr)
        rows = [json.loads(x) for x in lines(p)[1:]]
        self.assertTrue(rows and all(r["statement"].startswith("FX-1.1-") for r in rows))
        self.assertTrue(all("by" not in r for r in rows))
        self.assertTrue(all("by" in json.loads(x) for x in lines(run(ws, "get", "parts", "--scope", "section:1.1", "--by"))[1:]))
        p = run(ws, "get", "issues", "--where", "items~=FX-1-2.1", "--fields", "id")
        self.assertEqual(p.returncode, 0, p.stderr)

    def test_unknown_kind_and_where_form_refused(self):
        ws = clean_ws()
        self.assertIn("no record kind", run(ws, "get", "widgets").stderr)
        self.assertIn("field=value", run(ws, "get", "issues", "--where", "nonsense").stderr)


class Find(unittest.TestCase):
    def test_search_the_listing(self):
        ws = clean_ws()
        p = run(ws, "find", "5 dBm")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(lines(p)[0].startswith("selection find '5 dBm': "))
        n = int(lines(p)[0].split(": ")[1].split()[0])
        self.assertEqual(n, len(lines(p)) - 1)
        self.assertGreater(n, 0)
        self.assertIn("[classified]", lines(p)[1])

    def test_bad_pattern_refused(self):
        self.assertIn("not a regular expression", run(clean_ws(), "find", "(").stderr)


class NewId(unittest.TestCase):
    def test_unused_and_never_drawn_twice(self):
        ws = clean_ws()
        mutate(ws, lambda X, w: X["issues"].append(dict(find(X["issues"], id="I-0001"), id="I-dead")))
        mutate(ws, lambda X, w: X.__setitem__("issues", [i for i in X["issues"] if i["id"] != "I-dead"]))
        got = set()
        for _ in range(3):
            p = run(ws, "new-id", "I", "--n", "5")
            self.assertEqual(p.returncode, 0, p.stderr)
            ids = lines(p)[-1].split()
            self.assertEqual(len(ids), 5)
            got |= set(ids)
        self.assertEqual(len(got), 15)
        self.assertNotIn("I-dead", got)  # used in the history
        self.assertTrue(all(i not in {"I-0001", "I-0002", "I-0003", "I-0004", "I-0005"} for i in got))
        drawn = (Path(ws) / ".git/syr-ids-drawn").read_text().split()
        self.assertEqual(set(drawn), got)
        # all but 1,000 identifiers drawn: the next ones come from the 1,000 only
        free = {f"I-{n:04x}" for n in range(0, 65536, 65)} - got
        (Path(ws) / ".git/syr-ids-drawn").write_text("\n".join(f"I-{n:04x}" for n in range(65536) if f"I-{n:04x}" not in free) + "\n")
        ids = lines(run(ws, "new-id", "I", "--n", "5"))[-1].split()
        self.assertTrue(set(ids) <= free, ids)


class Merge(unittest.TestCase):
    def test_one_field_changed_and_the_merged_record_validated(self):
        ws = clean_ws()
        before = store.load(ws)["ISS"]["I-0002"]
        p = run(ws, "put", "issues", "--merge", stdin=jl({"id": "I-0002", "remark": "merged", "by": W}))
        self.assertEqual(p.returncode, 0, p.stderr)
        after = store.load(ws)["ISS"]["I-0002"]
        self.assertEqual(after["remark"], "merged")
        self.assertEqual({k: v for k, v in after.items() if k != "remark"}, {k: v for k, v in before.items() if k != "remark"})
        p = run(ws, "put", "issues", "--merge", stdin=jl({"id": "I-0002", "status": "closed", "by": W}))
        self.assertNotEqual(p.returncode, 0)  # closed without closed_how: the merged record is validated as a whole put
        self.assertIn("--merge: no issues", run(ws, "put", "issues", "--merge", stdin=jl({"id": "I-ffff", "by": W})).stderr)
        self.assertIn("keyed kind", run(ws, "put", "parts", "--merge", stdin=jl({"statement": "FX-1-1", "by": W})).stderr)


class RulesChecksStatus(unittest.TestCase):
    def test_rules_by_section(self):
        p = run(clean_ws(), "rules", "writer", "--sections", "6.3")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("### 6.3 Formulation", p.stdout)
        self.assertNotIn("### 5.2 The type test", p.stdout)

    def test_check_list(self):
        p = run(clean_ws(), "check", "--list")
        ks = [x.split()[0] for x in lines(p)]
        self.assertEqual(ks, [f"K{n:02d}" for n in range(1, 24)])

    def test_status_scoped_and_unknown_scope_refused(self):
        ws = clean_ws()
        p = run(ws, "status", "--scope", "section:1.1")
        self.assertEqual(p.returncode, 0, p.stderr)
        p = run(ws, "status", "--scope", "chapter:1")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("unknown scope", p.stderr)


class ScopedStatus(unittest.TestCase):
    def test_a_scoped_status_lists_only_what_touches_the_scope(self):
        """CA-9 smoke run: `status --scope` listed other units' unread items and checks, so a unit could not see it was done."""
        ws = clean_ws()
        mutate(ws, lambda X, w: X["requirements"].append(dict(find(X["requirements"], id="R-0a01"), id="R-0b01")))
        full = run(ws, "status").stdout
        self.assertIn("requirement R-0b01", full)
        p = run(ws, "status", "--scope", "ids:FX-1.1-2.2")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertNotIn("R-0b01", p.stdout)
        self.assertIn("not counted", lines(p)[0])
        self.assertIn("requirements", next(x for x in lines(p) if x.strip().startswith("SRC-")))


class Claim(unittest.TestCase):
    def test_one_holder(self):
        ws = clean_ws()
        self.assertEqual(run(ws, "claim", "unit:1.1", "--instance", "lead-a").returncode, 0)
        self.assertIn("claimed by lead-a", run(ws, "claim", "unit:1.1", "--instance", "lead-b").stderr)
        self.assertNotEqual(run(ws, "claim", "unit:1.1", "--release", "--instance", "lead-b").returncode, 0)
        self.assertEqual(run(ws, "claim", "unit:1.1", "--release", "--instance", "lead-a").returncode, 0)
        self.assertEqual(run(ws, "claim", "unit:1.1", "--instance", "lead-b").returncode, 0)


class Readings(unittest.TestCase):
    def test_packet_prints_the_launch_text_and_the_audit_compares_it(self):
        ws = clean_ws()
        p = run(ws, "reading", "packet", "source", "section:1.1", "--tag", "fx-offer")
        self.assertEqual(p.returncode, 0, p.stderr)
        rid = lines(p)[-1]
        d = Path(ws) / "syr/packets" / rid
        launch = json.loads((d / "meta.json").read_text())["launch"]
        self.assertIn("  " + launch, lines(p))
        self.assertIn(str(d.resolve()), launch)

        def transcript(prompt, calls=()):
            t = Path(ws).parent / f"t-{abs(hash(prompt)) % 9999}.jsonl"
            rows = [{"type": "user", "message": {"role": "user", "content": prompt}}]
            rows += [{"type": "assistant", "message": {"content": [{"type": "tool_use", "name": n, "input": i}]}} for n, i in calls]
            t.write_text(jl(*rows))
            return t
        ok = RD.audit(transcript(launch), "reader", d)
        self.assertEqual(ok["breaches"], [])
        bad = RD.audit(transcript(launch + " Also look at the parts."), "reader", d)
        self.assertTrue(any(b.startswith("prompt:") for b in bad["breaches"]))
        # the reader's own spilled output and the methodology repository the tool reads are not breaches (L4 s61r)
        spill = "/home/u/.claude/projects/p/s/tool-results/b1.txt"
        t = transcript(launch, [("Bash", {"command": f"SYR_METHODOLOGY_REPO=/home/u/eng python3 x"}),
                                ("Read", {"file_path": spill})])
        t.write_text(t.read_text() + jl({"type": "user", "message": {"content": [
            {"type": "tool_result", "content": f"Output too large. Full output saved to: {spill}"}]}}))
        self.assertEqual(RD.audit(t, "reader", d)["breaches"], [])
        # as the harness writes it: the path inside JSON text, followed by an escaped newline (CA-9 u113-a1)
        t.write_text(t.read_text().replace(f"saved to: {spill}", f"saved to: {spill}\nPreview"))
        self.assertEqual(RD.audit(t, "reader", d)["breaches"], [])
        other = transcript(launch, [("Read", {"file_path": "/home/u/.claude/projects/p/s/tool-results/other.txt"})])
        self.assertTrue(RD.audit(other, "reader", d)["breaches"])

    def test_audit_lists_get_and_find_as_selections(self):
        ws = clean_ws()
        t = Path(ws).parent / "w.jsonl"
        t.write_text(jl({"type": "user", "message": {"content": "unit 1"}},
                        {"type": "assistant", "message": {"content": [
                            {"type": "tool_use", "name": "Bash", "input": {"command": "$SYR get parts --scope unit:1"}},
                            {"type": "tool_use", "name": "Bash", "input": {"command": "$SYR find 'dBm'"}}]}}))
        self.assertEqual(len(RD.audit(t, "writer")["selections"]), 2)

    def test_compare_at_the_revision_read_and_reread_scope(self):
        """`reading compare` lists the differences K23 counts, at the revision the reader read; a later put does not hide
        them. `--reread` reads again exactly the items settled `corrected`."""
        ws = clean_ws()
        p = run(ws, "reading", "compare", "requirement-1")
        self.assertEqual(p.returncode, 0, p.stderr)
        first = json.loads(p.stdout[p.stdout.index("["):])
        self.assertTrue(all("settle_form" in d and "settled_by_K23" in d for d in first))
        self.assertIn("against revision", lines(p)[0])
        mutate(ws, lambda X, w: find(X["requirements"], id="R-0a01").update(text="Where mode is A, the UNIT shall output 7 dBm."))
        again = json.loads((q := run(ws, "reading", "compare", "requirement-1")).stdout[q.stdout.index("["):])
        self.assertEqual([(d["item"], d["difference"]) for d in again], [(d["item"], d["difference"]) for d in first])
        self.assertIn("no item settled as `corrected`", run(ws, "reading", "packet", "requirement", "--reread", "requirement-1",
                                                           "--tag", "fx-offer").stderr)
        mutate(ws, lambda X, w: X["settlements"].append({"reading": "requirement-1", "item": "R-0a02", "difference": "changed",
                                                          "settled": "corrected: value", "by": W}))
        build.git(ws, "tag", "-a", "fx-corr", "-m", "c")
        p = run(ws, "reading", "packet", "requirement", "--reread", "requirement-1", "--tag", "fx-corr")
        self.assertEqual(p.returncode, 0, p.stderr)
        meta = json.loads((Path(ws) / "syr/packets" / lines(p)[-1] / "meta.json").read_text())
        self.assertEqual(meta["scope"], "ids:R-0a02")
        self.assertEqual(meta["items"], ["R-0a02"])

    def test_compare_keeps_a_difference_the_writer_has_since_put(self):
        """Trial s61: a difference vanished from `reading compare` once the parts were put; K23 kept counting it."""
        ws = clean_ws()
        rid = lines(run(ws, "reading", "packet", "source", "ids:FX-1-6", "--tag", "fx-offer"))[-1]
        p = run(ws, "reading", "submit", rid, "-", "--instance", "r", "--model", "opus",
                stdin=jl({"item": "FX-1-6", "required": ["Figure 1 shows the clock."], "undecided": []}))
        self.assertEqual(p.returncode, 0, p.stderr)

        def diffs():
            q = run(ws, "reading", "compare", rid)
            self.assertEqual(q.returncode, 0, q.stderr)
            return [(d["item"], d["difference"], d["settled_by_K23"]) for d in json.loads(q.stdout[q.stdout.index("["):])]
        self.assertEqual(diffs(), [("FX-1-6", "required by the reader only", False)])
        p = run(ws, "put", "parts", stdin=jl({"statement": "FX-1-6", "words": ["Figure 1 shows the clock."], "type": "requirement",
                                             "kind": None, "ground": "external need", "names": [], "reason": "reading",
                                             "added_by_reading": rid, "by": W}))
        self.assertEqual(p.returncode, 0, p.stderr)
        p = run(ws, "put", "settlements", stdin=jl({"reading": rid, "item": "FX-1-6", "difference": "required by the reader only",
                                                   "settled": "added as requirement", "by": W}))
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertEqual(diffs(), [("FX-1-6", "required by the reader only", True)])

    def test_a_short_difference_is_placed_where_it_was_compared(self):
        """CA-9, SFU-11.3-58.2: "and" first occurs inside "handoff"; K23 looked there and found no requirement part."""
        import checks as C
        s = {"id": "X-1", "text": "A handoff step; the unit sends and the host acks."}
        parts = [{"statement": "X-1", "words": ["A handoff step;"], "type": "information"},
                 {"statement": "X-1", "words": ["the unit sends and the host acks."], "type": "requirement"}]
        R = {"S": {"X-1": s}, "PARTS": {"X-1": parts}, "ISS": {}, "issues": []}
        at = s["text"].index(" and ") + 1
        d = {"item": "X-1", "difference": "required by the writer only", "words": "and", "at": [at, at + 3]}
        self.assertIsNone(C._settled_mechanically(R, d, [{}], {"header": {"kind": "source"}}))
        d.pop("at")
        self.assertIsNotNone(C._settled_mechanically(R, d, [{}], {"header": {"kind": "source"}}))

    def test_requirement_packet_shows_a_condition_row_it_names(self):
        ws = clean_ws()
        p = run(ws, "reading", "packet", "requirement", "ids:R-0a03", "--tag", "fx-offer")
        body = json.loads((Path(ws) / "syr/packets" / lines(p)[-1] / "packet.json").read_text())
        self.assertEqual([c["dimension"] for c in body["requirements"][0]["conditions"]], ["mode"])
        self.assertTrue(RD._names_condition({"dimension": "satellite type", "wordings": {"F": ["FPGA satellite", "FPGA"]}},
                                            "Where the FPGA satellite is used, ..."))
        self.assertFalse(RD._names_condition({"dimension": "satellite type", "wordings": {"F": ["FPGA"]}}, "The FPGA shall ..."))


class NeverADisposition(unittest.TestCase):
    """Review §9 "adopt": a failed or missing call is never a disposition; an unavailable check is not a pass."""

    def test_records_at_an_unreadable_revision_are_refused_not_empty(self):
        ws = clean_ws()
        with self.assertRaises(store.Refused):
            store.read_file(ws, f"{store.REC}/parts.jsonl", "0" * 40)
        p = run(ws, "check", "--rev", "deadbeef")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("passes", p.stdout)
        # a kind absent at a real revision is empty, as before
        first = build.git(ws, "rev-list", "--max-parents=0", "HEAD").split()[0]
        self.assertEqual(store.read_file(ws, f"{store.REC}/no-such-kind.jsonl", first), "")

    def test_a_packet_never_submitted_leaves_its_items_unread(self):
        ws = clean_ws()
        R = store.load(ws)
        before = RD.not_read(R)
        mutate(ws, lambda X, w: X["requirements"].append(dict(find(X["requirements"], id="R-0a01"), id="R-0b01")))
        build.git(ws, "tag", "-a", "fx-new", "-m", "n")
        p = run(ws, "reading", "packet", "requirement", "ids:R-0b01", "--tag", "fx-new")
        self.assertEqual(p.returncode, 0, p.stderr)
        R = store.load(ws)
        self.assertIn(("requirement", "R-0b01"), RD.not_read(R))
        self.assertEqual(set(RD.not_read(R)) - {("requirement", "R-0b01")}, set(before))
        st = run(ws, "status")
        self.assertNotIn("0 items remain", lines(st)[0])

    def test_a_failed_submit_records_nothing(self):
        ws = clean_ws()
        rid = lines(run(ws, "reading", "packet", "source", "section:1.1", "--tag", "fx-offer"))[-1]
        n = len(store.load(ws)["readings"])
        p = run(ws, "reading", "submit", rid, "-", "--instance", "r", "--model", "opus", stdin="not json\n")
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(len(store.load(ws)["readings"]), n)
        self.assertEqual(store.git(ws, "status", "--porcelain", "--", store.REC).strip(), "")


if __name__ == "__main__":
    unittest.main()
