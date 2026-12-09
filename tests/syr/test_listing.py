"""EC-01: listing fidelity on both SFU sources (read only): SYR.R16, SYR.R17; identifiers and Text of the earlier SFU listing
kept; a rerun gives the same bytes. Under a minute (about one second)."""
import re
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "fixtures"))
sys.path.insert(0, str(HERE.parents[1] / "tools" / "syr"))
import build  # noqa: E402
import listing  # noqa: E402
from test_checks_states import run  # noqa: E402

SFU = HERE.parents[2] / "soc-fpga-sfu-workspace"
SOURCES = [("sfu_v06_11_final.html", "SRC-SFU", "SFU"), ("obg_v06_11_final.html", "SRC-OBG", "OBG")]


def earlier_listing():
    old = {}
    for md in sorted((SFU / "syr" / "statements").glob("*.md")):
        for line in md.read_text(encoding="utf-8").splitlines():
            c = [x.strip() for x in re.split(r"(?<!\\)\|", line)]
            if len(c) == 6 and re.fullmatch(r"SFU-[\w.-]+", c[1]):
                old[c[1]] = re.sub(r"\\(.)", r"\1", c[2])
    return old


@unittest.skipUnless((SFU / "sources").is_dir(), "soc-fpga-sfu-workspace not cloned beside soc-fpga-agent")
class EC01Listing(unittest.TestCase):
    def test_listing_checks_hold_on_both_sources(self):
        for f, sid, prefix in SOURCES:
            with self.subTest(source=f):
                raw = (SFU / "sources" / f).read_bytes()
                items = listing.list_source(raw, sid, prefix)
                fails, dropped = listing.listing_checks(raw, items)
                self.assertEqual({k: v for k, v in fails.items() if v}, {})
                self.assertGreater(len(items), 500)

    def test_identifiers_and_text_of_the_earlier_listing_kept(self):
        raw = (SFU / "sources" / SOURCES[0][0]).read_bytes()
        new = {s["id"]: s["text"] for s in listing.list_source(raw, "SRC-SFU", "SFU") if s["kind"] != "figure"}
        old = earlier_listing()
        self.assertEqual(len(old), 1353)
        self.assertEqual(set(new), set(old))
        self.assertEqual([k for k in old if old[k] != new[k]], [])

    def test_rerun_same_bytes_through_the_cli(self):
        d = Path(tempfile.mkdtemp()) / "w"
        d.mkdir()
        build.git(d, "init", "-q")
        build.git(d, "config", "user.email", "t@t")
        build.git(d, "config", "user.name", "t")
        self.assertEqual(run(d, "init", "--methodology", "9e3275f").returncode, 0)
        for f, sid, prefix in SOURCES:
            p = run(d, "list", str(SFU / "sources" / f), "--id", sid, "--prefix", prefix)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertIn("SYR.R16 holds; SYR.R17 holds", p.stdout)
        first = (d / "syr/records/statements.jsonl").read_bytes()
        for f, sid, prefix in SOURCES:
            p = run(d, "list", str(SFU / "sources" / f), "--id", sid, "--prefix", prefix)
            self.assertIn("Text changed 0; structure changed 0; added 0; removed 0", p.stdout)
        self.assertEqual(first, (d / "syr/records/statements.jsonl").read_bytes())

    def test_covered_label_marked(self):
        raw = (SFU / "sources" / SOURCES[0][0]).read_bytes()
        figs = [s for s in listing.list_source(raw, "SRC-SFU", "SFU") if s["kind"] == "figure"]
        self.assertTrue(any(s.get("covered") for s in figs))
        for s in figs:
            self.assertTrue(set(s.get("covered") or []) <= set(s["labels"]))


if __name__ == "__main__":
    unittest.main()
