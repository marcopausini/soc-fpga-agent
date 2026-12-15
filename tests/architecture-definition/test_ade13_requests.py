"""ADE13 and the system part of ADE40: requests of proposals, the lookup, the match calls of the stand-in, the
proposals held by their open request; a step whose callee is not declared and a method under a module outside the
thread held by gap issues (ADA.R15, ADA.R46 to ADA.R49, ADA.R105, ADA.R112, ADA.R116)."""
import json
import shutil

import yaml

from archdef import calls as K, config as CF
from archdef.cli import main
from archdef.common import load_yaml
from archdef.levels import Level, Merger
from archdef.store import Store
from test_ade5_6_7_12_levels import FIX, MAP, fresh, run_system, usage  # noqa: F401  (fixture)

TH = "out/architecture/widget"


def with_stand_in(project):
    p = project / "architecture/config.yaml"
    cfg = load_yaml(p)
    cfg["stand_in"] = {"proposals": "syr/stand-in/proposals.yaml"}
    p.write_text(yaml.safe_dump(cfg, sort_keys=False))


def reqs(tmp_path):
    return {f.stem: load_yaml(f) for f in sorted((tmp_path / TH / "requests").glob("*.yaml"))}


def test_requests_lookup_match_and_held_proposals(fresh, tmp_path):
    with_stand_in(fresh)
    assert run_system(fresh, tmp_path / "out") == 0
    rf = reqs(tmp_path)
    assert sorted(rf) == ["2", "3", "4"]                         # one request file per unit, by the cited passage
    needs = {u: [r["need"] for r in d["requests"]] for u, d in rf.items()}
    assert needs["2"] == ["Which step the tone starts at after a reset."]     # raised in unit 4, unit of its passage
    assert needs["4"] == ["What the card reports when no tone runs."]         # its row is no live row: left open
    closed = load_yaml(tmp_path / "calls/widget-run-system-1/requests-closed.yaml")["closed"]
    assert {(c["closed_by"], c["reason"]) for c in closed} == {
        ("REQAAD", "live stated row REQAAD"), ("PRPAAA", "approved proposal PRPAAA")}
    assert not any("samples reach" in n or "waits for a tone" in n for v in needs.values() for n in v)
    sysm = load_yaml(tmp_path / "out/syr/graph/widget-system.yaml")
    opens = [i for i in sysm["items"] if i.get("request")]
    ids = {r["id"]: u for u, d in rf.items() for r in d["requests"]}
    assert sorted(i["request"] for i in opens) == sorted(ids)               # one per request (ADA.R46, 08e6f21)
    assert all(i["unit"] == ids[i["request"]] and i["request"] in i["text"] for i in opens)
    # ADA.R48: one match call per unit with a request; ADA.R47: the answering proposals held drafts
    names = sorted(x["name"] for x in usage(tmp_path / "calls") if x["stage"] == "proposals")
    assert names == ["system-match-2", "system-match-3", "system-match-4"]
    assert rf["3"]["requests"][0]["proposals"] == ["PRPAAB", "PRPAAC"]
    u3 = next(i for i in opens if i["request"] == rf["3"]["requests"][0]["id"])
    assert {"PRPAAB", "PRPAAC", "REQAAF"} <= set(u3["concerns"])
    al = {a["id"]: a["allocated-to"] for a in sysm["allocated"]}
    assert al["PRPAAB"] == ["PLFABR"] and al["PRPAAC"] == ["PSPROC"]
    assert al["REQAAC"] == ["PSPLIF"]          # ADA.R105: the interaction of the PS and the PL to their interface


def test_draft_proposals_answering_a_request_read_without_a_stop(tmp_path, capsys):
    p = tmp_path / "project"
    shutil.copytree(FIX, p)
    (p / "architecture/widget/requests").mkdir(parents=True, exist_ok=True)
    (p / "architecture/widget/requests/3.yaml").write_text(yaml.safe_dump({"unit": "3", "requests": [
        {"id": "RQSAAA", "passages": ["PSGAAK"], "need": "x", "waiting": [], "proposals": ["PRPAAB", "PRPAAC"]}]}))
    assert main(["inputs", "--project", str(p)]) == 1                  # project run: the draft row stops it
    err = capsys.readouterr().err
    assert "REQAAF" in err and "PRPAAB" not in err and "PRPAAC" not in err
    (p / "architecture/widget/requests/3.yaml").unlink()
    assert main(["inputs", "--project", str(p)]) == 1
    assert "PRPAAB (proposal): draft" in capsys.readouterr().err       # not answering a request: gated


