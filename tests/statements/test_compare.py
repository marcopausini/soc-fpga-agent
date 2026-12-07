"""Tests of tools/statements/compare.py. Run: python3 tests/statements/test_compare.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "statements"))
import compare  # noqa: E402

BODY = "| ID | Text | Type | Reason |\n|---|---|---|---|\n| X-6.1-1 | Rate is 19.6608 Gbps on 4 lanes, TRACKER_CH set, 1PPS_SEQ_ERR raised, EPOCH-STATUS read, see SFU-SIG-02, OI-S15, CRC-32 and SFU-BG-* rows. |  |  |\n| X-6.2-1 | Frame of 5,760 bins. |  |  |\n"
TAB = "| ID | Text | Type | Reason |\n|---|---|---|---|\n| X-18.1-1 | R-01 \\| Rate 19.6608 Gbps, 5,760 bins, 76 slots \\| §6.1 |  |  |\n| X-18.1-2 | R-02 \\| 5,760 bins \\| §6.2 |  |  |\n"


class T(unittest.TestCase):
    def test_values_and_names(self):
        with tempfile.TemporaryDirectory() as d:
            s = Path(d) / "s"
            s.mkdir()
            (s / "06.md").write_text(BODY)
            (s / "18.md").write_text(TAB)
            self.assertEqual(compare.main(["x", str(s), str(Path(d) / "o"), "--tables", "18"]), 0)
            v = (Path(d) / "o" / "values.md").read_text()
            self.assertIn("| X-18.1-1 | R-01 | §6.1 | 5760, 76 | 5760: X-6.2-1; 76: nowhere |", v)
            self.assertNotIn("X-18.1-2", v)
            n = (Path(d) / "o" / "names.md").read_text()
            self.assertIn("| TRACKER_CH | X-6.1-1 | 6 |", n)
            self.assertIn("| 1PPS_SEQ_ERR | X-6.1-1 | 6 |", n)
            self.assertIn("| EPOCH-STATUS | X-6.1-1 | 6 |", n)
            self.assertIn("| SFU-BG-* | X-6.1-1 | 6 |", n)
            for no in ("SFU-SIG", "OI-S15", "CRC-32"):
                self.assertNotIn("| " + no, n)


if __name__ == "__main__":
    unittest.main()
