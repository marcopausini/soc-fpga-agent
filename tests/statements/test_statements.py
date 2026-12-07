"""Tests of tools/statements/statements.py. Run: python3 tests/statements/test_statements.py"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "statements"))
import statements as st  # noqa: E402

DOC = b"""<html><head><title>x</title></head><body>
<div class="title">Doc <b>title</b> here</div>
<h1>1. Intro</h1><p>First   para.</p>
<div class="note"><strong>Note.</strong> Bare text.</div>
<ul><li>Outer<ul><li>Inner</li></ul></li></ul>
<h2>1.1 Sub</h2><table><tr><th>A</th><th>B</th></tr><tr><td>1</td><td>x | y</td></tr></table>
<svg><text>hidden</text></svg><nav><p>toc</p></nav>
<h1>2. Next</h1><dl><dt>T</dt><dd>D</dd></dl>
</body></html>"""


class T(unittest.TestCase):
    def test_rows_and_locations(self):
        self.assertEqual(st.parse_html(DOC), [
            ("0", "1", "Doc title here"), ("1", "1", "1. Intro"), ("1", "2", "First para."), ("1", "3.1", "Note."),
            ("1", "3.2", "Bare text."), ("1", "4", "Outer"), ("1", "5", "Inner"), ("1.1", "1", "1.1 Sub"),
            ("1.1", "2", "A | B"), ("1.1", "3", "1 | x | y"), ("2", "1", "2. Next"), ("2", "2", "T: D")])

    def test_sentences(self):
        t = "Rate is 19.6 Gbps (see Fig. 4.1). It uses e.g. Aurora. Done (§6.2)."
        self.assertEqual(st.sentences(t), ["Rate is 19.6 Gbps (see Fig. 4.1).", "It uses e.g. Aurora.", "Done (§6.2)."])
        self.assertEqual(st.sentences("No split here"), ["No split here"])

    def test_refuses_unclosed_row(self):
        with self.assertRaises(st.Refused):
            st.parse_html(b"<ul><li>a<p>b</li></ul>")

    def test_rerun_keeps_classes_and_bytes(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "s.html"
            src.write_bytes(DOC)
            out = Path(d) / "out"
            self.assertEqual(st.main(["x", str(src), str(out)]), 0)
            f = out / "01.md"
            first = f.read_text()
            self.assertIn("| STM-1.1-3 | 1 \\| x \\| y |  |  |", first)
            f.write_text(first.replace("| STM-1-2 | First para. |  |  |", "| STM-1-2 | First para. | information | intro |"))
            st.main(["x", str(src), str(out)])
            self.assertIn("| STM-1-2 | First para. | information | intro |", f.read_text())
            src.write_bytes(DOC.replace(b"First   para.", b"Changed."))
            st.main(["x", str(src), str(out)])
            self.assertIn("| STM-1-2 | Changed. |  |  |", f.read_text())


if __name__ == "__main__":
    unittest.main()