def ps_level(tmp_path):
    p = tmp_path / "project"
    shutil.copytree(FIX, p)
    from test_ade11_12_pl_ps import g1_applied
    (tmp_path / "out").mkdir()
    g1_applied(p, tmp_path / "out")
    cfg = CF.Config(p, CF.load(p), tmp_path / "out")
    store = Store(p, cfg, tmp_path / "out")
    run = K.RunFolder(tmp_path / "calls", "widget", "run-ps", 7)
    iss = K.Issuer(run, cfg, K.Backends("fake", {}, tmp_path), "run-ps", "test")
    return cfg, store, Level(cfg, store, iss, "ps"), run


def test_undeclared_callee_and_method_outside_the_thread_held_by_gap_issues(tmp_path):
    cfg, store, lv, run = ps_level(tmp_path)
    ps = load_yaml(store.project / "syr/graph/widget-ps.yaml")
    flow = next(i for i in ps["items"] if i.get("kind") == "scenario" and i.get("steps"))
    flow["steps"][0]["call"] = "tone.set_volume"                      # ADA.R116
    (tmp_path / "out/syr/graph").mkdir(parents=True, exist_ok=True)
    (tmp_path / "out/syr/graph/widget-ps.yaml").write_text(yaml.safe_dump(ps, sort_keys=False))
    tree = load_yaml(store.project / "syr/graph/widget-tree.yaml")
    tree["items"].append({"id": "OTHRMD", "kind": "element", "name": "Other block", "level": "pl", "key": "other",
                          "parent": "PLFABR", "owner": "PLA", "origin": "developed"})
    tree.setdefault("fields", {})["OTHRMD"] = {"methods": [{"name": "start", "purpose": "Start it."}]}   # ADA.R49
    (tmp_path / "out/syr/graph/widget-tree.yaml").write_text(yaml.safe_dump(tree, sort_keys=False))
    mg = Merger(cfg, store, run, "ps", False)
    lv.gap_holds(mg)
    ps = load_yaml(tmp_path / "out/syr/graph/widget-ps.yaml")
    gaps = [i for i in ps["items"] if i.get("kind") == "issue" and i.get("subtype") == "gap" and i.get("iss")
            and "callee" in i.get("text", "") or "outside the thread" in i.get("text", "")]
    step = [g for g in gaps if "callee" in g["text"]]
    assert len(step) == 1 and "set_volume" in step[0]["text"] and step[0]["concerns"] == [flow["id"]]
    assert step[0]["check"] == ["step-call"]
    out = [g for g in gaps if "outside the thread" in g["text"]]
    assert len(out) == 1 and "start" in out[0]["text"] and out[0]["concerns"] == ["OTHRMD"]
    t = load_yaml(tmp_path / "out/syr/graph/widget-tree.yaml")
    assert t["fields"]["OTHRMD"]["methods"][0]["status"] == "draft"
    assert "ISS-" in (tmp_path / "out/architecture/widget/issues.md").read_text()


def test_a_carried_draft_named_for_a_request_held_and_marked_earlier(fresh, tmp_path):
    """D-15 (3), (6): from syr's questions file, a draft of the unit that the propose call carried (`earlier: true`)
    and that a question names for a request is one of the request's proposals, held by its open-request issue as a
    draft of this thread (ADA.R47), and listed under the request's `earlier` for the explorer's G1 page."""
    from test_ade18_gate import review
    p = fresh / "architecture/config.yaml"
    c = load_yaml(p)
    c["syr"]["review"] = "syr/review"
    p.write_text(yaml.safe_dump(c, sort_keys=False))
    assert run_system(fresh, tmp_path / "out") == 0
    rid = reqs(tmp_path)["3"]["requests"][0]["id"]
    review(fresh, "3", [{"id": rid, "need": "n", "passages": ["PSGAAK"], "answer": {"proposals": ["PRPAAB"]}}],
           proposals=("PRPAAB", "PRPAAC"), earlier=("PRPAAC",))                          # PRPAAC carried, named for rid
    assert run_system(fresh, tmp_path / "out", f"replay:{MAP}", "--from", "proposals") == 0
    r3 = reqs(tmp_path)["3"]["requests"][0]
    assert r3["proposals"] == ["PRPAAB", "PRPAAC"] and r3["earlier"] == ["PRPAAC"]
    sysm = load_yaml(tmp_path / "out/syr/graph/widget-system.yaml")
    iss = next(i for i in sysm["items"] if i.get("request") == rid)
    assert {"PRPAAB", "PRPAAC"} <= set(iss["concerns"])
    summary = (tmp_path / "calls/widget-run-system-2/summary.md").read_text()
    assert "carried drafts held" in summary and "PRPAAC" in summary
