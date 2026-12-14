"""The call adapter (specification §2.5) and the exit statuses of a stopped run (SYRA.R18, SYRA.R30).

Test cases: TC-30, TC-33, TC-34, TC-35, TC-107, TC-108; the adapter's part of TC-110 (a dry run writes the request and
`sizes.json` and logs no call) and of TC-111 (the corrective call and the merge by key). The `cli` backend runs the
fake `claude` executable of `fixtures/bin/` first on `PATH`; no model is called."""
import json

import pytest

from conftest import yaml_reply
from minidriver import REPLY_SCHEMA, USAGE, Mini, good, prompts, use
from syr.adapter import Adapter, Backends, Call, merge_by_key
from syr.common import BoundStop, CallStop, sha256_file, write
from syr.runstate import Run


def harness(project, tmp_path, backends, out=True, command="split"):
    """A run folder named after `tmp_path`'s last part under the project's calls folder, its adapter and one call."""
    s = project.store(out=tmp_path / "out" if out else None)
    folder = f"split/{tmp_path.name}"
    run = Run(s.cfg.calls_dir, folder, ["split", "--all"], s.cfg, "out" if out else "project")
    system, task, corr = prompts(tmp_path / "prompts")
    inp = write(run.dir / "inputs" / "rows.yaml", "rows:\n- sid: DUT-IF-01\n")
    call = Call(name="split-1", kind="split", stage="split", system=system, task=task, inputs=[inp], reply_schema=REPLY_SCHEMA)
    return s, run, Adapter(run, s.cfg, backends, command, "syr split --all"), call, corr


def usage_log(run):
    p = run.dir / "calls" / "usage.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.is_file() else []


def stream_msg(text, stop="end_turn"):
    return {"text": text, "stop_reason": stop}


def test_tc_107_cli_flags_message_and_stream(project, tmp_path, fake_claude):
    """TC-107 (SYRA.R10, SYRA.R11): the flags, model and effort of SYRA.R10; the message is the task prompt and the
    named inputs only; the reply is the text of the two assistant messages, in order, and parses."""
    text = yaml_reply(good())
    half = len(text) // 2
    fake_claude.set([{"messages": [stream_msg(text[:half], "max_tokens"), stream_msg(text[half:])]}])
    s, run, ad, call, _ = harness(project, tmp_path, Backends("cli"))
    assert ad.issue(call) == good()
    [c] = fake_claude.calls()
    system = call.system.read_text()
    assert c["argv"] == ["-p", "--tools", "", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands",
                         "--no-session-persistence", "--output-format", "stream-json", "--verbose",
                         "--model", "claude-opus-5-5", "--effort", "high", "--system-prompt", system]
    assert "--fallback-model" not in c["argv"]
    want = call.task.read_text().rstrip() + "\n\n" + f'<input name="rows.yaml">\n{call.inputs[0].read_text().rstrip()}\n</input>\n'
    assert c["stdin"] == want
    [e] = usage_log(run)
    assert e["backend"] == "cli" and e["cli_version"] == "9.9.9 (Claude Code)" and e["outcome"] == "ok"
    assert (run.dir / "calls" / "split-1.stream.jsonl").is_file()


def test_tc_107_model_and_effort_per_call_kind(project, tmp_path, fake_claude):
    """SYRA.R10 with §2.3 `model`, `effort`: each call kind its own (SYRA-38 sets one value for all in a project)."""
    project.edit_config(lambda c: (c["model"].update(split="model-of-split"), c["effort"].update(split="low")))
    fake_claude.set([{"messages": [stream_msg(yaml_reply(good()))]}])
    s, run, ad, call, _ = harness(project, tmp_path, Backends("cli"))
    ad.issue(call)
    argv = fake_claude.calls()[0]["argv"]
    assert argv[argv.index("--model") + 1] == "model-of-split" and argv[argv.index("--effort") + 1] == "low"


