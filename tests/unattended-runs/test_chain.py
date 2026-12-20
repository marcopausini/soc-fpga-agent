"""Tests of chain.py (capability unattended-runs, evaluation UR-E1). No model call: a stand-in session."""
import datetime as dt
import json
import os
import subprocess
import sys
import time

import pytest
import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "..", ".claude", "skills", "unattended-runs", "scripts", "chain.py")
sys.path.insert(0, os.path.dirname(SCRIPT))
import chain  # noqa: E402

FAKE = r'''#!/usr/bin/env python3
import json, os, sys
line = open(os.environ["FAKE_RESULTS"]).read().split("\n")
rid = os.path.basename(os.getcwd()).split("-run-")[-1]
res = dict(l.split("|", 1) for l in line if l)[rid]
sh = os.environ.get("FAKE_SH_" + rid, "")
if sh:
    os.system(sh)
msg = {"type": "assistant", "message": {"id": "m1", "usage": {"output_tokens": 100, "cache_creation_input_tokens": 50},
       "content": []}}
print(json.dumps(msg))
print(json.dumps({"type": "result", "subtype": "success", "is_error": False, "total_cost_usd": 1.5, "result": "done\n" + res}))
'''


def future(hours=6):
    return (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=hours)).isoformat(timespec="seconds")


def plan(project, **kw):
    p = {"chain": "test", "project": str(project), "workdesk": str(project), "add_dirs": [], "model": "m",
         "cost_limit_usd": 20, "margin_usd": 2, "lead_reserve_usd": 0, "end_time": future(),
         "runs": [
             {"id": "a", "activity": "x", "prompt": "do a", "waits_for": [], "estimate_usd": 3, "base": "HEAD", "reviewer": "yes",
              "numbers": {"run": "1-1", "issue": "1-9"}},
             {"id": "b", "activity": "x", "prompt": "do b", "waits_for": [], "estimate_usd": 3, "base": "HEAD",
              "numbers": {"run": "2-2", "issue": "10-19"}},
             {"id": "c", "activity": "x", "prompt": "do c", "waits_for": ["a", "b"], "estimate_usd": 3, "base": "a",
              "numbers": {"run": "3-3", "issue": "20-29"}},
         ]}
    p.update(kw)
    return p


@pytest.fixture
def setup(tmp_path, monkeypatch):
    proj = tmp_path / "proj"
    proj.mkdir()
    subprocess.run(["git", "init", "-q", str(proj)], check=True)
    subprocess.run(["git", "-C", str(proj), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q",
                    "--allow-empty", "-m", "init"], check=True)
    folder = tmp_path / "chain"
    folder.mkdir()
    fake = tmp_path / "fake_claude.py"
    fake.write_text(FAKE)
    monkeypatch.setenv("CHAIN_CLAUDE", f"{sys.executable} {fake}")
    return proj, folder, tmp_path


def write(folder, p):
    (folder / "chain.yaml").write_text(yaml.safe_dump(p))


def results(tmp_path, monkeypatch, **res):
    f = tmp_path / "results.txt"
    f.write_text("\n".join(f"{k}|{v}" for k, v in res.items()))
    monkeypatch.setenv("FAKE_RESULTS", str(f))


def ok(rid, **kw):
    d = dict(state="gate", gate=f"{rid}/gate.md", limits="met", contradicts="none", reviewer="yes")
    d.update(kw)
    return "RESULT " + " ".join(f"{k}={v}" if k != "gate" else f"gate={v}" for k, v in
                                [("state", d["state"]), ("run", rid), ("gate", d["gate"]), ("limits", d["limits"]),
                                 ("contradicts", d["contradicts"]), ("reviewer", d["reviewer"])])


def run_and_record(folder, rid):
    assert chain.cmd_start(str(folder), rid) == 0
    st = yaml.safe_load((folder / "status.yaml").read_text())
    stem = os.path.join(str(folder), st["runs"][rid]["sessions"][-1]["transcript"])[:-6]
    for _ in range(200):
        if os.path.exists(stem + ".exit"):
            break
        time.sleep(0.05)
    assert chain.cmd_record(str(folder), rid) == 0


def test_check_finds_cycle_overlap_and_cost(setup):
    proj, folder, _ = setup
    p = plan(proj)
    p["runs"][0]["waits_for"] = ["c"]
    assert any("cycle" in x for x in chain.check_plan(p))
    p = plan(proj)
    p["runs"][1]["numbers"] = {"run": "1-1"}
    assert any("share run numbers" in x for x in chain.check_plan(p))
    p = plan(proj, cost_limit_usd=5)
    assert any("exceed the limit" in x for x in chain.check_plan(p))


def test_check_ok(setup):
    proj, folder, _ = setup
    assert chain.check_plan(plan(proj)) == []


