#!/usr/bin/env python3
"""Stand-in testbench runner: sim.py <rtl.f> <out> <extra.f>. Fails every test on the stub, on a faulty variant
(extra source) and on even-numbered mutants; FAKE_SIM_FAIL fails test_gain; FAKE_VACUOUS passes test_gaps on the stub."""
import json, os, re, sys
rtl, out, extra = sys.argv[1:4]
seed = int(sys.argv[4]) if len(sys.argv) > 4 else 1
files = open(rtl).read().split()
ex = open(extra).read().split() if os.path.exists(extra) else []
stub = any("/stub/" in f for f in files)
mut = [re.search(r"/m(\d+)/", f) for f in files]
mut = [int(m.group(1)) for m in mut if m]
tests = {}
for t in ("test_gain", "test_gaps", "test_reset"):
    bad = stub or bool(ex) or (mut and mut[0] % 2 == 0)
    if stub and t == "test_gaps" and os.environ.get("FAKE_VACUOUS"):
        bad = False
    if t == "test_gain" and os.environ.get("FAKE_SIM_FAIL"):
        bad = True
    tests[t] = "FAIL" if bad else "PASS"
os.makedirs(out, exist_ok=True)
res = {"result": "PASS" if all(v == "PASS" for v in tests.values()) else "FAIL",
       "tests": [{"name": k, "verdict": v, "first_mismatch": None if v == "PASS" else "sample 0: 1 != 0"} for k, v in tests.items()],
       "seed": seed, "assertion_failures": 0, "tool_errors": 1 if os.environ.get("FAKE_TOOL_ERRORS") else 0}
json.dump(res, open(os.path.join(out, "results.json"), "w"))
json.dump({"line": 100.0, "branch": 100.0, "uncovered": []}, open(os.path.join(out, "coverage.json"), "w"))