def test_tc_30_log_entry(project, tmp_path):
    """TC-30 (SYRA.R12): one fake call gives a log entry with every field; each hash equals the file's."""
    b = Backends("fake", {"split-1": {"replies": [{"yaml": good(), "usage": USAGE, "cost": 0.02}]}})
    s, run, ad, call, _ = harness(project, tmp_path, b)
    ad.issue(call)
    [e] = usage_log(run)
    for k in ("name", "stage", "backend", "model", "effort", "cli_version", "sha256", "usage", "summed", "cost_usd",
              "duration_ms", "outcome", "issuer", "run_id"):
        assert k in e, k
    assert (e["name"], e["stage"], e["backend"], e["outcome"]) == ("split-1", "split", "fake", "ok")
    assert (e["model"], e["effort"], e["issuer"], e["run_id"]) == ("claude-opus-5-5", "high", "syr split --all", run.run_id)
    assert set(e["usage"]) == {"input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens"}
    assert e["summed"] == 100 and e["cost_usd"] == 0.02
    assert e["sha256"] == {"system": sha256_file(call.system), "task": sha256_file(call.task),
                           "inputs": {"rows.yaml": sha256_file(call.inputs[0])}}


def test_tc_33_failed_call_issued_once_more(project, tmp_path, fake_claude):
    """TC-33 (SYRA.R15): a reply with two `yaml` blocks, then a good one: one repeat, the run goes on; a process
    exit 1 twice: exit 4."""
    two = "```yaml\na: 1\n```\n```yaml\nb: 2\n```\n"
    fake_claude.set([{"messages": [stream_msg(two)]}, {"messages": [stream_msg(yaml_reply(good()))]}])
    s, run, ad, call, _ = harness(project, tmp_path, Backends("cli"))
    assert ad.issue(call) == good()
    log = usage_log(run)
    assert [e["attempt"] for e in log] == [1, 2]
    assert log[0]["outcome"].startswith("failed: 2 closed yaml blocks") and log[1]["outcome"] == "ok"

    fake_claude.set([{"exit": 1, "messages": []}, {"exit": 1, "messages": []}])
    s, run, ad, call, _ = harness(project, tmp_path / "b", Backends("cli"))
    with pytest.raises(CallStop) as e:
        ad.issue(call)
    assert e.value.code == 4
    assert [x["outcome"][:20] for x in usage_log(run)] == ["failed: exit status "] * 2


@pytest.mark.parametrize("bad, why", [
    ({"messages": [{"text": "```yaml\nrows: [\n```\n", "stop_reason": "end_turn"}]}, "yaml"),
    ({"messages": [{"text": "```yaml\nrows: []\n```\n", "stop_reason": "end_turn"}], "is_error": True}, "is_error"),
])
def test_tc_33_other_failures(project, tmp_path, fake_claude, bad, why):
    """SYRA.R15: YAML that does not parse, `is_error`: each issued once more."""
    fake_claude.set([bad, {"messages": [stream_msg(yaml_reply(good()))]}])
    s, run, ad, call, _ = harness(project, tmp_path, Backends("cli"))
    assert ad.issue(call) == good()
    assert [e["outcome"].split(":")[0] for e in usage_log(run)] == ["failed", "ok"]


def test_tc_33_reply_schema_failure(project, tmp_path):
    """SYRA.R15: a reply that fails its reply schema is a failed call, issued once more."""
    b = Backends("fake", {"split-1": {"replies": [{"yaml": {"rows": [{"text": "no key"}]}}, {"yaml": good()}]}})
    s, run, ad, call, _ = harness(project, tmp_path, b)
    assert ad.issue(call) == good()
    log = usage_log(run)
    assert log[0]["outcome"].startswith("failed: reply schema reply-test")


def test_tc_34_cut_replies(project, tmp_path, fake_claude):
    """TC-34 (SYRA.R190, SYRA.R10): an unclosed fence; a stream whose last assistant message stops at the output limit:
    one call logged, no repeat, exit 4, the reply kept. A stream whose earlier message stops there and whose last ends
    normally: taken as the reply."""
    unclosed = "```yaml\nrows:\n- key: k1\n"
    cases = [{"messages": [stream_msg(unclosed)]},
             {"messages": [stream_msg(yaml_reply(good()), "max_tokens")], "stop_reason": "end_turn"}]
    for i, case in enumerate(cases):
        fake_claude.set([case, {"messages": [stream_msg(yaml_reply(good()))]}])
        s, run, ad, call, _ = harness(project, tmp_path / str(i), Backends("cli"))
        with pytest.raises(CallStop) as e:
            ad.issue(call)
        assert e.value.code == 4 and "SYRA.R190" in str(e.value)
        log = usage_log(run)
        assert len(log) == 1 and log[0]["outcome"].startswith("cut")
        assert (run.dir / "calls" / "split-1.reply.md").read_text() == case["messages"][0]["text"]
        assert len(fake_claude.calls()) == 1
        fake_claude.log.unlink()
    text = yaml_reply(good())
    fake_claude.set([{"messages": [stream_msg(text[:10], "max_tokens"), stream_msg(text[10:])]}])
    s, run, ad, call, _ = harness(project, tmp_path / "third", Backends("cli"))
    assert ad.issue(call) == good()


