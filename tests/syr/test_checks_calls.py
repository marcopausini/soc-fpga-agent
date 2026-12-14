"""Checks of the calls (specification §3.3, `call.*`) on made-up requests and replies, given as the check context's
attributes the way the call code gives them (`syr.checks.calls`); each test seeds one bad input on a clean one. No
model call: the replies are written here. The reply schemas, and the corrective call, are the calls' (I2c).

Test cases: TC-102, TC-103, TC-104, TC-105, TC-106 (the check part; SYRA.R152, the request's content, is the
iteration-0 call's)."""
import copy

import pytest

from support_i2b import fails, run_checks
from syr.common import dump_yaml

P1 = {"id": "PASSA2", "text": "The DUT shall answer each host request within 10 µs."}
P2 = {"id": "PASSB2", "text": "The ports are disabled while the supply is low."}


def call_fails(project, name, **extra):
    f, _ = run_checks(project, "call", [name], **extra)
    return fails(f)


def test_call_checks_without_their_inputs(project):
    """A check whose inputs the caller does not give reports nothing."""
    f, rep = run_checks(project, "call")
    assert f == [] and all(f"OK call.{c}" in rep for c in ("packet", "split", "reconcile", "propose", "areas"))


def test_tc_102_packet(project):
    """TC-102 (`call.packet`): a recorded request missing one passage of its unit's packet fails, the passage named."""
    request = f"## Packet\n\n{P1['id']}: {P1['text']}\n"
    assert call_fails(project, "call.packet", request=request, packet=[P1]) == []
    assert call_fails(project, "call.packet", request=request, packet=[P1, P2]) == [
        "FAIL call.packet: passage PASSB2 of the unit's packet is missing from the request: 'The ports are disabled while "
        "the supply is low.'"]


SPLIT = {"rows": [{"row": "DUT-IF-01", "tree": [{"key": "1", "text": "a"}, {"key": "2", "text": "b"}]},
                  {"row": "DUT-IF-02", "tree": [{"key": "1", "text": "c", "children": [{"key": "2", "text": "d"}]}]}]}


@pytest.mark.parametrize("seed,expect", [
    (None, None),
    ("missing", "FAIL call.split: row DUT-IF-02 of the set missing from the reply"),
    ("twice", "FAIL call.split: row DUT-IF-01 given 2 times"),
    ("key", "FAIL call.split: row DUT-IF-02: key 1 given twice"),
])
def test_tc_103_split(project, seed, expect):
    """TC-103 (`call.split`): a split reply missing a row of its set; one giving a row twice; one with a key twice in a
    row (a node's child included): one failure each; the clean reply passes."""
    r = copy.deepcopy(SPLIT)
    if seed == "missing":
        r["rows"].pop()
    elif seed == "twice":
        r["rows"].append(copy.deepcopy(r["rows"][0]))
    elif seed == "key":
        r["rows"][1]["tree"][0]["children"][0]["key"] = "1"
    got = call_fails(project, "call.split", reply=r, set_rows=["DUT-IF-01", "DUT-IF-02"])
    assert got == ([expect] if expect else [])


UNIT = {"packet": [P1, P2],
        "rows": [{"id": "ROWAA2", "sid": "DUT-IF-01", "text": "The DUT shall answer each host request within 10 µs.",
                  "tree": [{"id": "NODEA2", "text": "the DUT shall answer each host request within 10 µs"}]},
                 {"id": "ROWBB2", "sid": "DUT-IF-03", "text": "While the supply is low, the ports are disabled and reset.",
                  "tree": []}],
        "cites": {"DUT-IF-01": ["2.1"], "DUT-IF-03": ["2.2", "4.1"]}}
