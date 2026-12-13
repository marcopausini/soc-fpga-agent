"""Test cases TC-29 to TC-36 (evaluation §3): the call adapter (§2.5) and the exit statuses (SYRA.R18)."""
import json
import re
import subprocess
from pathlib import Path

from conftest import U, base_graph, good_items, good_placement, good_replies, good_triage, sha

from syr.adapter import Backends
from syr.common import PKG, dump_yaml


class StubRunner:
    """A process runner that records argument list and standard input, and answers as `claude -p` would."""

    def __init__(self, pj, usage=None):
        self.calls, self.pj = [], pj
        self.replies = {"triage": good_triage(pj), "items": good_items(pj), "placement": good_placement(pj)}
        self.usage = usage or U

    def __call__(self, argv, input=None, **kw):
        self.calls.append({"argv": list(argv), "input": input, "kw": kw})
        if argv[1:] == ["--version"]:
            return subprocess.CompletedProcess(argv, 0, stdout="9.9.9 (Claude Code)\n", stderr="")
        name = re.search(r"call `([^`]+)`", input).group(1)
        text = "```yaml\n" + dump_yaml(self.replies[name]) + "```\n"
        out = {"type": "result", "is_error": False, "result": text, "usage": self.usage, "total_cost_usd": 0.01, "duration_ms": 5}
        return subprocess.CompletedProcess(argv, 0, stdout=json.dumps(out), stderr="")


def inputs_named(request):
    return re.findall(r'<input name="([^"]+)">', request)


def test_tc_29_cli_flags_and_message(pj, tmp_path):
    runner = StubRunner(pj)
    assert pj.syr("chapter", "2", "--backend", "cli", runner=runner, out=tmp_path / "o") == 0
    p = [c for c in runner.calls if "-p" in c["argv"]]
    assert len(p) == 3 and all(c["argv"][0] == "claude" for c in runner.calls)
    system = (PKG / "prompts" / "system-chapter.md").read_text()
    want = ["claude", "-p", "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
            "--no-session-persistence", "--output-format", "stream-json", "--verbose", "--model", "test-model", "--effort", "low", "--system-prompt", system]
    for c in p:
        assert c["argv"] == want and "--fallback-model" not in c["argv"]
    first = p[0]["input"]
    task = (PKG / "prompts" / "triage.md").read_text().rstrip()
    assert first.startswith(task + "\n\n<input ")
    assert inputs_named(first) == ["passages.yaml", "earlier-issues.yaml", "rulings.yaml"]
    rd = tmp_path / "o" / "syr" / "graph" / "2"
    body = task + "\n\n" + "\n\n".join(f'<input name="{n}">\n{(rd / "inputs" / n).read_text().rstrip()}\n</input>' for n in inputs_named(first)) + "\n"
    assert first == body  # the prompt and the named inputs only
    log = pj.usage(out=tmp_path / "o")
    assert {e["backend"] for e in log} == {"cli"} and {e["cli_version"] for e in log} == {"9.9.9 (Claude Code)"}


class TwoTurnRunner(StubRunner):
    """A `stream-json` stream in which the reply runs over one turn: the result object holds only the last turn's text."""

    def __call__(self, argv, input=None, **kw):
        r = super().__call__(argv, input=input, **kw)
        if "-p" not in argv:
            return r
        out = json.loads(r.stdout)
        text = out["result"]
        cut = len(text) // 2
        lines = [{"type": "system", "subtype": "init"},
                 {"type": "assistant", "message": {"id": "m1", "content": [{"type": "text", "text": text[:cut]}]}},
                 {"type": "user", "message": {"content": [{"type": "text", "text": "Output token limit hit. Resume directly."}]}},
                 {"type": "assistant", "message": {"id": "m2", "content": [{"type": "text", "text": text[cut:]}]}},
                 {**out, "result": text[cut:], "num_turns": 2}]
        return subprocess.CompletedProcess(argv, 0, stdout="\n".join(json.dumps(x) for x in lines) + "\n", stderr="")


def test_tc_29_reply_over_two_turns(pj, tmp_path):
    """A reply continued in a second turn is read whole, from every assistant message of the stream."""
    out = tmp_path / "o"
    assert pj.syr("chapter", "2", "--backend", "cli", runner=TwoTurnRunner(pj), out=out) == 0
    assert {e["outcome"] for e in pj.usage(out=out)} == {"ok"}
    calls = pj.rundir(out=out) / "calls"
    assert json.loads((calls / "triage.cli.json").read_text())["num_turns"] == 2
    assert (calls / "triage.stream.jsonl").is_file()


