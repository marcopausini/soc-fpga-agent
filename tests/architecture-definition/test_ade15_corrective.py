"""ADE15: the corrective calls of the `check` stage on fake corrective replies (ADA.R57 to ADA.R61): one that fixes,
one that changes a kind, one that fails again; a reassembly after which a held item passes; an unrelated open issue
on a failing item."""
import json

import yaml

from archdef.cli import main
from archdef.common import load_yaml
from test_ade5_6_7_12_levels import MAP, fresh, run_system, usage  # noqa: F401  (fixture)

SYS = "out/syr/graph/widget-system.yaml"


def seed(tmp_path):
    """The system level run on its recorded replies, then three rules broken in its output."""
    p = tmp_path / SYS
    doc = load_yaml(p)
    items = doc["items"]
    d1 = next(i for i in items if i.get("kind") == "decision" and i.get("subtype") == "architecture")
    d2 = next(i for i in items if i.get("kind") == "decision" and i.get("subtype") == "design")
    ctx = next(i for i in items if i.get("kind") == "context" and i.get("subtype") == "other")
    sc = next(i for i in items if i.get("kind") == "scenario")
    d1.pop("criteria")                                   # decision-fields
    d2.pop("consequences")                               # decision-consequences
    sc["steps"][0]["item"] = ctx["id"]                   # step-call: a system step naming a context item
    items.append({"id": "UNRLTD", "kind": "issue", "subtype": "gap", "iss": "ISS-990", "text": "An unrelated question.",
                  "concerns": [sc["id"]]})
    p.write_text(yaml.safe_dump(doc, sort_keys=False))
    return d1, d2, ctx, sc


def fake_map(tmp_path, d1, ctx):
    m = load_yaml(MAP)
    calls = {k: {**v, "backend": "replay", "reply": str(MAP.parent / v["reply"])} for k, v in m["calls"].items()}
    calls["system-corrective-decision-fields"] = {"replies": [{"yaml": {"items": [{"id": d1["id"], "criteria": ["load"]}]}}]}
    calls["system-corrective-step-call"] = {"replies": [{"yaml": {"items": [
        {"id": ctx["id"], "kind": "requirement", "type": "functional"}]}}]}
    calls["system-corrective-decision-consequences"] = {"replies": [{"yaml": {"items": []}}]}
    f = tmp_path / "fake.yaml"
    f.write_text(json.dumps({"calls": calls}))
    return f


def by_id(doc, iid):
    return next(i for i in doc["items"] if i["id"] == iid)


def test_corrective_calls_holds_and_pruning(fresh, tmp_path, capsys):
    assert run_system(fresh, tmp_path / "out") == 0
    d1, d2, ctx, sc = seed(tmp_path)
    capsys.readouterr()
    assert run_system(fresh, tmp_path / "out", f"fake:{fake_map(tmp_path, d1, ctx)}", "--from", "check") == 0
    out = capsys.readouterr().out
    runs = sorted((tmp_path / "calls").glob("widget-run-system-*"))
    lines = [json.loads(x) for x in (runs[-1] / "calls/usage.jsonl").read_text().splitlines()]
    names = sorted(x["name"] for x in lines)
    # ADA.R57: one corrective call per failing rule (the unrelated issue holds nothing: step-call is corrected)
    assert names == ["system-corrective-decision-consequences", "system-corrective-decision-fields",
                     "system-corrective-step-call"]
    req = (runs[-1] / "calls/system-corrective-decision-fields.request.md").read_text()
    assert d1["id"] in req and "text: Another field" in req and "messages:" in req and "passages.yaml" in req
    doc = load_yaml(tmp_path / SYS)
    assert by_id(doc, d1["id"])["criteria"] == ["load"]                          # the fix merged
    assert by_id(doc, ctx["id"])["kind"] == "context"                            # ADA.R58: kind kept
    issues = [i for i in doc["items"] if i.get("kind") == "issue"]
    assert any("changes the kind" in i["text"] and i["concerns"] == [ctx["id"]] for i in issues)
    holds = {i["check"][0]: i for i in issues if i.get("check")}
    assert set(holds) == {"decision-consequences", "step-call"}                  # ADA.R59: one per rule
    assert holds["decision-consequences"]["concerns"] == [d2["id"]]
    assert holds["step-call"]["concerns"] == [sc["id"]]
    f = load_yaml(tmp_path / "out/architecture/widget/check/failures.yaml")      # ADA.R61
    assert set(f["rules"]) == {"decision-consequences", "step-call"}
    assert "hold after corrective call" in f["rules"]["step-call"]["written"]["held"]
    assert "information" in f and "information: case: interface requirement also allocated to a module: 1" in out
    # reassembly after which the held decision passes: its hold issue pruned (superseded), the other kept
    doc = load_yaml(tmp_path / SYS)
    by_id(doc, d2["id"])["consequences"] = ["Both channels share one design."]
    (tmp_path / SYS).write_text(yaml.safe_dump(doc, sort_keys=False))
    assert run_system(fresh, tmp_path / "out", f"replay:{MAP}", "--from", "assemble") == 0
    doc = load_yaml(tmp_path / SYS)
    holds = {i["check"][0]: i for i in doc["items"] if i.get("kind") == "issue" and i.get("check")}
    assert holds["decision-consequences"]["status"] == "superseded"
    assert holds["step-call"].get("status") != "superseded" and holds["step-call"]["concerns"] == [sc["id"]]
    f = load_yaml(tmp_path / "out/architecture/widget/check/failures.yaml")
    assert set(f["rules"]) == {"step-call"}