def test_tc_34_cut_on_the_result(project, tmp_path, fake_claude):
    """SYRA.R190: the stop reason of the output limit on the result of the stream."""
    fake_claude.set([{"messages": [stream_msg(yaml_reply(good()))], "stop_reason": "max_tokens"}])
    s, run, ad, call, _ = harness(project, tmp_path, Backends("cli"))
    with pytest.raises(CallStop):
        ad.issue(call)
    assert len(usage_log(run)) == 1


def test_tc_35_replay(project, tmp_path, monkeypatch):
    """TC-35 (SYRA.R17): a replay map naming a recorded file: no process started, backend `replay` logged; a call with
    no entry fails as SYRA.R15."""
    monkeypatch.setenv("PATH", str(tmp_path / "no-bin"))  # no `claude` reachable
    rec = tmp_path / "recorded"
    write(rec / "split.reply.md", "Recorded reply.\n\n" + yaml_reply(good()))
    m = write(tmp_path / "map.yaml", "calls:\n  split-1:\n    reply: recorded/split.reply.md\n    usage: {input_tokens: 5, output_tokens: 5}\n")
    b = Backends.from_option(f"replay:{m}")
    s, run, ad, call, _ = harness(project, tmp_path, b)
    assert ad.issue(call) == good()
    other = Call(name="split-2", kind="split", stage="split", system=call.system, task=call.task, inputs=call.inputs,
                 reply_schema=REPLY_SCHEMA)
    with pytest.raises(CallStop):
        ad.issue(other)
    log = usage_log(run)
    assert [(e["name"], e["backend"]) for e in log] == [("split-1", "replay"), ("split-2", "replay"), ("split-2", "replay")]
    assert log[0]["summed"] == 10 and log[0]["cli_version"] is None
    assert all("no recorded reply" in e["outcome"] for e in log[1:])
    assert (rec / "split.reply.md").is_file()  # read in place


def test_tc_108_run_bound_refuses_next_call(project, tmp_path, fake_claude):
    """TC-108 (SYRA.R13): a log whose sum equals the run bound: the next call refused, no process started, exit 3."""
    s, run, ad, call, _ = harness(project, tmp_path, Backends("cli"))
    write(run.dir / "calls" / "usage.jsonl", json.dumps({"name": "earlier", "summed": s.cfg.run_bound("split")}) + "\n")
    with pytest.raises(BoundStop) as e:
        ad.issue(call)
    assert e.value.code == 3 and "SYRA.R13" in str(e.value)
    assert fake_claude.calls() == [] and len(usage_log(run)) == 1


def test_tc_108_call_bound_and_run_bound(project, tmp_path):
    """TC-108 (SYRA.R14): a reply over its call bound; a reply within it that brings the run's sum over the run bound:
    the run stops before the next call, exit 3."""
    over_call = {**USAGE, "output_tokens": 70000}  # over bounds.call.split 60000
    b = Backends("fake", {"split-1": {"replies": [{"yaml": good(), "usage": over_call}]}})
    s, run, ad, call, _ = harness(project, tmp_path, b)
    with pytest.raises(BoundStop) as e:
        ad.issue(call)
    assert "call bound" in str(e.value) and e.value.code == 3
    project.edit_config(lambda c: c["bounds"]["run"].update(split=150))
    b = Backends("fake", {"split-1": {"replies": [{"yaml": good(), "usage": USAGE}]},
                          "split-2": {"replies": [{"yaml": good(), "usage": USAGE}]}})
    s, run, ad, call, _ = harness(project, tmp_path / "b", b)
    ad.issue(call)  # 100 of 150
    c2 = Call(name="split-2", kind="split", stage="split", system=call.system, task=call.task, inputs=call.inputs,
              reply_schema=REPLY_SCHEMA)
    with pytest.raises(BoundStop) as e:
        ad.issue(c2)  # 200 > 150
    assert "run bound" in str(e.value)
    assert [x["name"] for x in usage_log(run)] == ["split-1", "split-2"]


