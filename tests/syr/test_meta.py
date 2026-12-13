"""Every L1 test case of the evaluation specification (§3) has at least one test named `test_tc_<NN>_…`."""
import re
from pathlib import Path

L1 = set(range(1, 66)) | {70, 72, 73, 74, 75}


def test_every_l1_case_has_a_test():
    names = set()
    for f in Path(__file__).parent.glob("test_*.py"):
        names |= {int(m) for m in re.findall(r"^def test_tc_(\d+)_", f.read_text(encoding="utf-8"), re.M)}
    assert sorted(L1 - names) == []