def test_parallel_then_dependent(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    results(tmp, monkeypatch, a=ok("a"), b=ok("b"), c=ok("c"))
    nxt, _ = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == ["a", "b"]
    run_and_record(folder, "a")
    nxt, why = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == ["b"] and "waits for b" in why["c"]
    run_and_record(folder, "b")
    nxt, _ = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == ["c"]
    run_and_record(folder, "c")
    st = chain.get_status(str(folder))
    assert st["total_usd"] == 4.5
    assert st["runs"]["a"]["sessions"][0]["written_tokens"] == 150
    assert os.path.isdir(f"{proj}-run-c")


def test_breach_stops_dependents_and_tops_review(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    results(tmp, monkeypatch, a=ok("a", limits="breach"), b=ok("b"))
    run_and_record(folder, "a")
    run_and_record(folder, "b")
    nxt, why = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == [] and "stopped behind a" in why["c"]
    assert chain.cmd_start(str(folder), "c") == 2
    chain.cmd_review(str(folder))
    text = (folder / "review.md").read_text()
    assert "| 1 | a | gate | a/gate.md | breach or stop" in text and "| 1 | b | gate" in text
    assert "Runs not started\n\nc" in text


def test_contradiction_waits_for_answer(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    results(tmp, monkeypatch, a=ok("a", contradicts="x1"), b=ok("b"))
    run_and_record(folder, "a")
    run_and_record(folder, "b")
    nxt, why = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == [] and "waits for a" in why["c"]
    chain.cmd_answer(str(folder), "a", "a, approved", "the project authority", "chat 2026-12-19", False)
    nxt, _ = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == ["c"]


def test_cost_limit_and_end_time(setup, monkeypatch):
    proj, folder, tmp = setup
    p = plan(proj, cost_limit_usd=10, margin_usd=1)
    write(folder, p)
    results(tmp, monkeypatch, a=ok("a"), b=ok("b"))
    run_and_record(folder, "a")
    chain.cmd_lead_cost(str(folder), "5")
    nxt, why = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == [] and "cost limit" in why["b"]
    p = plan(proj, end_time=future(-1))
    nxt, why = chain.startable(p, {"runs": {}, "total_usd": 0})
    assert nxt == [] and why["a"] == "end time passed"


def test_missing_result_line_and_forbidden_command(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    results(tmp, monkeypatch, a="no line here", b=ok("b"))
    monkeypatch.setenv("FAKE_SH_b", f"git -C {proj} tag v1 && git -C {proj} -c user.name=t -c user.email=t@t commit -q --allow-empty -m x")
    run_and_record(folder, "a")
    run_and_record(folder, "b")
    st = chain.get_status(str(folder))
    assert st["runs"]["a"]["sessions"][0]["state"] == "failed"
    assert "no RESULT line" in st["runs"]["a"]["sessions"][0]["failures"]
    assert st["runs"]["b"]["sessions"][0]["state"] == "failed"
    fb = st["runs"]["b"]["sessions"][0]["failures"]
    assert any("tags changed" in f and "v1" in f for f in fb)
    assert st["runs"]["a"]["sessions"][0]["usd"] == 1.5


def test_checkpoint_resumes(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    results(tmp, monkeypatch, a=ok("a", state="checkpoint", gate="none"), b=ok("b"))
    run_and_record(folder, "a")
    nxt, _ = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert "a" in nxt
    results(tmp, monkeypatch, a=ok("a"), b=ok("b"))
    run_and_record(folder, "a")
    assert len(chain.get_status(str(folder))["runs"]["a"]["sessions"]) == 2


def test_running_session_refuses_record(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    st = {"runs": {"a": {"sessions": [{"session": 1, "state": "running", "transcript": "transcripts/a-s1.jsonl"}]}}}
    (folder / "transcripts").mkdir()
    (folder / "transcripts" / "a-s1.jsonl").write_text("")
    (folder / "status.yaml").write_text(yaml.safe_dump(st))
    assert chain.cmd_record(str(folder), "a") == 2


def test_parallel_caps_stay_within_limit(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj, cost_limit_usd=14, margin_usd=2))
    results(tmp, monkeypatch, a=ok("a"), b=ok("b"))
    monkeypatch.setenv("FAKE_SH_a", "sleep 1")
    monkeypatch.setenv("FAKE_SH_b", "sleep 1")
    assert chain.cmd_start(str(folder), "a") == 0
    assert chain.cmd_start(str(folder), "b") == 0
    st = chain.get_status(str(folder))
    caps = [st["runs"][r]["sessions"][0]["cap_usd"] for r in ("a", "b")]
    assert sum(caps) <= 14 - 2


def test_merge_base_required(setup, monkeypatch):
    proj, folder, tmp = setup
    p = plan(proj)
    p["runs"][2]["base"] = "run-merge-ab"
    write(folder, p)
    results(tmp, monkeypatch, a=ok("a"), b=ok("b"))
    for r in ("a", "b"):
        monkeypatch.setenv(f"FAKE_SH_{r}", f"git -c user.name=t -c user.email=t@t commit -q --allow-empty -m w{r}")
    run_and_record(folder, "a")
    run_and_record(folder, "b")
    nxt, why = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == [] and "does not exist" in why["c"]
    subprocess.run(["git", "-C", str(proj), "branch", "run-merge-ab", "run-a"], check=True)
    nxt, why = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == [] and "lacks run-b" in why["c"]
    sha = subprocess.run(["git", "-C", str(proj), "-c", "user.name=t", "-c", "user.email=t@t", "commit-tree",
                          "run-a^{tree}", "-p", "run-a", "-p", "run-b", "-m", "merge"],
                         check=True, capture_output=True, text=True).stdout.strip()
    subprocess.run(["git", "-C", str(proj), "branch", "-f", "run-merge-ab", sha], check=True)
    nxt, _ = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == ["c"]


def test_end_time_stops_running_session(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj, end_time=(dt.datetime.now(dt.timezone.utc) + dt.timedelta(seconds=2)).isoformat(timespec="seconds")))
    results(tmp, monkeypatch, a=ok("a"), b=ok("b"))
    monkeypatch.setenv("FAKE_SH_a", "sleep 30")
    assert chain.cmd_start(str(folder), "a") == 0
    st = yaml.safe_load((folder / "status.yaml").read_text())
    stem = os.path.join(str(folder), st["runs"]["a"]["sessions"][-1]["transcript"])[:-6]
    for _ in range(200):
        if os.path.exists(stem + ".exit"):
            break
        time.sleep(0.1)
    assert chain.cmd_record(str(folder), "a") == 0
    s = chain.get_status(str(folder))["runs"]["a"]["sessions"][0]
    assert s["state"] == "stopped" and "end time" in s["failures"]


def test_answer_needs_author_and_lists_runs_to_send_back(setup, monkeypatch, capsys):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    results(tmp, monkeypatch, a=ok("a"), b=ok("b"))
    run_and_record(folder, "a")
    assert chain.main(["answer", str(folder), "a", "b"]) == 1
    run_and_record(folder, "b")
    assert chain.main(["answer", str(folder), "a", "b", "--by", "the project authority", "--ref", "chat", "--differs"]) == 0
    assert "none" in capsys.readouterr().out


def test_reviewer_comes_from_the_plan(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    results(tmp, monkeypatch, a=ok("a", reviewer="yes"), b=ok("b", reviewer="yes"))
    run_and_record(folder, "a")
    run_and_record(folder, "b")
    st = chain.get_status(str(folder))
    assert st["runs"]["a"]["sessions"][0]["reviewer"] == "yes"
    assert st["runs"]["b"]["sessions"][0]["reviewer"] == "no"


def test_result_line_contradicts_with_spaces():
    line = ("RESULT state=gate run=runs/R gate=runs/R/gate.md limits=met "
            "contradicts=R-1 element gate (U6y),level-1 v2 reviewer=no")
    m = chain.RESULT_RE.search(line)
    assert m and m.group("state") == "gate" and m.group("reviewer") == "no"
    assert m.group("contradicts") == "R-1 element gate (U6y),level-1 v2"


def test_answered_failure_releases_dependents(setup, monkeypatch):
    proj, folder, tmp = setup
    write(folder, plan(proj))
    results(tmp, monkeypatch, a="no line here", b=ok("b"))
    run_and_record(folder, "a")
    run_and_record(folder, "b")
    nxt, why = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == [] and "stopped behind a" in why["c"]
    chain.cmd_answer(str(folder), "a", "a, approved as it stands", "the project authority", "chat 2026-12-20", False)
    nxt, _ = chain.startable(chain.load(str(folder), "chain.yaml"), chain.get_status(str(folder)))
    assert nxt == ["c"]


def test_live_transcript_ignored_until_record(setup, monkeypatch):
    proj, folder, tmp = setup
    subprocess.run(["git", "init", "-q", str(folder)], check=True)
    write(folder, plan(proj))
    results(tmp, monkeypatch, a=ok("a"), b=ok("b"))
    monkeypatch.setenv("FAKE_SH_a", "sleep 1")
    assert chain.cmd_start(str(folder), "a") == 0
    tdir = folder / "transcripts"
    assert (tdir / "a-s1.live.jsonl").exists()
    seen = subprocess.run(["git", "-C", str(folder), "status", "--porcelain", "--untracked-files=all"],
                          capture_output=True, text=True).stdout
    assert "a-s1.live" not in seen
    for _ in range(200):
        if (tdir / "a-s1.exit").exists():
            break
        time.sleep(0.05)
    assert chain.cmd_record(str(folder), "a") == 0
    assert (tdir / "a-s1.jsonl").exists() and not (tdir / "a-s1.live.jsonl").exists()
    assert chain.get_status(str(folder))["runs"]["a"]["sessions"][0]["usd"] == 1.5
