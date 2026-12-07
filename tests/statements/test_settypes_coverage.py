"""Tests of settypes.py and coverage.py. Run: python3 tests/statements/test_settypes_coverage.py"""
import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "statements"))
import coverage  # noqa: E402
import settypes  # noqa: E402

TAB = "| ID | Text | Type | Reason |\n|---|---|---|---|\n| X-6.1-1 | Rate is 19 Gbps \\| A2 |  |  |\n| X-6.1-2.1 | A buffer per lane. |  |  |\n| X-6.2-1 | Zeros on unmapped channels. |  |  |\n"
REQ = "| ID | Requirement | From | Author row | Note |\n|---|---|---|---|---|\n| X-REQ-001 | The X shall run at 19 Gbps. | X-6.1-1, [X-6.1-2.1] | — | held: ISS-1 |\n"


def run(f, args):
    with contextlib.redirect_stdout(io.StringIO()) as o:
        return f(args), o.getvalue()


class T(unittest.TestCase):
    def test_both(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            (d / "s").mkdir()
            ch, tsv, req = d / "s" / "06.md", d / "c.tsv", d / "r.md"
            ch.write_text(TAB)
            tsv.write_text('X-6.1-1\trequirement\t"19 Gbps", "A2"\nX-6.1-2.1\tdecision\t"A buffer per lane"\n')
            rc, out = run(settypes.main, ["x", str(ch), str(tsv)])
            self.assertEqual(rc, 0)
            self.assertIn("2 written; 1 without type: X-6.2-1", out)
            self.assertIn('| X-6.1-1 | Rate is 19 Gbps \\| A2 | requirement | "19 Gbps", "A2" |', ch.read_text())
            tsv.write_text("X-9-1\trequirement\t\n")
            before = ch.read_text()
            self.assertEqual(run(settypes.main, ["x", str(ch), str(tsv)])[0], 1)
            self.assertEqual(ch.read_text(), before)
            req.write_text(REQ)
            rc, out = run(coverage.main, ["x", str(d / "s"), str(req), "--sections", "6.1,6.2"])
            self.assertEqual(rc, 0)
            self.assertIn("1 requirements; 1 of 1 requirement statements cited; 1 without author row; 1 held", out)
            tsv.write_text("X-6.2-1\trequirement\t\n")
            run(settypes.main, ["x", str(ch), str(tsv)])
            rc, out = run(coverage.main, ["x", str(d / "s"), str(req), "--sections", "6.1,6.2"])
            self.assertEqual(rc, 1)
            self.assertIn("not cited: X-6.2-1", out)
            req.write_text(REQ.replace("[X-6.1-2.1]", "X-6.1-2.1, X-7-1"))
            rc, out = run(coverage.main, ["x", str(d / "s"), str(req), "--sections", "6.1"])
            self.assertIn("unknown statement: X-REQ-001: X-7-1", out)
            self.assertIn("not a requirement statement: X-REQ-001: X-6.1-2.1 (decision)", out)
            # an author row of another file accounts for a statement of the slice
            req.write_text(REQ)
            (d / "other.md").write_text(REQ.replace("X-REQ-001", "X-REQ-002").replace("| — |", "| X-A-01 (X-6.2-1) |"))
            rc, out = run(coverage.main, ["x", str(d / "s"), str(req), "--sections", "6.1,6.2"])
            self.assertEqual(rc, 0)
            self.assertIn("2 of 2 requirement statements cited (1 as author row)", out)
            # an escaped quote is refused and nothing is written
            tsv.write_text('X-6.1-1\trequirement\t\\"19 Gbps\\"\n')
            before = ch.read_text()
            rc, out = run(settypes.main, ["x", str(ch), str(tsv)])
            self.assertEqual(rc, 1)
            self.assertIn("escaped quote", out)
            self.assertEqual(ch.read_text(), before)


if __name__ == "__main__":
    unittest.main()