def test_tc_30_log_entry(pj, tmp_path):
    out = tmp_path / "o"
    assert pj.run_chapter(good_replies(pj), out=out) == 0
    e = pj.usage(out=out)[0]
    for k in ("name", "stage", "backend", "model", "effort", "cli_version", "sha256", "usage", "summed", "cost_usd", "duration_ms",
              "outcome", "issuer", "run_id"):
        assert k in e, k
    assert e["name"] == "triage" and e["stage"] == "triage" and e["backend"] == "fake" and e["outcome"] == "ok"
    assert e["model"] == "test-model" and e["effort"] == "low" and e["issuer"] == "syr chapter 2" and e["run_id"]
    assert set(e["usage"]) == {"input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"} and e["summed"] == 100
    assert e["sha256"]["system"] == sha(PKG / "prompts" / "system-chapter.md")
    assert e["sha256"]["task"] == sha(PKG / "prompts" / "triage.md")
    rd = pj.rundir(out=out)
    assert e["sha256"]["inputs"] == {n: sha(rd / "inputs" / n) for n in ("passages.yaml", "earlier-issues.yaml", "rulings.yaml")}


def stopped(rd):
    return (rd / "stop.md").is_file() and (rd / "summary.md").is_file()


def test_tc_31_run_bound_refuses_next_call(pj, tmp_path):
    out = tmp_path / "o"
    rd = pj.rundir(out=out)
    (rd / "calls").mkdir(parents=True)
    (rd / "calls" / "usage.jsonl").write_text(json.dumps({"name": "earlier", "summed": 1000000}) + "\n")
    runner = StubRunner(pj)
    assert pj.syr("chapter", "2", "--backend", "cli", runner=runner, out=out) == 3
    assert runner.calls == []  # no process started
    assert len(pj.usage(out=out)) == 1 and stopped(rd)  # TC-47
    assert "SYRA.R13" in (rd / "stop.md").read_text()


def border_replies(pj, **over):
    from test_border import good_border
    return good_border(pj, **over)


def test_tc_31_border_bound_over_builds(pj, tmp_path):
    out = tmp_path / "o"
    comp = out / "syr" / "border" / "compare"
    for k, s in ((1, 600000), (2, 400000)):
        (comp / f"pdf-{k}" / "calls").mkdir(parents=True)
        (comp / f"pdf-{k}" / "calls" / "usage.jsonl").write_text(json.dumps({"name": "border-1", "summed": s}) + "\n")
    code = pj.syr("border", "--form", "pdf", "--build", "2", backends=Backends("fake", border_replies(pj), None), out=out)
    assert code == 3 and len(pj.usage(folder=comp / "pdf-2")) == 1 and stopped(comp / "pdf-2")


def test_tc_32_call_bound_and_run_bound(pj, tmp_path):
    big = {**U, "output_tokens": 200000}
    out = tmp_path / "a"
    assert pj.run_chapter(good_replies(pj, triage=[{"yaml": good_triage(pj), "usage": big}]), out=out) == 3
    assert [e["name"] for e in pj.usage(out=out)] == ["triage"] and stopped(pj.rundir(out=out))
    assert "call bound" in (pj.rundir(out=out) / "stop.md").read_text()
    pj.config["bounds"]["run"]["chapter"] = 150
    pj.save_config()
    out = tmp_path / "b"
    assert pj.run_chapter(good_replies(pj), out=out) == 3  # 100 within the call bound, 200 over the run bound
    assert [e["name"] for e in pj.usage(out=out)] == ["triage", "items"] and stopped(pj.rundir(out=out))
    pj.config["bounds"]["run"]["border"] = 1000
    pj.save_config()
    out = tmp_path / "c"
    comp = out / "syr" / "border" / "compare"
    (comp / "pdf-1" / "calls").mkdir(parents=True)
    (comp / "pdf-1" / "calls" / "usage.jsonl").write_text(json.dumps({"name": "border-1", "summed": 950}) + "\n")
    code = pj.syr("border", "--form", "pdf", "--build", "2", backends=Backends("fake", border_replies(pj), None), out=out)
    assert code == 3 and [e["name"] for e in pj.usage(folder=comp / "pdf-2")] == ["border-1"] and stopped(comp / "pdf-2")


def test_tc_33_failed_call_issued_once_more(pj, tmp_path):
    two = "```yaml\na: 1\n```\n```yaml\nb: 2\n```\n"
    out = tmp_path / "a"
    assert pj.run_chapter(good_replies(pj, triage=[{"text": two, "usage": U}, {"yaml": good_triage(pj), "usage": U}]), out=out) == 0
    log = pj.usage(out=out)
    assert [e["name"] for e in log] == ["triage", "triage", "items", "placement"]
    assert log[0]["outcome"].startswith("failed: 2 closed yaml blocks") and log[1]["outcome"] == "ok"
    out = tmp_path / "b"
    assert pj.run_chapter(good_replies(pj, triage=[{"exit": 1}, {"exit": 1}]), out=out) == 4
    assert [e["outcome"][:20] for e in pj.usage(out=out)] == ["failed: exit status "] * 2 and stopped(pj.rundir(out=out))


def test_tc_34_cut_reply_not_issued_again(pj, tmp_path):
    cut = "```yaml\ntriage:\n  '7': information\n"
    out = tmp_path / "a"
    assert pj.run_chapter(good_replies(pj, triage=[{"text": cut, "usage": U}, {"yaml": good_triage(pj)}]), out=out) == 4
    log = pj.usage(out=out)
    rd = pj.rundir(out=out)
    assert len(log) == 1 and log[0]["outcome"].startswith("cut") and stopped(rd)
    assert (rd / "calls" / "triage.reply.md").read_text() == cut  # the reply kept
    out = tmp_path / "b"  # a stop reason of the output limit
    assert pj.run_chapter(good_replies(pj, triage=[{"yaml": good_triage(pj), "stop_reason": "max_tokens"}]), out=out) == 4
    assert len(pj.usage(out=out)) == 1