RECONCILE = {
    "findings": [
        {"key": "F1", "concerns": ["ROWAA2", "ROWBB2"], "mark": "contradiction",
         "quotes": [{"ref": "PASSA2", "exact": "within 10 µs"}, {"ref": "NODEA2", "exact": "each host request"}],
         "question": "Which holds?", "options": [{"key": "a", "effect": "supersede ROWAA2"}, {"key": "b", "effect": "keep"}],
         "recommendation": "a", "reason": "the later row"},
        {"key": "F2", "concerns": ["ROWBB2"], "mark": "packed", "quotes": [{"ref": "DUT-IF-03", "exact": "disabled and reset"}],
         "question": "Split?", "options": [{"key": "a", "effect": "reworded"}, {"key": "b", "effect": "keep"}],
         "recommendation": "a", "reason": "two actions", "reworded": "While the supply is low, the ports are disabled."}],
    "rows": [{"id": "ROWAA2", "type": "performance", "verification": "test"},
             {"id": "NODEA2", "type": "performance", "verification": "test", "rationale": "the time is the row's"},
             {"id": "ROWBB2", "type": "functional", "verification": "test", "area": "io"}]}


def _rows(r):
    return {e["id"]: e for e in r["rows"]}


RECONCILE_SEEDS = [
    ("key", lambda r: r["findings"][1].__setitem__("key", "F1"), "finding key F1 given twice"),
    ("ref", lambda r: r["findings"][0]["quotes"][0].__setitem__("ref", "NOSUCH"),
     "finding F1: ref NOSUCH is no passage of the packet, row or node of the unit"),
    ("quote", lambda r: r["findings"][0]["quotes"][0].__setitem__("exact", "within 11 µs"),
     "finding F1: quote 'within 11 µs' is not a part of PASSA2"),
    ("recommendation", lambda r: r["findings"][0].__setitem__("recommendation", "c"), "finding F1: recommendation 'c' is no option"),
    ("reworded-mark", lambda r: r["findings"][0].__setitem__("reworded", "x"),
     "finding F1: reworded on mark 'contradiction'; only on packed or ambiguous"),
    ("reworded-option", lambda r: r["findings"][1].pop("reworded"),
     "finding F2: option a has effect reworded and the finding no reworded text"),
    ("node", lambda r: r["rows"].pop(1), "node NODEA2 of the unit without its fields"),
    ("area", lambda r: _rows(r)["ROWAA2"].__setitem__("area", "io"), "row DUT-IF-01 (ROWAA2): area on a row that cites one section"),
    ("rationale", lambda r: _rows(r)["ROWAA2"].__setitem__("rationale", "x"), "row DUT-IF-01 (ROWAA2): rationale on a row; only on a node"),
    ("supersede-one", lambda r: r["findings"][1]["options"][1].__setitem__("effect", "supersede ROWBB2"),
     "finding F2: option b supersede ROWBB2 on a finding that does not concern two items"),
    ("supersede-other", lambda r: r["findings"][0]["options"][0].__setitem__("effect", "supersede NODEA2"),
     "finding F1: option a supersedes NODEA2, which the finding does not concern"),
    ("text", lambda r: _rows(r)["ROWAA2"].__setitem__("text", "The DUT shall answer within 10 µs."),
     "ROWAA2: field 'text' is not one the reconcile call gives (method §4.2)"),
]


def test_tc_104_reconcile_clean(project):
    assert call_fails(project, "call.reconcile", reply=RECONCILE, unit=UNIT) == []


@pytest.mark.parametrize("seed,fn,expect", RECONCILE_SEEDS, ids=[s[0] for s in RECONCILE_SEEDS])
def test_tc_104_reconcile(project, seed, fn, expect):
    """TC-104 (`call.reconcile`): a key twice; a `ref` that is no passage, row or node of the unit; a quote not a part
    of its `ref`; a `recommendation` that is no option; `reworded` on a `contradiction`; an option `reworded` without
    `reworded`; a node without its fields; an `area` on a row that cites one section; a `rationale` on a row; an
    option `supersede <item>` on a finding that concerns one item; one whose `<item>` the finding does not concern;
    `text` written for a stated row: one failure each."""
    r = copy.deepcopy(RECONCILE)
    fn(r)
    assert call_fails(project, "call.reconcile", reply=r, unit=UNIT) == [f"FAIL call.reconcile: {expect}"]


PROPOSE = {"proposals": [{"key": "1", "passage": "PASSB2", "exact": "The ports are disabled while the supply is low.",
                          "text": "While the supply is low, the DUT shall keep the ports disabled.", "type": "functional",
                          "verification": "test", "reason": "a behaviour of the DUT"}],
           "covered": [{"passage": "PASSA2", "exact": "within 10 µs", "by": ["ROWAA2"]}]}
