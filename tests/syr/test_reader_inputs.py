"""`tools/syr/scripts/reader_inputs.py`: the inputs of the quality reader for one unit, on the made-up project of part I2c
(no project content). Covers: the six files and the key map; one item per split row, finding and proposal; the
shuffle fixed by its seed; nothing the reader must not get (identifiers of the run, status, answers)."""
import importlib.util
from pathlib import Path

import yaml

from conftest import make_project
from i2c_project import fake, fields_for, imported, split_all
from test_i2c_propose import PROPOSALS, run_unit

SCRIPT = Path(__file__).resolve().parents[2] / "tools" / "syr" / "scripts" / "reader_inputs.py"
spec = importlib.util.spec_from_file_location("reader_inputs", SCRIPT)
RI = importlib.util.module_from_spec(spec)
spec.loader.exec_module(RI)

FINDING = {"key": "f1", "concerns": ["DUT-IF-02"], "mark": "ambiguous",
           "quotes": [{"ref": "KZXC2K", "exact": "two serial ports"}], "question": "Two?",
           "options": [{"key": "a", "text": "Yes.", "effect": "close"}, {"key": "b", "text": "No.", "effect": "open"}],
           "recommendation": "a", "reason": "Made up.", "reworded": "The DUT shall provide two serial ports."}


def build(project, tmp_path, seed=None):
    imported(project)
    out = tmp_path / "out"
    split_all(project, out)
    run_unit(project, out, "2.1", reply={"findings": [FINDING], "rows": fields_for(project.store(out), "2.1")})
    run_unit(project, out, "2.1", "propose", {"proposals": PROPOSALS})
    dest = tmp_path / "dest"
    args = ["--out", str(out), "--calls", str(project.calls), "--unit", "2.1", "--dest", str(dest),
            "--project", str(project.root)]
    if seed is not None:
        args += ["--seed", str(seed)]
    assert RI.main(args) == 0
    return dest / "2.1"


def items_of(d):
    return yaml.safe_load((d / "items.yaml").read_text(encoding="utf-8"))["items"]


def test_reader_inputs_files_and_items(project, tmp_path):
    d = build(project, tmp_path)
    assert sorted(p.name for p in d.iterdir()) == ["items.yaml", "keymap.yaml", "packet.md", "rows.md", "rulings.md",
                                                  "system.md", "tree.md"]
    items = items_of(d)
    kinds = sorted(i["kind"] for i in items)
    assert kinds.count("finding") == 1 and kinds.count("proposal") == 2 and kinds.count("split") == 3  # rows IF-01, 02, 06
    assert [i["key"] for i in items] == [f"I{n}" for n in range(1, len(items) + 1)]
    sp = next(i for i in items if i["kind"] == "split" and i["sid"] == "DUT-IF-01")
    assert sp["tree"][0]["when"] == "When the host link is enabled"
    assert sp["tree"][0]["children"][0]["reading"] == "When the host link is enabled the DUT shall answer each host request within 10 µs"
    two = next(i for i in items if i["kind"] == "split" and i["sid"] == "DUT-IF-02")
    assert two["tree"][1]["reworded"] == "The DUT shall hold the settings of the serial ports after reset."
    assert two["no_obligation"] == []
    fi = next(i for i in items if i["kind"] == "finding")
    assert fi["mark"] == "ambiguous" and fi["reworded"] == FINDING["reworded"] and fi["recommendation"] == "a"
    assert fi["quotes"] == [{"ref": "KZXC2K", "exact": "two serial ports"}]
    pr = next(i for i in items if i["kind"] == "proposal" and i["text"] == PROPOSALS[0]["text"])
    assert pr["quote"] == {"ref": "H8S9J5", "exact": PROPOSALS[0]["exact"]} and pr["reason"] == PROPOSALS[0]["reason"]


def test_reader_inputs_nothing_the_reader_must_not_get(project, tmp_path):
    d = build(project, tmp_path)
    items = items_of(d)
    keys = set()
    for i in items:
        keys |= set(i)
    assert keys <= {"key", "kind", "row", "sid", "tree", "no_obligation", "mark", "quotes", "question", "options",
                    "recommendation", "reason", "reworded", "quote", "text"}  # no status, answer, issue, check, source
    assert "ISS-" not in (d / "items.yaml").read_text(encoding="utf-8")
    km = (d / "keymap.yaml").read_text(encoding="utf-8")
    assert "ISS-" in km and "ISS-" not in "".join((d / n).read_text(encoding="utf-8") for n in
                                                  ("packet.md", "rows.md", "tree.md", "rulings.md", "system.md"))
    assert "- The DUT" in (d / "system.md").read_text(encoding="utf-8")
    assert "None." in (d / "rulings.md").read_text(encoding="utf-8")
    tree = (d / "tree.md").read_text(encoding="utf-8")
    assert "DRAFTE" not in tree  # a draft item of the tree is not read


def test_reader_inputs_keymap_and_seed(project, tmp_path):
    d = build(project, tmp_path, seed=7)
    km = yaml.safe_load((d / "keymap.yaml").read_text(encoding="utf-8"))
    items = items_of(d)
    assert km["seed"] == 7 and [k["key"] for k in km["keys"]] == [i["key"] for i in items]
    by_key = {k["key"]: k for k in km["keys"]}
    for i in items:
        k = by_key[i["key"]]
        assert k["kind"] == i["kind"]
        if i["kind"] == "split":
            assert k["sid"] == i["sid"]
    assert any(k["kind"] == "finding" and k["issue"].startswith("ISS-") for k in km["keys"])
    assert sorted(RI.shuffled_keys(6, 7)) == list(range(6)) and RI.shuffled_keys(6, 7) == RI.shuffled_keys(6, 7)
    # the same seed gives the same files; another seed another order
    other = make_project(tmp_path / "again")
    d2 = build(other, tmp_path / "again", seed=7)
    assert (d2 / "items.yaml").read_text(encoding="utf-8") == (d / "items.yaml").read_text(encoding="utf-8")
    assert RI.shuffled_keys(30, 1) != RI.shuffled_keys(30, 2)