def test_tc_108_exit_3_with_stop_report(project, tmp_path, monkeypatch):
    """TC-108 through a command: exit 3, `stop.md` and `summary.md` written (SYRA.R30)."""
    project.edit_config(lambda c: c["bounds"]["run"].update(split=150))
    project.commit_all("bound")
    mini = Mini(tmp_path, {"split/1": [("split-1", "split", "a: 1\n"), ("split-2", "split", "b: 2\n"), ("split-3", "split", "c: 3\n")]})
    use(monkeypatch, mini)
    b = Backends("fake", {n: {"replies": [{"yaml": good(), "usage": USAGE}]} for n in ("split-1", "split-2", "split-3")})
    assert project.syr("split", "--all", out=tmp_path / "out", backends=b) == 3
    rd = project.calls / "split" / "1"
    stop = (rd / "stop.md").read_text()
    assert "SYRA.R14" in stop and "run bound: 150" in stop and "syr split --all" in stop
    assert "Outcome: stopped, exit 3" in (rd / "summary.md").read_text()


def test_tc_110_dry_run_writes_request_and_sizes(project, tmp_path, monkeypatch):
    """TC-110, the adapter's part (SYRA.R31): a dry run writes each request and `sizes.json`, the output estimate at
    `dry_run.output` of its kind marked as an estimate, and logs no call."""
    mini = Mini(tmp_path, {"split/1": [("split-1", "split", "a: 1\n"), ("split-2", "split", "b: 2\n")]})
    use(monkeypatch, mini)
    assert project.syr("split", "--all", "--dry-run", out=tmp_path / "out", backends=Backends("fake", {})) == 0
    d = project.calls / "split" / "1" / "dry-run"
    sizes = json.loads((d / "sizes.json").read_text())
    assert set(sizes) == {"split-1", "split-2"}
    assert sizes["split-1"]["output_tokens"] == {"value": 4000, "estimate": "dry_run.output.split of the configuration (SYRA.R195)"}
    assert sizes["split-1"]["request_chars"] == len((d / "split-1.request.md").read_text())
    assert not (project.calls / "split" / "1" / "calls" / "usage.jsonl").exists()


def test_tc_111_corrective_call_and_merge(project, tmp_path):
    """TC-111, the adapter's part (SYRA.R105): one corrective call carrying the failing items by key, each check's
    message, the rule and the inputs of the call; its reply merged by key, the other items unchanged."""
    first = {"rows": [{"key": "k1", "text": "a"}, {"key": "k2", "text": "bad"}, {"key": "k3", "text": "c"}]}
    fixed = {"rows": [{"key": "k2", "text": "good"}]}
    b = Backends("fake", {"split-1": {"replies": [{"yaml": first}]}, "split-1-corrective": {"replies": [{"yaml": fixed}]}})
    s, run, ad, call, corr = harness(project, tmp_path, b)
    reply = ad.issue(call)
    failures = [{"key": "k2", "item": reply["rows"][1],
                 "checks": [{"check": "call.split", "message": "quote not in its ref"}, {"check": "graph.verbatim", "message": "not verbatim"}]}]
    rules = ["call.split: every quote a part of its ref (method §5)"]
    cr = ad.corrective(call, failures, rules, corr)
    merged, replaced, extra = merge_by_key(reply["rows"], cr["rows"])
    assert merged == [{"key": "k1", "text": "a"}, {"key": "k2", "text": "good"}, {"key": "k3", "text": "c"}]
    assert replaced == ["k2"] and extra == []
    req = (run.dir / "calls" / "split-1-corrective.request.md").read_text()
    assert req.startswith(corr.read_text().rstrip())
    assert "k2" in req and "quote not in its ref" in req and "not verbatim" in req and rules[0] in req
    assert '<input name="rows.yaml">' in req  # the inputs of the call
    log = usage_log(run)
    assert [(e["name"], e["kind"]) for e in log] == [("split-1", "split"), ("split-1-corrective", "corrective")]


def test_cut_reply_not_issued_again_on_resume(project, tmp_path, fake_claude):
    """SYRA.R190 with SYRA.R29: a new start with the request unchanged does not issue a cut call again."""
    fake_claude.set([{"messages": [stream_msg("```yaml\nrows:\n")]}])
    s, run, ad, call, _ = harness(project, tmp_path, Backends("cli"))
    with pytest.raises(CallStop):
        ad.issue(call)
    run2 = Run(s.cfg.calls_dir, run.folder, ["split", "--all"], s.cfg, "out")
    ad2 = Adapter(run2, s.cfg, Backends("cli"), "split", "syr split --all")
    with pytest.raises(CallStop):
        ad2.issue(call)
    assert len(fake_claude.calls()) == 1