def test_tc_35_replay(pj, tmp_path):
    rec = tmp_path / "recorded"
    rec.mkdir()
    (rec / "tri.response.md").write_text("Reply recorded.\n\n```yaml\n" + dump_yaml(good_triage(pj)) + "```\n")
    m = tmp_path / "map.yaml"
    m.write_text(dump_yaml({"calls": {"triage": {"reply": str(rec / "tri.response.md"), "usage": U}}}))
    out = tmp_path / "o"
    code = pj.syr("chapter", "2", "--backend", "replay", "--calls", str(m), runner=lambda *a, **k: (_ for _ in ()).throw(AssertionError("process")), out=out)
    assert code == 4
    log = pj.usage(out=out)
    assert [(e["name"], e["backend"]) for e in log] == [("triage", "replay"), ("items", "replay"), ("items", "replay")]
    assert log[0]["outcome"] == "ok" and all("no recorded reply" in e["outcome"] for e in log[1:])
    assert (rec / "tri.response.md").is_file()  # read in place


def test_tc_36_exit_statuses(pj, tmp_path, capsys):
    assert pj.syr("config", "--check") == 0
    assert pj.syr("check", "areas") == 0
    pj.write_yaml("syr/graph/2.yaml", {**base_graph(pj), "items": base_graph(pj)["items"] + [{"id": "BADAA2", "kind": "requirement"}]})
    assert pj.syr("check", "graph", "2") == 2
    assert pj.syr("review", "9") == 1  # no graph file of chapter 9
    assert pj.syr("answers", "items-gate-2") == 1  # no answers file
    assert pj.syr("migrate-status", "syr/graph/missing.yaml") == 1
    assert pj.syr("border-compare", out=tmp_path / "none") == 1
    assert pj.syr("chapter", "2", "--from", "nostage", "--backend", "fake", backends=Backends("fake", {}, None), out=tmp_path / "x") == 1
    assert pj.run_chapter(good_replies(pj, items=[{"exit": 2}, {"exit": 2}]), out=tmp_path / "y") == 4
    t = pj.yaml("syr/border/product-tree.yaml")
    t["items"][0].pop("soi")
    pj.write_yaml("syr/border/bad-tree.yaml", t)
    assert pj.syr("check", "tree", "syr/border/bad-tree.yaml") == 2
    pj.write("syr/areas/areas.yaml", pj.read("syr/areas/areas.yaml").replace('  "2.2": {area: ports}\n', ""))
    assert pj.syr("check", "areas") == 2
    pj.config["bounds"]["run"]["chapter"] = 0
    pj.save_config()
    assert pj.run_chapter(good_replies(pj), out=tmp_path / "z") == 3
    pj.config["effort"] = ""
    pj.save_config()
    assert pj.syr("config", "--check") == 1


def test_tc_47_stop_and_summary_written(pj, tmp_path):
    """Each stop of TC-31 to TC-34 writes `stop.md` and `summary.md` (SYRA.R30)."""
    cut = "```yaml\ntriage:\n  '7': information\n"
    cases = {"31-run-bound": None,
             "32-call-bound": good_replies(pj, triage=[{"yaml": good_triage(pj), "usage": {**U, "output_tokens": 200000}}]),
             "33-failed-twice": good_replies(pj, triage=[{"exit": 1}, {"exit": 1}]),
             "34-cut": good_replies(pj, triage=[{"text": cut, "usage": U}])}
    for case, replies in cases.items():
        out = tmp_path / case
        rd = pj.rundir(out=out)
        if replies is None:
            (rd / "calls").mkdir(parents=True)
            (rd / "calls" / "usage.jsonl").write_text(json.dumps({"name": "earlier", "summed": 1000000}) + "\n")
            code = pj.syr("chapter", "2", "--backend", "cli", runner=StubRunner(pj), out=out)
        else:
            code = pj.run_chapter(replies, out=out)
        assert code in (3, 4), case
        assert stopped(rd), case
        assert "uv run --project " + str(PKG.parent) + " syr chapter 2" in (rd / "stop.md").read_text(), case
        assert "Checks:" not in (rd / "summary.md").read_text(), case  # no graph of this run yet


def test_tc_47_summary_ignores_project_graph(pj, tmp_path):
    """A run stopped before placement under `--out` reports no checks of the project's own graph file."""
    pj.write_yaml("syr/graph/2.yaml", {"chapter": "2", "items": [{"id": "BAD"}], "without_item": []})
    out = tmp_path / "o"
    replies = good_replies(pj, triage=[{"yaml": good_triage(pj), "usage": {**U, "output_tokens": 200000}}])
    assert pj.run_chapter(replies, out=out) == 3
    assert "Checks:" not in (pj.rundir(out=out) / "summary.md").read_text()
