"""EC-04 replay of trial 2, and EC-05 views on the replay (built twice identically, no proposal among the set, counts)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "tools" / "syr"))
import replay  # noqa: E402
import model as M  # noqa: E402
import views as V  # noqa: E402


# Pinned to revision 3 (evaluation amendment A8, WI-010): EC-04 is run with the tool at revision 3 (`c1b7e82`), never again
# at revision 4; the replay's expected counts and views are those of process.md@9e3275f.
@unittest.skip("EC-04 is pinned to the tool at revision 3 (c1b7e82; evaluation amendment A8)")
@unittest.skipUnless(replay.TRIAL.is_dir() and replay.SRC.is_file(), "trial 2 data or SFU source not beside soc-fpga-agent")
class EC04Replay(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ws = replay.build_replay(tempfile.mkdtemp(prefix="syr-replay-"))
        cls.R, cls.got = replay.counts(cls.ws)

    def test_every_difference_explained(self):
        out = Path(tempfile.mkdtemp()) / "report.md"
        unexplained, _, _ = replay.report(self.ws, self.R, self.got, out)
        self.assertEqual(unexplained, [])

    def test_the_main_counts_are_reproduced(self):
        for k in ("parts", "requirement parts", "external need", "imposed", "context parts", "information parts",
                  "decision parts", "open parts", "requirements live", "withdrawn", "with a marker", "issues", "closed",
                  "settlements", "reading items kept", "parts added by the source reading"):
            with self.subTest(count=k):
                self.assertEqual(self.got[k], replay.EXPECTED[k])

    def test_views_on_the_replay(self):
        for name in ("V1", "V2", "V3", "V4", "V5", "V6"):
            with self.subTest(view=name):
                a = V.render(V.build(str(self.ws), self.R, name, "HEAD", replay.SCOPE), "json")
                b = V.render(V.build(str(self.ws), self.R, name, "HEAD", replay.SCOPE), "json")
                self.assertEqual(a, b)
                v = json.loads(a)
                if name == "V3":
                    ids = {r["id"] for s in v["sections"] for r in s["requirements"]}
                    self.assertFalse(ids & M.proposed(self.R))
                    self.assertEqual(v["count"], len(ids))
                    md = V.render(v, "md")
                    self.assertTrue(all(line.startswith("- **") for line in md.splitlines() if " · R-" in line))
                if name == "V6":
                    self.assertEqual(v["count"], len(v["items"]))
                if name == "V2":
                    named = sum(len(b["items"]) for b in v["blocks"])
                    self.assertEqual(sum(it["content"] is None for b in v["blocks"] for it in b["items"]), 0, f"of {named}")


if __name__ == "__main__":
    unittest.main()