PROPOSE_SEEDS = [
    ("key", lambda r: r["proposals"].append(copy.deepcopy(r["proposals"][0])), "proposal key 1 given twice"),
    ("passage", lambda r: r["proposals"][0].__setitem__("passage", "PASSZZ"), "proposal 1: passage PASSZZ is outside the packet"),
    ("quote", lambda r: r["proposals"][0].__setitem__("exact", "The ports are enabled"),
     "proposal 1: quote 'The ports are enabled' is not a part of passage PASSB2"),
    ("status", lambda r: r["proposals"][0].__setitem__("status", "approved"),
     "proposal 1: field 'status' is not one the propose call gives (method §4.2)"),
]


@pytest.mark.parametrize("seed,fn,expect", [(None, None, None)] + PROPOSE_SEEDS, ids=["clean"] + [s[0] for s in PROPOSE_SEEDS])
def test_tc_105_propose(project, seed, fn, expect):
    """TC-105 (`call.propose`): a key twice; a passage outside the packet; a quote not a part of its passage; `status`
    in a proposal: one failure each; the clean reply passes."""
    r = copy.deepcopy(PROPOSE)
    if fn:
        fn(r)
    assert call_fails(project, "call.propose", reply=r, packet=[P1, P2]) == ([f"FAIL call.propose: {expect}"] if expect else [])


SECTIONS = ["0", "1", "1.1", "2"]
AREAS = {"areas": [{"id": "control", "name": "Control", "subject": "the control", "basis": ["DEVCTL"]},
                   {"id": "io", "name": "Interfaces", "subject": "the links", "basis": ["IFHOST"]}],
         "sections": {"0": {"area": "none", "note": "front matter"}, "1": {"area": "none", "note": "chapter header"},
                      "1.1": {"area": "control"}, "2": {"area": "io"}},
         "questions": [{"question": "Is section 1.1 control?", "options": [{"key": "a", "effect": "keep"},
                                                                           {"key": "b", "effect": "map 1.1 io"},
                                                                           {"key": "c", "effect": "map 1.1 none front matter"}],
                        "recommendation": "a", "reason": "the scope names the control"}]}
AREAS_SEEDS = [
    ("missing", lambda r: r["sections"].pop("2"), "section 2 of sections.md missing"),
    ("extra", lambda r: r["sections"].__setitem__("9", {"area": "io"}), "section 9 is not a section of sections.md"),
    ("area-twice", lambda r: r["areas"].append(dict(r["areas"][0], name="Control again")), "area identifier control given twice"),
    ("reason", lambda r: r["questions"][0].pop("reason"), "question 1: no reason"),
    ("effect", lambda r: r["questions"][0]["options"][0].pop("effect"), "question 1: option a has no effect of SYRA.R158"),
]


@pytest.mark.parametrize("seed,fn,expect", [(None, None, None)] + AREAS_SEEDS, ids=["clean"] + [s[0] for s in AREAS_SEEDS])
def test_tc_106_areas(project, seed, fn, expect):
    """TC-106, the check part (`call.areas`): a reply missing a section; one with an extra section; one with an area
    identifier twice; a question without `reason`; an option without an effect: one failure each; the clean reply
    passes. (A section given twice: `test_tc_106_section_twice`.)"""
    r = copy.deepcopy(AREAS)
    if fn:
        fn(r)
    assert call_fails(project, "call.areas", reply=r, sections=SECTIONS, reply_text=dump_yaml(r)) == (
        [f"FAIL call.areas: {expect}"] if expect else [])


def test_tc_106_section_twice(project):
    """TC-106 (`call.areas`): a reply giving a section twice, seen in the reply's text (a parsed mapping keeps one)."""
    body = dump_yaml(AREAS).replace("sections:\n", "sections:\n  '2':\n    area: control\n")
    text = "```yaml\n" + body + "```\n"
    import yaml
    r = yaml.safe_load(body)
    assert call_fails(project, "call.areas", reply=r, sections=SECTIONS, reply_text=text) == [
        "FAIL call.areas: section 2 given twice"]
